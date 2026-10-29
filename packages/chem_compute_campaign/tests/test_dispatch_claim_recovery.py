"""Accepted dispatches reconnect to original claims without another submission."""

import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel, SideEffectLevel
from chem_compute_core.durable_state import DurableStateKey, durable_state_payload_sha256
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueTaskSpec,
    QueueTaskState,
    RunnerDispatchRequest,
    SqliteQueueConsumer,
)


def _ticket(**changes):
    values = dict(
        authorization_ticket_id="auth.test",
        approval_decision_ref="decision.test",
        side_effect_level=SideEffectLevel.P1,
        allowed_actions=["queue.enqueue", "queue.dispatch", "runner.dispatch"],
        runner_profile_refs=["default.runner"],
        resource_limits={"max_cpus": 2, "max_walltime_minutes": 5},
        target_environment="development",
        stop_conditions=["Synthetic fixture only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    values.update(changes)
    return AuthorizationTicketModel(**values)


def _nodes():
    return tuple(
        CampaignDagNodeSpec(
            node_id=name,
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="compute_task",
            task_ref_id=f"task.{name}",
            task_ref_type="local_test_task",
            resource_hints={"max_cpus": 1, "max_walltime_minutes": 5},
            depends_on=() if name == "A" else ("A",),
        )
        for name in ["A", "B"]
    )


def _queue(tmp_path, mode, resolver):
    options = dict(skip_authorization=False, authorization_ticket_resolver=resolver)
    return (
        InMemoryQueueConsumer(**options)
        if mode == "memory"
        else SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite3", **options)
    )


def _dispatcher(tmp_path, runner, resolver, *, store=None):
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        authorization_ticket_resolver=resolver,
        state_store=store or SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3"),
        state_namespace="test.claim.recovery",
    )
    if runner is not None:
        dispatcher.register_runner("vasp", runner)
    return dispatcher


def _accepted_before_queue_binding(tmp_path, mode):
    current = {"ticket": _ticket()}

    def resolver(ref):
        return current["ticket"]

    queue = _queue(tmp_path, mode, resolver)
    runner = MockEngineRunner("vasp", ("default.runner",))
    dispatcher = _dispatcher(tmp_path, runner, resolver)
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    orchestrator.submit_campaign(
        campaign_id="campaign",
        graph_id="graph",
        nodes=_nodes(),
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.test"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.test"),
    )
    original = queue.mark_dispatched

    def interrupted(**kwargs):
        raise OSError("Synthetic crash after dispatch receipt")

    queue.mark_dispatched = interrupted
    with pytest.raises(OSError):
        orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    queue.mark_dispatched = original
    assert len(runner._runs) == 1
    run_id = next(iter(runner._runs))
    assert queue.get_task("campaign.A").dispatch_claim_id
    return queue, runner, run_id, current


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_accepted_result_recovers_original_claim_and_releases_child_after_collection(
    tmp_path, mode
):
    queue, runner, run_id, current = _accepted_before_queue_binding(tmp_path, mode)
    runner.advance_to_completed(run_id)

    def resolver(ref):
        return current["ticket"]

    queue = queue if mode == "memory" else _queue(tmp_path, mode, resolver)
    restored = CampaignQueueOrchestrator(
        queue_consumer=queue, runner_dispatcher=_dispatcher(tmp_path, runner, resolver)
    )
    reports = restored.reconcile_active_tasks(
        campaign_id="campaign", graph_id="graph", nodes=_nodes()
    )
    assert len(reports) == 1
    assert reports[0].disposition == "reconciled_completed"
    assert reports[0].before_state == QueueTaskState.READY
    assert reports[0].after_state == QueueTaskState.COMPLETED
    assert queue.get_task("campaign.A").run_id == run_id
    assert queue.get_task("campaign.A").dispatch_claim_id is None
    assert queue.get_task("campaign.B").state == QueueTaskState.READY
    assert len(runner._runs) == 1


def _saved_dispatch(tmp_path):
    store = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")
    return store.read(
        DurableStateKey(scope="core.runner_dispatcher", entity_id="test.claim.recovery")
    )


