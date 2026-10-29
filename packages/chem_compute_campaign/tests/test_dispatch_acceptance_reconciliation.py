"""Saved lower-layer acceptance repairs only its complete original dispatch intent."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

import pytest
from chem_compute_core.durable_state import DurableStateKey, durable_state_payload_sha256
from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_core import (
    DomainRef,
    InMemoryRunnerDispatcher,
    QueueTaskSpec,
    QueueTaskState,
    RunnerDispatchRequest,
    RunnerQueueState,
)

from .test_dispatch_claim_recovery import _nodes, _queue, _reconcile, _ticket
from .test_runner_adapter_restart import _durable
from .test_ssh_slurm_runner_adapter import RecordingRunner, _authorization, _payload


class InterruptedAcceptanceStore:
    def __init__(self, base):
        self.base = base

    def read(self, key):
        return self.base.read(key)

    def compare_and_set(self, request):
        if request.expected_revision == 1:
            raise OSError("Synthetic crash before dispatcher accepted-result write")
        return self.base.compare_and_set(request)


def _dispatcher(tmp_path, adapter, ticket, *, store=None, resolver=None):
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        authorization_ticket_resolver=resolver or (lambda ref: ticket),
        state_store=store or SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3"),
        state_namespace="test.reconcile.dispatch",
    )
    dispatcher.register_runner("vasp", adapter)
    return dispatcher


def _interrupted(tmp_path, mode, *, before_submit=None, queue_resolver=None):
    auth = _authorization()
    ticket = _ticket(
        authorization_ticket_id=auth.authorization_ticket_ref,
        runner_profile_refs=["cluster.vasp"],
    )
    queue = _queue(tmp_path, mode, queue_resolver or (lambda ref: ticket))
    queue.enqueue_task(
        QueueTaskSpec(
            task_id="task.adapter.001",
            campaign_id="campaign",
            graph_id="graph",
            node_id="A",
            engine_family="vasp",
            runner_profile_ref="cluster.vasp",
            task_payload=_payload(tmp_path, auth),
            authorization_ref=DomainRef(
                ref_type="authorization", ref_id=auth.authorization_ticket_ref
            ),
            decision_package_ref=DomainRef(ref_type="operation_request", ref_id="test.operation"),
            resource_hints={"max_cpus": 1, "max_walltime_minutes": 5},
        )
    )
    runner = RecordingRunner()
    if before_submit is not None:
        original = runner.submit

        def submit(request):
            before_submit()
            return original(request)

        runner.submit = submit
    adapter = _durable(tmp_path, runner, auth)
    store = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")
    dispatcher = _dispatcher(tmp_path, adapter, ticket, store=InterruptedAcceptanceStore(store))
    from chem_compute_campaign import CampaignQueueOrchestrator

    (result,) = CampaignQueueOrchestrator(
        queue_consumer=queue, runner_dispatcher=dispatcher
    ).dispatch_ready_tasks(campaign_id="campaign")
    assert result.failure_kind == "submission_uncertain"
    assert len(runner.submit_requests) == 1
    assert queue.get_task("task.adapter.001").dispatch_claim_id
    return queue, runner, auth, ticket


def _saved(tmp_path, *, adapter=False):
    return SqliteDurableStateStore(
        database_path=tmp_path / ("adapter.sqlite3" if adapter else "dispatch.sqlite3")
    ).read(
        DurableStateKey(
            scope="campaign.runner_adapter" if adapter else "core.runner_dispatcher",
            entity_id="test.adapter" if adapter else "test.reconcile.dispatch",
        )
    )


def _original_request(tmp_path):
    return RunnerDispatchRequest.model_validate(
        _saved(tmp_path).payload["entries"]["task.adapter.001"]["request"]
    )


def _edit_store(tmp_path, mutate, *, adapter=False, schema=None, bad_hash=False):
    path = tmp_path / ("adapter.sqlite3" if adapter else "dispatch.sqlite3")
    with sqlite3.connect(path) as db:
        row = db.execute("select payload_json,schema_ref from durable_state_records").fetchone()
        payload = json.loads(row[0])
        mutate(payload)
        db.execute(
            "update durable_state_records set payload_json=?,payload_sha256=?,schema_ref=?",
            (
                json.dumps(payload),
                "0" * 64 if bad_hash else durable_state_payload_sha256(payload),
                schema or row[1],
            ),
        )


def test_full_original_dispatch_context_saved_before_runner_and_replayed_exactly(tmp_path):
    def before_submit():
        pending = _saved(tmp_path).payload["entries"]["task.adapter.001"]
        adapter = _saved(tmp_path, adapter=True).payload["entries"]["task.adapter.001"]
        assert pending["outcome"] is None and adapter["result"] is None
        assert adapter["dispatch_request"] == pending["request"]

    _, runner, auth, _ = _interrupted(tmp_path, "sqlite", before_submit=before_submit)
    request = _original_request(tmp_path)
    adapter_entry = _saved(tmp_path, adapter=True).payload["entries"][request.task_id]
    assert adapter_entry["dispatch_request"] == request.model_dump(mode="json")
    adapter = _durable(tmp_path, runner, auth)
    request = request.model_copy(update={"requested_at": datetime.now(UTC)})
    assert adapter.submit_dispatch(request) == "run.cluster.adapter.001"
    receipt = adapter.recover_accepted_submission(request)
    assert receipt.run_id == "run.cluster.adapter.001"
    assert receipt.runner_metadata["acceptance_observation"] == "historical"
    assert len(runner.submit_requests) == 1


def test_acceptance_lookup_has_no_storage_write_runner_or_authority_call(tmp_path):
    _, runner, auth, _ = _interrupted(tmp_path, "sqlite")
    before = _saved(tmp_path, adapter=True)
    base = SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3")

    def forbidden(*args, **kwargs):
        pytest.fail("Accepted lookup must be local and read-only")

    class ReadOnly:
        read = base.read
        compare_and_set = staticmethod(forbidden)

    adapter = _durable(tmp_path, runner, auth, store=ReadOnly(), resolver=forbidden)
    for name in ("submit", "poll", "collect_artifacts", "cancel", "stream_logs"):
        setattr(runner, name, forbidden)
    adapter.submit_task = forbidden
    receipt = adapter.recover_accepted_submission(_original_request(tmp_path))
    assert receipt.run_id == "run.cluster.adapter.001"
    assert _saved(tmp_path, adapter=True) == before


@pytest.mark.parametrize(
    "field",
    [
        "campaign_id",
        "engine_family",
        "runner_profile_ref",
        "authorization_ref",
        "task_payload",
        "resource_hints",
        "evidence_refs",
        "decision_package_ref",
        "dispatch_claim_id",
        "queue_task_spec_sha256",
    ],
)
def test_same_task_cannot_adopt_other_dispatch_attempt_or_source(tmp_path, field):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    changes = {
        "campaign_id": "other",
        "engine_family": "other",
        "runner_profile_ref": "other",
        "authorization_ref": DomainRef(ref_type="authorization", ref_id="other"),
        "task_payload": {**request.task_payload, "other_source": True},
        "resource_hints": {"max_cpus": 2, "max_walltime_minutes": 5},
        "evidence_refs": ("other",),
        "decision_package_ref": DomainRef(ref_type="operation_request", ref_id="other"),
        "dispatch_claim_id": "other.claim",
        "queue_task_spec_sha256": "0" * 64,
    }
    changed = request.model_copy(update={field: changes[field]})
    before = _saved(tmp_path)
    adapter = _durable(tmp_path, runner, auth)
    with pytest.raises(ValueError):
        adapter.recover_accepted_submission(changed)
    with pytest.raises(ValueError):
        _dispatcher(tmp_path, adapter, ticket).reconcile_dispatch(changed)
    assert _saved(tmp_path) == before
    assert len(runner.submit_requests) == 1


@pytest.mark.parametrize(
    "change",
    [
        "legacy",
        "pending",
        "missing",
        "hash",
        "schema",
        "profile",
        "collection",
        "materialized",
        "result",
        "dispatch_context",
    ],
)
def test_missing_or_damaged_lower_acceptance_never_repairs_intent(tmp_path, change):
    queue, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    before = _saved(tmp_path)
    claim = queue.get_task("task.adapter.001")

    def mutate(payload):
        entry = payload["entries"]["task.adapter.001"]
        if change == "legacy":
            entry.pop("dispatch_request")
        if change == "pending":
            entry["result"] = None
        if change == "missing":
            payload["entries"].clear()
        if change == "profile":
            payload["supported_profiles"] = ["other"]
        if change == "collection":
            entry["collection_package"]["max_transfer_bytes"] += 1
        if change == "materialized":
            entry["request"]["input_bundle"]["workdir"] += "/other"
        if change == "result":
            entry["result"]["run_handle"]["task_id"] = "other"
        if change == "dispatch_context":
            entry["dispatch_request"]["dispatch_claim_id"] = "other"

    _edit_store(
        tmp_path,
        mutate,
        adapter=True,
        bad_hash=change == "hash",
        schema="other" if change == "schema" else None,
    )
    (report,) = _reconcile(queue, _dispatcher(tmp_path, _durable(tmp_path, runner, auth), ticket))
    assert report.disposition == "needs_attention"
    assert queue.get_task(claim.spec.task_id) == claim
    assert _saved(tmp_path) == before
    assert len(runner.submit_requests) == 1


@pytest.mark.parametrize("denial", ["missing", "expired", "action", "target", "profile", "budget"])
def test_repair_requires_current_dispatch_authority_before_lookup_or_write(tmp_path, denial):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    changes = {
        "expired": {"expires_at": datetime(2020, 1, 1, tzinfo=UTC)},
        "action": {"allowed_actions": ["queue.dispatch"]},
        "target": {"target_environment": "other"},
        "profile": {"runner_profile_refs": ["other"]},
        "budget": {"resource_limits": {"max_cpus": 0, "max_walltime_minutes": 5}},
    }
    current = None if denial == "missing" else ticket.model_copy(update=changes[denial])
    adapter = _durable(tmp_path, runner, auth)
    adapter.recover_accepted_submission = lambda request: pytest.fail(
        "No lookup before current authority"
    )
    before = _saved(tmp_path)
    with pytest.raises(ValueError):
        _dispatcher(tmp_path, adapter, current).reconcile_dispatch(_original_request(tmp_path))
    assert _saved(tmp_path) == before


@pytest.mark.parametrize("drift", ["revoke", "intent", "acceptance", "registration"])
def test_resolution_io_rechecks_current_authority_original_intent_and_source(tmp_path, drift):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    calls = []
    adapter = _durable(tmp_path, runner, auth)
    dispatcher = None

    def resolve(ref):
        calls.append(ref)
        if len(calls) == 2:
            if drift == "revoke":
                return ticket.model_copy(update={"allowed_actions": ["queue.dispatch"]})
            if drift == "intent":
                _edit_store(tmp_path, lambda p: p["entries"].clear())
            if drift == "acceptance":
                _edit_store(tmp_path, lambda p: p["entries"].clear(), adapter=True)
            if drift == "registration":
                dispatcher._runners["vasp"] = object()
        return ticket

    dispatcher = _dispatcher(tmp_path, adapter, ticket, resolver=resolve)
    with pytest.raises(ValueError):
        dispatcher.reconcile_dispatch(request)
    saved = _saved(tmp_path).payload["entries"].get(request.task_id)
    assert saved is None or saved["outcome"] is None
    assert len(runner.submit_requests) == 1


@pytest.mark.parametrize(
    "field",
    [
        "task_id",
        "engine_family",
        "runner_profile_ref",
        "dispatch_claim_id",
        "queue_task_spec_sha256",
        "run_id",
        "contract_version",
        "dict",
    ],
)
def test_untrusted_lower_receipt_cannot_create_route(tmp_path, field):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    adapter = _durable(tmp_path, runner, auth)
    original = adapter.recover_accepted_submission

    def foreign(request):
        receipt = original(request)
        if field == "dict":
            return receipt.model_dump()
        return receipt.model_copy(
            update={
                field: "0" * 64
                if field == "queue_task_spec_sha256"
                else ""
                if field == "run_id"
                else "other"
            }
        )

    adapter.recover_accepted_submission = foreign
    before = _saved(tmp_path)
    with pytest.raises(ValueError):
        _dispatcher(tmp_path, adapter, ticket).reconcile_dispatch(request)
    assert _saved(tmp_path) == before


@pytest.mark.parametrize("after", [False, True])
def test_repair_write_interruption_keeps_real_prefix_and_next_call_recovers(tmp_path, after):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    adapter = _durable(tmp_path, runner, auth)
    base = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")

    class Interrupted:
        read = base.read

        def compare_and_set(self, request):
            if after:
                base.compare_and_set(request)
            raise OSError("Synthetic repair write interruption")

    with pytest.raises(ValueError, match="write unconfirmed"):
        _dispatcher(tmp_path, adapter, ticket, store=Interrupted()).reconcile_dispatch(request)
    entry = _saved(tmp_path).payload["entries"][request.task_id]
    assert (entry["outcome"] is not None) == after
    receipt = _dispatcher(tmp_path, adapter, ticket).reconcile_dispatch(request)
    assert receipt.run_id == "run.cluster.adapter.001"
    assert len(runner.submit_requests) == 1


def test_two_instances_repair_one_original_intent_without_submit(tmp_path):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    barrier = Barrier(2)
    adapters = [_durable(tmp_path, runner, auth) for _ in range(2)]
    for adapter in adapters:
        original = adapter.recover_accepted_submission

        def recover(request, lookup=original):
            result = lookup(request)
            barrier.wait(timeout=10)
            return result

        adapter.recover_accepted_submission = recover
    dispatchers = [_dispatcher(tmp_path, a, ticket) for a in adapters]
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(pool.map(lambda d: d.reconcile_dispatch(request), dispatchers))
    assert receipts[0] == receipts[1]
    assert _saved(tmp_path).revision == 2
    assert len(runner.submit_requests) == 1


def test_absent_dispatch_intent_is_never_created_by_reconciliation(tmp_path):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    adapter = _durable(tmp_path, runner, auth)

    def forbidden(*args, **kwargs):
        pytest.fail("No lower lookup without an original intent")

    adapter.recover_accepted_submission = forbidden
    _edit_store(tmp_path, lambda p: p["entries"].clear())
    before = _saved(tmp_path)
    assert _dispatcher(tmp_path, adapter, ticket).reconcile_dispatch(request) is None
    assert _saved(tmp_path) == before


@pytest.mark.parametrize("fault", ["none", "foreign", "status", "readback"])
def test_bad_repair_write_ack_cannot_claim_success(tmp_path, fault):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    base = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")

    class BadStore:
        unreadable = False

        def read(self, key):
            return None if self.unreadable else base.read(key)

        def compare_and_set(self, request):
            receipt = base.compare_and_set(request)
            if fault == "none":
                return None
            if fault == "foreign":
                return receipt.model_copy(update={"record": None})
            if fault == "status":
                return receipt.model_copy(update={"current_revision": 999})
            self.unreadable = True
            return receipt

    adapter = _durable(tmp_path, runner, auth)
    with pytest.raises(ValueError, match="write unconfirmed"):
        _dispatcher(tmp_path, adapter, ticket, store=BadStore()).reconcile_dispatch(request)
    assert (
        _dispatcher(tmp_path, adapter, ticket).recover_dispatch(request).run_id
        == "run.cluster.adapter.001"
    )
    assert len(runner.submit_requests) == 1


def test_repair_cannot_collide_with_another_accepted_run(tmp_path):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    adapter = _durable(tmp_path, runner, auth)
    receipt = adapter.recover_accepted_submission(request)

    def other_route(payload):
        other = request.model_copy(update={"task_id": "other.task"})
        payload["entries"]["other.task"] = {
            "request": other.model_dump(mode="json"),
            "outcome": receipt.model_copy(update={"task_id": "other.task"}).model_dump(mode="json"),
        }

    _edit_store(tmp_path, other_route)
    before = _saved(tmp_path)
    with pytest.raises(ValueError):
        _dispatcher(tmp_path, adapter, ticket).reconcile_dispatch(request)
    assert _saved(tmp_path) == before


def test_missing_optional_reader_leaves_original_intent_untouched(tmp_path):
    _, runner, auth, ticket = _interrupted(tmp_path, "sqlite")
    adapter = _durable(tmp_path, runner, auth)

    class Older:
        def __getattr__(self, name):
            if name == "recover_accepted_submission":
                raise AttributeError(name)
            return getattr(adapter, name)

    before = _saved(tmp_path)
    assert (
        _dispatcher(tmp_path, Older(), ticket).reconcile_dispatch(_original_request(tmp_path))
        is None
    )
    assert _saved(tmp_path) == before


def test_fresh_process_repairs_pending_dispatch_and_collects_without_submit(tmp_path):
    from .test_dispatch_claim_recovery import _source_process_recovers_claim

    base = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")
    _source_process_recovers_claim(tmp_path, dispatch_store=InterruptedAcceptanceStore(base))


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_adapter_acceptance_repairs_dispatch_and_queue_without_resubmission(tmp_path, mode):
    queue, runner, auth, ticket = _interrupted(tmp_path, mode)
    runner.poll_states = [RunnerQueueState.COMPLETED, RunnerQueueState.COMPLETED]
    queue = queue if mode == "memory" else _queue(tmp_path, mode, lambda ref: ticket)
    adapter = _durable(tmp_path, runner, auth)
    dispatcher = _dispatcher(tmp_path, adapter, ticket)

    def forbidden(*args, **kwargs):
        pytest.fail("Recovery must not call dispatch or submit")

    dispatcher.dispatch_task = adapter.submit_task = runner.submit = forbidden
    (report,) = _reconcile(queue, dispatcher, nodes=_nodes())
    assert report.disposition == "reconciled_completed"
    assert report.before_state == QueueTaskState.READY
    assert queue.get_task("task.adapter.001").run_id == "run.cluster.adapter.001"
    assert queue.get_task("task.adapter.001").dispatch_claim_id is None
    assert len(runner.submit_requests) == 1


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_dispatch_repair_does_not_grant_queue_binding_authority(tmp_path, mode):
    current = {
        "ticket": _ticket(
            authorization_ticket_id="ticket.adapter.001",
            runner_profile_refs=["cluster.vasp"],
        )
    }
    queue, runner, auth, ticket = _interrupted(
        tmp_path, mode, queue_resolver=lambda ref: current["ticket"]
    )
    claim = queue.get_task("task.adapter.001")
    current["ticket"] = ticket.model_copy(update={"allowed_actions": ["queue.enqueue"]})
    dispatcher = _dispatcher(tmp_path, _durable(tmp_path, runner, auth), ticket)

    def forbidden(*args, **kwargs):
        pytest.fail("No new submission or poll without queue binding authority")

    dispatcher.dispatch_task = runner.submit = runner.poll = forbidden
    (report,) = _reconcile(queue, dispatcher)
    assert report.disposition == "needs_attention"
    assert queue.get_task(claim.spec.task_id) == claim
    assert _saved(tmp_path).payload["entries"][claim.spec.task_id]["outcome"] is not None

    current["ticket"] = ticket
    runner.poll = lambda request: RecordingRunner.poll(runner, request)
    runner.poll_states = [RunnerQueueState.COMPLETED, RunnerQueueState.COMPLETED]
    (report,) = _reconcile(queue, dispatcher)
    assert report.disposition == "reconciled_completed"
    assert queue.get_task(claim.spec.task_id).dispatch_claim_id is None
    assert len(runner.submit_requests) == 1


@pytest.mark.parametrize(
    "field",
    [
        "task_id",
        "engine_family",
        "runner_profile_ref",
        "task_payload",
        "authorization_ref",
        "resource_hints",
    ],
)
def test_adapter_rejects_mismatched_explicit_dispatch_context_before_submit(tmp_path, field):
    _, runner, auth, _ = _interrupted(tmp_path, "sqlite")
    request = _original_request(tmp_path)
    changes = {
        "task_id": "other.task",
        "engine_family": "other",
        "runner_profile_ref": "other",
        "task_payload": {**request.task_payload, "other_source": True},
        "authorization_ref": DomainRef(ref_type="authorization", ref_id="other"),
        "resource_hints": {"max_cpus": 2, "max_walltime_minutes": 5},
    }
    before = _saved(tmp_path, adapter=True)
    with pytest.raises(RunnerSubmissionRejectedError, match="dispatch context"):
        _durable(tmp_path, runner, auth).submit_task(
            task_id=request.task_id,
            runner_profile_ref=request.runner_profile_ref,
            task_payload=request.task_payload,
            authorization_ref=request.authorization_ref,
            resource_hints=request.resource_hints,
            dispatch_request=request.model_copy(update={field: changes[field]}),
        )
    assert _saved(tmp_path, adapter=True) == before
    assert len(runner.submit_requests) == 1
