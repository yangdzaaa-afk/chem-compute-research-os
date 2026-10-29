"""Synthetic local dispatch-route recovery; no execution or service backend."""

import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateWriteStatus,
    durable_state_payload_sha256,
)
from chem_compute_core.in_memory_runner_dispatcher import InMemoryRunnerDispatcher
from chem_compute_core.runner_dispatcher import (
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerSubmissionRejectedError,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from test_local_runner_authorization import FakeRunner, _request, _ticket


def _dispatcher(tmp_path, runner=None, *, store=None, resolver=None, **options):
    ticket = _ticket(allowed_actions=["runner.dispatch"])
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        authorization_ticket_resolver=resolver or (lambda ref: ticket),
        state_store=store or SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3"),
        state_namespace="fixture.dispatcher",
        **options,
    )
    if runner is not None:
        dispatcher.register_runner("vasp", runner)
    return dispatcher


def test_restarted_dispatcher_can_observe_existing_run(tmp_path):
    runner = FakeRunner()
    first = _dispatcher(tmp_path, runner).dispatch_task(_request())
    assert isinstance(first, RunnerDispatchReceipt)
    restored = _dispatcher(tmp_path, runner)
    assert restored.get_runner_status(run_id=first.run_id).run_id == first.run_id
    assert len(runner.submissions) == 1


def test_accepted_replay_precedes_capacity_and_never_submits_again(tmp_path):
    runner = FakeRunner()
    request = _request()
    first = _dispatcher(tmp_path, runner).dispatch_task(request)
    runner._max_concurrent = 1
    restored = _dispatcher(tmp_path, runner)
    replay = restored.dispatch_task(
        request.model_copy(update={"requested_at": datetime.now(UTC) + timedelta(seconds=1)})
    )
    assert replay == first
    assert len(runner.submissions) == 1


@pytest.mark.parametrize("change", ["campaign_id", "task_payload", "resource_hints"])
def test_changed_request_cannot_reuse_accepted_route(tmp_path, change):
    runner = FakeRunner()
    request = _request()
    assert isinstance(_dispatcher(tmp_path, runner).dispatch_task(request), RunnerDispatchReceipt)
    altered = {
        "campaign_id": "campaign.other",
        "task_payload": {"fixture": "changed"},
        "resource_hints": {"max_cpus": 2, "max_walltime_minutes": 5},
    }[change]
    result = _dispatcher(tmp_path, runner).dispatch_task(
        request.model_copy(update={change: altered})
    )
    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "submission_uncertain"
    assert not result.retryable
    assert len(runner.submissions) == 1


@pytest.mark.parametrize("operation", ["status", "cancel", "collect"])
def test_recovered_route_delegates_to_original_registered_engine(tmp_path, operation):
    runner = FakeRunner()
    receipt = _dispatcher(tmp_path, runner).dispatch_task(_request())
    restored = _dispatcher(tmp_path, runner)
    if operation == "status":
        assert restored.get_runner_status(run_id=receipt.run_id).state == RunnerQueueState.SUBMITTED
    elif operation == "cancel":
        assert restored.cancel_run(run_id=receipt.run_id).state == RunnerQueueState.CANCELLED
    else:
        runner.advance_to_completed(receipt.run_id)
        assert restored.collect_artifacts(run_id=receipt.run_id)
    assert len(runner.submissions) == 1


@pytest.mark.parametrize("denial", ["missing", "expired", "action", "target", "budget", "profile"])
def test_replay_still_requires_current_dispatch_authority(tmp_path, denial):
    runner = FakeRunner()
    request = _request()
    assert isinstance(_dispatcher(tmp_path, runner).dispatch_task(request), RunnerDispatchReceipt)
    ticket = _ticket(allowed_actions=["runner.dispatch"])
    if denial == "missing":
        ticket = None
    else:
        changes = {
            "expired": {"expires_at": datetime(2020, 1, 1, tzinfo=UTC)},
            "action": {"allowed_actions": ["queue.dispatch"]},
            "target": {"target_environment": "other"},
            "budget": {"resource_limits": {"max_cpus": 0, "max_walltime_minutes": 5}},
            "profile": {"runner_profile_refs": ["other"]},
        }
        ticket = ticket.model_copy(update=changes[denial])
    result = _dispatcher(tmp_path, runner, resolver=lambda ref: ticket).dispatch_task(request)
    assert result.failure_kind == "authorization_denied"
    assert len(runner.submissions) == 1