def _saved_request(tmp_path):
    return RunnerDispatchRequest.model_validate(
        _saved_dispatch(tmp_path).payload["entries"]["campaign.A"]["request"]
    )


def _reconcile(queue, dispatcher, *, nodes=None):
    return CampaignQueueOrchestrator(
        queue_consumer=queue, runner_dispatcher=dispatcher
    ).reconcile_active_tasks(campaign_id="campaign", graph_id="graph", nodes=nodes or _nodes())


def _replace_record(queue, mode, record):
    """Inject valid, separately committed competing state for boundary tests."""
    if mode == "memory":
        queue._tasks[record.spec.task_id] = record
    else:
        with queue._write_transaction() as connection:
            queue._store_record(connection, record)


def _changed_spec(task, field):
    changes = {
        "graph_id": "other.graph",
        "node_id": "other.node",
        "priority": "high",
        "task_payload": {"source": "other.fixture"},
        "evidence_refs": ("evidence.other",),
        "depends_on_task_ids": ("campaign.other",),
        "enqueued_at": task.spec.enqueued_at + timedelta(seconds=1),
        "resource_hints": {"max_cpus": 2, "max_walltime_minutes": 5},
        "decision_package_ref": DomainRef(ref_type="research_decision", ref_id="other"),
    }
    spec = type(task.spec).model_validate({**task.spec.model_dump(), field: changes[field]})
    return task.model_copy(update={"spec": spec})


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_normal_dispatch_saves_claim_and_complete_queue_spec_identity(tmp_path, mode):
    queue, _, _, _ = _accepted_before_queue_binding(tmp_path, mode)
    claim = queue.get_task("campaign.A")
    saved = _saved_dispatch(tmp_path).payload["entries"]["campaign.A"]
    for part in (saved["request"], saved["outcome"]):
        assert part["dispatch_claim_id"] == claim.dispatch_claim_id
        assert part["queue_task_spec_sha256"] == durable_state_payload_sha256(
            claim.spec.model_dump(mode="json")
        )


