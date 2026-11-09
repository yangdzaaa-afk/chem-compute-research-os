"""Stale recovery must retain run identity and the normal completion evidence gate."""

from __future__ import annotations

from datetime import timedelta

import pytest
from chem_compute_campaign.fault_recovery import FaultRecoveryManager

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator, fault_recovery
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    QueueTaskSpec,
    QueueTaskState,
    RunnerQueueState,
    RunnerQueueStatus,
    SqliteQueueConsumer,
)


class SyntheticObservations:
    def __init__(self) -> None:
        self.status = RunnerQueueStatus(run_id="run.synthetic.A", state=RunnerQueueState.RUNNING)
        self.refs = ("output.expected.A",)
        self.error: Exception | None = None
        self.collection_error = False
        self.queries: list[str] = []
        self.collections: list[str] = []

    def get_runner_status(self, *, run_id):
        self.queries.append(run_id)
        if self.error:
            raise self.error
        return self.status

    def collect_artifacts(self, *, run_id):
        self.collections.append(run_id)
        if self.collection_error:
            raise OSError("synthetic output temporarily unavailable")
        return self.refs

    def dispatch_task(self, request):
        raise AssertionError("Recovery must never submit a task")


def _scenario(tmp_path, monkeypatch, storage="memory", before_state="running"):
    database = tmp_path / "queue.sqlite3"
    queue = (
        InMemoryQueueConsumer()
        if storage == "memory"
        else SqliteQueueConsumer(database_path=database)
    )
    nodes = []
    for name in ("A", "B"):
        deps = () if name == "A" else ("A",)
        queue.enqueue_task(
            QueueTaskSpec(
                task_id=f"campaign.{name}",
                campaign_id="campaign",
                graph_id="graph",
                node_id=name,
                engine_family="vasp",
                runner_profile_ref="synthetic.runner",
                task_payload={},
                authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.synthetic"),
                decision_package_ref=DomainRef(
                    ref_type="operation_request", ref_id="request.synthetic"
                ),
                evidence_refs=("source.input",),
                depends_on_task_ids=tuple(f"campaign.{dep}" for dep in deps),
            )
        )
        nodes.append(
            CampaignDagNodeSpec(
                node_id=name,
                engine_family="vasp",
                owner_package="chem_compute_vasp",
                node_type="compute_task",
                task_ref_id=f"task.{name}",
                task_ref_type="synthetic_task",
                depends_on=deps,
                evidence_output_refs=(f"output.expected.{name}",),
            )
        )
    queue.mark_dispatched(
        task_id="campaign.A", run_id="run.synthetic.A", runner_profile_ref="synthetic.runner"
    )
    if before_state == "running":
        queue.update_runner_state(task_id="campaign.A", runner_state=RunnerQueueState.RUNNING)
    moment = queue.get_task("campaign.A").state_updated_at + timedelta(hours=2)

    class Clock:
        @staticmethod
        def now(zone=None):
            return moment

    monkeypatch.setattr(fault_recovery, "datetime", Clock)
    dispatcher = SyntheticObservations()
    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=dispatcher)
    context = {"campaign_id": "campaign", "graph_id": "graph", "nodes": tuple(nodes)}
    return queue, dispatcher, manager, context, database