@pytest.mark.parametrize("same_task", [True, False])
def test_separate_instances_preserve_concurrent_intents_without_duplicate_submit(
    tmp_path, same_task
):
    runner = FakeRunner()
    barrier = Barrier(2)
    original = runner.get_capabilities

    def capabilities():
        result = original()
        barrier.wait(timeout=10)
        return result

    runner.get_capabilities = capabilities
    requests = [_request(), _request(task_id="task.synthetic" if same_task else "task.second")]
    dispatchers = [_dispatcher(tmp_path, runner), _dispatcher(tmp_path, runner)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda pair: pair[0].dispatch_task(pair[1]), zip(dispatchers, requests, strict=True)
            )
        )
    assert any(isinstance(r, RunnerDispatchReceipt) for r in results)
    assert len(runner.submissions) == (1 if same_task else 2)
    if not same_task:
        assert all(isinstance(r, RunnerDispatchReceipt) for r in results)
    runner.get_capabilities = original
    for request in requests:
        replay = _dispatcher(tmp_path, runner).dispatch_task(request)
        assert isinstance(replay, RunnerDispatchReceipt)
    assert len(runner.submissions) == (1 if same_task else 2)


class InterruptedStore:
    def __init__(self, base, phase, after):
        self.base, self.phase, self.after = base, phase, after

    def read(self, key):
        return self.base.read(key)

    def compare_and_set(self, request):
        if request.expected_revision != (0 if self.phase == "intent" else 1):
            return self.base.compare_and_set(request)
        if self.after:
            self.base.compare_and_set(request)
        raise OSError("synthetic interrupted write")


@pytest.mark.parametrize("phase", ["intent", "accepted"])
@pytest.mark.parametrize("after", [False, True])
def test_interrupted_write_preserves_real_prefix_and_never_blindly_resubmits(
    tmp_path, phase, after
):
    base = SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3")
    runner = FakeRunner()
    request = _request()
    result = _dispatcher(
        tmp_path, runner, store=InterruptedStore(base, phase, after)
    ).dispatch_task(request)
    assert result.failure_kind == "submission_uncertain" and not result.retryable
    assert len(runner.submissions) == (0 if phase == "intent" else 1)
    replay = _dispatcher(tmp_path, runner).dispatch_task(request)
    if (phase == "intent" and not after) or (phase == "accepted" and after):
        assert isinstance(replay, RunnerDispatchReceipt)
        assert len(runner.submissions) == 1
    else:
        assert replay.failure_kind == "submission_uncertain"
        assert len(runner.submissions) == (0 if phase == "intent" else 1)


def _change_store(tmp_path, mutate, *, schema=None, bad_hash=False):
    with sqlite3.connect(tmp_path / "routes.sqlite3") as db:
        payload = json.loads(
            db.execute("select payload_json from durable_state_records").fetchone()[0]
        )
        mutate(payload)
        db.execute(
            "update durable_state_records set payload_json=?,payload_sha256=?,schema_ref=?",
            (
                json.dumps(payload),
                "0" * 64 if bad_hash else durable_state_payload_sha256(payload),
                schema or "chem_compute_core.local_runner_dispatch_state.v1",
            ),
        )


