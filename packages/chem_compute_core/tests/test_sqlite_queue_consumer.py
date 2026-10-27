"""Source-backed tests for the local durable queue consumer."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.queue_consumer import QueueTaskSpec, QueueTaskState
from chem_compute_core.sqlite_queue_consumer import (
    SQLITE_QUEUE_SCHEMA_VERSION,
    SqliteQueueConsumer,
    SqliteQueueIntegrityError,
)


def _spec(task_id: str, *, depends_on: tuple[str, ...] = ()) -> QueueTaskSpec:
    return QueueTaskSpec(
        task_id=task_id,
        campaign_id="campaign-0331",
        graph_id="graph-0331",
        node_id=f"node-{task_id}",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={"task": task_id, "created": "fixture"},
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth-0331"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision-0331"),
        evidence_refs=("input-evidence",),
        depends_on_task_ids=depends_on,
        resource_hints={"cores": 1},
        enqueued_at=datetime(2026, 10, 27, 10, 0, tzinfo=UTC),
    )


def test_round_trip_across_instances_preserves_spec_and_metrics(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    first = SqliteQueueConsumer(database_path=database)
    created = first.enqueue_task(_spec("task-a"))

    second = SqliteQueueConsumer(database_path=database)
    restored = second.get_task("task-a")

    assert restored == created
    assert restored is not None
    assert restored.spec.task_payload == {"task": "task-a", "created": "fixture"}
    assert second.get_metrics().ready_count == 1


def test_dependency_release_survives_restart(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    first = SqliteQueueConsumer(database_path=database)
    first.enqueue_task(_spec("parent"))
    child = first.enqueue_task(_spec("child", depends_on=("parent",)))
    assert child.state == QueueTaskState.PENDING

    first.mark_dispatched(task_id="parent", run_id="run-parent", runner_profile_ref="local.mock")
    first.update_runner_state(task_id="parent", runner_state=RunnerQueueState.RUNNING)
    first.mark_completed(task_id="parent", evidence_refs=("evidence-parent",))

    second = SqliteQueueConsumer(database_path=database)
    restored = second.get_task("child")
    assert restored is not None
    assert restored.state == QueueTaskState.READY
    assert second.get_ready_tasks()[0].spec.task_id == "child"


def test_duplicate_enqueue_fails_closed_and_preserves_original(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    original = queue.enqueue_task(_spec("same"))

    with pytest.raises(ValueError, match="already exists"):
        queue.enqueue_task(_spec("same"))

    assert queue.get_task("same") == original


def test_lifecycle_retry_cancel_and_active_recovery_survive_restart(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    queue.enqueue_task(_spec("active"))
    queue.mark_dispatched(task_id="active", run_id="run-active", runner_profile_ref="local.mock")
    running = queue.update_runner_state(task_id="active", runner_state=RunnerQueueState.RUNNING)
    assert running.state == QueueTaskState.RUNNING

    restarted = SqliteQueueConsumer(database_path=database)
    active = restarted.get_active_tasks()
    assert len(active) == 1
    assert active[0].run_id == "run-active"
    assert active[0].state == QueueTaskState.RUNNING

    retried = restarted.mark_failed(
        task_id="active", failure_message="temporary runner failure", retryable=True
    )
    assert retried.state == QueueTaskState.READY
    assert retried.retry_count == 1
    cancelled = restarted.cancel_task("active")
    assert cancelled.state == QueueTaskState.CANCELLED
    assert SqliteQueueConsumer(database_path=database).get_task("active") == cancelled


def test_completion_persists_run_and_evidence(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    queue.enqueue_task(_spec("complete"))
    queue.mark_dispatched(
        task_id="complete", run_id="run-complete", runner_profile_ref="local.mock"
    )
    queue.update_runner_state(task_id="complete", runner_state=RunnerQueueState.RUNNING)
    completed = queue.mark_completed(task_id="complete", evidence_refs=("e-1", "e-2"))

    restored = SqliteQueueConsumer(database_path=database).get_task("complete")
    assert restored == completed
    assert restored is not None
    assert restored.produced_evidence_refs == ("e-1", "e-2")


@pytest.mark.parametrize(
    "mutation",
    [
        pytest.param(lambda payload: "{broken", id="malformed-json"),
        pytest.param(lambda payload: {**payload, "state": "not-a-state"}, id="invalid-state"),
        pytest.param(
            lambda payload: {**payload, "contract_version": "future.queue.v99"}, id="schema-drift"
        ),
    ],
)
def test_corrupt_records_fail_closed(tmp_path, mutation) -> None:
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    queue.enqueue_task(_spec("corrupt"))

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "select record_json from queue_tasks where task_id = ?", ("corrupt",)
        ).fetchone()
        assert row is not None
        original = json.loads(row[0])
        changed = mutation(original)
        record_json = (
            changed
            if isinstance(changed, str)
            else json.dumps(changed, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        )
        digest = hashlib.sha256(record_json.encode("utf-8")).hexdigest()
        connection.execute(
            "update queue_tasks set record_json = ?, record_sha256 = ? where task_id = ?",
            (record_json, digest, "corrupt"),
        )

    with pytest.raises(SqliteQueueIntegrityError):
        SqliteQueueConsumer(database_path=database).get_task("corrupt")


def test_digest_mismatch_and_schema_marker_drift_fail_closed(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    queue.enqueue_task(_spec("integrity"))

    with sqlite3.connect(database) as connection:
        connection.execute(
            "update queue_tasks set record_sha256 = ? where task_id = ?",
            ("0" * 64, "integrity"),
        )
    with pytest.raises(SqliteQueueIntegrityError):
        SqliteQueueConsumer(database_path=database).get_task("integrity")

    with sqlite3.connect(database) as connection:
        connection.execute(
            "update queue_meta set value = ? where key = ?",
            ("chem_compute_core.sqlite_queue_consumer.v99", "schema_version"),
        )
    with pytest.raises(SqliteQueueIntegrityError):
        SqliteQueueConsumer(database_path=database).get_metrics()


def test_missing_dependency_is_not_ready(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    queue.enqueue_task(_spec("orphan", depends_on=("missing",)))

    assert queue.get_ready_tasks() == ()
    assert queue.get_task("orphan").state == QueueTaskState.PENDING


def test_schema_is_initialized_with_explicit_marker(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    SqliteQueueConsumer(database_path=database)

    with sqlite3.connect(database) as connection:
        value = connection.execute(
            "select value from queue_meta where key = 'schema_version'"
        ).fetchone()
    assert value == (SQLITE_QUEUE_SCHEMA_VERSION,)


def test_concurrent_duplicate_enqueue_has_one_winner_and_readable_database(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"

    def enqueue() -> str:
        try:
            SqliteQueueConsumer(database_path=database).enqueue_task(_spec("race"))
            return "created"
        except ValueError:
            return "duplicate"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(executor.map(lambda _: enqueue(), range(2)))

    assert sorted(results) == ["created", "duplicate"]
    restored = SqliteQueueConsumer(database_path=database).get_task("race")
    assert restored is not None
    assert restored.state == QueueTaskState.READY


def test_concurrent_ready_claim_has_one_winner_and_hides_task(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    SqliteQueueConsumer(database_path=database).enqueue_task(_spec("claim-race"))

    def claim(claim_id: str) -> str:
        try:
            SqliteQueueConsumer(database_path=database).claim_ready_task(
                task_id="claim-race", claim_id=claim_id
            )
            return "won"
        except ValueError as exc:
            assert str(exc) == "dispatch_claim_conflict"
            return "lost"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(executor.map(claim, ("claim-a", "claim-b")))

    assert sorted(results) == ["lost", "won"]
    queue = SqliteQueueConsumer(database_path=database)
    assert queue.get_ready_tasks() == ()
    assert len(queue.get_dispatch_claims()) == 1


def test_claim_release_and_matching_dispatch_are_restart_safe(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    queue = SqliteQueueConsumer(database_path=database)
    queue.enqueue_task(_spec("claim-release"))
    queue.claim_ready_task(task_id="claim-release", claim_id="claim-1")
    assert queue.get_ready_tasks() == ()
    queue.release_dispatch_claim(task_id="claim-release", claim_id="claim-1")
    assert queue.get_ready_tasks()[0].spec.task_id == "claim-release"
    queue.claim_ready_task(task_id="claim-release", claim_id="claim-2")
    dispatched = queue.mark_dispatched(
        task_id="claim-release",
        run_id="run-claim-release",
        runner_profile_ref="local.mock",
        claim_id="claim-2",
    )
    assert dispatched.dispatch_claim_id is None
    assert SqliteQueueConsumer(database_path=database).get_dispatch_claims() == ()
