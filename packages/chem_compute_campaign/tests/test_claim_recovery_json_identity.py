"""Exact original claim and readback identity, with no real service or runner."""

from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    QueueTaskSpec,
    QueueTaskState,
    RunnerDispatchReceipt,
    RunnerQueueState,
    RunnerQueueStatus,
    SqliteQueueConsumer,
)

TYPE_CHANGES = [(1, True), (True, 1), (0, False), (False, 0), (1, 1.0), (1.0, 1)]


def _ticket():
    return AuthorizationTicketModel(
        authorization_ticket_id="auth.fixture",
        approval_decision_ref="decision.fixture",
        side_effect_level="P1",
        allowed_actions=["queue.enqueue", "queue.dispatch"],
        runner_profile_refs=["runner.fixture"],
        resource_limits={"max_cpus": 1, "max_walltime_minutes": 5},
        target_environment="development",
        stop_conditions=["Synthetic local recovery only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _queue(tmp_path, mode, location, value):
    options = dict(skip_authorization=False, authorization_ticket_resolver=lambda ref: _ticket())
    queue = (
        InMemoryQueueConsumer(**options)
        if mode == "memory"
        else SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite", **options)
    )
    payload = {"fixed_input": "input.fixture"}
    resources = {"max_cpus": 1, "max_walltime_minutes": 5}
    (payload if location == "task_payload" else resources)["source"] = {"values": [value]}
    queue.enqueue_task(
        QueueTaskSpec(
            task_id="campaign.A",
            campaign_id="campaign",
            graph_id="graph",
            node_id="A",
            engine_family="vasp",
            runner_profile_ref="runner.fixture",
            task_payload=payload,
            resource_hints=resources,
            authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
            decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
            evidence_refs=("input.fixture",),
        )
    )
    claim = queue.claim_ready_task(task_id="campaign.A", claim_id="claim.fixture")
    return queue, claim.model_copy(deep=True)


def _changed(task, location, value):
    result = task.model_copy(deep=True)
    getattr(result.spec, location)["source"]["values"][0] = value
    return result


def _put(queue, mode, task):
    if mode == "memory":
        queue._tasks[task.spec.task_id] = task
    else:
        with queue._write_transaction() as connection:
            queue._store_record(connection, task)


def _snapshot(queue):
    return sha(queue.get_task("campaign.A").model_dump(mode="json"))


class _AcceptedHistory:
    def __init__(self, original):
        self.original = original
        self.polls = self.collections = self.lookups = 0

    def recover_dispatch(self, request):
        self.lookups += 1
        assert request.queue_task_spec_sha256 == sha(self.original.spec.model_dump(mode="json"))
        return RunnerDispatchReceipt(
            task_id=request.task_id,
            run_id="run.fixture",
            engine_family=request.engine_family,
            runner_profile_ref=request.runner_profile_ref,
            initial_state=RunnerQueueState.SUBMITTED,
            dispatch_claim_id=request.dispatch_claim_id,
            queue_task_spec_sha256=request.queue_task_spec_sha256,
        )

    def dispatch_task(self, request):
        pytest.fail("Recovery must never dispatch or submit")

    def get_runner_status(self, *, run_id):
        self.polls += 1
        return RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.COMPLETED)

    def collect_artifacts(self, *, run_id):
        self.collections += 1
        return ("evidence.fixture",)


def _reconcile(queue, history):
    node = CampaignDagNodeSpec(
        node_id="A",
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="compute_task",
        task_ref_id="task.fixture",
        task_ref_type="local_test_task",
        evidence_output_refs=("evidence.fixture",),
    )
    return CampaignQueueOrchestrator(
        queue_consumer=queue, runner_dispatcher=history
    ).reconcile_active_tasks(campaign_id="campaign", graph_id="graph", nodes=(node,))[0]


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("location", ["task_payload", "resource_hints"])
@pytest.mark.parametrize(("before", "after"), TYPE_CHANGES)
def test_original_claim_requires_exact_nested_json_types(tmp_path, mode, location, before, after):
    queue, original = _queue(tmp_path, mode, location, before)
    initial = _snapshot(queue)
    with pytest.raises(ValueError, match="snapshot_changed"):
        queue.bind_recovered_dispatch(
            expected=_changed(original, location, after), run_id="run.fixture"
        )
    assert _snapshot(queue) == initial
    assert queue.get_task("campaign.A").dispatch_claim_id == "claim.fixture"


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("location", ["task_payload", "resource_hints"])
@pytest.mark.parametrize(("before", "after"), TYPE_CHANGES)
def test_authority_callback_cannot_hide_claim_type_drift(tmp_path, mode, location, before, after):
    queue, original = _queue(tmp_path, mode, location, before)
    changed = _changed(original, location, after)
    if mode == "memory":
        authorize = queue._authorization.authorize

        def mutate(spec, *, action):
            checked = authorize(spec, action=action)
            _put(queue, mode, changed)
            return checked

        queue._authorization.authorize = mutate
    else:
        load = queue._load_task
        calls = []

        def mutate(connection, task_id):
            calls.append(task_id)
            if len(calls) == 2:
                queue._store_record(connection, changed)
            return load(connection, task_id)

        queue._load_task = mutate
    with pytest.raises(ValueError, match="snapshot_changed"):
        queue.bind_recovered_dispatch(expected=original, run_id="run.fixture")
    expected = changed if mode == "memory" else original  # SQLite rolls back callback writes too.
    assert _snapshot(queue) == sha(expected.model_dump(mode="json"))
    assert queue.get_task("campaign.A").dispatch_claim_id == "claim.fixture"


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("location", ["task_payload", "resource_hints"])
@pytest.mark.parametrize(("before", "after"), TYPE_CHANGES)
@pytest.mark.parametrize("lost_ack", [False, True])
def test_recovered_binding_readback_rejects_type_drift_without_poll(
    tmp_path, mode, location, before, after, lost_ack
):
    queue, original = _queue(tmp_path, mode, location, before)
    history = _AcceptedHistory(original)
    bind = queue.bind_recovered_dispatch

    def changed_after_binding(**kwargs):
        bound = bind(**kwargs)
        _put(queue, mode, _changed(bound, location, after))
        if lost_ack:
            raise OSError("Synthetic lost binding acknowledgment")
        return bound

    queue.bind_recovered_dispatch = changed_after_binding
    report = _reconcile(queue, history)
    assert report.disposition == "needs_attention"
    assert report.blockers == ("dispatch_claim_recovery_unavailable",)
    assert history.polls == history.collections == 0
    # The local write really happened; refusing it must not fabricate rollback.
    actual = queue.get_task("campaign.A")
    assert actual.state == QueueTaskState.DISPATCHED and actual.run_id == "run.fixture"
    assert actual.dispatch_claim_id is None
    assert type(getattr(actual.spec, location)["source"]["values"][0]) is type(after)


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("location", ["task_payload", "resource_hints"])
def test_lookup_argument_mutation_cannot_replace_the_expected_original_claim(
    tmp_path, mode, location
):
    queue, original = _queue(tmp_path, mode, location, 1)
    history = _AcceptedHistory(original)
    lookup = history.recover_dispatch

    def mutate(request):
        receipt = lookup(request)
        getattr(request, location)["source"]["values"][0] = True
        _put(queue, mode, _changed(original, location, True))
        return receipt

    history.recover_dispatch = mutate
    report = _reconcile(queue, history)
    assert report.disposition == "needs_attention"
    assert history.polls == history.collections == 0
    actual = queue.get_task("campaign.A")
    assert actual.dispatch_claim_id == "claim.fixture" and actual.run_id is None


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("location", ["task_payload", "resource_hints"])
def test_reconciliation_lookup_receives_the_unchanged_original_request(tmp_path, mode, location):
    queue, original = _queue(tmp_path, mode, location, 1)
    history = _AcceptedHistory(original)
    lookup = history.recover_dispatch

    def mutate(request):
        getattr(request, location)["source"]["values"][0] = True
        return None

    def reconcile(request):
        assert type(getattr(request, location)["source"]["values"][0]) is int
        return lookup(request)

    history.recover_dispatch = mutate
    history.reconcile_dispatch = reconcile
    report = _reconcile(queue, history)
    assert report.disposition == "reconciled_completed"
    assert history.polls == history.collections == 1


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_exact_json_key_reordering_recovers_and_collects_original_run(tmp_path, mode):
    queue, original = _queue(tmp_path, mode, "task_payload", 1)
    reordered = original.model_copy(deep=True)
    reordered.spec.task_payload.clear()
    reordered.spec.task_payload.update(reversed(list(original.spec.task_payload.items())))
    _put(queue, mode, reordered)
    queue.bind_recovered_dispatch(expected=original, run_id="run.fixture")
    # Reset only this synthetic fixture to its original pending claim.
    _put(queue, mode, original)
    history = _AcceptedHistory(original)
    report = _reconcile(queue, history)
    assert report.disposition == "reconciled_completed"
    assert history.polls == history.collections == 1
    assert queue.get_task("campaign.A").produced_evidence_refs == ("evidence.fixture",)


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_claim_enqueue_timestamp_has_no_replay_exception(tmp_path, mode):
    queue, original = _queue(tmp_path, mode, "task_payload", 1)
    changed = original.model_copy(
        update={
            "spec": original.spec.model_copy(
                update={"enqueued_at": original.spec.enqueued_at + timedelta(seconds=1)}
            )
        }
    )
    with pytest.raises(ValueError, match="snapshot_changed"):
        queue.bind_recovered_dispatch(expected=changed, run_id="run.fixture")
    assert _snapshot(queue) == sha(original.model_dump(mode="json"))
