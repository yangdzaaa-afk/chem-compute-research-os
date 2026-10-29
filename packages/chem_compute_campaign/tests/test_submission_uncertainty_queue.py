"""Known and uncertain synthetic submissions across queue restarts; no execution."""

from __future__ import annotations

import pytest
from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError

from chem_compute_campaign import CampaignQueueOrchestrator
from chem_compute_core import (
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueTaskState,
    RunnerDispatchReceipt,
    RunnerQueueState,
    RunnerQueueStatus,
    SqliteQueueConsumer,
)

from .test_queue_response_binding import _scenario
from .test_ssh_slurm_runner_adapter import RecordingRunner, _adapter, _authorization, _payload


class AmbiguousRunner(MockEngineRunner):
    def __init__(self):
        super().__init__("vasp", ("default.runner",))
        self.submissions = 0
        self.mode = "normal"
        self.observation_available = False
        self.outputs = ("evidence.synthetic.A",)
        self.collections = 0

    def submit_task(self, **kwargs):
        self.submissions += 1
        if self.mode == "rejected":
            raise RunnerSubmissionRejectedError("synthetic preflight rejection")
        run_id = super().submit_task(**kwargs)
        if self.mode == "value-error":
            raise ValueError("synthetic response lost after acceptance")
        if self.mode == "transport-error":
            raise OSError("synthetic response lost after acceptance")
        return run_id

    def get_status(self, run_id):
        if not self.observation_available:
            raise ValueError("synthetic initial observation unavailable")
        return super().get_status(run_id)

    def collect_artifacts(self, run_id):
        self.collections += 1
        return self.outputs


def _real_dispatch_scenario(tmp_path, storage):
    queue, _, _, context, database = _scenario(tmp_path, storage)
    runner = AmbiguousRunner()
    dispatcher = InMemoryRunnerDispatcher()
    dispatcher.register_runner("vasp", runner)
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    return queue, runner, dispatcher, orchestrator, context, database


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("mode", ["value-error", "transport-error"])
def test_uncertain_accepted_submission_never_automatically_resubmits(tmp_path, storage, mode):
    queue, runner, dispatcher, orchestrator, context, database = _real_dispatch_scenario(
        tmp_path, storage
    )
    runner.mode = mode
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    task = queue.get_task("campaign.A")
    assert task.state == QueueTaskState.READY
    assert task.dispatch_claim_id
    assert task.run_id is None
    assert task.retry_count == 0
    assert task.failure_message is None
    assert len(runner._runs) == 1
    if storage == "sqlite":
        queue = SqliteQueueConsumer(database_path=database)
        orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (report,) = orchestrator.reconcile_active_tasks(**context)
    assert report.blockers == ("dispatch_claim_unresolved",)
    (again,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert again.failure_kind == "dispatch_conflict"
    assert runner.submissions == 1
    assert runner.collections == 0
    assert queue.get_task("campaign.A").model_dump() == task.model_dump()
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("outputs", [("evidence.synthetic.A",), (), ("unrelated.evidence",)])
def test_known_run_survives_query_failure_then_uses_original_output_gate(
    tmp_path, storage, outputs
):
    queue, runner, dispatcher, orchestrator, context, database = _real_dispatch_scenario(
        tmp_path, storage
    )
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert isinstance(result, RunnerDispatchReceipt)
    assert result.initial_state == RunnerQueueState.SUBMITTED
    assert result.runner_metadata["initial_status_verified"] is False
    assert queue.get_task("campaign.A").state == QueueTaskState.DISPATCHED
    if storage == "sqlite":
        queue = SqliteQueueConsumer(database_path=database)
        orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (report,) = orchestrator.reconcile_active_tasks(**context)
    assert report.blockers == ("runner_status_unavailable",)
    assert orchestrator.dispatch_ready_tasks(campaign_id="campaign") == ()
    runner.observation_available = True
    runner.outputs = outputs
    runner._runs[result.run_id] = RunnerQueueStatus(
        run_id=result.run_id, state=RunnerQueueState.COMPLETED
    )
    orchestrator.reconcile_active_tasks(**context)
    task = queue.get_task("campaign.A")
    assert task.state == (
        QueueTaskState.COMPLETED if outputs == ("evidence.synthetic.A",) else QueueTaskState.FAILED
    )
    assert task.produced_evidence_refs == (
        outputs if task.state == QueueTaskState.COMPLETED else ()
    )
    assert queue.get_task("campaign.B").state == (
        QueueTaskState.READY if task.state == QueueTaskState.COMPLETED else QueueTaskState.PENDING
    )
    assert runner.submissions == 1
    assert runner.collections == 1


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
def test_guaranteed_pre_submission_rejection_releases_claim(tmp_path, storage):
    queue, runner, _, orchestrator, _, _ = _real_dispatch_scenario(tmp_path, storage)
    runner.mode = "rejected"
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert result.failure_kind == "submission_rejected"
    task = queue.get_task("campaign.A")
    assert task.state == QueueTaskState.FAILED
    assert task.dispatch_claim_id is None
    assert task.run_id is None
    assert runner._runs == {}
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
def test_uncertain_failure_flag_cannot_opt_into_retry(tmp_path, storage):
    queue, dispatcher, orchestrator, _, _ = _scenario(tmp_path, storage)
    dispatcher.result_kind = "failure"
    dispatcher.result_changes = {"failure_kind": "submission_uncertain", "retryable": True}
    orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    task = queue.get_task("campaign.A")
    assert task.dispatch_claim_id
    assert task.state == QueueTaskState.READY
    assert (
        orchestrator.dispatch_ready_tasks(campaign_id="campaign")[0].failure_kind
        == "dispatch_conflict"
    )
    assert len(dispatcher.dispatches) == 1


@pytest.mark.parametrize("failure", ["local-preflight", "underlying-value", "underlying-transport"])
def test_adapter_only_guarantees_rejection_before_underlying_submit(tmp_path, monkeypatch, failure):
    from chem_compute_core import DomainRef, RunnerDispatchRequest

    runner = RecordingRunner()
    adapter = _adapter(runner)
    payload = _payload(tmp_path, _authorization())
    if failure == "local-preflight":
        payload.pop("authorization")
    else:
        original_submit = runner.submit

        def submit_then_lose_response(request):
            original_submit(request)
            error = ValueError if failure == "underlying-value" else OSError
            raise error("private underlying detail")

        monkeypatch.setattr(runner, "submit", submit_then_lose_response)
    dispatcher = InMemoryRunnerDispatcher()
    dispatcher.register_runner("vasp", adapter)
    result = dispatcher.dispatch_task(
        RunnerDispatchRequest(
            task_id="task.adapter.001",
            campaign_id="campaign.synthetic",
            engine_family="vasp",
            runner_profile_ref="cluster.vasp",
            task_payload=payload,
            authorization_ref=DomainRef(ref_id="ticket.adapter.001", ref_type="authorization"),
            decision_package_ref=DomainRef(
                ref_id="request.synthetic", ref_type="operation_request"
            ),
        )
    )
    assert result.failure_kind == (
        "submission_rejected" if failure == "local-preflight" else "submission_uncertain"
    )
    assert not result.retryable
    assert len(runner.submit_requests) == (0 if failure == "local-preflight" else 1)
    assert "private" not in result.failure_message
