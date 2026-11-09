from __future__ import annotations

import pytest
from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.in_memory_queue_consumer import InMemoryQueueConsumer
from chem_compute_core.queue_consumer import QueueTaskSpec, QueueTaskState
from chem_compute_core.recovery_receipts import build_completion_output_receipt
from chem_compute_core.sqlite_queue_consumer import SqliteQueueConsumer


def _spec(task_id: str, *, depends_on: tuple[str, ...] = ()) -> QueueTaskSpec:
    return QueueTaskSpec(
        task_id=task_id,
        campaign_id="campaign.receipts",
        graph_id="graph.receipts",
        node_id=task_id,
        engine_family="gaussian",
        runner_profile_ref="local.fixture",
        task_payload={},
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.receipts"),
        decision_package_ref=DomainRef(
            ref_type="research_decision", ref_id="decision.receipts"
        ),
        depends_on_task_ids=depends_on,
    )


@pytest.mark.parametrize("backend", ["memory", "sqlite"])
def test_runner_completion_observation_does_not_release_child(backend, tmp_path) -> None:
    queue = (
        InMemoryQueueConsumer()
        if backend == "memory"
        else SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite3")
    )
    queue.enqueue_task(_spec("parent"))
    child = queue.enqueue_task(_spec("child", depends_on=("parent",)))
    assert child.state == QueueTaskState.PENDING

    queue.mark_dispatched(task_id="parent", run_id="run.parent", runner_profile_ref="local.fixture")
    queue.update_runner_state(task_id="parent", runner_state=RunnerQueueState.RUNNING)
    observed = queue.update_runner_state(
        task_id="parent", runner_state=RunnerQueueState.COMPLETED
    )

    assert observed.state == QueueTaskState.RUNNING
    assert observed.runner_state == RunnerQueueState.COMPLETED
    assert queue.get_task("child").state == QueueTaskState.PENDING
    assert queue.get_ready_tasks() == ()

    with pytest.raises(ValueError, match="completion_output_refs_required"):
        queue.mark_completed(task_id="parent", evidence_refs=())
    wrong_receipt = build_completion_output_receipt(
        task_id="another-task",
        run_id="run.parent",
        attempt_id=observed.attempt_id,
        output_refs=("output.parent",),
    )
    with pytest.raises(ValueError, match="dependency_completion_task_mismatch"):
        queue.mark_completed(
            task_id="parent",
            evidence_refs=("output.parent",),
            completion_receipt=wrong_receipt,
        )
    assert queue.get_task("child").state == QueueTaskState.PENDING

    completed = queue.mark_completed(
        task_id="parent", evidence_refs=("output.parent",)
    )
    assert completed.state == QueueTaskState.COMPLETED
    assert completed.completion_receipt is not None
    assert completed.completion_receipt.task_id == "parent"
    assert completed.completion_receipt.run_id == "run.parent"
    assert completed.completion_receipt.attempt_id == completed.attempt_id
    assert queue.get_task("child").state == QueueTaskState.READY
    assert tuple(task.spec.task_id for task in queue.get_ready_tasks()) == ("child",)


def test_memory_terminal_failure_and_cancel_preserve_attempt_lineage() -> None:
    queue = InMemoryQueueConsumer()
    queue.enqueue_task(_spec("failed"))
    queue.enqueue_task(_spec("cancelled"))

    failed_dispatch = queue.mark_dispatched(
        task_id="failed", run_id="run.failed", runner_profile_ref="local.fixture"
    )
    cancelled_dispatch = queue.mark_dispatched(
        task_id="cancelled", run_id="run.cancelled", runner_profile_ref="local.fixture"
    )
    failed = queue.mark_failed(
        task_id="failed", failure_message="fixture failure", retryable=False
    )
    cancelled = queue.cancel_task("cancelled")

    assert failed.attempt_id == failed_dispatch.attempt_id
    assert cancelled.attempt_id == cancelled_dispatch.attempt_id


@pytest.mark.parametrize("backend", ["memory", "sqlite"])
def test_stale_attempt_cannot_complete_fail_or_update_retried_task(backend, tmp_path) -> None:
    queue = (
        InMemoryQueueConsumer()
        if backend == "memory"
        else SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite3")
    )
    queue.enqueue_task(_spec("parent"))
    queue.enqueue_task(_spec("child", depends_on=("parent",)))
    old_dispatch = queue.mark_dispatched(
        task_id="parent", run_id="run.old", runner_profile_ref="local.fixture"
    )
    queue.update_runner_state(task_id="parent", runner_state=RunnerQueueState.RUNNING)
    queue.mark_failed(
        task_id="parent",
        failure_message="retry old attempt",
        retryable=True,
        expected_run_id=old_dispatch.run_id,
        expected_attempt_id=old_dispatch.attempt_id,
    )
    new_dispatch = queue.mark_dispatched(
        task_id="parent", run_id="run.new", runner_profile_ref="local.fixture"
    )
    queue.update_runner_state(task_id="parent", runner_state=RunnerQueueState.RUNNING)

    stale_identity = {
        "expected_run_id": old_dispatch.run_id,
        "expected_attempt_id": old_dispatch.attempt_id,
    }
    with pytest.raises(ValueError, match="queue_attempt_identity_mismatch"):
        queue.mark_completed(
            task_id="parent",
            evidence_refs=("artifact.from.old.run",),
            **stale_identity,
        )
    with pytest.raises(ValueError, match="queue_attempt_identity_mismatch"):
        queue.mark_failed(
            task_id="parent",
            failure_message="stale old-run failure",
            retryable=False,
            **stale_identity,
        )
    with pytest.raises(ValueError, match="queue_attempt_identity_mismatch"):
        queue.update_runner_state(
            task_id="parent",
            runner_state=RunnerQueueState.FAILED,
            **stale_identity,
        )

    current = queue.get_task("parent")
    assert current.state == QueueTaskState.RUNNING
    assert current.run_id == new_dispatch.run_id
    assert current.attempt_id == new_dispatch.attempt_id
    assert current.completion_receipt is None
    assert queue.get_task("child").state == QueueTaskState.PENDING
    assert queue.get_ready_tasks() == ()