def _records(queue):
    return [queue.get_task(f"campaign.{name}").model_dump() for name in ("A", "B")]


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("state", list(RunnerQueueState))
def test_wrong_run_cannot_fail_cancel_or_complete_stale_task(tmp_path, monkeypatch, storage, state):
    queue, dispatcher, manager, _, _ = _scenario(tmp_path, monkeypatch, storage)
    before = _records(queue)
    dispatcher.status = RunnerQueueStatus(run_id="other.run", state=state)
    assert manager.recover_stale_tasks() == ()
    assert _records(queue) == before
    assert queue.get_ready_tasks() == ()
    assert dispatcher.collections == []
    assert dispatcher.queries == ["run.synthetic.A"]
    (report,) = manager.last_task_reconciliations
    assert report.blockers == ("runner_status_identity_mismatch",)
    assert report.disposition == "needs_attention"
    assert report.before_state == report.after_state == QueueTaskState.RUNNING
    assert manager.get_recovery_statistics()["total_recoveries"] == 0


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize(
    "invalid", ["none", "dict", "copied", "value-error", "os-error", "missing-run"]
)
def test_invalid_or_unknown_run_remains_unresolved_without_mutation(
    tmp_path, monkeypatch, storage, invalid
):
    queue, dispatcher, manager, _, _ = _scenario(tmp_path, monkeypatch, storage)
    before = _records(queue)
    if invalid == "none":
        dispatcher.status = None
    elif invalid == "dict":
        dispatcher.status = dispatcher.status.model_dump()
    elif invalid == "copied":
        dispatcher.status = dispatcher.status.model_copy(update={"state": "invalid"})
    elif invalid in {"value-error", "os-error"}:
        dispatcher.error = (
            ValueError("private.run.details")
            if invalid == "value-error"
            else OSError("private.run.details")
        )
    else:
        missing = queue.get_task("campaign.A").model_copy(update={"run_id": None})
        monkeypatch.setattr(queue, "get_active_tasks", lambda **kwargs: (missing,))
    assert manager.recover_stale_tasks() == ()
    assert _records(queue) == before
    assert dispatcher.collections == []
    (report,) = manager.last_task_reconciliations
    expected = (
        "runner_run_id_missing"
        if invalid == "missing-run"
        else "runner_status_unavailable"
        if invalid in {"value-error", "os-error"}
        else "runner_status_invalid"
    )
    assert report.blockers == (expected,)
    assert "private.run.details" not in report.model_dump_json()
    assert report.disposition == "needs_attention"


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("before_state", ["dispatched", "running"])
@pytest.mark.parametrize("outcome", ["valid", "empty", "input-only", "unavailable"])
def test_completion_requires_plan_context_and_can_resume_through_existing_gate(
    tmp_path, monkeypatch, storage, before_state, outcome
):
    queue, dispatcher, manager, context, database = _scenario(
        tmp_path, monkeypatch, storage, before_state
    )
    dispatcher.status = RunnerQueueStatus(
        run_id="run.synthetic.A", state=RunnerQueueState.COMPLETED
    )
    if outcome == "empty":
        dispatcher.refs = ()
    elif outcome == "input-only":
        dispatcher.refs = ("source.input",)
    dispatcher.collection_error = outcome == "unavailable"
    before = _records(queue)
    assert manager.recover_stale_tasks() == ()
    assert _records(queue) == before
    assert dispatcher.collections == []
    (report,) = manager.last_task_reconciliations
    assert report.disposition == "needs_attention"
    assert report.blockers == ("campaign_completion_context_required",)
    assert report.before_state == report.after_state == QueueTaskState(before_state)
    assert manager.get_recovery_statistics()["total_recoveries"] == 0
    if storage == "sqlite":
        queue = SqliteQueueConsumer(database_path=database)
        assert _records(queue) == before
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (resolved,) = orchestrator.reconcile_active_tasks(**context)
    if outcome == "valid":
        assert resolved.disposition == "reconciled_completed"
        assert resolved.evidence_refs == ("output.expected.A",)
        assert [t.spec.node_id for t in queue.get_ready_tasks()] == ["B"]
    elif outcome == "unavailable":
        assert resolved.disposition == "needs_attention"
        assert _records(queue) == before
        dispatcher.collection_error = False
        (resolved,) = orchestrator.reconcile_active_tasks(**context)
        assert resolved.disposition == "reconciled_completed"
    else:
        assert resolved.disposition == "reconciled_failed"
        assert resolved.blockers == ("evidence_collection_incomplete",)
        assert queue.get_ready_tasks() == ()
    assert queue.get_task("campaign.A").retry_count == 0


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("state", [RunnerQueueState.FAILED, RunnerQueueState.CANCELLED])
def test_confirmed_own_terminal_state_is_recorded_without_retry_and_reports_reset(
    tmp_path, monkeypatch, storage, state
):
    queue, dispatcher, manager, _, _ = _scenario(tmp_path, monkeypatch, storage)
    assert manager.last_task_reconciliations == ()
    dispatcher.status = RunnerQueueStatus(run_id="run.synthetic.A", state=state)
    (record,) = manager.recover_stale_tasks(max_retries=10)
    assert record.state == QueueTaskState(state.value)
    assert record.run_id == "run.synthetic.A"
    assert record.retry_count == 0
    assert dispatcher.collections == []
    assert queue.get_ready_tasks() == ()
    (report,) = manager.last_task_reconciliations
    assert report.after_state == record.state
    assert report.disposition == f"reconciled_{state.value}"
    assert report.blockers == ()
    assert manager.get_recovery_statistics()["total_recoveries"] == 1
    assert manager.recover_stale_tasks() == ()
    assert manager.last_task_reconciliations == ()


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("state", [RunnerQueueState.FAILED, RunnerQueueState.CANCELLED])
def test_stale_terminal_observation_cannot_mutate_a_new_attempt(
    tmp_path, monkeypatch, storage, state
):
    queue, dispatcher, manager, _, _ = _scenario(tmp_path, monkeypatch, storage)
    old_attempt = queue.get_task("campaign.A")

    def retry_while_observing(*, run_id):
        assert run_id == old_attempt.run_id
        retried = queue.mark_failed(
            task_id="campaign.A",
            failure_message="retry while stale status is in flight",
            retryable=True,
            expected_run_id=old_attempt.run_id,
            expected_attempt_id=old_attempt.attempt_id,
        )
        assert retried.state == QueueTaskState.READY
        new_attempt = queue.mark_dispatched(
            task_id="campaign.A",
            run_id="run.synthetic.new",
            runner_profile_ref="synthetic.runner",
        )
        queue.update_runner_state(
            task_id="campaign.A",
            runner_state=RunnerQueueState.RUNNING,
            expected_run_id=new_attempt.run_id,
            expected_attempt_id=new_attempt.attempt_id,
        )
        return RunnerQueueStatus(run_id=run_id, state=state)

    monkeypatch.setattr(dispatcher, "get_runner_status", retry_while_observing)

    assert manager.recover_stale_tasks() == ()
    current = queue.get_task("campaign.A")
    assert current.state == QueueTaskState.RUNNING
    assert current.run_id == "run.synthetic.new"
    assert current.retry_count == 1
    assert queue.get_ready_tasks() == ()
    assert dispatcher.collections == []
    (report,) = manager.last_task_reconciliations
    assert report.disposition == "superseded"
    assert report.blockers == ("queue_attempt_identity_mismatch",)
    assert report.before_state == QueueTaskState.RUNNING
    assert report.after_state == QueueTaskState.RUNNING
    assert manager.get_recovery_statistics()["total_recoveries"] == 0


