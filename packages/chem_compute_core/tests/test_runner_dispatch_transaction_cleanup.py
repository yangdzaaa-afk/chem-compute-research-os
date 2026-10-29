"""Dispatch transaction cleanup with an in-memory connection and synthetic runner."""

from __future__ import annotations

import chem_compute_core.postgresql_runner_registry as registry_module
import pytest
from chem_compute_core.runner_dispatcher import (
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerSubmissionRejectedError,
)

from .test_dispatch_submission_uncertainty import SyntheticRunner
from .test_postgresql_runner_registry_authority import _registry, _request, _ticket


class DispatchConnection:
    """Track a transaction until commit, rollback or close, without a driver."""

    def __init__(self):
        self.row = {"runner_id": "runner.registry.001"}
        self.fail_at = None
        self.fail_rollback = False
        self.fail_close = False
        self.active = False
        self.closed = False
        self.commits = 0
        self.rollbacks = 0
        self.events = []

    def cursor(self, **_kwargs):
        if self.fail_at == "cursor":
            raise OSError("synthetic cursor unavailable")
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def execute(self, sql, _params):
        self.active = True
        stage = sql.lstrip().split(None, 1)[0].lower()
        self.events.append(stage)
        if self.fail_at == stage:
            raise OSError(f"synthetic {stage} unavailable")

    def fetchone(self):
        if self.fail_at == "fetch":
            raise OSError("synthetic fetch unavailable")
        return self.row

    def commit(self):
        self.commits += 1
        self.events.append("commit")
        if self.fail_at == "commit-before":
            raise OSError("synthetic commit unavailable")
        self.active = False
        if self.fail_at == "commit-after":
            raise OSError("synthetic commit acknowledgement lost")

    def rollback(self):
        self.rollbacks += 1
        self.events.append("rollback")
        if self.fail_rollback:
            raise OSError("synthetic rollback unavailable")
        self.active = False

    def close(self):
        self.events.append("close")
        if self.fail_close:
            raise OSError("synthetic close unavailable")
        self.active = False
        self.closed = True


def _setup(monkeypatch):
    registry = _registry(monkeypatch, lambda _ref: _ticket())
    connection = DispatchConnection()
    runner = SyntheticRunner()
    # Exercise the real local pool; accidental creation of a real connection fails.
    registry._initialized = True
    registry._connections = [connection]
    registry._runner_cache["runner.registry.001"] = runner
    monkeypatch.setattr(
        registry_module.psycopg2,
        "connect",
        lambda **_kwargs: pytest.fail("real database connection is forbidden"),
        raising=False,
    )
    return registry, connection, runner


@pytest.mark.parametrize("missing", ["registration", "cached-runner"])
def test_unavailable_runner_returns_idle_connection_and_next_dispatch_recovers(
    monkeypatch, missing
):
    registry, conn, runner = _setup(monkeypatch)
    if missing == "registration":
        conn.row = None
    else:
        registry._runner_cache.clear()

    result = registry.dispatch_task(_request())

    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "runner_unavailable" and result.retryable
    assert runner.calls == 0
    assert not conn.active, "early return leaked a transaction into the pool"
    assert conn.rollbacks == 1 and conn.commits == 0
    assert registry._connections == [conn]
    conn.row = {"runner_id": "runner.registry.001"}
    registry._runner_cache["runner.registry.001"] = runner

    recovered = registry.dispatch_task(_request())

    assert isinstance(recovered, RunnerDispatchReceipt)
    assert runner.calls == 1 and conn.commits == 1 and conn.rollbacks == 1
    assert registry._connections == [conn] and not conn.active and not conn.closed


@pytest.mark.parametrize("stage", ["cursor", "select", "fetch"])
def test_lookup_error_is_preserved_and_clean_connection_can_be_reused(monkeypatch, stage):
    registry, conn, runner = _setup(monkeypatch)
    conn.fail_at = stage

    with pytest.raises(OSError, match=f"synthetic {stage} unavailable"):
        registry.dispatch_task(_request())

    assert runner.calls == 0
    assert not conn.active and not conn.closed
    assert conn.rollbacks == 1 and conn.commits == 0
    assert registry._connections == [conn]
    conn.fail_at = None
    assert isinstance(registry.dispatch_task(_request()), RunnerDispatchReceipt)
    assert runner.calls == 1 and not conn.active


def test_successful_commit_does_not_rollback_or_close_reusable_connection(monkeypatch):
    registry, conn, runner = _setup(monkeypatch)
    result = registry.dispatch_task(_request())
    assert isinstance(result, RunnerDispatchReceipt)
    assert runner.calls == 1
    assert conn.events == ["select", "insert", "update", "commit"]
    assert not conn.active and not conn.closed
    assert conn.commits == 1 and conn.rollbacks == 0
    assert registry._connections == [conn]


def _fail_submission(conn, runner, stage):
    if stage == "rejected":
        runner.submit_error = RunnerSubmissionRejectedError("synthetic rejection before submit")
    elif stage == "submit":
        runner.submit_error = OSError("synthetic submission acknowledgement lost")
    elif stage == "invalid-id":
        runner.run_id = ""
    else:
        conn.fail_at = stage


@pytest.mark.parametrize(
    "stage",
    ["rejected", "submit", "invalid-id", "insert", "update", "commit-before", "commit-after"],
)
def test_post_submit_cleanup_keeps_rejection_or_uncertainty_without_retry(monkeypatch, stage):
    registry, conn, runner = _setup(monkeypatch)
    _fail_submission(conn, runner, stage)

    result = registry.dispatch_task(_request())

    assert isinstance(result, RunnerDispatchFailure)
    expected = "submission_rejected" if stage == "rejected" else "submission_uncertain"
    assert result.failure_kind == expected and not result.retryable
    assert runner.calls == 1
    assert conn.rollbacks == 1 and not conn.active and not conn.closed
    assert registry._connections == [conn]


@pytest.mark.parametrize("close_fails", [False, True])
@pytest.mark.parametrize(
    "stage",
    [
        "registration",
        "cached-runner",
        "cursor",
        "select",
        "fetch",
        "rejected",
        "submit",
        "invalid-id",
        "insert",
        "update",
        "commit-before",
        "commit-after",
    ],
)
def test_failed_rollback_discards_connection_and_preserves_original_outcome(
    monkeypatch, stage, close_fails
):
    registry, conn, runner = _setup(monkeypatch)
    conn.fail_rollback = True
    conn.fail_close = close_fails
    if stage == "registration":
        conn.row = None
    elif stage == "cached-runner":
        registry._runner_cache.clear()
    else:
        _fail_submission(conn, runner, stage)

    if stage in {"cursor", "select", "fetch"}:
        with pytest.raises(OSError, match=f"synthetic {stage} unavailable"):
            registry.dispatch_task(_request())
    else:
        result = registry.dispatch_task(_request())
        assert isinstance(result, RunnerDispatchFailure)
        expected = (
            "runner_unavailable"
            if stage in {"registration", "cached-runner"}
            else "submission_rejected"
            if stage == "rejected"
            else "submission_uncertain"
        )
        assert result.failure_kind == expected
        assert result.retryable == (expected == "runner_unavailable")

    assert conn.rollbacks == 1
    assert conn.events[-2:] == ["rollback", "close"]
    assert conn.closed == (not close_fails)
    assert registry._connections == [], "failed cleanup returned an unsafe connection"
    assert runner.calls == (
        0 if stage in {"registration", "cached-runner", "cursor", "select", "fetch"} else 1
    )
