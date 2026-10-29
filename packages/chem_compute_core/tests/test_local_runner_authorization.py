"""Synthetic operation tickets and the in-memory fake runner; no execution backend."""

import copy
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.authorization import SideEffectLevel
from test_local_queue_authorization import _spec, _ticket

from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueTaskState,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    SqliteQueueConsumer,
)


def _request(**changes):
    spec = _spec()
    return RunnerDispatchRequest(
        **{
            "task_id": spec.task_id,
            "campaign_id": spec.campaign_id,
            "engine_family": spec.engine_family,
            "runner_profile_ref": spec.runner_profile_ref,
            "task_payload": spec.task_payload,
            "authorization_ref": spec.authorization_ref,
            "decision_package_ref": spec.decision_package_ref,
            "resource_hints": spec.resource_hints,
            **changes,
        }
    )


class FakeRunner(MockEngineRunner):
    def __init__(self):
        super().__init__("vasp", ("local.synthetic",))
        self.submissions = []
        self.capability_checks = 0

    def get_capabilities(self):
        self.capability_checks += 1
        return super().get_capabilities()

    def submit_task(self, **kwargs):
        self.submissions.append(kwargs)
        return super().submit_task(**kwargs)


@pytest.mark.parametrize("environment", ["development", "local"])
def test_current_runner_ticket_can_authorize_strict_fake_dispatch(environment):
    ticket = _ticket(allowed_actions=["runner.dispatch"], target_environment=environment)
    calls = []

    def resolve(ref):
        calls.append(ref)
        return ticket

    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        authorization_ticket_resolver=resolve,
        target_environment=environment,
    )
    runner = FakeRunner()
    dispatcher.register_runner("vasp", runner)
    request = _request()
    receipt = dispatcher.dispatch_task(request)
    assert isinstance(receipt, RunnerDispatchReceipt), receipt
    assert receipt.task_id == request.task_id
    assert calls == [request.authorization_ref, request.authorization_ref]
    assert len(runner.submissions) == 1
    assert runner.submissions[0]["resource_hints"] == request.resource_hints


def _dispatcher(resolve=None, **options):
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        authorization_ticket_resolver=resolve,
        **options,
    )
    runner = FakeRunner()
    dispatcher.register_runner("vasp", runner)
    return dispatcher, runner


def _denied(result, runner, reason=None):
    assert isinstance(result, RunnerDispatchFailure), result
    assert result.failure_kind == "authorization_denied"
    assert result.retryable is False
    if reason:
        assert reason in result.failure_message
    assert runner.submissions == []


@pytest.mark.parametrize("kind", ["absent", "missing", "exception", "dict", "copied"])
def test_unavailable_or_invalid_resolver_never_calls_runner(kind):
    def resolve(ref):
        if kind == "exception":
            raise RuntimeError("synthetic lookup unavailable")
        if kind == "dict":
            return _ticket(allowed_actions=["runner.dispatch"]).model_dump()
        if kind == "copied":
            return _ticket(allowed_actions=["runner.dispatch"]).model_copy(
                update={"allowed_actions": []}
            )
        return None

    dispatcher, runner = _dispatcher(None if kind == "absent" else resolve)
    _denied(dispatcher.dispatch_task(_request()), runner)
    assert runner.capability_checks == 0


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"authorization_ticket_id": "other"}, "identity_mismatch"),
        ({"allowed_actions": ["queue.enqueue", "queue.dispatch"]}, "action_not_authorized"),
        ({"target_environment": "other"}, "target_environment_not_authorized"),
        ({"runner_profile_refs": ["other"]}, "runner_profile_not_authorized"),
        ({"stop_conditions": []}, "missing_stop_conditions"),
        ({"expires_at": datetime(2020, 1, 1, tzinfo=UTC)}, "authorization_ticket_expired"),
        ({"resource_limits": {"max_cpus": 0, "max_walltime_minutes": 5}}, "exceeded"),
        ({"resource_limits": {"max_cpus": 2}}, "missing_resource_limit"),
        (
            {"side_effect_level": SideEffectLevel.P4, "allowed_commands": ["synthetic"]},
            "missing_command",
        ),
        (
            {"resource_limits": {"max_cpus": True, "max_walltime_minutes": 5}},
            "invalid_resource_budget",
        ),
    ],
)
def test_current_ticket_identity_action_scope_expiry_and_budget(changes, reason):
    changes = dict(changes)
    ticket = _ticket(allowed_actions=changes.pop("allowed_actions", ["runner.dispatch"]), **changes)
    dispatcher, runner = _dispatcher(lambda ref: ticket)
    _denied(dispatcher.dispatch_task(_request()), runner, reason)
    assert runner.capability_checks == 0


