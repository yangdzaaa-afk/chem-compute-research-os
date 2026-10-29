"""Production dispatchers with synthetic runners and a connection that cannot connect."""

from __future__ import annotations

import pytest
from chem_compute_core.contracts import RunnerQueueState, RunnerQueueStatus
from chem_compute_core.runner_dispatcher import RunnerDispatchFailure, RunnerDispatchReceipt

from chem_compute_core import (
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    QueueTaskSpec,
    QueueTaskState,
    SqliteQueueConsumer,
)

from .test_postgresql_runner_registry_authority import (
    _Connection,
    _RecordingEngineRunner,
    _registry,
    _request,
    _ticket,
)


class SyntheticRunner(_RecordingEngineRunner):
    def __init__(self):
        super().__init__()
        self.calls = 0
        self.run_id = "run.registry.001"
        self.submit_error = None
        self.observation = "normal"

    def submit_task(self, **kwargs):
        self.calls += 1
        if self.submit_error is not None:
            raise self.submit_error
        self.payload = kwargs["task_payload"]
        return self.run_id

    def get_status(self, run_id):
        if self.observation == "value-error":
            raise ValueError("private backend detail")
        if self.observation == "transport-error":
            raise OSError("private backend detail")
        status = RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.RUNNING)
        if self.observation == "wrong-run":
            return status.model_copy(update={"run_id": "other.run"})
        if self.observation == "invalid-state":
            return status.model_copy(update={"state": "invalid"})
        if self.observation == "dictionary":
            return status.model_dump()
        return status


class FakeConnection(_Connection):
    """No driver or socket; fail precise post-submit SQL/commit stages on demand."""

    def __init__(self):
        super().__init__(
            {"runner_id": "runner.registry.001", "state": "submitted", "completed_at": None}
        )
        self.commands = []
        self.fail_at = None
        self.commits = 0
        self.rollbacks = 0
        self.cursor_instance.execute = self.execute

    def execute(self, sql, params):
        self.commands.append((sql, params))
        command = sql.lstrip()
        stage = (
            "insert"
            if command.startswith("INSERT")
            else "update"
            if command.startswith("UPDATE")
            else "select"
        )
        if self.fail_at == stage:
            raise ValueError("private database detail")

    def commit(self):
        self.commits += 1
        if self.fail_at == "commit":
            raise OSError("private commit detail")

    def rollback(self):
        self.rollbacks += 1
        if self.fail_at == "rollback":
            raise OSError("private rollback detail")


@pytest.fixture(params=["memory", "postgres-fake"])
def dispatch_case(request, monkeypatch):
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
    return dispatcher, runner, connection


@pytest.mark.parametrize(
    "observation,blocker",
    [
        ("value-error", "runner_status_unavailable"),
        ("transport-error", "runner_status_unavailable"),
        ("wrong-run", "runner_status_identity_mismatch"),
        ("invalid-state", "runner_status_invalid"),
        ("dictionary", "runner_status_invalid"),
    ],
)
def test_known_submission_survives_unverified_initial_status(dispatch_case, observation, blocker):
    dispatcher, runner, connection = dispatch_case
    runner.observation = observation
    result = dispatcher.dispatch_task(_request())
    assert isinstance(result, RunnerDispatchReceipt)
    assert result.run_id == runner.run_id
    assert result.initial_state == RunnerQueueState.SUBMITTED
    assert result.runner_metadata == {
        "initial_status_verified": False,
        "initial_status_blocker": blocker,
    }
    assert "private" not in result.model_dump_json()
    assert runner.calls == 1
    if connection:
        inserts = [p for sql, p in connection.commands if "INSERT INTO" in sql]
        assert len(inserts) == 1
        assert inserts[0][0] == runner.run_id
        assert inserts[0][5] == "submitted"
        assert connection.commits == 1
        assert connection.rollbacks == 0
    runner.observation = "normal"
    assert dispatcher.get_runner_status(run_id=result.run_id).state == RunnerQueueState.RUNNING


def test_valid_initial_observation_retains_actual_state(dispatch_case):
    dispatcher, runner, _ = dispatch_case
    result = dispatcher.dispatch_task(_request())
    assert isinstance(result, RunnerDispatchReceipt)
    assert result.initial_state == RunnerQueueState.RUNNING
    assert result.runner_metadata == {}
    assert runner.calls == 1


@pytest.mark.parametrize("error", [ValueError("private detail"), OSError("private detail")])
def test_submit_exception_without_confirmed_rejection_is_uncertain(dispatch_case, error):
    dispatcher, runner, _ = dispatch_case
    runner.submit_error = error
    result = dispatcher.dispatch_task(_request())
    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    assert "private" not in result.failure_message
    assert runner.calls == 1


@pytest.mark.parametrize("run_id", [None, "", "  ", 12, True, [], {}])
def test_invalid_submission_identifier_is_uncertain(dispatch_case, run_id):
    dispatcher, runner, connection = dispatch_case
    runner.run_id = run_id
    result = dispatcher.dispatch_task(_request())
    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    assert runner.calls == 1
    if connection:
        assert not any("INSERT INTO" in sql for sql, _ in connection.commands)
    else:
        assert dispatcher._dispatches == {}


