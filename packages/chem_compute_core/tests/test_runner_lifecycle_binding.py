"""Response binding before production dispatcher returns or database writes."""

from __future__ import annotations

import pytest

from chem_compute_core import InMemoryRunnerDispatcher, RunnerQueueState, RunnerQueueStatus

from .test_dispatch_submission_uncertainty import FakeConnection, SyntheticRunner
from .test_postgresql_runner_registry_authority import _registry, _request, _ticket


@pytest.fixture(params=["memory", "postgres-fake"])
def lifecycle_case(request, monkeypatch):
    runner = SyntheticRunner()
    connection = None
    if request.param == "memory":
        dispatcher = InMemoryRunnerDispatcher()
        dispatcher.register_runner("vasp", runner)
    else:
        ticket = _ticket()
        dispatcher = _registry(monkeypatch, lambda _ref: ticket)
        connection = FakeConnection()
        dispatcher._runner_cache["runner.registry.001"] = runner
        monkeypatch.setattr(dispatcher, "_get_connection", lambda: connection)
        monkeypatch.setattr(dispatcher, "_return_connection", lambda _conn: None)
    receipt = dispatcher.dispatch_task(_request())
    if connection:
        connection.commands.clear()
        connection.commits = 0
        connection.rollbacks = 0
    return dispatcher, runner, connection, receipt.run_id


def _invoke(dispatcher, operation, run_id):
    return getattr(dispatcher, "get_runner_status" if operation == "observe" else "cancel_run")(
        run_id=run_id
    )


@pytest.mark.parametrize("operation", ["observe", "cancel"])
@pytest.mark.parametrize("state", list(RunnerQueueState))
def test_different_run_never_updates_dispatch_state_or_load(
    lifecycle_case, monkeypatch, operation, state
):
    dispatcher, runner, connection, run_id = lifecycle_case
    foreign = RunnerQueueStatus(run_id="other.run", state=state)
    monkeypatch.setattr(
        runner, "get_status" if operation == "observe" else "cancel", lambda _run: foreign
    )
    with pytest.raises(ValueError, match="runner_status_identity_mismatch"):
        _invoke(dispatcher, operation, run_id)
    if connection:
        assert not any(sql.lstrip().startswith("UPDATE") for sql, _ in connection.commands)
        assert connection.commits == 0
        assert connection.rollbacks == 1


@pytest.mark.parametrize("operation", ["observe", "cancel"])
@pytest.mark.parametrize("invalid", ["dict", "none", "state", "run-id"])
def test_invalid_response_never_updates_dispatch_state_or_load(
    lifecycle_case, monkeypatch, operation, invalid
):
    dispatcher, runner, connection, run_id = lifecycle_case
    status = RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.COMPLETED)
    raw = {
        "dict": status.model_dump(),
        "none": None,
        "state": status.model_copy(update={"state": "bad-state"}),
        "run-id": status.model_copy(update={"run_id": ""}),
    }[invalid]
    monkeypatch.setattr(
        runner, "get_status" if operation == "observe" else "cancel", lambda _run: raw
    )
    with pytest.raises(ValueError, match="runner_status_invalid"):
        _invoke(dispatcher, operation, run_id)
    if connection:
        assert len(connection.commands) == 1
        assert connection.commits == 0
        assert connection.rollbacks == 1


@pytest.mark.parametrize("operation", ["observe", "cancel"])
@pytest.mark.parametrize("state", list(RunnerQueueState))
def test_valid_declared_status_is_reconstructed_before_return(
    lifecycle_case, monkeypatch, operation, state
):
    dispatcher, runner, connection, run_id = lifecycle_case
    status = RunnerQueueStatus(run_id=run_id, state=state)
    expected = status.model_dump()
    monkeypatch.setattr(
        runner, "get_status" if operation == "observe" else "cancel", lambda _run: status
    )
    actual = _invoke(dispatcher, operation, run_id)
    assert actual.model_dump() == expected
    assert actual is not status
    status.run_id = "later-mutated-source"
    assert actual.run_id == run_id
    if connection:
        updates = [
            params for sql, params in connection.commands if sql.lstrip().startswith("UPDATE")
        ]
        assert updates[0][0] == state.value
        assert updates[0][-1] == run_id
        assert connection.commits == 1


@pytest.mark.parametrize("operation", ["observe", "cancel"])
def test_later_correct_response_can_recover_after_invalid_observation(
    lifecycle_case, monkeypatch, operation
):
    dispatcher, runner, connection, run_id = lifecycle_case
    method = "get_status" if operation == "observe" else "cancel"
    monkeypatch.setattr(
        runner,
        method,
        lambda _run: RunnerQueueStatus(run_id="other", state=RunnerQueueState.COMPLETED),
    )
    with pytest.raises(ValueError):
        _invoke(dispatcher, operation, run_id)
    monkeypatch.setattr(
        runner,
        method,
        lambda _run: RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.CANCELLED),
    )
    assert _invoke(dispatcher, operation, run_id).state == RunnerQueueState.CANCELLED
    if connection:
        assert connection.rollbacks == 1
        assert connection.commits == 1


@pytest.mark.parametrize("operation", ["observe", "cancel"])
def test_unknown_run_never_reaches_engine(lifecycle_case, monkeypatch, operation):
    dispatcher, runner, connection, _ = lifecycle_case
    if connection:
        connection.cursor_instance.row = None
    monkeypatch.setattr(runner, "get_status", lambda _run: pytest.fail("unexpected engine poll"))
    monkeypatch.setattr(runner, "cancel", lambda _run: pytest.fail("unexpected engine cancel"))
    with pytest.raises(ValueError, match="not found"):
        _invoke(dispatcher, operation, "unknown.run")


@pytest.mark.parametrize("operation", ["observe", "cancel"])
@pytest.mark.parametrize("error_type", [ValueError, OSError])
def test_engine_lifecycle_exception_does_not_write_or_retry(
    lifecycle_case, monkeypatch, operation, error_type
):
    dispatcher, runner, connection, run_id = lifecycle_case
    calls = []

    def unavailable(actual_run_id):
        calls.append(actual_run_id)
        raise error_type("synthetic lifecycle response unavailable")

    monkeypatch.setattr(runner, "get_status" if operation == "observe" else "cancel", unavailable)
    with pytest.raises(error_type, match="synthetic lifecycle"):
        _invoke(dispatcher, operation, run_id)
    assert calls == [run_id]
    if connection:
        assert len(connection.commands) == 1
        assert connection.commits == 0
        assert connection.rollbacks == 1