@pytest.mark.parametrize(
    "hints,valid",
    [
        ({"cpus": 1, "walltime_minutes": 5}, True),
        ({"cores": 1, "max_cpus": 1, "walltime_minutes": 5}, True),
        ({"max_cpus": 1, "cpus": 2, "max_walltime_minutes": 5}, False),
        ({"max_cpus": True, "max_walltime_minutes": 5}, False),
        ({"max_cpus": -1, "max_walltime_minutes": 5}, False),
        ({"max_cpus": float("inf"), "max_walltime_minutes": 5}, False),
        ({"max_cpus": "1", "max_walltime_minutes": 5}, False),
        ({"max_cpus": 1}, False),
        ({}, False),
        ({"max_cpus": 0, "max_walltime_minutes": 5}, False),
        ({"max_cpus": 1, "max_walltime_minutes": 0}, False),
    ],
)
def test_resource_aliases_are_checked_but_original_runner_payload_is_preserved(hints, valid):
    ticket = _ticket(allowed_actions=["runner.dispatch"])
    dispatcher, runner = _dispatcher(lambda ref: ticket)
    result = dispatcher.dispatch_task(_request(resource_hints=hints))
    if valid:
        assert isinstance(result, RunnerDispatchReceipt), result
        assert runner.submissions[0]["resource_hints"] == hints
    else:
        _denied(result, runner)
        assert runner.capability_checks == 0


@pytest.mark.parametrize("ref_type", ["artifact", "authorization_ticket", "research_decision"])
def test_wrong_authorization_reference_is_not_resolved(ref_type):
    def forbidden(ref):
        pytest.fail("wrong reference type reached trusted resolver")

    dispatcher, runner = _dispatcher(forbidden)
    _denied(
        dispatcher.dispatch_task(
            _request(authorization_ref=DomainRef(ref_type=ref_type, ref_id="auth.synthetic"))
        ),
        runner,
        "reference_invalid",
    )


@pytest.mark.parametrize("change", ["revoke", "budget", "action", "expiry", "exception"])
def test_recheck_after_capabilities_rejects_current_revocation_or_scope_change(change):
    ticket = _ticket(allowed_actions=["runner.dispatch"])
    state = {"ticket": ticket}

    def resolve(ref):
        if state["ticket"] == "exception":
            raise RuntimeError("synthetic source failed")
        return state["ticket"]

    dispatcher, runner = _dispatcher(resolve)
    capabilities = runner.get_capabilities

    def revoke():
        state["ticket"] = {
            "revoke": None,
            "budget": ticket.model_copy(
                update={"resource_limits": {"max_cpus": 0, "max_walltime_minutes": 5}}
            ),
            "action": ticket.model_copy(update={"allowed_actions": ["queue.dispatch"]}),
            "expiry": ticket.model_copy(
                update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
            ),
            "exception": "exception",
        }[change]
        return capabilities()

    runner.get_capabilities = revoke
    _denied(dispatcher.dispatch_task(_request()), runner)
    assert runner.capability_checks == 1


def test_resolver_reference_and_caller_request_are_isolated_from_authorized_submission():
    request = _request(task_payload={"fixture": {"value": "original"}})
    before = copy.deepcopy(request.model_dump(mode="python"))
    ticket = _ticket(allowed_actions=["runner.dispatch"])

    def resolve(ref):
        ref.ref_id = "mutated.lookup.copy"
        return ticket

    dispatcher, runner = _dispatcher(resolve)
    capabilities = runner.get_capabilities

    def mutate_caller():
        request.resource_hints["max_cpus"] = 999
        request.task_payload["fixture"]["value"] = "changed externally"
        return capabilities()

    runner.get_capabilities = mutate_caller
    result = dispatcher.dispatch_task(request)
    assert isinstance(result, RunnerDispatchReceipt), result
    assert runner.submissions[0]["resource_hints"] == before["resource_hints"]
    assert runner.submissions[0]["task_payload"] == before["task_payload"]
    assert request.authorization_ref.ref_id == "auth.synthetic"