@pytest.mark.parametrize(
    "change",
    ["hash", "schema", "task", "profile", "engine", "request", "target", "extra", "missing"],
)
def test_damaged_state_blocks_both_cached_and_restarted_route(tmp_path, change):
    runner = FakeRunner()
    original = _dispatcher(tmp_path, runner)
    receipt = original.dispatch_task(_request())

    def mutate(payload):
        entry = payload["entries"]["task.synthetic"]
        if change == "task":
            entry["outcome"]["task_id"] = "other"
        if change == "profile":
            entry["outcome"]["runner_profile_ref"] = "other"
        if change == "engine":
            entry["outcome"]["engine_family"] = "other"
        if change == "request":
            entry["request"]["contract_version"] = "other"
        if change == "target":
            payload["target_environment"] = "other"
        if change == "extra":
            payload["extra"] = True
        if change == "missing":
            payload["entries"] = {}

    _change_store(
        tmp_path, mutate, schema="other" if change == "schema" else None, bad_hash=change == "hash"
    )
    for dispatcher in [original, _dispatcher(tmp_path, runner)]:
        with pytest.raises(ValueError):
            dispatcher.get_runner_status(run_id=receipt.run_id)
    assert len(runner.submissions) == 1


def test_duplicate_backend_run_id_never_overwrites_earlier_route(tmp_path):
    runner = FakeRunner()
    receipt = _dispatcher(tmp_path, runner).dispatch_task(_request())
    runner.submit_task = lambda **kw: receipt.run_id
    restored = _dispatcher(tmp_path, runner)
    result = restored.dispatch_task(_request(task_id="task.second"))
    assert result.failure_kind == "submission_uncertain"
    assert restored.get_runner_status(run_id=receipt.run_id).run_id == receipt.run_id
    assert _dispatcher(tmp_path, runner).dispatch_task(_request()) == receipt


@pytest.mark.parametrize("fault", ["exception", "empty", "invalid"])
def test_unknown_submit_result_stays_unresolved_across_restart(tmp_path, fault):
    runner = FakeRunner()
    calls = []

    def submit(**kw):
        calls.append(kw)
        if fault == "exception":
            raise TimeoutError("synthetic response lost")
        return "" if fault == "empty" else 7

    runner.submit_task = submit
    for _ in range(2):
        result = _dispatcher(tmp_path, runner).dispatch_task(_request())
        assert result.failure_kind == "submission_uncertain" and not result.retryable
    assert len(calls) == 1


def test_definite_rejection_is_preserved_and_does_not_retry(tmp_path):
    runner = FakeRunner()
    calls = []

    def submit(**kw):
        calls.append(kw)
        raise RunnerSubmissionRejectedError("synthetic local preflight")

    runner.submit_task = submit
    first = _dispatcher(tmp_path, runner).dispatch_task(_request())
    assert first.failure_kind == "submission_rejected"
    assert _dispatcher(tmp_path, runner).dispatch_task(_request()) == first
    assert len(calls) == 1


@pytest.mark.parametrize("phase", ["intent", "accepted"])
@pytest.mark.parametrize("fault", ["none", "foreign", "readback", "status"])
def test_bad_storage_ack_cannot_report_dispatch_success(tmp_path, phase, fault):
    base = SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3")

    class BadStore:
        unreadable = False

        def read(self, key):
            return None if self.unreadable else base.read(key)

        def compare_and_set(self, request):
            receipt = base.compare_and_set(request)
            if request.expected_revision != (0 if phase == "intent" else 1):
                return receipt
            if fault == "none":
                return None
            if fault == "foreign":
                record = DurableStateRecord.issue(
                    key=DurableStateKey(scope="other", entity_id=request.key.entity_id),
                    schema_ref=request.schema_ref,
                    revision=receipt.current_revision,
                    payload=request.payload,
                    recorded_at=request.recorded_at,
                )
                return receipt.model_copy(update={"record": record})
            if fault == "status":
                return receipt.model_copy(
                    update={
                        "status": DurableStateWriteStatus.UPDATED
                        if phase == "intent"
                        else DurableStateWriteStatus.CREATED
                    }
                )
            self.unreadable = True
            return receipt

    runner = FakeRunner()
    result = _dispatcher(tmp_path, runner, store=BadStore()).dispatch_task(_request())
    assert result.failure_kind == "submission_uncertain"
    assert len(runner.submissions) == (0 if phase == "intent" else 1)
    replay = _dispatcher(tmp_path, runner).dispatch_task(_request())
    if phase == "accepted":
        assert isinstance(replay, RunnerDispatchReceipt)
    else:
        assert replay.failure_kind == "submission_uncertain"
    assert len(runner.submissions) == (0 if phase == "intent" else 1)


