"""Synthetic response identity checks at the queue/dispatcher boundary."""

from __future__ import annotations

from typing import Any

import pytest

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    QueueTaskState,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    RunnerQueueState,
    RunnerQueueStatus,
    SqliteQueueConsumer,
)


class SyntheticDispatcher:
    """No engine execution; responses can be replaced independently of requests."""

    def __init__(self) -> None:
        self.dispatches: list[RunnerDispatchRequest] = []
        self.queries: list[str] = []
        self.collections: list[str] = []
        self.result_kind = "success"
        self.result_changes: dict[str, Any] = {}
        self.invalid_result: str | None = None
        self.status = RunnerQueueStatus(run_id="run.synthetic.A", state=RunnerQueueState.COMPLETED)

    def dispatch_task(self, request: RunnerDispatchRequest) -> Any:
        self.dispatches.append(request)
        if self.invalid_result == "exception":
            raise OSError("synthetic transport lost after possible submission")
        fields = {
            "task_id": request.task_id,
            "engine_family": request.engine_family,
            "runner_profile_ref": request.runner_profile_ref,
        }
        if self.result_kind == "success":
            response = RunnerDispatchReceipt(
                **fields,
                run_id="run.synthetic.A",
                initial_state=RunnerQueueState.SUBMITTED,
            )
        else:
            response = RunnerDispatchFailure(
                **fields,
                failure_kind="runner_unavailable",
                failure_message="synthetic runner unavailable",
                retryable=False,
            )
        if self.invalid_result == "none":
            return None
        if self.invalid_result == "dict":
            return response.model_dump(mode="python")
        if self.invalid_result == "copied":
            return response.model_copy(update={"run_id": ""})
        if self.invalid_result == "failure-copied":
            self.result_kind = "failure"
            return RunnerDispatchFailure(
                **fields, failure_kind="synthetic", failure_message="synthetic", retryable=False
            ).model_copy(update={"retryable": "invalid"})
        if self.invalid_result == "version":
            return response.model_copy(update={"contract_version": "unsupported.v999"})
        return response.model_copy(update=self.result_changes)

    def get_runner_status(self, *, run_id: str) -> RunnerQueueStatus:
        self.queries.append(run_id)
        return self.status

    def collect_artifacts(self, *, run_id: str) -> tuple[str, ...]:
        self.collections.append(run_id)
        return ("evidence.synthetic.A",)


def _scenario(tmp_path, storage):
    database = tmp_path / "queue.sqlite3"
    queue = (
        InMemoryQueueConsumer()
        if storage == "memory"
        else SqliteQueueConsumer(database_path=database)
    )
    dispatcher = SyntheticDispatcher()
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    nodes = tuple(
        CampaignDagNodeSpec(
            node_id=name,
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="compute_task",
            task_ref_id=f"task.{name}",
            task_ref_type="synthetic_task",
            depends_on=() if name == "A" else ("A",),
            evidence_output_refs=(f"evidence.synthetic.{name}",),
            resource_hints={"cpus": 1},
        )
        for name in ("A", "B")
    )
    context = {"campaign_id": "campaign", "graph_id": "graph", "nodes": nodes}
    orchestrator.submit_campaign(
        **context,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.synthetic"),
        decision_package_ref=DomainRef(ref_type="operation_request", ref_id="request.synthetic"),
    )
    return queue, dispatcher, orchestrator, context, database


