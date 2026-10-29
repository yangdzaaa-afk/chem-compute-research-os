"""Synthetic submit replies must bind the original request before acceptance."""

from __future__ import annotations

import pytest
from chem_compute_core.contracts import RunnerFailure, RunnerFailureKind
from chem_compute_core.runner_dispatcher import (
    RunnerResponseBindingError,
    RunnerSubmissionRejectedError,
)

from chem_compute_campaign import CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    QueueTaskSpec,
    QueueTaskState,
    RunnerQueueState,
    SqliteQueueConsumer,
)

from .test_ssh_slurm_runner_adapter import RecordingRunner, _adapter, _authorization, _payload


def _submit(adapter, payload, *, task_id="task.adapter.001"):
    return adapter.submit_task(
        task_id=task_id,
        runner_profile_ref="cluster.vasp",
        task_payload=payload,
        authorization_ref=DomainRef(ref_id="ticket.adapter.001", ref_type="authorization"),
        resource_hints={},
    )


@pytest.mark.parametrize("field", ["request_id", "task_id", "runner_profile_id"])
def test_foreign_submission_never_enters_active_runs(tmp_path, monkeypatch, field):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    original = runner.submit

    def foreign(request):
        result = original(request)
        return (
            result.model_copy(update={"request_id": "other.request"})
            if field == "request_id"
            else result.model_copy(
                update={"run_handle": result.run_handle.model_copy(update={field: "other"})}
            )
        )

    monkeypatch.setattr(runner, "submit", foreign)
    with pytest.raises(ValueError, match="runner_submit_identity_mismatch"):
        _submit(adapter, _payload(tmp_path, _authorization()))
    assert len(runner.submit_requests) == 1
    assert not adapter._active_runs
    assert not runner.poll_requests
    assert not runner.cancel_requests
    assert not runner.collection_requests


def _alter(result, kind):
    if kind == "request":
        return result.model_copy(update={"request_id": "other.request"})
    if kind in {"task_id", "runner_profile_id"}:
        return result.model_copy(
            update={"run_handle": result.run_handle.model_copy(update={kind: "other"})}
        )
    if kind == "none":
        return None
    if kind == "dict":
        return result.model_dump()
    if kind == "no-handle":
        return result.model_copy(update={"run_handle": None})
    failure = RunnerFailure(
        failure_id="synthetic.failure",
        kind=RunnerFailureKind.SUBMISSION_REJECTED,
        message="private submission detail",
        retryable=True,
    )
    if kind == "failure":
        return result.model_copy(update={"failure": failure})
    return result.model_copy(
        update={"queue_status": result.queue_status.model_copy(update={"failure": failure})}
    )


@pytest.mark.parametrize("kind", ["failure", "status-failure"])
def test_failed_response_is_sanitized_and_not_guaranteed_unsubmitted(tmp_path, monkeypatch, kind):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    original = runner.submit
    monkeypatch.setattr(runner, "submit", lambda req: _alter(original(req), kind))
    with pytest.raises(RunnerResponseBindingError, match="runner_submit_failed") as exc:
        _submit(adapter, _payload(tmp_path, _authorization()))
    assert not isinstance(exc.value, RunnerSubmissionRejectedError)
    assert "private" not in str(exc.value)
    assert len(runner.submit_requests) == 1
    assert not adapter._active_runs


def test_accepted_snapshot_survives_caller_and_runner_mutation(tmp_path, monkeypatch):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    payload = _payload(tmp_path, _authorization())
    payload["authorization"] = _authorization()
    original = runner.submit
    replies = []

    def submit_and_mutate(request):
        result = original(request)
        replies.append(result)
        request.input_bundle.task_id = "mutated.inside.runner"
        request.authorization.allowed_commands.append("unrequested-command")
        return result

    monkeypatch.setattr(runner, "submit", submit_and_mutate)
    run_id = _submit(adapter, payload)
    payload["collection_package"].source_locations.append("other.source")
    payload["authorization"].allowed_actions.clear()
    payload["input_bundle"].task_id = "mutated.by.caller"
    replies[0].run_handle.task_id = "mutated.response"
    replies[0].queue_status.run_id = "mutated.response"
    assert adapter.get_status(run_id).state == RunnerQueueState.RUNNING
    assert adapter.cancel(run_id).state == RunnerQueueState.CANCELLED
    assert adapter.collect_artifacts(run_id) == ("artifact.remote.real.outcar",)
    for request in [*runner.poll_requests, *runner.cancel_requests, *runner.collection_requests]:
        assert request.run_handle.task_id == "task.adapter.001"
        assert "unrequested-command" not in request.authorization.allowed_commands
        assert "run.observe" in request.authorization.allowed_actions
    assert runner.collection_requests[0].collection_package.source_locations == [
        "ssh://cluster/run"
    ]


