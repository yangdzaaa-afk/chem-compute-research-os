"""Production SQL with a small transactional fake, never a database connection."""

from __future__ import annotations

import copy
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    QueueTaskSpec,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerQueueState,
    RunnerQueueStatus,
)

from .test_postgresql_runner_registry_authority import _registry, _request, _ticket

TERMINAL = [RunnerQueueState.COMPLETED, RunnerQueueState.FAILED, RunnerQueueState.CANCELLED]
ACTIVE = [s for s in RunnerQueueState if s not in TERMINAL]


class TransactionDatabase:
    """Emulate only this adapter's SELECT/UPDATE and commit boundary.

    Both old and new SQL are supported, so the assertions express accounting
    outcomes independently of the new statement shape. The local lock proves
    fake interleaving only, not PostgreSQL isolation or server syntax.
    """

    def __init__(self):
        self.rows = {
            run_id: {"runner_id": "runner.registry.001", "state": "running", "completed_at": None}
            for run_id in ("run.A", "run.B")
        }
        self.load = 2
        self.capacity = 0
        self.max_runs = 2
        self.lock = threading.RLock()
        self.lock_attempt = threading.Event()
        self.connections = []

    def connect(self):
        conn = TransactionConnection(self)
        self.connections.append(conn)
        return conn

    def snapshot(self):
        return copy.deepcopy((self.rows, self.load, self.capacity))


class TransactionConnection:
    def __init__(self, database):
        self.database = database
        self.working = None
        self.row = None
        self.commands = []
        self.locked = False
        self.fail_at = None
        self.fail_rollback = False
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def cursor(self, **_kwargs):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def execute(self, sql, params):
        self.commands.append((sql, params))
        statement = " ".join(sql.split())
        if statement.startswith("SELECT"):
            if ".runner_registrations" in statement and self.database.capacity <= 0:
                self.working = list(self.database.snapshot())
                self.row = None
                return
            if "FOR UPDATE" in statement:
                self.database.lock_attempt.set()
                self.database.lock.acquire()
                self.locked = True
            self.working = list(self.database.snapshot())
            self.row = (
                {"runner_id": "runner.registry.001"}
                if ".runner_registrations" in statement
                else copy.deepcopy(self.working[0].get(params[0]))
            )
            return
        assert self.working is not None, "write without a run lookup"
        if statement.startswith("INSERT"):
            columns = statement.split("(", 1)[1].split(")", 1)[0].replace(" ", "").split(",")
            row = dict(zip(columns, params, strict=True))
            assert row["run_id"] not in self.working[0]
            row["completed_at"] = None
            self.working[0][row["run_id"]] = row
            stage = "insert"
        elif ".runner_dispatches" in statement:
            assignments = re.findall(r"(\w+)\s*=\s*%s", statement.split("WHERE")[0])
            for field, value in zip(assignments, params[:-1], strict=True):
                self.working[0][params[-1]][field] = value
            stage = "dispatch-write"
        elif ".runner_registrations" in statement:
            if "current_load = current_load + 1" in statement:
                self.working[1] += 1
                self.working[2] -= 1
            else:
                self.working[1] = max(0, self.working[1] - 1)
                self.working[2] = min(self.database.max_runs, self.working[2] + 1)
            stage = "capacity-write"
        else:
            pytest.fail(f"unexpected SQL: {statement}")
        if self.fail_at == stage:
            raise OSError(f"synthetic {stage} failure")

    def fetchone(self):
        return self.row

    def commit(self):
        self.commits += 1
        if self.fail_at == "commit-before":
            raise OSError("synthetic commit acknowledgement lost before commit")
        self.database.rows, self.database.load, self.database.capacity = copy.deepcopy(self.working)
        self.working = None
        self._unlock()
        if self.fail_at == "commit-after":
            raise OSError("synthetic commit acknowledgement lost after commit")

    def rollback(self):
        self.rollbacks += 1
        if self.fail_rollback:
            raise OSError("synthetic rollback unavailable")
        self.working = None
        self._unlock()

    def close(self):
        self.closed = True
        self.working = None
        self._unlock()

    def _unlock(self):
        if self.locked:
            self.locked = False
            self.database.lock.release()


class LifecycleRunner:
    def __init__(self):
        self.state = RunnerQueueState.CANCELLED
        self.calls = []
        self.before_reply = None

    def _reply(self, operation, run_id):
        self.calls.append((operation, run_id))
        if self.before_reply:
            self.before_reply()
        return RunnerQueueStatus(run_id=run_id, state=self.state)

    def get_status(self, run_id):
        return self._reply("observe", run_id)

    def cancel(self, run_id):
        return self._reply("cancel", run_id)

    def submit_task(self, **_kwargs):
        self.calls.append(("submit", "run.C"))
        return "run.C"