def _assert_claim_preserved(queue, dispatcher, orchestrator, context, database, storage):
    task = queue.get_task("campaign.A")
    assert task.state == QueueTaskState.READY
    assert task.dispatch_claim_id
    assert task.run_id is None
    assert task.retry_count == 0
    assert task.failure_message is None
    assert task.produced_evidence_refs == ()
    assert queue.get_ready_tasks() == ()
    if storage == "sqlite":
        queue = SqliteQueueConsumer(database_path=database)
        orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    assert queue.get_task("campaign.A").model_dump() == task.model_dump()
    (report,) = orchestrator.reconcile_active_tasks(**context)
    assert report.disposition == "needs_attention"
    assert report.blockers == ("dispatch_claim_unresolved",)
    (again,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert again.failure_kind == "dispatch_conflict"
    assert len(dispatcher.dispatches) == 1
    assert dispatcher.collections == []
    assert queue.get_task("campaign.A").model_dump() == task.model_dump()


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("result_kind", ["success", "failure"])
@pytest.mark.parametrize("field", ["task_id", "engine_family", "runner_profile_ref"])
def test_mismatched_dispatch_response_keeps_claim_without_binding_or_retry(
    tmp_path, storage, result_kind, field
):
    queue, dispatcher, orchestrator, context, database = _scenario(tmp_path, storage)
    dispatcher.result_kind = result_kind
    dispatcher.result_changes = {field: "other-identity"}
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "dispatch_identity_mismatch"
    assert result.task_id == "campaign.A"
    assert result.engine_family == "vasp"
    assert result.runner_profile_ref == "default.runner"
    assert not result.retryable
    assert "other-identity" not in result.failure_message
    _assert_claim_preserved(queue, dispatcher, orchestrator, context, database, storage)


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("invalid_result", ["none", "dict", "copied", "failure-copied", "version"])
def test_invalid_dispatch_response_is_uncertain_and_does_not_release_claim(
    tmp_path, storage, invalid_result
):
    queue, dispatcher, orchestrator, context, database = _scenario(tmp_path, storage)
    dispatcher.invalid_result = invalid_result
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "dispatch_result_invalid"
    assert not result.retryable
    _assert_claim_preserved(queue, dispatcher, orchestrator, context, database, storage)


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
def test_ambiguous_transport_exception_preserves_original_claim(tmp_path, storage):
    queue, dispatcher, orchestrator, context, database = _scenario(tmp_path, storage)
    dispatcher.invalid_result = "exception"
    with pytest.raises(OSError, match="synthetic transport lost"):
        orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    _assert_claim_preserved(queue, dispatcher, orchestrator, context, database, storage)


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("state", list(RunnerQueueState))
def test_wrong_run_status_never_updates_task_or_collects_or_releases_child(
    tmp_path, storage, state
):
    queue, dispatcher, orchestrator, context, _ = _scenario(tmp_path, storage)
    orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    before = {name: queue.get_task(f"campaign.{name}").model_dump() for name in ("A", "B")}
    dispatcher.status = RunnerQueueStatus(run_id="another.run", state=state)
    with pytest.raises(ValueError, match=r"^runner_status_identity_mismatch$"):
        orchestrator.poll_and_update(**context)
    assert dispatcher.queries == ["run.synthetic.A"]
    assert dispatcher.collections == []
    assert queue.get_ready_tasks() == ()
    assert {name: queue.get_task(f"campaign.{name}").model_dump() for name in ("A", "B")} == before


@pytest.mark.parametrize("before_state", ["dispatched", "running"])
@pytest.mark.parametrize("wrong_status", ["identity", "copied", "dict"])
def test_restart_reports_untrusted_status_and_can_later_recover_without_resubmission(
    tmp_path, before_state, wrong_status
):
    queue, dispatcher, orchestrator, context, database = _scenario(tmp_path, "sqlite")
    orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    if before_state == "running":
        queue.update_runner_state(task_id="campaign.A", runner_state=RunnerQueueState.RUNNING)
    original = queue.get_task("campaign.A").model_dump()
    queue = SqliteQueueConsumer(database_path=database)
    restarted = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    if wrong_status == "identity":
        dispatcher.status = RunnerQueueStatus(
            run_id="another.run", state=RunnerQueueState.COMPLETED
        )
    elif wrong_status == "copied":
        dispatcher.status = dispatcher.status.model_copy(update={"state": "not-a-state"})
    else:
        dispatcher.status = dispatcher.status.model_dump()
    (report,) = restarted.reconcile_active_tasks(**context)
    assert report.disposition == "needs_attention"
    expected = (
        "runner_status_identity_mismatch" if wrong_status == "identity" else "runner_status_invalid"
    )
    assert report.blockers == (expected,)
    assert queue.get_task("campaign.A").model_dump() == original
    assert dispatcher.collections == []
    assert len(dispatcher.dispatches) == 1
    dispatcher.status = RunnerQueueStatus(
        run_id="run.synthetic.A", state=RunnerQueueState.COMPLETED
    )
    (recovered,) = restarted.reconcile_active_tasks(**context)
    assert recovered.disposition == "reconciled_completed"
    assert recovered.evidence_refs == ("evidence.synthetic.A",)
    assert dispatcher.collections == ["run.synthetic.A"]
    assert [task.spec.node_id for task in queue.get_ready_tasks()] == ["B"]
    assert restarted.reconcile_active_tasks(**context) == ()
    assert len(dispatcher.dispatches) == 1


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("result_kind", ["success", "failure"])
def test_matching_response_retains_existing_success_and_failure_paths(
    tmp_path, storage, result_kind
):
    queue, dispatcher, orchestrator, context, _ = _scenario(tmp_path, storage)
    dispatcher.result_kind = result_kind
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    task = queue.get_task("campaign.A")
    assert task.dispatch_claim_id is None
    assert task.retry_count == 0
    if result_kind == "success":
        assert isinstance(result, RunnerDispatchReceipt)
        assert task.run_id == result.run_id
        orchestrator.poll_and_update(**context)
        assert dispatcher.collections == [result.run_id]
        assert queue.get_task("campaign.A").state == QueueTaskState.COMPLETED
        assert [task.spec.node_id for task in queue.get_ready_tasks()] == ["B"]
    else:
        assert isinstance(result, RunnerDispatchFailure)
        assert task.state == QueueTaskState.FAILED
        assert task.failure_message == result.failure_message
        assert not result.retryable
        assert task.run_id is None
        assert dispatcher.collections == []