def test_exact_lookup_is_read_only_and_needs_no_new_dispatch_or_runner_authority(tmp_path):
    _, _, _, _ = _accepted_before_queue_binding(tmp_path, "sqlite")
    before = _saved_dispatch(tmp_path)
    base = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")

    class ReadOnlyStore:
        def read(self, key):
            return base.read(key)

        def compare_and_set(self, request):
            pytest.fail("Historical lookup must not write CAS")

    def forbidden(*args, **kwargs):
        pytest.fail("Historical lookup must not resolve authority, dispatch or call a runner")

    dispatcher = _dispatcher(tmp_path, None, forbidden, store=ReadOnlyStore())
    dispatcher.dispatch_task = forbidden
    request = _saved_request(tmp_path)
    receipt = dispatcher.recover_dispatch(
        request.model_copy(update={"requested_at": datetime.now(UTC)})
    )
    assert receipt.run_id == before.payload["entries"]["campaign.A"]["outcome"]["run_id"]
    receipt.runner_metadata["changed"] = True
    assert _saved_dispatch(tmp_path) == before
    assert "changed" not in dispatcher.recover_dispatch(request).runner_metadata


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize(
    "field",
    [
        "graph_id",
        "node_id",
        "priority",
        "task_payload",
        "evidence_refs",
        "depends_on_task_ids",
        "enqueued_at",
        "resource_hints",
        "decision_package_ref",
    ],
)
def test_atomic_recovery_rejects_any_changed_complete_spec(tmp_path, mode, field):
    queue, _, run_id, _ = _accepted_before_queue_binding(tmp_path, mode)
    before = queue.get_task("campaign.A")
    with pytest.raises(ValueError, match="snapshot_changed"):
        queue.bind_recovered_dispatch(expected=_changed_spec(before, field), run_id=run_id)
    assert queue.get_task("campaign.A") == before


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("change", ["claim", "claimed_at", "retry", "version", "blank", "run"])
def test_atomic_recovery_rejects_wrong_attempt_or_invalid_record(tmp_path, mode, change):
    queue, _, run_id, _ = _accepted_before_queue_binding(tmp_path, mode)
    before = queue.get_task("campaign.A")
    changes = {
        "claim": {"dispatch_claim_id": "other.claim"},
        "claimed_at": {"dispatch_claimed_at": before.dispatch_claimed_at + timedelta(seconds=1)},
        "retry": {"retry_count": 1},
        "version": {"dispatch_claim_contract_version": "other"},
        "blank": {"dispatch_claim_id": " "},
        "run": {"run_id": "other.run"},
    }
    with pytest.raises(ValueError):
        queue.bind_recovered_dispatch(
            expected=before.model_copy(update=changes[change]), run_id=run_id
        )
    assert queue.get_task("campaign.A") == before


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("denial", ["missing", "expired", "action", "target", "profile", "budget"])
def test_recovery_requires_current_queue_dispatch_authority(tmp_path, mode, denial):
    queue, runner, _, current = _accepted_before_queue_binding(tmp_path, mode)
    before = queue.get_task("campaign.A")
    changes = {
        "expired": {"expires_at": datetime(2020, 1, 1, tzinfo=UTC)},
        "action": {"allowed_actions": ["queue.enqueue"]},
        "target": {"target_environment": "other"},
        "profile": {"runner_profile_refs": ["other"]},
        "budget": {"resource_limits": {"max_cpus": 0, "max_walltime_minutes": 5}},
    }
    current["ticket"] = None if denial == "missing" else _ticket(**changes[denial])
    dispatcher = _dispatcher(tmp_path, runner, lambda ref: current["ticket"])
    report = _reconcile(queue, dispatcher)[0]
    assert report.disposition == "needs_attention"
    assert queue.get_task("campaign.A") == before
    assert len(runner._runs) == 1
    current["ticket"] = _ticket(allowed_actions=["queue.dispatch"])
    # The accepted result can be read without a renewed runner.dispatch grant.
    assert _reconcile(queue, dispatcher)[0].after_state == QueueTaskState.DISPATCHED


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("phase", ["lookup", "authority"])
def test_spec_drift_during_lookup_or_authorization_cannot_bind(tmp_path, mode, phase):
    queue, runner, run_id, _ = _accepted_before_queue_binding(tmp_path, mode)
    before = queue.get_task("campaign.A")
    changed = _changed_spec(before, "task_payload")
    dispatcher = _dispatcher(tmp_path, runner, lambda ref: _ticket())
    if phase == "lookup":
        original = dispatcher.recover_dispatch

        def recover(request):
            result = original(request)
            _replace_record(queue, mode, changed)
            return result

        dispatcher.recover_dispatch = recover
        report = _reconcile(queue, dispatcher)[0]
        assert report.disposition == "needs_attention"
        assert queue.get_task("campaign.A") == changed
    elif mode == "memory":
        original = queue._authorization.authorize

        def authorize(spec, *, action):
            original(spec, action=action)
            _replace_record(queue, mode, changed)

        queue._authorization.authorize = authorize
        with pytest.raises(ValueError, match="snapshot_changed"):
            queue.bind_recovered_dispatch(expected=before, run_id=run_id)
        assert queue.get_task("campaign.A") == changed
    else:
        # A second writer cannot enter SQLite's write transaction. Simulate a
        # reentrant callback changing its active connection before the recheck.
        original = queue._load_task
        calls = []

        def load(connection, task_id):
            calls.append(task_id)
            if len(calls) == 2:
                queue._store_record(connection, changed)
            return original(connection, task_id)

        queue._load_task = load
        with pytest.raises(ValueError, match="snapshot_changed"):
            queue.bind_recovered_dispatch(expected=before, run_id=run_id)
        # The failed transaction rolls back even the synthetic callback write.
        assert queue.get_task("campaign.A") == before
    assert len(runner._runs) == 1


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("after", [False, True])
def test_binding_write_interruption_preserves_actual_prefix(tmp_path, mode, after):
    queue, runner, run_id, _ = _accepted_before_queue_binding(tmp_path, mode)
    before = queue.get_task("campaign.A")
    original = queue.bind_recovered_dispatch

    def interrupted(**kwargs):
        if after:
            original(**kwargs)
        raise OSError("Synthetic lost queue write acknowledgment")

    queue.bind_recovered_dispatch = interrupted
    dispatcher = _dispatcher(tmp_path, runner, lambda ref: _ticket())
    report = _reconcile(queue, dispatcher)[0]
    if after:
        assert report.after_state == QueueTaskState.DISPATCHED
        assert queue.get_task("campaign.A").run_id == run_id
    else:
        assert report.disposition == "needs_attention"
        assert queue.get_task("campaign.A") == before
    queue.bind_recovered_dispatch = original
    runner.advance_to_completed(run_id)
    assert _reconcile(queue, dispatcher)[0].disposition == "reconciled_completed"
    assert len(runner._runs) == 1


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_two_reconcilers_only_bind_the_original_claim_once(tmp_path, mode):
    queue, runner, run_id, _ = _accepted_before_queue_binding(tmp_path, mode)
    barrier = Barrier(2)
    dispatchers = [_dispatcher(tmp_path, runner, lambda ref: _ticket()) for _ in range(2)]
    queues = [queue, queue if mode == "memory" else _queue(tmp_path, mode, lambda ref: _ticket())]
    for dispatcher in dispatchers:
        original = dispatcher.recover_dispatch

        def recover(request, lookup=original):
            result = lookup(request)
            barrier.wait(timeout=10)
            return result

        dispatcher.recover_dispatch = recover
    with ThreadPoolExecutor(max_workers=2) as pool:
        reports = list(pool.map(lambda i: _reconcile(queues[i], dispatchers[i])[0], range(2)))
    assert all(r.after_state == QueueTaskState.DISPATCHED for r in reports)
    assert queue.get_task("campaign.A").run_id == run_id
    assert queue.get_task("campaign.A").dispatch_claim_id is None
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING
    assert len(runner._runs) == 1


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_fresh_poll_failure_reports_bound_state_and_can_resume_later(tmp_path, mode):
    queue, runner, run_id, _ = _accepted_before_queue_binding(tmp_path, mode)
    dispatcher = _dispatcher(tmp_path, runner, lambda ref: _ticket())
    original = runner.get_status

    def unavailable(run_id):
        raise OSError("Synthetic unavailable status")

    runner.get_status = unavailable
    report = _reconcile(queue, dispatcher)[0]
    assert report.before_state == QueueTaskState.READY
    assert report.after_state == QueueTaskState.DISPATCHED
    assert report.blockers == ("runner_status_unavailable",)
    assert queue.get_task("campaign.A").run_id == run_id
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING
    runner.get_status = original
    runner.advance_to_completed(run_id)
    assert _reconcile(queue, dispatcher)[0].disposition == "reconciled_completed"


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("collection", ["empty", "incomplete"])
def test_recovered_run_still_requires_complete_collected_evidence(tmp_path, mode, collection):
    queue, runner, run_id, _ = _accepted_before_queue_binding(tmp_path, mode)
    runner.advance_to_completed(run_id)
    if collection == "empty":
        runner.collect_artifacts = lambda run_id: ()
    nodes = (
        _nodes()[0].model_copy(update={"evidence_output_refs": ("expected.output",)}),
        _nodes()[1],
    )
    report = _reconcile(queue, _dispatcher(tmp_path, runner, lambda ref: _ticket()), nodes=nodes)[0]
    assert report.disposition == "reconciled_failed"
    assert report.blockers == ("evidence_collection_incomplete",)
    assert queue.get_task("campaign.B").state != QueueTaskState.READY
    assert len(runner._runs) == 1