def _setup(monkeypatch, database=None, runner=None):
    database = database or TransactionDatabase()
    runner = runner or LifecycleRunner()
    registry = _registry(monkeypatch, lambda _ref: None)
    registry._runner_cache["runner.registry.001"] = runner
    returned = []
    monkeypatch.setattr(registry, "_get_connection", database.connect)
    monkeypatch.setattr(registry, "_return_connection", returned.append)
    return registry, database, runner, returned


def _invoke(registry, operation, run_id="run.A"):
    return getattr(registry, "get_runner_status" if operation == "observe" else "cancel_run")(
        run_id=run_id
    )


@pytest.mark.parametrize("state", ACTIVE)
@pytest.mark.parametrize("operation", ["observe", "cancel"])
def test_nonterminal_response_keeps_capacity_reserved(monkeypatch, state, operation):
    registry, db, runner, _ = _setup(monkeypatch)
    runner.state = state
    assert _invoke(registry, operation).state == state
    assert (db.load, db.capacity) == (2, 0)
    assert db.rows["run.A"]["completed_at"] is None


@pytest.mark.parametrize("state", TERMINAL)
def test_terminal_poll_releases_once_and_preserves_first_completion_time(monkeypatch, state):
    registry, db, runner, _ = _setup(monkeypatch)
    runner.state = state
    _invoke(registry, "observe")
    first = db.rows["run.A"]["completed_at"]
    assert first is not None
    assert (db.load, db.capacity) == (1, 1)
    for _ in range(3):
        _invoke(registry, "observe")
    assert db.rows["run.A"]["completed_at"] == first
    assert (db.load, db.capacity) == (1, 1)


def test_repeated_cancel_never_releases_another_running_tasks_slot(monkeypatch):
    registry, db, runner, _ = _setup(monkeypatch)
    _invoke(registry, "cancel")
    with pytest.raises(ValueError, match="run_already_terminal"):
        _invoke(registry, "cancel")
    assert runner.calls == [("cancel", "run.A")]
    assert (db.load, db.capacity) == (1, 1)
    assert db.rows["run.B"]["state"] == "running"


@pytest.mark.parametrize("state", TERMINAL)
@pytest.mark.parametrize(
    "operations",
    [
        ("observe", "cancel"),
        ("cancel", "observe"),
        ("cancel", "cancel", "observe"),
        ("observe", "observe", "observe"),
    ],
)
def test_poll_cancel_interleavings_release_exactly_once(monkeypatch, state, operations):
    registry, db, runner, _ = _setup(monkeypatch)
    runner.state = state
    for index, operation in enumerate(operations):
        if index > 0 and operation == "cancel":
            with pytest.raises(ValueError, match="run_already_terminal"):
                _invoke(registry, operation)
        else:
            _invoke(registry, operation)
        assert (db.load, db.capacity) == (1, 1)


def test_separate_runs_release_their_own_capacity_and_object_reconstruction_reads_marker(
    monkeypatch,
):
    registry, db, runner, _ = _setup(monkeypatch)
    _invoke(registry, "cancel")
    registry, _, _, _ = _setup(monkeypatch, db, runner)
    _invoke(registry, "observe")
    assert (db.load, db.capacity) == (1, 1)
    _invoke(registry, "observe", "run.B")
    assert (db.load, db.capacity) == (0, 2)


@pytest.mark.parametrize(
    "old_state,new_state", [(a, b) for a in TERMINAL for b in RunnerQueueState if a != b]
)
def test_known_terminal_state_cannot_change(monkeypatch, old_state, new_state):
    registry, db, runner, _ = _setup(monkeypatch)
    db.rows["run.A"].update(state=old_state.value, completed_at=datetime.now(UTC))
    db.load, db.capacity = 1, 1
    before = db.snapshot()
    runner.state = new_state
    with pytest.raises(ValueError, match="runner_status_terminal_conflict"):
        _invoke(registry, "observe")
    assert db.snapshot() == before


@pytest.mark.parametrize("state", TERMINAL)
def test_legacy_terminal_poll_without_completion_marker_reconciles_once(monkeypatch, state):
    registry, db, runner, _ = _setup(monkeypatch)
    db.rows["run.A"]["state"] = state.value
    runner.state = state
    with pytest.raises(ValueError, match="run_already_terminal"):
        _invoke(registry, "cancel")
    assert runner.calls == []
    _invoke(registry, "observe")
    _invoke(registry, "observe")
    assert (db.load, db.capacity) == (1, 1)


def test_existing_completion_marker_is_never_counted_twice_even_for_old_active_row(monkeypatch):
    registry, db, _runner, _ = _setup(monkeypatch)
    marker = datetime.now(UTC)
    db.rows["run.A"]["completed_at"] = marker
    db.load, db.capacity = 1, 1
    _invoke(registry, "cancel")
    _invoke(registry, "observe")
    assert (db.load, db.capacity) == (1, 1)
    assert db.rows["run.A"]["completed_at"] == marker