@pytest.mark.parametrize("age", [3599, 3600, 3601])
def test_age_only_controls_observation_never_creates_retry(tmp_path, monkeypatch, age):
    queue, dispatcher, manager, _, _ = _scenario(tmp_path, monkeypatch)
    before = _records(queue)
    moment = queue.get_task("campaign.A").state_updated_at + timedelta(seconds=age)

    class Clock:
        @staticmethod
        def now(zone=None):
            return moment

    monkeypatch.setattr(fault_recovery, "datetime", Clock)
    assert manager.recover_stale_tasks(max_retries=10) == ()
    assert _records(queue) == before
    assert len(dispatcher.queries) == (0 if age < 3600 else 1)
    if age >= 3600:
        assert manager.last_task_reconciliations[0].disposition == "observed_active"
    else:
        assert manager.last_task_reconciliations == ()


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
def test_untrusted_task_does_not_block_independent_confirmed_failure(
    tmp_path, monkeypatch, storage
):
    queue, dispatcher, manager, _, _ = _scenario(tmp_path, monkeypatch, storage)
    original = _records(queue)
    queue.enqueue_task(
        queue.get_task("campaign.A").spec.model_copy(
            update={"task_id": "campaign.C", "node_id": "C"}
        )
    )
    queue.mark_dispatched(
        task_id="campaign.C", run_id="run.synthetic.C", runner_profile_ref="synthetic.runner"
    )
    future = queue.get_task("campaign.C").state_updated_at + timedelta(hours=2)

    class Clock:
        @staticmethod
        def now(zone=None):
            return future

    monkeypatch.setattr(fault_recovery, "datetime", Clock)

    def observe(*, run_id):
        dispatcher.queries.append(run_id)
        return RunnerQueueStatus(
            run_id="other.run" if run_id == "run.synthetic.A" else run_id,
            state=RunnerQueueState.FAILED,
        )

    monkeypatch.setattr(dispatcher, "get_runner_status", observe)
    (failed,) = manager.recover_stale_tasks()
    assert failed.spec.task_id == "campaign.C"
    assert failed.state == QueueTaskState.FAILED
    assert _records(queue) == original
    reports = {r.task_id: r for r in manager.last_task_reconciliations}
    assert reports["campaign.A"].blockers == ("runner_status_identity_mismatch",)
    assert reports["campaign.C"].disposition == "reconciled_failed"
    assert dispatcher.collections == []
