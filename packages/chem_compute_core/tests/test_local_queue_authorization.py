"""Local queue authorization with synthetic tickets; no dispatcher or runner."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel, SideEffectLevel
from chem_compute_core.contracts import DomainRef
from chem_compute_core.in_memory_queue_consumer import InMemoryQueueConsumer
from chem_compute_core.queue_consumer import QueueTaskSpec, QueueTaskState
from chem_compute_core.sqlite_queue_consumer import SqliteQueueConsumer


def _ticket(**changes):
    return AuthorizationTicketModel(
        **{
            "authorization_ticket_id": "auth.synthetic",
            "approval_decision_ref": "decision.synthetic",
            "side_effect_level": SideEffectLevel.P1,
            "allowed_actions": ["queue.enqueue", "queue.dispatch"],
            "runner_profile_refs": ["local.synthetic"],
            "resource_limits": {"max_cpus": 2, "max_walltime_minutes": 5},
            "target_environment": "development",
            "stop_conditions": ["Stop at fixture boundary; never execute a runner."],
            "expires_at": datetime.now(UTC) + timedelta(hours=1),
            **changes,
        }
    )


def _spec(**changes):
    return QueueTaskSpec(
        **{
            "task_id": "task.synthetic",
            "campaign_id": "campaign.synthetic",
            "graph_id": "graph.synthetic",
            "node_id": "node.synthetic",
            "engine_family": "vasp",
            "runner_profile_ref": "local.synthetic",
            "task_payload": {"fixture": True},
            "authorization_ref": DomainRef(ref_type="authorization", ref_id="auth.synthetic"),
            "decision_package_ref": DomainRef(
                ref_type="research_decision", ref_id="decision.synthetic"
            ),
            "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
            **changes,
        }
    )


@pytest.fixture(params=["memory", "sqlite"])
def queue_factory(request, tmp_path):
    def make(**kwargs):
        if request.param == "memory":
            return InMemoryQueueConsumer(**kwargs)
        return SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite3", **kwargs)

    return make


def test_existing_ticket_authorizes_enqueue_claim_and_dispatch(queue_factory):
    ticket = _ticket()
    calls = []

    def resolve(ref):
        calls.append(ref)
        return ticket

    queue = queue_factory(skip_authorization=False, authorization_ticket_resolver=resolve)
    queued = queue.enqueue_task(_spec())
    assert queued.state == QueueTaskState.READY
    assert queue.get_ready_tasks() == (queued,)
    claimed = queue.claim_ready_task(task_id=queued.spec.task_id, claim_id="claim.synthetic")
    assert claimed.dispatch_claim_id == "claim.synthetic"
    dispatched = queue.mark_dispatched(
        task_id=queued.spec.task_id,
        run_id="run.synthetic",
        runner_profile_ref="local.synthetic",
        claim_id="claim.synthetic",
    )
    assert dispatched.state == QueueTaskState.DISPATCHED
    assert dispatched.dispatch_claim_id is None
    assert calls == [queued.spec.authorization_ref] * 4


@pytest.mark.parametrize("resolver_kind", ["absent", "missing", "exception", "dict", "copied"])
def test_unavailable_or_invalid_resolver_cannot_enqueue(queue_factory, resolver_kind):
    def resolve(ref):
        if resolver_kind == "exception":
            raise RuntimeError("synthetic store unavailable")
        if resolver_kind == "dict":
            return _ticket().model_dump()
        if resolver_kind == "copied":
            return _ticket().model_copy(update={"allowed_actions": []})
        return None

    queue = queue_factory(
        skip_authorization=False,
        authorization_ticket_resolver=None if resolver_kind == "absent" else resolve,
    )
    with pytest.raises(ValueError, match="Authorization denied"):
        queue.enqueue_task(_spec())
    assert queue.get_task("task.synthetic") is None
    assert queue.get_metrics().ready_count == 0


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"authorization_ticket_id": "other"}, "identity_mismatch"),
        ({"allowed_actions": ["queue.dispatch"]}, "action_not_authorized"),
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
    ],
)
def test_enqueue_checks_identity_scope_expiry_and_budget(queue_factory, changes, reason):
    ticket = _ticket(**changes)
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    with pytest.raises(ValueError, match=reason):
        queue.enqueue_task(_spec())
    assert queue.get_task("task.synthetic") is None


@pytest.mark.parametrize("ref_type", ["artifact", "authorization_ticket", "", "research_decision"])
def test_wrong_reference_type_is_not_resolved(queue_factory, ref_type):
    calls = []
    queue = queue_factory(
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: calls.append(ref) or _ticket(),
    )
    spec = _spec(authorization_ref=DomainRef(ref_type=ref_type, ref_id="auth.synthetic"))
    with pytest.raises(ValueError, match="authorization_reference_invalid"):
        queue.enqueue_task(spec)
    assert calls == []
    assert queue.get_task(spec.task_id) is None


@pytest.mark.parametrize(
    "value", [True, "1", -1, float("nan"), float("inf"), -float("inf"), None, 10**400]
)
@pytest.mark.parametrize("location", ["hint", "ticket"])
def test_invalid_resource_values_never_reach_float_comparison(queue_factory, value, location):
    ticket = _ticket()
    spec = _spec()
    if location == "hint":
        spec.resource_hints["max_cpus"] = value
    else:
        ticket.resource_limits["max_cpus"] = value
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    with pytest.raises(ValueError, match="invalid_resource_budget"):
        queue.enqueue_task(spec)
    assert queue.get_task(spec.task_id) is None


@pytest.mark.parametrize(
    ("name", "budget"),
    [
        ("max_nodes", "max_nodes"),
        ("nodes", "max_nodes"),
        ("max_gpus", "max_gpus"),
        ("gpus", "max_gpus"),
        ("max_storage_gb", "max_storage_gb"),
        ("storage_gb", "max_storage_gb"),
        ("max_cpus", "max_cpus"),
        ("cpus", "max_cpus"),
        ("cores", "max_cpus"),
        ("max_walltime_minutes", "max_walltime_minutes"),
        ("walltime_minutes", "max_walltime_minutes"),
    ],
)
def test_each_supported_resource_is_bounded(queue_factory, name, budget):
    ticket = _ticket(resource_limits={budget: 1})
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    with pytest.raises(ValueError, match=f"resource_budget_exceeded:{budget}"):
        queue.enqueue_task(_spec(resource_hints={name: 2}))
    assert queue.get_task("task.synthetic") is None
    assert queue.enqueue_task(_spec(resource_hints={name: 1})).state == QueueTaskState.READY


def test_conflicting_aliases_cannot_hide_budget(queue_factory):
    ticket = _ticket()
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    with pytest.raises(ValueError, match="conflicting_resource_hints:max_cpus"):
        queue.enqueue_task(_spec(resource_hints={"max_cpus": 1, "cores": 3}))
    queue.enqueue_task(_spec(resource_hints={"max_cpus": 1, "cores": 1, "note": "fixture"}))


@pytest.mark.parametrize("operation", ["ready", "claim", "dispatch", "claimed_dispatch"])
@pytest.mark.parametrize("revocation", ["missing", "expired", "scope", "exception", "over_budget"])
def test_authorization_changes_block_execution_without_state_mutation(
    queue_factory, operation, revocation
):
    current = _ticket()

    def resolve(ref):
        if isinstance(current, Exception):
            raise current
        return current

    queue = queue_factory(skip_authorization=False, authorization_ticket_resolver=resolve)
    record = queue.enqueue_task(_spec())
    if operation == "claimed_dispatch":
        record = queue.claim_ready_task(task_id=record.spec.task_id, claim_id="claim.synthetic")
    before = queue.get_task(record.spec.task_id).model_dump_json()
    current = {
        "missing": None,
        "expired": _ticket(expires_at=datetime(2020, 1, 1, tzinfo=UTC)),
        "scope": _ticket(allowed_actions=["queue.enqueue"]),
        "exception": OSError("synthetic resolver unavailable"),
        "over_budget": _ticket(resource_limits={"max_cpus": 0, "max_walltime_minutes": 5}),
    }[revocation]

    if operation == "ready":
        assert queue.get_ready_tasks() == ()
    else:
        with pytest.raises(ValueError, match="Authorization denied"):
            if operation == "claim":
                queue.claim_ready_task(task_id=record.spec.task_id, claim_id="claim.synthetic")
            else:
                queue.mark_dispatched(
                    task_id=record.spec.task_id,
                    run_id="run.synthetic",
                    runner_profile_ref="local.synthetic",
                    claim_id="claim.synthetic" if operation == "claimed_dispatch" else None,
                )
    assert queue.get_task(record.spec.task_id).model_dump_json() == before
    # Restoring the trusted source makes the same task usable; no re-enqueue.
    current = _ticket()
    if operation == "claimed_dispatch":
        queue.release_dispatch_claim(task_id=record.spec.task_id, claim_id="claim.synthetic")
    assert len(queue.get_ready_tasks()) == 1


def test_enqueue_only_ticket_does_not_grant_dispatch(queue_factory):
    ticket = _ticket(allowed_actions=["queue.enqueue"])
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    record = queue.enqueue_task(_spec())
    assert queue.get_ready_tasks() == ()
    assert queue.get_metrics().ready_count == 1
    with pytest.raises(ValueError, match="action_not_authorized"):
        queue.claim_ready_task(task_id=record.spec.task_id, claim_id="claim.synthetic")
    assert queue.get_task(record.spec.task_id) == record


def test_actual_runner_must_equal_task_binding(queue_factory):
    ticket = _ticket(runner_profile_refs=["local.synthetic", "other"])
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    record = queue.enqueue_task(_spec())
    with pytest.raises(ValueError, match="dispatch_runner_profile_mismatch"):
        queue.mark_dispatched(
            task_id=record.spec.task_id, run_id="run.synthetic", runner_profile_ref="other"
        )
    assert queue.get_task(record.spec.task_id) == record


def test_explicit_environment_configuration(queue_factory):
    ticket = _ticket(target_environment="local-fixture")
    queue = queue_factory(
        skip_authorization=False,
        target_environment="local-fixture",
        authorization_ticket_resolver=lambda ref: ticket,
    )
    record = queue.enqueue_task(_spec())
    assert queue.get_ready_tasks() == (record,)


@pytest.mark.parametrize(
    "changes",
    [
        {"skip_authorization": "false"},
        {"target_environment": " "},
        {"authorization_ticket_resolver": {}},
    ],
)
def test_invalid_trusted_configuration_fails_before_storage(queue_factory, tmp_path, changes):
    with pytest.raises(ValueError):
        queue_factory(**changes)
    assert not (tmp_path / "queue.sqlite3").exists()


def test_sqlite_reopen_resolves_again_and_needs_new_application_callback(tmp_path):
    path = tmp_path / "restart.sqlite3"
    ticket = _ticket()
    first = SqliteQueueConsumer(
        database_path=path,
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
    )
    record = first.enqueue_task(_spec())
    second = SqliteQueueConsumer(database_path=path, skip_authorization=False)
    assert second.get_task(record.spec.task_id) == record
    assert second.get_ready_tasks() == ()
    with pytest.raises(ValueError, match="missing_authorization_ticket"):
        second.claim_ready_task(task_id=record.spec.task_id, claim_id="claim.synthetic")
    assert second.get_task(record.spec.task_id) == record
    third = SqliteQueueConsumer(
        database_path=path,
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
    )
    assert third.get_ready_tasks() == (record,)
    assert third.claim_ready_task(task_id=record.spec.task_id, claim_id="claim.synthetic")
    assert second.get_dispatch_claims()[0].dispatch_claim_id == "claim.synthetic"


def test_two_claimers_with_valid_ticket_cannot_both_win(queue_factory):
    ticket = _ticket()
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    record = queue.enqueue_task(_spec())

    def claim(claim_id):
        try:
            return queue.claim_ready_task(
                task_id=record.spec.task_id, claim_id=claim_id
            ).dispatch_claim_id
        except ValueError as exc:
            assert "dispatch_claim_conflict" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, ["claim.a", "claim.b"]))
    assert sum(result is not None for result in results) == 1
    assert queue.get_task(record.spec.task_id).dispatch_claim_id in {"claim.a", "claim.b"}


def test_skip_mode_remains_explicit_engineering_compatibility(queue_factory):
    def resolve(ref):
        pytest.fail("skip mode must not call a ticket source")

    queue = queue_factory(authorization_ticket_resolver=resolve)
    record = queue.enqueue_task(_spec())
    assert queue.get_ready_tasks() == (record,)
    queue.claim_ready_task(task_id=record.spec.task_id, claim_id="claim.synthetic")
    assert (
        queue.mark_dispatched(
            task_id=record.spec.task_id,
            run_id="run.synthetic",
            runner_profile_ref="local.synthetic",
            claim_id="claim.synthetic",
        ).state
        == QueueTaskState.DISPATCHED
    )


def test_enqueue_revalidates_copied_spec_before_resolving(queue_factory):
    calls = []
    queue = queue_factory(
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: calls.append(ref) or _ticket(),
    )
    with pytest.raises(ValueError):
        queue.enqueue_task(_spec().model_copy(update={"runner_profile_ref": ""}))
    assert calls == []
    assert queue.get_task("task.synthetic") is None


def test_input_mutation_after_enqueue_does_not_change_bound_resources(queue_factory):
    ticket = _ticket()
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: ticket
    )
    spec = _spec()
    queued = queue.enqueue_task(spec)
    spec.resource_hints["max_cpus"] = 100
    assert queue.get_ready_tasks() == (queued,)
    assert queue.get_task(spec.task_id).spec.resource_hints["max_cpus"] == 1


def test_ready_filter_applies_before_limit_without_hiding_valid_tasks(queue_factory):
    ticket = _ticket()
    other = _ticket(authorization_ticket_id="auth.other")
    tickets = {ticket.authorization_ticket_id: ticket, other.authorization_ticket_id: other}
    queue = queue_factory(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: tickets.get(ref.ref_id)
    )
    revoked = queue.enqueue_task(_spec())
    valid = queue.enqueue_task(
        _spec(
            task_id="task.other",
            authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.other"),
        )
    )
    tickets.pop(ticket.authorization_ticket_id)
    assert queue.get_ready_tasks(limit=1) == (valid,)
    assert queue.get_task(revoked.spec.task_id) == revoked


def test_separate_sqlite_instances_claim_atomically_with_fresh_resolvers(tmp_path):
    path = tmp_path / "concurrent.sqlite3"
    ticket = _ticket()
    first = SqliteQueueConsumer(
        database_path=path,
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
    )
    second = SqliteQueueConsumer(
        database_path=path,
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
    )
    record = first.enqueue_task(_spec())

    def claim(pair):
        queue, claim_id = pair
        try:
            return queue.claim_ready_task(task_id=record.spec.task_id, claim_id=claim_id)
        except ValueError as exc:
            assert "dispatch_claim_conflict" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, [(first, "claim.a"), (second, "claim.b")]))
    assert sum(result is not None for result in results) == 1
    assert first.get_dispatch_claims() == second.get_dispatch_claims()