@pytest.mark.parametrize("field", ["task", "profile", "request", "authorization"])
def test_runner_cannot_rewrite_request_then_return_matching_foreign_identity(
    tmp_path, monkeypatch, field
):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    original = runner.submit
    payload = _payload(tmp_path, _authorization())
    payload["authorization"] = _authorization()

    def mutate(request):
        if field == "task":
            request.input_bundle.task_id = "other.task"
        elif field == "profile":
            request.runner_profile_id = "other.profile"
        elif field == "request":
            request.request_id = "other.request"
        else:
            request.authorization.allowed_actions.clear()
        return original(request)

    monkeypatch.setattr(runner, "submit", mutate)
    if field == "authorization":
        run_id = _submit(adapter, payload)
        assert "run.observe" in adapter._active_runs[run_id].authorization.allowed_actions
    else:
        with pytest.raises(RunnerResponseBindingError, match="runner_submit_identity_mismatch"):
            _submit(adapter, payload)
        assert not adapter._active_runs
    assert payload["input_bundle"].task_id == "task.adapter.001"
    assert "run.observe" in payload["authorization"].allowed_actions


@pytest.mark.parametrize("field", ["task", "external", "authorization", "collection", "inputs"])
def test_reused_run_id_cannot_overwrite_original_execution(tmp_path, monkeypatch, field):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    payload = _payload(tmp_path, _authorization())
    run_id = _submit(adapter, payload)
    original_record = adapter._active_runs[run_id]
    task_id = "task.adapter.001"
    if field == "task":
        task_id = payload["input_bundle"].task_id = "other.task"
    elif field == "authorization":
        payload["authorization"]["allowed_commands"].append("unrequested-command")
    elif field == "collection":
        payload["collection_package"].source_locations.append("other.source")
    elif field == "inputs":
        payload["input_bundle"].artifact_refs.append("other.input")
    else:
        original = runner.submit

        def replace_external(req):
            result = original(req)
            result.run_handle.external_id = "other.external"
            return result

        monkeypatch.setattr(runner, "submit", replace_external)
    with pytest.raises(RunnerResponseBindingError, match="runner_submit_run_conflict"):
        _submit(adapter, payload, task_id=task_id)
    assert len(runner.submit_requests) == 2
    assert adapter._active_runs[run_id] is original_record
    assert adapter.cancel(run_id).state == RunnerQueueState.CANCELLED
    assert runner.cancel_requests[-1].run_handle.task_id == "task.adapter.001"
    assert runner.cancel_requests[-1].run_handle.external_id == "98765"


def test_identical_reply_keeps_last_observation_and_original_handle(tmp_path):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    payload = _payload(tmp_path, _authorization())
    run_id = _submit(adapter, payload)
    record = adapter._active_runs[run_id]
    adapter.get_status(run_id)
    assert _submit(adapter, payload) == run_id
    assert adapter._active_runs[run_id] is record
    assert record.last_status.state == RunnerQueueState.RUNNING
    assert adapter.get_capabilities().current_load == 1