@pytest.mark.parametrize(
    "field,value",
    [
        ("skip_authorization", "false"),
        ("skip_authorization", 1),
        ("authorization_ticket_resolver", {}),
        ("target_environment", ""),
        ("target_environment", " "),
        ("target_environment", None),
    ],
)
def test_invalid_trusted_configuration_is_rejected(field, value):
    with pytest.raises(ValueError):
        InMemoryRunnerDispatcher(**{field: value})


def test_default_fixture_skip_does_not_resolve_or_change_payload():
    def forbidden(ref):
        pytest.fail("development skip resolved authorization")

    dispatcher = InMemoryRunnerDispatcher(authorization_ticket_resolver=forbidden)
    runner = FakeRunner()
    dispatcher.register_runner("vasp", runner)
    request = _request()
    result = dispatcher.dispatch_task(request)
    assert isinstance(result, RunnerDispatchReceipt), result
    assert runner.submissions[0]["task_payload"] == request.task_payload


def test_daily_operation_reference_does_not_require_research_decision():
    ticket = _ticket(allowed_actions=["runner.dispatch"])
    dispatcher, runner = _dispatcher(lambda ref: ticket)
    request = _request(
        decision_package_ref=DomainRef(ref_type="operation_request", ref_id="operation.synthetic")
    )
    result = dispatcher.dispatch_task(request)
    assert isinstance(result, RunnerDispatchReceipt), result
    assert len(runner.submissions) == 1


def test_each_new_dispatch_rechecks_the_current_resolver():
    ticket = _ticket(allowed_actions=["runner.dispatch"])
    state = {"ticket": ticket}
    dispatcher, runner = _dispatcher(lambda ref: state["ticket"])
    first = dispatcher.dispatch_task(_request())
    assert isinstance(first, RunnerDispatchReceipt), first
    state["ticket"] = None
    second = dispatcher.dispatch_task(_request(task_id="task.next"))
    assert isinstance(second, RunnerDispatchFailure), second
    assert second.failure_kind == "authorization_denied"
    assert len(runner.submissions) == 1
    assert runner.capability_checks == 1


@pytest.mark.parametrize("kind", ["memory", "sqlite_restart"])
def test_strict_queue_to_fake_runner_uses_independent_current_dispatch_authority(tmp_path, kind):
    from chem_compute_campaign import CampaignQueueOrchestrator

    ticket = _ticket(allowed_actions=["queue.enqueue", "queue.dispatch", "runner.dispatch"])
    options = {"skip_authorization": False, "authorization_ticket_resolver": lambda ref: ticket}
    if kind == "memory":
        queue = InMemoryQueueConsumer(**options)
    else:
        queue = SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite", **options)
    task = queue.enqueue_task(_spec())
    if kind == "sqlite_restart":
        queue = SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite", **options)
    dispatcher, runner = _dispatcher(lambda ref: ticket)
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id=task.spec.campaign_id)
    assert isinstance(result, RunnerDispatchReceipt), result
    stored = queue.get_task(task.spec.task_id)
    assert stored.state is QueueTaskState.DISPATCHED
    assert stored.run_id == result.run_id
    assert stored.dispatch_claim_id is None
    assert len(runner.submissions) == 1


def test_enqueue_dispatch_scope_does_not_grant_runner_dispatch():
    from chem_compute_campaign import CampaignQueueOrchestrator

    ticket = _ticket()
    queue = InMemoryQueueConsumer(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    task = queue.enqueue_task(_spec())
    dispatcher, runner = _dispatcher(lambda ref: ticket)
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (result,) = orchestrator.dispatch_ready_tasks(campaign_id=task.spec.campaign_id)
    _denied(result, runner, "action_not_authorized")
    assert runner.capability_checks == 0
    assert queue.get_task(task.spec.task_id).state is QueueTaskState.FAILED
