"""Explicit current authority for an unchanged source; no real executor."""

from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_campaign.campaign_queue_orchestrator import _claimed_dispatch_request
from chem_compute_core._queue_authorization import LocalOperationAuthorization
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha

from chem_compute_core import DomainRef, InMemoryQueueConsumer, QueueTaskPriority, QueueTaskSpec


def spec():
    return QueueTaskSpec(
        task_id="task.bound",
        campaign_id="campaign.bound",
        graph_id="graph.bound",
        node_id="node.bound",
        engine_family="vasp",
        runner_profile_ref="synthetic.vasp",
        task_payload={"fixed_input": "input.original"},
        authorization_ref=DomainRef(ref_type="authorization", ref_id="enqueue.original"),
        decision_package_ref=DomainRef(ref_type="operation_request", ref_id="operation.original"),
        evidence_refs=("evidence.original",),
        resource_hints={"max_cpus": 1, "max_walltime_minutes": 5},
        enqueued_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def ticket(**updates):
    return AuthorizationTicketModel(
        authorization_ticket_id="execution.current",
        approval_decision_ref="synthetic.approval",
        side_effect_level="P2",
        allowed_actions=["queue.dispatch", "runner.dispatch"],
        runner_profile_refs=["synthetic.vasp"],
        resource_limits={"max_cpus": 1, "max_walltime_minutes": 5},
        target_environment="development",
        stop_conditions=["stop on fixture failure"],
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    ).model_copy(update=updates)


def binding(source=None, current=None):
    from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding

    return QueueTaskAuthorizationBinding(task_specs=(source or spec(),), ticket=current or ticket())


def policy(resolve):
    return LocalOperationAuthorization(
        skip_authorization=False,
        authorization_ticket_resolver=resolve,
        target_environment="development",
    )


def test_distinct_current_ticket_authorizes_only_an_explicit_exact_source():
    source = spec()
    bound = binding(source)
    gate = policy(lambda ref: bound)
    assert gate.authorize(source, action="queue.dispatch") == source
    queue = InMemoryQueueConsumer()
    queue.enqueue_task(source)
    claimed = queue.claim_ready_task(task_id=source.task_id, claim_id="claim.original")
    request = _claimed_dispatch_request(claimed, claimed.dispatch_claim_id)
    assert request.queue_task_spec_sha256 == sha(source.model_dump(mode="json"))
    assert gate.authorize(request, action="runner.dispatch") == request
    assert request.authorization_ref.ref_id == "enqueue.original"
    assert bound.ticket.authorization_ticket_id == "execution.current"


def test_direct_different_id_and_enqueue_only_history_do_not_grant_dispatch():
    with pytest.raises(ValueError, match="identity_mismatch"):
        policy(lambda ref: ticket()).authorize(spec(), action="queue.dispatch")
    historical = ticket(
        authorization_ticket_id="enqueue.original", allowed_actions=["queue.enqueue"]
    )
    with pytest.raises(ValueError, match="Authorization denied"):
        policy(lambda ref: historical).authorize(spec(), action="queue.dispatch")
    with pytest.raises(ValueError, match="Authorization denied"):
        policy(lambda ref: binding(current=historical)).authorize(spec(), action="queue.dispatch")


@pytest.mark.parametrize(
    "field,value",
    [
        ("task_payload", {"fixed_input": "changed"}),
        ("campaign_id", "other"),
        ("graph_id", "other"),
        ("node_id", "other"),
        ("priority", QueueTaskPriority.HIGH),
        ("evidence_refs", ("changed",)),
        ("depends_on_task_ids", ("other",)),
        ("resource_hints", {"max_cpus": 1, "max_walltime_minutes": 4}),
        ("enqueued_at", datetime(2020, 1, 1, tzinfo=UTC)),
    ],
)
def test_bound_queue_spec_drift_is_rejected(field, value):
    source = spec()
    gate = policy(lambda ref: binding(source))
    with pytest.raises(ValueError, match="Authorization denied"):
        gate.authorize(source.model_copy(update={field: value}), action="queue.dispatch")


@pytest.mark.parametrize(
    "updates",
    [
        {"allowed_actions": ["queue.enqueue"]},
        {"target_environment": "other"},
        {"runner_profile_refs": ["other"]},
        {"resource_limits": {"max_cpus": 0}},
        {"expires_at": datetime(2020, 1, 1, tzinfo=UTC)},
    ],
)
def test_bound_ticket_still_uses_original_action_environment_expiry_and_budget_gate(updates):
    with pytest.raises(ValueError, match="Authorization denied"):
        policy(lambda ref: binding(current=ticket(**updates))).authorize(
            spec(), action="queue.dispatch"
        )


def test_binding_cannot_authorize_enqueue_or_load_authority_from_payload():
    with pytest.raises(ValueError, match="Authorization denied"):
        policy(lambda ref: binding()).authorize(spec(), action="queue.enqueue")
    with pytest.raises(ValueError, match="Authorization denied"):
        policy(lambda ref: binding().model_dump(mode="json")).authorize(
            spec(), action="queue.dispatch"
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("task_id", "other"),
        ("campaign_id", "other"),
        ("engine_family", "md"),
        ("runner_profile_ref", "other"),
        ("task_payload", {"fixed_input": "changed"}),
        ("authorization_ref", DomainRef(ref_type="authorization", ref_id="other")),
        ("decision_package_ref", DomainRef(ref_type="operation_request", ref_id="other")),
        ("evidence_refs", ("changed",)),
        ("resource_hints", {"max_cpus": 1}),
        ("queue_task_spec_sha256", "0" * 64),
        ("dispatch_claim_id", None),
    ],
)
def test_bound_dispatch_checks_original_projection_and_complete_queue_digest(field, value):
    source = spec()
    queue = InMemoryQueueConsumer()
    queue.enqueue_task(source)
    claimed = queue.claim_ready_task(task_id=source.task_id, claim_id="claim.original")
    request = _claimed_dispatch_request(claimed, claimed.dispatch_claim_id)
    with pytest.raises(ValueError, match="Authorization denied"):
        policy(lambda ref: binding(source)).authorize(
            request.model_copy(update={field: value}), action="runner.dispatch"
        )