def test_explicit_controlled_context_is_preserved_for_later_lifecycle(tmp_path, monkeypatch):
    from chem_compute_core.contracts import CanonicalExecutionContext

    runner = RecordingRunner()
    adapter = _adapter(runner)
    payload = _payload(tmp_path, _authorization())
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(ref_id="synthetic.rdp", ref_type="rdp"),
        task_graph_ref=payload["execution_package"].task_graph_ref,
        task_ref=DomainRef(ref_id="task.adapter.001", ref_type="task"),
        submission_request_ref=DomainRef(
            ref_id="submit_req.task.adapter.001", ref_type="submission_request"
        ),
    )
    payload["canonical_execution_context"] = context
    original = runner.submit

    def contextual_reply(request):
        result = original(request)
        run_ref = DomainRef(ref_id=result.run_handle.run_id, ref_type="run")
        result.canonical_execution_context = result.run_handle.canonical_execution_context = (
            request.canonical_execution_context.with_run(run_ref)
        )
        result.canonical_execution_chain = result.run_handle.canonical_execution_chain = (
            request.canonical_execution_context.bind_run(run_ref)
        )
        return result

    monkeypatch.setattr(runner, "submit", contextual_reply)
    run_id = _submit(adapter, payload)
    context.task_graph_ref.ref_id = "mutated.after.acceptance"
    assert adapter.cancel(run_id).state == RunnerQueueState.CANCELLED
    handle = runner.cancel_requests[0].run_handle
    assert handle.canonical_execution_context.task_graph_ref.ref_id == "graph.adapter.001"
    assert handle.canonical_execution_chain.run_ref.ref_id == run_id


@pytest.mark.parametrize("kind", ["input", "collection", "authorization", "context"])
def test_invalid_copied_payload_is_rejected_before_underlying_submit(tmp_path, kind):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    payload = _payload(tmp_path, _authorization())
    if kind == "input":
        payload["input_bundle"] = payload["input_bundle"].model_copy(update={"artifact_refs": None})
    elif kind == "collection":
        payload["collection_package"].expected_required_files = None
    elif kind == "authorization":
        payload["authorization"] = _authorization().model_copy(update={"allowed_commands": None})
    else:
        from chem_compute_core.contracts import CanonicalExecutionContext

        payload["canonical_execution_context"] = CanonicalExecutionContext.model_construct(
            task_ref=None
        )
    with pytest.raises(RunnerSubmissionRejectedError):
        _submit(adapter, payload)
    assert not runner.submit_requests


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize(
    "kind",
    [
        "request",
        "task_id",
        "runner_profile_id",
        "none",
        "dict",
        "no-handle",
        "failure",
        "status-failure",
    ],
)
def test_invalid_submit_keeps_queue_claim_across_reopen(tmp_path, monkeypatch, storage, kind):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    original = runner.submit
    monkeypatch.setattr(runner, "submit", lambda req: _alter(original(req), kind))
    dispatcher = InMemoryRunnerDispatcher()
    dispatcher.register_runner("vasp", adapter)
    database = tmp_path / "queue.sqlite3"
    queue = (
        InMemoryQueueConsumer()
        if storage == "memory"
        else SqliteQueueConsumer(database_path=database)
    )
    for name in ["A", "B"]:
        payload = _payload(tmp_path, _authorization())
        payload["input_bundle"].task_id = f"campaign.{name}"
        queue.enqueue_task(
            QueueTaskSpec(
                task_id=f"campaign.{name}",
                campaign_id="campaign",
                graph_id="graph",
                node_id=name,
                engine_family="vasp",
                runner_profile_ref="cluster.vasp",
                task_payload={
                    k: v.model_dump(mode="json") if hasattr(v, "model_dump") else v
                    for k, v in payload.items()
                },
                authorization_ref=DomainRef(ref_id="ticket.adapter.001", ref_type="authorization"),
                decision_package_ref=DomainRef(
                    ref_id="request.synthetic", ref_type="operation_request"
                ),
                depends_on_task_ids=() if name == "A" else ("campaign.A",),
            )
        )
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    before = queue.get_task("campaign.A")
    assert before.state == QueueTaskState.READY
    assert before.dispatch_claim_id and before.run_id is None
    assert not adapter._active_runs
    if storage == "sqlite":
        queue = SqliteQueueConsumer(database_path=database)
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (again,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert again.failure_kind == "dispatch_conflict"
    assert queue.get_task("campaign.A").model_dump() == before.model_dump()
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING
    assert len(runner.submit_requests) == 1
    assert (
        not runner.poll_requests and not runner.collection_requests and not runner.cancel_requests
    )