@pytest.mark.parametrize("phase", ["replay", "lifecycle"])
def test_resolution_io_cannot_return_changed_route_as_success(tmp_path, phase):
    runner = FakeRunner()
    request = _request()
    receipt = _dispatcher(tmp_path, runner).dispatch_task(request)
    calls = []
    ticket = _ticket(allowed_actions=["runner.dispatch"])

    def resolve(ref):
        calls.append(ref)
        if len(calls) == 2:
            _change_store(tmp_path, lambda p: p["entries"].clear())
        return ticket

    restored = _dispatcher(tmp_path, runner, resolver=resolve)
    if phase == "replay":
        result = restored.dispatch_task(request)
        assert result.failure_kind == "submission_uncertain"
    else:
        original = runner.get_capabilities

        def drift():
            _change_store(tmp_path, lambda p: p["entries"].clear())
            return original()

        runner.get_capabilities = drift
        with pytest.raises(ValueError):
            restored.get_runner_status(run_id=receipt.run_id)
    assert len(runner.submissions) == 1


@pytest.mark.parametrize("missing", ["store", "namespace", "strict"])
def test_incomplete_or_skipping_durable_configuration_refuses(tmp_path, missing):
    options = dict(
        state_store=SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3"),
        state_namespace="fixture.dispatcher",
        skip_authorization=False,
    )
    if missing == "strict":
        options["skip_authorization"] = True
    else:
        options.pop("state_store" if missing == "store" else "state_namespace")
    with pytest.raises(ValueError):
        InMemoryRunnerDispatcher(**options)


@pytest.mark.parametrize("registration", ["missing", "profile", "engine"])
def test_current_registration_must_support_saved_route(tmp_path, registration):
    runner = FakeRunner()
    receipt = _dispatcher(tmp_path, runner).dispatch_task(_request())
    restored = _dispatcher(tmp_path, None if registration == "missing" else runner)
    if registration == "profile":
        runner._supported_profiles = ("other",)
    if registration == "engine":
        runner._engine_family = "other"
    with pytest.raises(ValueError):
        restored.get_runner_status(run_id=receipt.run_id)


def _three_layer_submission(tmp_path):
    from packages.chem_compute_campaign.tests.test_runner_adapter_restart import (
        RecordingRemoteExecutor,
        RemoteCommandResult,
        _remote_adapter,
        _remote_authorization,
        _remote_payload,
    )

    auth = _remote_authorization()
    first_executor = RecordingRemoteExecutor(
        [
            RemoteCommandResult(0, "Submitted batch job 123\n"),
            RemoteCommandResult(0, "RUNNING\n"),
        ]
    )
    adapter = _remote_adapter(tmp_path, first_executor, auth)
    ticket = _ticket(
        authorization_ticket_id=auth.authorization_ticket_ref,
        allowed_actions=["runner.dispatch"],
        runner_profile_refs=["yzw-cluster.slurm"],
    )
    request = _request(
        task_id="task-001",
        runner_profile_ref="yzw-cluster.slurm",
        task_payload=_remote_payload(tmp_path, auth),
        authorization_ref=DomainRef(ref_type="authorization", ref_id=auth.authorization_ticket_ref),
    )
    dispatcher = _dispatcher(tmp_path, adapter, resolver=lambda ref: ticket)
    receipt = dispatcher.dispatch_task(request)
    assert isinstance(receipt, RunnerDispatchReceipt), receipt
    return auth, ticket, receipt