@pytest.mark.parametrize(
    "change", ["hash", "schema", "target", "claim", "digest", "legacy", "pending", "version"]
)
def test_corrupt_old_or_unconfirmed_journal_never_releases_claim(tmp_path, change):
    queue, runner, _, _ = _accepted_before_queue_binding(tmp_path, "sqlite")
    before = queue.get_task("campaign.A")
    with sqlite3.connect(tmp_path / "dispatch.sqlite3") as db:
        payload = json.loads(
            db.execute("select payload_json from durable_state_records").fetchone()[0]
        )
        entry = payload["entries"]["campaign.A"]
        if change == "target":
            payload["target_environment"] = "other"
        elif change in {"claim", "digest"}:
            field = "dispatch_claim_id" if change == "claim" else "queue_task_spec_sha256"
            entry["outcome"][field] = "other" if change == "claim" else "0" * 64
        elif change == "legacy":
            for part in [entry["request"], entry["outcome"]]:
                part.pop("dispatch_claim_id")
                part.pop("queue_task_spec_sha256")
        elif change == "pending":
            entry["outcome"] = None
        elif change == "version":
            entry["request"]["contract_version"] = "other"
        db.execute(
            "update durable_state_records set payload_json=?,payload_sha256=?,schema_ref=?",
            (
                json.dumps(payload),
                "0" * 64 if change == "hash" else durable_state_payload_sha256(payload),
                "other"
                if change == "schema"
                else "chem_compute_core.local_runner_dispatch_state.v1",
            ),
        )
    dispatcher = _dispatcher(tmp_path, runner, lambda ref: _ticket())
    report = _reconcile(queue, dispatcher)[0]
    assert report.disposition == "needs_attention"
    assert queue.get_task("campaign.A") == before
    assert len(runner._runs) == 1


