"""Trusted application operation scope remains separate from controlled tickets."""

import pytest
from chem_compute_core._queue_authorization import LocalOperationAuthorization
from chem_compute_core.runner_dispatcher import RunnerDispatchRequest
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_core import (
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueTaskSpec,
    SqliteQueueConsumer,
)


def _spec():
    return QueueTaskSpec(
        task_id="daily.stage",
        campaign_id="daily",
        graph_id="daily",
        node_id="stage",
        engine_family="vasp",
        runner_profile_ref="default.runner",
        task_payload={"stage_id": "stage"},
    )


def test_default_strict_scope_does_not_accept_missing_authorization(tmp_path):
    queue = SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite3", skip_authorization=False)
    with pytest.raises(ValueError, match="authorization_reference_invalid"):
        queue.enqueue_task(_spec())


def test_daily_callback_checks_every_operation_and_rejection_blocks_queue(tmp_path):
    actions = []

    def authorize(source, action):
        actions.append(action)
        assert source.authorization_ref is source.decision_package_ref is None
        if action == "queue.dispatch":
            raise ValueError("project_scope_no_longer_available")

    queue = SqliteQueueConsumer(
        database_path=tmp_path / "queue.sqlite3",
        skip_authorization=False,
        operation_authorizer=authorize,
    )
    task = queue.enqueue_task(_spec())
    assert task.spec.authorization_ref is None
    assert queue.get_ready_tasks() == ()
    assert actions == ["queue.enqueue", "queue.dispatch"]


def test_callback_dispatch_is_durable_and_current_rejection_prevents_submit(tmp_path):
    state = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")
    spec = _spec()
    request = RunnerDispatchRequest(
        task_id=spec.task_id,
        campaign_id=spec.campaign_id,
        engine_family="vasp",
        runner_profile_ref=spec.runner_profile_ref,
        task_payload=spec.task_payload,
        dispatch_claim_id="original-claim",
        queue_task_spec_sha256="a" * 64,
    )
    allow = True

    def authorize(source, action):
        assert action == "runner.dispatch"
        if not allow:
            raise ValueError("project_scope_no_longer_available")

    runner = MockEngineRunner("vasp", ("default.runner",))
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        operation_authorizer=authorize,
        state_store=state,
        state_namespace="daily",
    )
    dispatcher.register_runner("vasp", runner)
    first = dispatcher.dispatch_task(request)
    assert first.run_id
    restarted = InMemoryRunnerDispatcher(
        skip_authorization=False,
        operation_authorizer=authorize,
        state_store=state,
        state_namespace="daily",
    )
    restarted.register_runner("vasp", runner)
    assert restarted.recover_dispatch(request).run_id == first.run_id
    allow = False
    rejected = restarted.dispatch_task(request.model_copy(update={"task_id": "daily.other"}))
    assert rejected.failure_kind == "authorization_denied"
    strict = LocalOperationAuthorization(
        skip_authorization=False,
        authorization_ticket_resolver=None,
        target_environment="development",
    )
    with pytest.raises(ValueError, match="authorization_reference_invalid"):
        strict.authorize(request, action="runner.dispatch")