def test_resolver_mutation_cannot_change_the_request_and_binding_is_fresh():
    source = spec()
    current = binding(source)

    def resolve(ref):
        ref.ref_id = "resolver-owned-copy"
        return current

    gate = policy(resolve)
    assert gate.authorize(source, action="queue.dispatch") == source
    current.ticket.allowed_actions.clear()
    with pytest.raises(ValueError, match="Authorization denied"):
        gate.authorize(source, action="queue.dispatch")
    assert source.authorization_ref.ref_id == "enqueue.original"


def test_duplicate_specs_and_unvalidated_nested_models_are_rejected():
    from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding

    source = spec()
    with pytest.raises(ValueError):
        QueueTaskAuthorizationBinding(task_specs=(source, source), ticket=ticket())
    invalid = binding(source).model_copy(update={"ticket": {"invalid": True}})
    with (
        pytest.warns(UserWarning, match="serializer warnings"),
        pytest.raises(ValueError, match="Authorization denied"),
    ):
        policy(lambda ref: invalid).authorize(source, action="queue.dispatch")


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
def test_current_binding_controls_queue_claim_and_record_without_changing_source(tmp_path, storage):
    from chem_compute_core import SqliteQueueConsumer

    source = spec()
    current = {
        "authority": ticket(
            authorization_ticket_id="enqueue.original", allowed_actions=["queue.enqueue"]
        )
    }
    options = dict(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: current["authority"]
    )
    queue = (
        InMemoryQueueConsumer(**options)
        if storage == "memory"
        else SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite3", **options)
    )
    queue.enqueue_task(source)
    assert queue.get_ready_tasks() == ()
    current["authority"] = binding(source)
    (ready,) = queue.get_ready_tasks()
    assert ready.spec == source
    queue.claim_ready_task(task_id=source.task_id, claim_id="claim.bound")
    current["authority"] = None
    with pytest.raises(ValueError, match="Authorization denied"):
        queue.mark_dispatched(
            task_id=source.task_id,
            run_id="run.synthetic",
            runner_profile_ref=source.runner_profile_ref,
            claim_id="claim.bound",
        )
    assert queue.get_task(source.task_id).dispatch_claim_id == "claim.bound"
    current["authority"] = binding(source)
    recorded = queue.mark_dispatched(
        task_id=source.task_id,
        run_id="run.synthetic",
        runner_profile_ref=source.runner_profile_ref,
        claim_id="claim.bound",
    )
    assert recorded.spec == source
    assert recorded.run_id == "run.synthetic"


def test_dispatcher_rechecks_bound_current_authority_after_capability_callback():
    from chem_compute_core import InMemoryRunnerDispatcher, MockEngineRunner

    source = spec()
    queue = InMemoryQueueConsumer()
    queue.enqueue_task(source)
    claimed = queue.claim_ready_task(task_id=source.task_id, claim_id="claim.original")
    current = binding(source)
    runner = MockEngineRunner("vasp", (source.runner_profile_ref,))
    original = runner.get_capabilities

    def revoke():
        current.ticket.allowed_actions.clear()
        return original()

    runner.get_capabilities = revoke
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False, authorization_ticket_resolver=lambda ref: current
    )
    dispatcher.register_runner("vasp", runner)
    failure = dispatcher.dispatch_task(
        _claimed_dispatch_request(claimed, claimed.dispatch_claim_id)
    )
    assert failure.failure_kind == "authorization_denied"
    assert not runner._runs


@pytest.mark.parametrize("dispatch", [False, True])
def test_bound_source_identity_preserves_json_value_types(dispatch):
    source = spec().model_copy(update={"task_payload": {"sequence": 1}})
    gate = policy(lambda ref: binding(source))
    if dispatch:
        queue = InMemoryQueueConsumer()
        queue.enqueue_task(source)
        claimed = queue.claim_ready_task(task_id=source.task_id, claim_id="claim.original")
        operation = _claimed_dispatch_request(claimed, claimed.dispatch_claim_id)
    else:
        operation = source
    changed = operation.model_copy(update={"task_payload": {"sequence": True}})
    with pytest.raises(ValueError, match="Authorization denied"):
        gate.authorize(changed, action="runner.dispatch" if dispatch else "queue.dispatch")