@pytest.mark.parametrize(
    "stage", ["dispatch-write", "capacity-write", "commit-before", "commit-after"]
)
def test_transaction_failure_and_lost_acknowledgement_do_not_double_release(monkeypatch, stage):
    registry, db, runner, returned = _setup(monkeypatch)
    connect = db.connect
    first = True

    def connection():
        nonlocal first
        conn = connect()
        if first:
            conn.fail_at = stage
            first = False
        return conn

    monkeypatch.setattr(registry, "_get_connection", connection)
    before = db.snapshot()
    with pytest.raises(OSError, match="synthetic"):
        _invoke(registry, "cancel")
    assert returned[-1].rollbacks == 1
    if stage != "commit-after":
        assert db.snapshot() == before
    else:
        assert (db.load, db.capacity) == (1, 1)
    _invoke(registry, "observe")
    _invoke(registry, "observe")
    assert (db.load, db.capacity) == (1, 1)
    assert runner.calls.count(("cancel", "run.A")) == 1


def test_rollback_failure_discards_connection_instead_of_reusing_pending_writes(monkeypatch):
    registry, db, _, returned = _setup(monkeypatch)
    conn = db.connect()
    conn.fail_at = "capacity-write"
    conn.fail_rollback = True
    monkeypatch.setattr(registry, "_get_connection", lambda: conn)
    before = db.snapshot()
    with pytest.raises(OSError, match="capacity-write"):
        _invoke(registry, "cancel")
    assert conn.closed
    assert returned == []
    assert db.snapshot() == before


def test_run_lock_precedes_engine_call_and_covers_capacity_transaction(monkeypatch):
    registry, db, runner, _ = _setup(monkeypatch)

    def before_reply():
        conn = db.connections[-1]
        assert conn.locked
        assert "FOR UPDATE" in conn.commands[0][0]
        assert len(conn.commands) == 1

    runner.before_reply = before_reply
    _invoke(registry, "observe")
    conn = db.connections[-1]
    assert ".runner_dispatches" in conn.commands[1][0]
    assert ".runner_registrations" in conn.commands[2][0]
    assert conn.commits == 1
    assert not conn.locked


def test_two_local_clients_observing_same_run_share_one_fake_locked_release(monkeypatch):
    registry, db, runner, _ = _setup(monkeypatch)
    other, _, _, _ = _setup(monkeypatch, db, runner)
    entered, release = threading.Event(), threading.Event()

    def pause_first_reply():
        if not entered.is_set():
            entered.set()
            assert release.wait(3)

    runner.before_reply = pause_first_reply
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_invoke, registry, "observe")
        assert entered.wait(3)
        db.lock_attempt.clear()
        second = pool.submit(_invoke, other, "observe")
        assert db.lock_attempt.wait(3)
        release.set()
        assert first.result(timeout=3).is_terminal
        assert second.result(timeout=3).is_terminal
    assert (db.load, db.capacity) == (1, 1)


def test_terminal_observation_allows_next_queued_candidate_through_production_dispatch(monkeypatch):
    from chem_compute_campaign import CampaignQueueOrchestrator

    registry, db, runner, _ = _setup(monkeypatch)
    ticket = _ticket()
    registry._authorization_ticket_resolver = lambda _ref: ticket
    denied = registry.dispatch_task(_request())
    assert isinstance(denied, RunnerDispatchFailure)
    assert denied.failure_kind == "runner_unavailable"
    assert runner.calls == []
    _invoke(registry, "observe")
    assert (db.load, db.capacity) == (1, 1)
    runner.state = RunnerQueueState.RUNNING
    request = _request()
    queue = InMemoryQueueConsumer()
    queue.enqueue_task(
        QueueTaskSpec(
            task_id=request.task_id,
            campaign_id=request.campaign_id,
            graph_id="graph.synthetic",
            node_id="next-candidate",
            engine_family=request.engine_family,
            runner_profile_ref=request.runner_profile_ref,
            task_payload=request.task_payload,
            authorization_ref=DomainRef(
                ref_id=ticket.authorization_ticket_id, ref_type="authorization"
            ),
            decision_package_ref=request.decision_package_ref,
        )
    )
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=registry)
    (accepted,) = orchestrator.dispatch_ready_tasks(campaign_id=request.campaign_id)
    assert isinstance(accepted, RunnerDispatchReceipt)
    assert accepted.run_id == "run.C"
    assert queue.get_task(request.task_id).run_id == "run.C"
    assert (db.load, db.capacity) == (2, 0)
    assert db.rows["run.B"]["state"] == "running"
    assert db.rows["run.C"]["state"] == "running"
    assert runner.calls.count(("submit", "run.C")) == 1