@pytest.mark.parametrize("operation", ["status", "cancel", "collect"])
def test_all_three_source_layers_restart_without_resubmission(tmp_path, operation):
    from packages.chem_compute_campaign.tests.test_runner_adapter_restart import (
        RecordingRemoteExecutor,
        RemoteCommandResult,
        _remote_adapter,
    )

    auth, ticket, receipt = _three_layer_submission(tmp_path)
    current = auth.model_copy(deep=True)
    current.authorization_id = current.authorization_ticket_ref = "ticket.current"
    replies = {
        "status": [RemoteCommandResult(0, "RUNNING\n")],
        "cancel": [RemoteCommandResult(0)],
        "collect": [
            RemoteCommandResult(0, "COMPLETED\n"),
            RemoteCommandResult(
                0,
                json.dumps(
                    {
                        "schema_version": "chem.compute.remote-artifact-manifest.v1",
                        "artifacts": [
                            {"filename": "slurm-123.out", "sha256": "a" * 64, "byte_size": 12}
                        ],
                    }
                ),
            ),
        ],
    }
    executor = RecordingRemoteExecutor(replies[operation])
    calls = []

    def current_authority(handle, action):
        calls.append((handle.run_id, action))
        return current

    restored_adapter = _remote_adapter(tmp_path, executor, current, resolver=current_authority)
    expired = ticket.model_copy(update={"expires_at": datetime(2020, 1, 1, tzinfo=UTC)})
    restored = _dispatcher(tmp_path, restored_adapter, resolver=lambda ref: expired)
    if operation == "status":
        assert restored.get_runner_status(run_id=receipt.run_id).state == RunnerQueueState.RUNNING
    elif operation == "cancel":
        assert restored.cancel_run(run_id=receipt.run_id).state == RunnerQueueState.CANCELLED
    else:
        assert restored.collect_artifacts(run_id=receipt.run_id) == (
            f"artifact.{receipt.run_id}.slurm-123.out",
        )
    assert calls and all(run_id == receipt.run_id for run_id, _ in calls)
    assert all(call[2][0] != "sbatch" for call in executor.calls)


def test_fresh_source_process_restores_route_without_dispatch(tmp_path):
    auth, _, receipt = _three_layer_submission(tmp_path)
    (tmp_path / "current-auth.json").write_text(auth.model_dump_json())
    child = tmp_path / "restart.py"
    child.write_text("""import json,sys,subprocess
from pathlib import Path
from chem_compute_core.in_memory_runner_dispatcher import InMemoryRunnerDispatcher
from chem_compute_core.contracts import ComputeAuthorization
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile,RemoteCommandResult
from chem_compute_campaign.ssh_slurm_runner_adapter import create_ssh_slurm_engine_runner
def forbidden(*a,**kw): raise AssertionError("No dispatch or real process")
subprocess.run=forbidden
root=Path(sys.argv[1])
auth=ComputeAuthorization.model_validate_json((root/"current-auth.json").read_text())
auth.authorization_id=auth.authorization_ticket_ref="ticket.current"
store=SqliteDurableStateStore(database_path=root/"bottom.sqlite3")
saved=store.read(DurableStateKey(scope="ops.ssh_slurm_runs.test.bottom",entity_id=sys.argv[2]))
class Fake:
 transport_profile=SshSlurmTransportProfile.model_validate(saved.payload["transport_profile"])
 calls=[]
 responses=[RemoteCommandResult(0,"RUNNING"),RemoteCommandResult(0,"synthetic logs"),RemoteCommandResult(0,"COMPLETED"),RemoteCommandResult(0,json.dumps({"schema_version":"chem.compute.remote-artifact-manifest.v1","artifacts":[{"filename":"slurm-123.out","sha256":"a"*64,"byte_size":12}]})),RemoteCommandResult(0)]
 def run(self,**kw):
  assert kw["target"]==self.transport_profile.ssh_target
  assert kw["workdir"]==saved.payload["request"]["remote_execution_binding"]["remote_workdir"]
  self.calls.append(kw["command"])
  return self.responses.pop(0)
executor=Fake()
bottom=SshSlurmRunner(transport_profile=executor.transport_profile,executor=executor,state_store=store,state_namespace="test.bottom")
adapter=create_ssh_slurm_engine_runner(ssh_slurm_runner=bottom,engine_family="vasp",supported_profiles=(executor.transport_profile.profile_id,),state_store=SqliteDurableStateStore(database_path=root/"adapter.sqlite3"),state_namespace="test.adapter",lifecycle_authorization_resolver=lambda handle,action:auth)
adapter.submit_task=forbidden
adapter._runner.submit=forbidden
d=InMemoryRunnerDispatcher(skip_authorization=False,state_store=SqliteDurableStateStore(database_path=root/"routes.sqlite3"),state_namespace="fixture.dispatcher")
d.register_runner("vasp",adapter)
d.dispatch_task=forbidden
run_id=sys.argv[2]
state=d.get_runner_status(run_id=run_id).state.value
logs=adapter.stream_logs(run_id)
refs=d.collect_artifacts(run_id=run_id)
cancel=d.cancel_run(run_id=run_id).state.value
assert all(command[0]!="sbatch" for command in executor.calls)
print(json.dumps({"state":state,"log":logs[0].content,"cancel":cancel,"refs":refs}))
""")
    result = subprocess.run(
        [sys.executable, str(child), str(tmp_path), receipt.run_id],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "state": "running",
        "log": "synthetic logs",
        "cancel": "cancelled",
        "refs": [f"artifact.{receipt.run_id}.slurm-123.out"],
    }