@pytest.mark.parametrize("missing", ["dispatcher", "queue"])
def test_older_backend_without_optional_port_leaves_claim_unresolved(tmp_path, missing):
    queue, runner, _, _ = _accepted_before_queue_binding(tmp_path, "memory")
    before = queue.get_task("campaign.A")
    dispatcher = _dispatcher(tmp_path, runner, lambda ref: _ticket())

    class OlderBackend:
        def __init__(self, base, excluded):
            self.base, self.excluded = base, excluded

        def __getattr__(self, name):
            if name == self.excluded:
                raise AttributeError(name)
            return getattr(self.base, name)

    if missing == "dispatcher":
        dispatcher = OlderBackend(dispatcher, "recover_dispatch")
    else:
        queue = OlderBackend(queue, "bind_recovered_dispatch")
    assert _reconcile(queue, dispatcher)[0].blockers == ("dispatch_claim_unresolved",)
    assert queue.get_task("campaign.A") == before
    assert len(runner._runs) == 1


@pytest.mark.parametrize("field", ["dispatch_claim_id", "queue_task_spec_sha256"])
@pytest.mark.parametrize("legacy", [False, True])
def test_untrusted_recovered_receipt_must_match_both_claim_identities(tmp_path, field, legacy):
    queue, runner, _, _ = _accepted_before_queue_binding(tmp_path, "memory")
    before = queue.get_task("campaign.A")
    dispatcher = _dispatcher(tmp_path, runner, lambda ref: _ticket())
    original = dispatcher.recover_dispatch

    def mismatched(request):
        wrong = None if legacy else ("other" if field == "dispatch_claim_id" else "0" * 64)
        return original(request).model_copy(update={field: wrong})

    dispatcher.recover_dispatch = mismatched
    assert _reconcile(queue, dispatcher)[0].disposition == "needs_attention"
    assert queue.get_task("campaign.A") == before
    assert len(runner._runs) == 1


@pytest.mark.parametrize("field", ["dispatch_claim_id", "queue_task_spec_sha256"])
@pytest.mark.parametrize("missing", [False, True])
def test_read_only_lookup_requires_exact_attempt_and_spec(tmp_path, field, missing):
    _accepted_before_queue_binding(tmp_path, "sqlite")
    request = _saved_request(tmp_path)
    value = None if missing else ("other" if field == "dispatch_claim_id" else "0" * 64)
    dispatcher = _dispatcher(tmp_path, None, lambda ref: pytest.fail("No new dispatch authority"))
    with pytest.raises(ValueError):
        dispatcher.recover_dispatch(request.model_copy(update={field: value}))


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
@pytest.mark.parametrize("evidence", [(), (" ",), ("fixture.output",)])
def test_competing_terminal_readback_still_checks_saved_evidence(tmp_path, mode, evidence):
    queue, runner, _, _ = _accepted_before_queue_binding(tmp_path, mode)
    original = queue.bind_recovered_dispatch

    def completed_elsewhere(**kwargs):
        bound = original(**kwargs)
        _replace_record(
            queue,
            mode,
            bound.model_copy(
                update={
                    "state": QueueTaskState.COMPLETED,
                    "completed_at": datetime.now(UTC),
                    "produced_evidence_refs": evidence,
                }
            ),
        )
        raise OSError("Synthetic competing completion before write acknowledgment")

    queue.bind_recovered_dispatch = completed_elsewhere
    report = _reconcile(queue, _dispatcher(tmp_path, runner, lambda ref: _ticket()))[0]
    assert report.after_state == QueueTaskState.COMPLETED
    if evidence == ("fixture.output",):
        assert report.disposition == "reconciled_completed"
    else:
        assert report.disposition == "needs_attention"
        assert report.blockers == ("evidence_collection_incomplete",)
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING


def test_fresh_source_process_recovers_queue_and_all_runner_layers_without_resubmission(tmp_path):
    _source_process_recovers_claim(tmp_path)


def _source_process_recovers_claim(tmp_path, *, dispatch_store=None):
    from .test_runner_adapter_restart import (
        RecordingRemoteExecutor,
        RemoteCommandResult,
        _remote_adapter,
        _remote_authorization,
        _remote_payload,
    )

    auth = _remote_authorization()
    ticket = _ticket(
        authorization_ticket_id=auth.authorization_ticket_ref,
        runner_profile_refs=["yzw-cluster.slurm"],
    )
    queue = _queue(tmp_path, "sqlite", lambda ref: ticket)
    for task_id, node, dependencies in [("task-001", "A", ()), ("campaign.B", "B", ("task-001",))]:
        queue.enqueue_task(
            QueueTaskSpec(
                task_id=task_id,
                campaign_id="campaign",
                graph_id="graph",
                node_id=node,
                engine_family="vasp",
                runner_profile_ref="yzw-cluster.slurm",
                task_payload=_remote_payload(tmp_path, auth) if node == "A" else {},
                authorization_ref=DomainRef(
                    ref_type="authorization", ref_id=auth.authorization_ticket_ref
                ),
                decision_package_ref=DomainRef(
                    ref_type="research_decision", ref_id="decision.test"
                ),
                depends_on_task_ids=dependencies,
                resource_hints={"max_cpus": 1, "max_walltime_minutes": 5},
            )
        )
    executor = RecordingRemoteExecutor(
        [
            RemoteCommandResult(0, "Submitted batch job 123\n"),
            RemoteCommandResult(0, "RUNNING\n"),
        ]
    )
    dispatcher = _dispatcher(
        tmp_path,
        _remote_adapter(tmp_path, executor, auth),
        lambda ref: ticket,
        store=dispatch_store,
    )

    def interrupted(**kwargs):
        raise OSError("Synthetic crash before queue binding")

    queue.mark_dispatched = interrupted
    try:
        response = CampaignQueueOrchestrator(
            queue_consumer=queue, runner_dispatcher=dispatcher
        ).dispatch_ready_tasks(campaign_id="campaign")
    except OSError:
        assert dispatch_store is None
    else:
        assert dispatch_store is not None, response
        assert len(response) == 1 and response[0].failure_kind == "submission_uncertain"
    accepted = SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3").read(
        DurableStateKey(scope="campaign.runner_adapter", entity_id="test.adapter")
    )
    run_id = accepted.payload["entries"]["task-001"]["result"]["run_handle"]["run_id"]
    if dispatch_store is not None:
        assert _saved_dispatch(tmp_path).payload["entries"]["task-001"]["outcome"] is None
    assert sum(call[2][0] == "sbatch" for call in executor.calls) == 1
    (tmp_path / "current-auth.json").write_text(auth.model_dump_json())
    (tmp_path / "queue-ticket.json").write_text(
        ticket.model_copy(update={"allowed_actions": ["queue.dispatch"]}).model_dump_json()
    )
    (tmp_path / "dispatch-ticket.json").write_text(ticket.model_dump_json())
    child = tmp_path / "restart-claim.py"
    child.write_text("""import json,sys,subprocess
from pathlib import Path
from chem_compute_core import InMemoryRunnerDispatcher,SqliteQueueConsumer,QueueTaskState
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.contracts import ComputeAuthorization
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile,RemoteCommandResult
from chem_compute_campaign import CampaignQueueOrchestrator,CampaignDagNodeSpec
from chem_compute_campaign.ssh_slurm_runner_adapter import create_ssh_slurm_engine_runner
def forbidden(*a,**kw): raise AssertionError("No dispatch, submit or real subprocess")
subprocess.run=forbidden
root=Path(sys.argv[1]);run_id=sys.argv[2]
auth=ComputeAuthorization.model_validate_json((root/"current-auth.json").read_text())
auth.authorization_id=auth.authorization_ticket_ref="ticket.current"
ticket=AuthorizationTicketModel.model_validate_json((root/"queue-ticket.json").read_text())
dispatch_ticket=AuthorizationTicketModel.model_validate_json((root/"dispatch-ticket.json").read_text())
store=SqliteDurableStateStore(database_path=root/"bottom.sqlite3")
saved=store.read(DurableStateKey(scope="ops.ssh_slurm_runs.test.bottom",entity_id=run_id))
class Fake:
 transport_profile=SshSlurmTransportProfile.model_validate(saved.payload["transport_profile"])
 calls=[]
 responses=[RemoteCommandResult(0,"COMPLETED"),RemoteCommandResult(0,"COMPLETED"),RemoteCommandResult(0,json.dumps({"schema_version":"chem.compute.remote-artifact-manifest.v1","artifacts":[{"filename":"slurm-123.out","sha256":"a"*64,"byte_size":12}]}))]
 def run(self,**kw):
  assert kw["target"]==self.transport_profile.ssh_target
  assert kw["workdir"]==saved.payload["request"]["remote_execution_binding"]["remote_workdir"]
  assert kw["command"][0]!="sbatch"
  self.calls.append(kw["command"])
  return self.responses.pop(0)
executor=Fake()
bottom=SshSlurmRunner(transport_profile=executor.transport_profile,executor=executor,state_store=store,state_namespace="test.bottom")
adapter=create_ssh_slurm_engine_runner(ssh_slurm_runner=bottom,engine_family="vasp",supported_profiles=(executor.transport_profile.profile_id,),state_store=SqliteDurableStateStore(database_path=root/"adapter.sqlite3"),state_namespace="test.adapter",lifecycle_authorization_resolver=lambda handle,action:auth)
adapter.submit_task=forbidden;bottom.submit=forbidden
resolver=(lambda ref:dispatch_ticket) if sys.argv[3]=="repair" else forbidden
dispatcher=InMemoryRunnerDispatcher(skip_authorization=False,authorization_ticket_resolver=resolver,state_store=SqliteDurableStateStore(database_path=root/"dispatch.sqlite3"),state_namespace="test.claim.recovery")
dispatcher.register_runner("vasp",adapter);dispatcher.dispatch_task=forbidden
queue=SqliteQueueConsumer(database_path=root/"queue.sqlite3",skip_authorization=False,authorization_ticket_resolver=lambda ref:ticket)
nodes=tuple(CampaignDagNodeSpec(node_id=name,engine_family="vasp",owner_package="chem_compute_vasp",node_type="compute_task",task_ref_id="task."+name,task_ref_type="local_test_task",depends_on=() if name=="A" else ("A",)) for name in ("A","B"))
orchestrator=CampaignQueueOrchestrator(queue_consumer=queue,runner_dispatcher=dispatcher)
report,=orchestrator.reconcile_active_tasks(campaign_id="campaign",graph_id="graph",nodes=nodes)
assert report.before_state==QueueTaskState.READY and report.after_state==QueueTaskState.COMPLETED
assert queue.get_task("task-001").dispatch_claim_id is None
assert queue.get_task("task-001").run_id==run_id
assert queue.get_task("campaign.B").state==QueueTaskState.READY
assert not executor.responses and len(executor.calls)==3
assert orchestrator.reconcile_active_tasks(campaign_id="campaign",graph_id="graph",nodes=nodes)==()
print(json.dumps({"disposition":report.disposition,"refs":report.evidence_refs,"child":queue.get_task("campaign.B").state.value}))
""")
    result = subprocess.run(
        [sys.executable, str(child), str(tmp_path), run_id, "repair" if dispatch_store else "read"],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "disposition": "reconciled_completed",
        "refs": [f"artifact.{run_id}.slurm-123.out"],
        "child": "ready",
    }