def test_explicit_no_submission_rejection_can_release(dispatch_case):
    from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError

    dispatcher, runner, _ = dispatch_case
    runner.submit_error = RunnerSubmissionRejectedError("private refusal detail")
    result = dispatcher.dispatch_task(_request())
    assert result.failure_kind == "submission_rejected"
    assert not result.retryable
    assert "private" not in result.failure_message


def test_reused_run_identifier_does_not_overwrite_existing_mapping():
    dispatcher = InMemoryRunnerDispatcher()
    runner = SyntheticRunner()
    dispatcher.register_runner("vasp", runner)
    original = dispatcher.dispatch_task(_request())
    saved = dict(dispatcher._dispatches)
    result = dispatcher.dispatch_task(_request().model_copy(update={"task_id": "other.task"}))
    assert isinstance(original, RunnerDispatchReceipt)
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    assert dispatcher._dispatches == saved


@pytest.mark.parametrize("stage", ["insert", "update", "commit"])
def test_post_submit_database_failure_does_not_claim_rejection(monkeypatch, stage):
    ticket = _ticket()
    dispatcher = _registry(monkeypatch, lambda _ref: ticket)
    runner = SyntheticRunner()
    connection = FakeConnection()
    connection.fail_at = stage
    dispatcher._runner_cache["runner.registry.001"] = runner
    monkeypatch.setattr(dispatcher, "_get_connection", lambda: connection)
    monkeypatch.setattr(dispatcher, "_return_connection", lambda _conn: None)
    result = dispatcher.dispatch_task(_request())
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    assert runner.calls == 1
    assert connection.rollbacks == 1
    assert "private" not in result.failure_message


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("failure_stage", ["submit", "insert", "update", "commit"])
def test_database_uncertainty_keeps_queue_claim_after_restart(
    monkeypatch, tmp_path, storage, failure_stage
):
    from chem_compute_campaign import CampaignQueueOrchestrator

    ticket = _ticket()
    dispatcher = _registry(monkeypatch, lambda _ref: ticket)
    runner = SyntheticRunner()
    connection = FakeConnection()
    if failure_stage == "submit":
        runner.submit_error = OSError("synthetic response lost")
    else:
        connection.fail_at = failure_stage
    dispatcher._runner_cache["runner.registry.001"] = runner
    monkeypatch.setattr(dispatcher, "_get_connection", lambda: connection)
    monkeypatch.setattr(dispatcher, "_return_connection", lambda _conn: None)
    database = tmp_path / "queue.sqlite3"
    queue = (
        InMemoryQueueConsumer()
        if storage == "memory"
        else SqliteQueueConsumer(database_path=database)
    )
    request = _request()
    fields = {
        name: getattr(request, name)
        for name in (
            "task_id",
            "campaign_id",
            "engine_family",
            "runner_profile_ref",
            "task_payload",
            "authorization_ref",
            "decision_package_ref",
        )
    }
    queue.enqueue_task(QueueTaskSpec(**fields, graph_id="graph.synthetic", node_id="A"))
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id=request.campaign_id)
    assert result.failure_kind == "submission_uncertain"
    original = queue.get_task(request.task_id)
    assert original.state == QueueTaskState.READY
    assert original.dispatch_claim_id
    assert original.run_id is None
    if storage == "sqlite":
        queue = SqliteQueueConsumer(database_path=database)
        orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (again,) = orchestrator.dispatch_ready_tasks(campaign_id=request.campaign_id)
    assert again.failure_kind == "dispatch_conflict"
    assert runner.calls == 1
    assert queue.get_task(request.task_id).model_dump() == original.model_dump()


def test_rollback_exception_cannot_turn_uncertainty_into_retry(monkeypatch):
    ticket = _ticket()
    dispatcher = _registry(monkeypatch, lambda _ref: ticket)
    runner = SyntheticRunner()
    runner.submit_error = OSError("private submit detail")
    connection = FakeConnection()
    connection.fail_at = "rollback"
    dispatcher._runner_cache["runner.registry.001"] = runner
    monkeypatch.setattr(dispatcher, "_get_connection", lambda: connection)
    monkeypatch.setattr(dispatcher, "_return_connection", lambda _conn: None)
    result = dispatcher.dispatch_task(_request())
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    assert connection.rollbacks == 1


@pytest.mark.parametrize("error_kind", ["rejected", "binding"])
def test_query_exception_type_cannot_claim_submission_rejection_or_leak_details(
    dispatch_case, error_kind, monkeypatch
):
    from chem_compute_core.runner_dispatcher import (
        RunnerResponseBindingError,
        RunnerSubmissionRejectedError,
    )

    dispatcher, runner, _ = dispatch_case

    def unavailable(_run_id):
        error_type = (
            RunnerSubmissionRejectedError
            if error_kind == "rejected"
            else RunnerResponseBindingError
        )
        raise error_type("private status detail")

    monkeypatch.setattr(runner, "get_status", unavailable)
    result = dispatcher.dispatch_task(_request())
    assert isinstance(result, RunnerDispatchReceipt)
    assert result.initial_state == RunnerQueueState.SUBMITTED
    assert result.runner_metadata["initial_status_blocker"] == "runner_status_unavailable"
    assert "private" not in result.model_dump_json()