def test_idempotent_intent_ack_does_not_grant_submit_ownership(tmp_path):
    base = SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3")

    class ReplayedStore:
        def read(self, key):
            return base.read(key)

        def compare_and_set(self, request):
            receipt = base.compare_and_set(request)
            return receipt.model_copy(update={"status": DurableStateWriteStatus.IDEMPOTENT_REPLAY})

    runner = FakeRunner()
    result = _dispatcher(tmp_path, runner, store=ReplayedStore()).dispatch_task(_request())
    assert result.failure_kind == "submission_uncertain"
    assert runner.submissions == []


def test_initial_observation_error_keeps_accepted_route_without_claiming_current_state(tmp_path):
    runner = FakeRunner()
    original = runner.get_status
    runner.get_status = lambda run_id: (_ for _ in ()).throw(TimeoutError("synthetic poll"))
    receipt = _dispatcher(tmp_path, runner).dispatch_task(_request())
    assert isinstance(receipt, RunnerDispatchReceipt)
    assert receipt.runner_metadata["initial_status_verified"] is False
    runner.get_status = original
    restored = _dispatcher(tmp_path, runner)
    assert restored.dispatch_task(_request()) == receipt
    assert restored.get_runner_status(run_id=receipt.run_id).run_id == receipt.run_id
    assert len(runner.submissions) == 1


def test_runner_and_returned_receipt_mutations_cannot_change_saved_request(tmp_path):
    runner = FakeRunner()
    original = runner.submit_task

    def mutate(**kw):
        kw["task_payload"]["fixture"] = "mutated"
        return original(**kw)

    runner.submit_task = mutate
    request = _request()
    receipt = _dispatcher(tmp_path, runner).dispatch_task(request)
    expected = receipt.model_copy(deep=True)
    receipt.runner_metadata["changed"] = True
    restored = _dispatcher(tmp_path, runner)
    assert restored.dispatch_task(request) == expected
    assert request.task_payload == {"fixture": True}
    assert len(runner.submissions) == 1


def test_authority_revoked_during_intent_write_never_reaches_runner(tmp_path):
    ticket = _ticket(allowed_actions=["runner.dispatch"])
    current = {"ticket": ticket}
    base = SqliteDurableStateStore(database_path=tmp_path / "routes.sqlite3")

    class RevokingStore:
        def read(self, key):
            return base.read(key)

        def compare_and_set(self, request):
            receipt = base.compare_and_set(request)
            current["ticket"] = None
            return receipt

    runner = FakeRunner()
    result = _dispatcher(
        tmp_path, runner, store=RevokingStore(), resolver=lambda ref: current["ticket"]
    ).dispatch_task(_request())
    assert result.failure_kind == "authorization_denied"
    assert runner.submissions == []
    assert (
        _dispatcher(tmp_path, runner).dispatch_task(_request()).failure_kind
        == "submission_uncertain"
    )
    assert runner.submissions == []


def test_unserializable_payload_is_rejected_before_record_or_runner(tmp_path):
    runner = FakeRunner()
    dispatcher = _dispatcher(tmp_path, runner)
    result = dispatcher.dispatch_task(_request(task_payload={"not_json": object()}))
    assert result.failure_kind == "invalid_payload"
    assert runner.submissions == []
    assert dispatcher._journal.store.read(dispatcher._journal.key) is None
