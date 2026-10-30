"""Synthetic, local recovery of complete campaign runner context."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from chem_compute_campaign.ssh_slurm_runner_adapter import (
    SshSlurmEngineRunnerAdapter,
    create_ssh_slurm_engine_runner,
)
from chem_compute_core.contracts import (
    RunHandle,
    RunnerFailure,
    RunnerFailureKind,
    RunnerQueueState,
    RunnerQueueStatus,
)
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateWriteStatus,
    durable_state_payload_sha256,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmRunner
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import (
    RecordingRemoteExecutor,
    _collection_request,
    _request,
)
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import (
    _authorization as _remote_authorization,
)

from .test_runner_submission_binding import _submit
from .test_ssh_slurm_runner_adapter import RecordingRunner, _authorization, _payload


def _durable(tmp_path, runner, auth, *, store=None, resolver=None, factory=False, **updates):
    options = dict(
        ssh_slurm_runner=runner,
        engine_family="vasp",
        supported_profiles=("cluster.vasp",),
        state_store=store or SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3"),
        state_namespace="test.adapter",
        lifecycle_authorization_resolver=resolver or (lambda handle, action: auth),
    )
    options.update(updates)
    return (create_ssh_slurm_engine_runner if factory else SshSlurmEngineRunnerAdapter)(**options)


def test_restarted_adapter_observes_existing_run(tmp_path):
    runner = RecordingRunner()
    auth = _authorization()
    initial = _durable(tmp_path, runner, auth)
    run_id = _submit(initial, _payload(tmp_path, auth))
    restarted = _durable(tmp_path, runner, auth)
    assert restarted.get_status(run_id).run_id == run_id


def _remote_payload(tmp_path, auth):
    request = _request(tmp_path, auth)
    handle = RunHandle(run_id="task-001", task_id="task-001", runner_profile_id="yzw-cluster.slurm")
    return {
        "authorization": auth,
        "execution_package": request.execution_package,
        "input_bundle": request.input_bundle,
        "remote_execution_binding": request.remote_execution_binding,
        "collection_package": _collection_request(handle, auth).collection_package,
    }


def _remote_adapter(tmp_path, executor, auth, **options):
    runner = SshSlurmRunner(
        transport_profile=executor.transport_profile,
        executor=executor,
        state_store=SqliteDurableStateStore(database_path=tmp_path / "bottom.sqlite3"),
        state_namespace="test.bottom",
    )
    return _durable(
        tmp_path,
        runner,
        auth,
        supported_profiles=(executor.transport_profile.profile_id,),
        **options,
    )


def _remote_submit(adapter, payload):
    return adapter.submit_task(
        task_id="task-001",
        runner_profile_ref="yzw-cluster.slurm",
        task_payload=payload,
        authorization_ref=payload["execution_package"].authorization_ticket_ref,
        resource_hints={},
    )


@pytest.mark.parametrize("operation", ["status", "logs", "cancel", "collect"])
def test_both_layers_restart_with_original_plan_and_current_authority(tmp_path, operation):
    auth = _remote_authorization()
    initial_executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "Submitted batch job 123\n")]
    )
    initial = _remote_adapter(tmp_path, initial_executor, auth)
    payload = _remote_payload(tmp_path, auth)
    run_id = _remote_submit(initial, payload)
    current = auth.model_copy(deep=True)
    current.authorization_id = current.authorization_ticket_ref = "ticket.current"
    calls = []

    def resolve(handle, action):
        assert handle.run_id == run_id and handle.external_id == "123"
        calls.append(action)
        return current

    responses = {
        "status": [RemoteCommandResult(0, "RUNNING\n")],
        "logs": [RemoteCommandResult(0, "synthetic logs\n")],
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
    restarted_executor = RecordingRemoteExecutor(responses[operation])
    restarted = _remote_adapter(
        tmp_path, restarted_executor, current, resolver=resolve, factory=True
    )
    if operation == "status":
        assert restarted.get_status(run_id).state == RunnerQueueState.RUNNING
    elif operation == "logs":
        assert restarted.stream_logs(run_id)[0].content == "synthetic logs\n"
    elif operation == "cancel":
        assert restarted.cancel(run_id).state == RunnerQueueState.CANCELLED
    else:
        assert restarted.collect_artifacts(run_id) == (f"artifact.{run_id}.slurm-123.out",)
        assert calls == ["run.observe", "run.collect"]
        assert restarted._active_runs[run_id].collection_package == payload["collection_package"]
    assert all(call[2][0] != "sbatch" for call in restarted_executor.calls)
    assert all(call[:2] == initial_executor.calls[0][:2] for call in restarted_executor.calls)
    receipts = [
        restarted._runner.get_authorization_receipt(ref)
        for ref in restarted._runner.authorization_receipt_refs()
    ]
    assert any(r.authorization_ticket_ref == "ticket.current" for r in receipts)


@pytest.mark.parametrize("operation", ["status", "logs", "cancel", "collect"])
@pytest.mark.parametrize(
    "denial", ["expired", "action", "profile", "target", "missing", "malformed"]
)
def test_current_resolver_denial_never_reaches_runner(tmp_path, operation, denial):
    auth = _authorization()
    runner = RecordingRunner()
    run_id = _submit(_durable(tmp_path, runner, auth), _payload(tmp_path, auth))
    current = auth.model_copy(deep=True)
    if denial == "expired":
        current.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    elif denial == "action":
        current.allowed_actions.clear()
    elif denial == "profile":
        current.allowed_runner_profiles.clear()
    elif denial == "target":
        current.target_environment = "other"
    elif denial == "missing":
        current = None
    else:
        current = auth.model_copy(update={"max_nodes": "bad"})
    restarted = _durable(tmp_path, runner, auth, resolver=lambda handle, action: current)
    with pytest.raises(ValueError):
        {
            "status": restarted.get_status,
            "logs": restarted.stream_logs,
            "cancel": restarted.cancel,
            "collect": restarted.collect_artifacts,
        }[operation](run_id)
    assert (
        not runner.poll_requests
        and not runner.cancel_requests
        and not runner.log_requests
        and not runner.collection_requests
    )


def test_exact_replay_preserves_observation_and_never_resubmits(tmp_path):
    auth = _authorization()
    runner = RecordingRunner()
    payload = _payload(tmp_path, auth)
    initial = _durable(tmp_path, runner, auth, max_concurrent=1)
    run_id = _submit(initial, payload)
    restarted = _durable(tmp_path, runner, auth, max_concurrent=1)
    assert restarted.get_capabilities().available_capacity == 0
    assert restarted.get_status(run_id).state == RunnerQueueState.RUNNING
    assert _submit(restarted, payload) == run_id
    assert len(runner.submit_requests) == 1
    assert restarted._active_runs[run_id].last_status.state == RunnerQueueState.RUNNING
    assert restarted.get_status(run_id).state == RunnerQueueState.COMPLETED
    assert restarted.get_capabilities().available_capacity == 1
    assert (
        _durable(tmp_path, runner, auth, max_concurrent=1).get_capabilities().available_capacity
        == 0
    )


@pytest.mark.parametrize("change", ["collection", "request", "authorization"])
def test_changed_replay_cannot_adopt_old_context(tmp_path, change):
    auth = _authorization()
    runner = RecordingRunner()
    payload = _payload(tmp_path, auth)
    _submit(_durable(tmp_path, runner, auth), payload)
    if change == "collection":
        payload["collection_package"].source_locations.append("other")
    elif change == "request":
        payload["input_bundle"].artifact_refs.append("other")
    else:
        payload["authorization"]["purpose"] = "other"
    with pytest.raises(ValueError, match="context conflict"):
        _submit(_durable(tmp_path, runner, auth), payload)
    assert len(runner.submit_requests) == 1


class FaultingStore:
    def __init__(self, base, fail_at, after):
        self.base, self.fail_at, self.after, self.writes = base, fail_at, after, 0

    def read(self, key):
        return self.base.read(key)

    def compare_and_set(self, request):
        self.writes += 1
        fail = self.writes == self.fail_at
        if fail and not self.after:
            raise OSError("synthetic interruption")
        receipt = self.base.compare_and_set(request)
        if fail:
            raise OSError("synthetic interruption after commit")
        return receipt


@pytest.mark.parametrize("fail_at,after", [(1, False), (1, True), (2, False), (2, True)])
def test_interrupted_adapter_write_keeps_actual_prefix(tmp_path, fail_at, after):
    auth = _authorization()
    runner = RecordingRunner()
    payload = _payload(tmp_path, auth)
    base = SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3")
    initial = _durable(tmp_path, runner, auth, store=FaultingStore(base, fail_at, after))
    with pytest.raises(OSError):
        _submit(initial, payload)
    assert len(runner.submit_requests) == (1 if fail_at == 2 else 0)
    restarted = _durable(tmp_path, runner, auth)
    if (fail_at == 1 and not after) or (fail_at == 2 and after):
        _submit(restarted, payload)
        assert len(runner.submit_requests) == 1
    else:
        assert restarted.get_capabilities().current_load == 1
        with pytest.raises(RuntimeError, match="unresolved"):
            _submit(restarted, payload)
        assert len(runner.submit_requests) == (1 if fail_at == 2 else 0)


def test_competing_instances_submit_once_and_reserve_capacity(tmp_path):
    auth = _authorization()
    payload = _payload(tmp_path, auth)
    runner = RecordingRunner()
    barrier = Barrier(2)

    class RacingStore:
        def __init__(self):
            self.base = SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3")

        def read(self, key):
            return self.base.read(key)

        def compare_and_set(self, request):
            if request.expected_revision == 0:
                barrier.wait(timeout=10)
            return self.base.compare_and_set(request)

    adapters = [
        _durable(tmp_path, runner, auth, store=RacingStore(), max_concurrent=1) for _ in range(2)
    ]

    def submit(adapter):
        try:
            return _submit(adapter, payload)
        except RuntimeError:
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, adapters))
    assert len(runner.submit_requests) == 1
    assert any(results)


def _change_store(tmp_path, mutate, *, schema=None, bad_hash=False):
    with sqlite3.connect(tmp_path / "adapter.sqlite3") as db:
        payload = json.loads(
            db.execute("select payload_json from durable_state_records").fetchone()[0]
        )
        mutate(payload)
        db.execute(
            "update durable_state_records set payload_json=?, payload_sha256=?, schema_ref=?",
            (
                json.dumps(payload),
                "0" * 64 if bad_hash else durable_state_payload_sha256(payload),
                schema or "chem_compute_campaign.runner_adapter_state.v1",
            ),
        )


@pytest.mark.parametrize(
    "change",
    [
        "hash",
        "schema",
        "engine",
        "profile",
        "capacity",
        "task",
        "result",
        "request",
        "auth",
        "extra",
    ],
)
def test_corrupt_context_cannot_bypass_cached_or_restarted_lookup(tmp_path, change):
    auth = _authorization()
    runner = RecordingRunner()
    initial = _durable(tmp_path, runner, auth)
    run_id = _submit(initial, _payload(tmp_path, auth))

    def mutate(data):
        entry = data["entries"]["task.adapter.001"]
        if change == "engine":
            data["engine_family"] = "other"
        elif change == "profile":
            data["supported_profiles"] = ["other"]
        elif change == "capacity":
            data["max_concurrent"] = 9
        elif change == "task":
            entry["request"]["input_bundle"]["task_id"] = "other"
        elif change == "result":
            entry["result"]["request_id"] = "other"
        elif change == "request":
            entry["request"]["request_id"] = "other"
        elif change == "auth":
            entry["request"]["authorization"]["authorization_id"] = "other"
        elif change == "extra":
            entry["unexpected"] = True

    _change_store(
        tmp_path, mutate, schema="other" if change == "schema" else None, bad_hash=change == "hash"
    )
    for adapter in [initial, _durable(tmp_path, runner, auth)]:
        with pytest.raises(ValueError):
            adapter.get_status(run_id)
    assert not runner.poll_requests


def test_resolver_cannot_mutate_saved_handle_and_plan(tmp_path):
    auth = _authorization()
    runner = RecordingRunner()
    run_id = _submit(_durable(tmp_path, runner, auth), _payload(tmp_path, auth))

    def resolve(handle, action):
        handle.external_id = "other"
        return auth

    restarted = _durable(tmp_path, runner, auth, resolver=resolve)
    restarted.get_status(run_id)
    assert runner.poll_requests[0].run_handle.external_id == "98765"

    def drift(handle, action):
        _change_store(
            tmp_path,
            lambda data: data["entries"]["task.adapter.001"]["collection_package"][
                "source_locations"
            ].append("other"),
        )
        return auth

    restarted._lifecycle_authorization_resolver = drift
    with pytest.raises(ValueError, match=r"cached context conflict|state prefix mismatch"):
        restarted.stream_logs(run_id)
    assert not runner.log_requests


@pytest.mark.parametrize(
    "missing", ["state_store", "state_namespace", "lifecycle_authorization_resolver"]
)
def test_partial_config_refuses_before_submit(tmp_path, missing):
    options = dict(
        state_store=SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3"),
        state_namespace="test",
        lifecycle_authorization_resolver=lambda h, a: _authorization(),
    )
    options.pop(missing)
    with pytest.raises(ValueError):
        SshSlurmEngineRunnerAdapter(
            ssh_slurm_runner=RecordingRunner(),
            engine_family="vasp",
            supported_profiles=("cluster.vasp",),
            **options,
        )


@pytest.mark.parametrize("capacity", [1, 2])
def test_distinct_concurrent_tasks_preserve_prefix_and_capacity(tmp_path, capacity):
    auth = _authorization()
    runner = RecordingRunner()
    original = runner.submit

    def unique(request):
        result = original(request)
        result.run_handle.run_id = result.queue_status.run_id = (
            "run." + request.input_bundle.task_id
        )
        return result

    runner.submit = unique
    barrier = Barrier(2)

    class RacingStore:
        def __init__(self):
            self.base = SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3")

        def read(self, key):
            return self.base.read(key)

        def compare_and_set(self, request):
            if request.expected_revision == 0:
                barrier.wait(timeout=10)
            return self.base.compare_and_set(request)

    adapters = [
        _durable(tmp_path, runner, auth, store=RacingStore(), max_concurrent=capacity)
        for _ in range(2)
    ]

    def submit(index):
        payload = _payload(tmp_path, auth)
        task_id = f"task.{index}"
        payload["input_bundle"].task_id = task_id
        try:
            return _submit(adapters[index], payload, task_id=task_id)
        except (RuntimeError, ValueError):
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, range(2)))
    assert len(runner.submit_requests) == capacity
    assert sum(result is not None for result in results) == capacity
    restored = _durable(tmp_path, runner, auth, max_concurrent=capacity)
    assert restored.get_capabilities().current_load == capacity
    assert len(restored._active_runs) == capacity


def test_uncertain_terminal_observation_keeps_slot_and_blocks_completion_collection(tmp_path):
    auth = _authorization()
    runner = RecordingRunner()
    run_id = _submit(_durable(tmp_path, runner, auth, max_concurrent=1), _payload(tmp_path, auth))
    runner.poll = lambda request: RunnerQueueStatus(
        run_id=run_id,
        state=RunnerQueueState.FAILED,
        failure=RunnerFailure(
            failure_id="synthetic.timeout",
            kind=RunnerFailureKind.TIMEOUT,
            message="synthetic timeout",
            retryable=True,
        ),
    )
    restored = _durable(tmp_path, runner, auth, max_concurrent=1)
    assert restored.get_status(run_id).failure is not None
    assert restored.get_capabilities().available_capacity == 0
    with pytest.raises(ValueError, match="requires reconciliation"):
        restored.collect_artifacts(run_id)
    assert not runner.collection_requests


def test_fresh_source_process_restores_both_layers_without_submit(tmp_path):
    auth = _remote_authorization()
    executor = RecordingRemoteExecutor([RemoteCommandResult(0, "Submitted batch job 123\n")])
    adapter = _remote_adapter(tmp_path, executor, auth)
    run_id = _remote_submit(adapter, _remote_payload(tmp_path, auth))
    (tmp_path / "current-auth.json").write_text(auth.model_dump_json())
    (tmp_path / "run.json").write_text(json.dumps({"run_id": run_id}))
    child = tmp_path / "restart.py"
    child.write_text("""import json,sys,subprocess
from pathlib import Path
from chem_compute_core.contracts import ComputeAuthorization
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile,RemoteCommandResult
from chem_compute_campaign.ssh_slurm_runner_adapter import create_ssh_slurm_engine_runner
root=Path(sys.argv[1]);run_id=json.loads((root/"run.json").read_text())["run_id"]
auth=ComputeAuthorization.model_validate_json((root/"current-auth.json").read_text())
def forbidden(*a,**kw): raise AssertionError("No real process, SSH, or submit")
subprocess.run=forbidden
store=SqliteDurableStateStore(database_path=root/"bottom.sqlite3")
saved=store.read(DurableStateKey(scope="ops.ssh_slurm_runs.test.bottom",entity_id=run_id))
class Fake:
 transport_profile=SshSlurmTransportProfile.model_validate(saved.payload["transport_profile"])
 polls=0
 def run(self,**kw):
  command=kw["command"]
  assert command[0]!="sbatch"
  assert kw["target"]==self.transport_profile.ssh_target
  assert kw["workdir"]==saved.payload["request"]["remote_execution_binding"]["remote_workdir"]
  if command[0]=="squeue":
   self.polls+=1
   return RemoteCommandResult(0,"RUNNING" if self.polls==1 else "COMPLETED")
  if command[0]=="tail": return RemoteCommandResult(0,"synthetic logs")
  if command[0]=="scancel": return RemoteCommandResult(0)
  assert command[0]=="python3"
  return RemoteCommandResult(0,json.dumps({"schema_version":"chem.compute.remote-artifact-manifest.v1","artifacts":[{"filename":"slurm-123.out","sha256":"a"*64,"byte_size":12}]}))
fake=Fake()
bottom=SshSlurmRunner(transport_profile=fake.transport_profile,executor=fake,state_store=store,state_namespace="test.bottom")
bottom.submit=forbidden
adapter=create_ssh_slurm_engine_runner(ssh_slurm_runner=bottom,engine_family="vasp",supported_profiles=(fake.transport_profile.profile_id,),state_store=SqliteDurableStateStore(database_path=root/"adapter.sqlite3"),state_namespace="test.adapter",lifecycle_authorization_resolver=lambda handle,action:auth)
adapter.submit_task=forbidden
status=adapter.get_status(run_id)
logs=adapter.stream_logs(run_id)
refs=adapter.collect_artifacts(run_id)
cancel=adapter.cancel(run_id)
print(json.dumps({"state":status.state.value,"log":logs[0].content,"refs":refs,"cancel":cancel.state.value}))
""")
    result = subprocess.run(
        [sys.executable, str(child), str(tmp_path)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout) == {
        "state": "running",
        "log": "synthetic logs",
        "refs": [f"artifact.{run_id}.slurm-123.out"],
        "cancel": "cancelled",
    }


def test_returned_observation_cannot_release_capacity_by_mutation(tmp_path):
    auth = _authorization()
    runner = RecordingRunner()
    adapter = _durable(tmp_path, runner, auth, max_concurrent=1)
    run_id = _submit(adapter, _payload(tmp_path, auth))
    status = adapter.get_status(run_id)
    status.state = RunnerQueueState.COMPLETED
    assert adapter.get_capabilities().available_capacity == 0
    assert adapter._active_runs[run_id].last_status.state == RunnerQueueState.RUNNING


def test_runner_mutation_cannot_rebind_cached_cancel_handle(tmp_path):
    auth = _authorization()
    runner = RecordingRunner()
    run_id = _submit(_durable(tmp_path, runner, auth), _payload(tmp_path, auth))
    original = runner.cancel

    def mutate(request):
        request.run_handle.external_id = "other"
        return original(request)

    runner.cancel = mutate
    adapter = _durable(tmp_path, runner, auth)
    with pytest.raises(ValueError, match="runner_cancel_identity_mismatch"):
        adapter.cancel(run_id)
    assert adapter._active_runs[run_id].run_handle.external_id == "98765"
    assert adapter._active_runs[run_id].last_status.state == RunnerQueueState.SUBMITTED


@pytest.mark.parametrize("phase", ["intent", "accepted"])
@pytest.mark.parametrize("fault", ["none", "foreign", "readback", "status"])
def test_malformed_state_acknowledgment_never_reports_submission_success(tmp_path, phase, fault):
    base = SqliteDurableStateStore(database_path=tmp_path / "adapter.sqlite3")

    class BadStore:
        broken_read = False

        def read(self, key):
            return None if self.broken_read else base.read(key)

        def compare_and_set(self, request):
            receipt = base.compare_and_set(request)
            if request.expected_revision != (0 if phase == "intent" else 1):
                return receipt
            if fault == "none":
                return None
            if fault == "foreign":
                foreign = DurableStateRecord.issue(
                    key=DurableStateKey(scope="other", entity_id=request.key.entity_id),
                    schema_ref=request.schema_ref,
                    revision=receipt.current_revision,
                    payload=request.payload,
                    recorded_at=request.recorded_at,
                )
                return receipt.model_copy(update={"record": foreign})
            if fault == "status":
                return receipt.model_copy(
                    update={
                        "status": DurableStateWriteStatus.UPDATED
                        if phase == "intent"
                        else DurableStateWriteStatus.CREATED
                    }
                )
            self.broken_read = True
            return receipt

    auth = _authorization()
    payload = _payload(tmp_path, auth)
    runner = RecordingRunner()
    with pytest.raises((ValueError, RuntimeError, AttributeError)):
        _submit(_durable(tmp_path, runner, auth, store=BadStore()), payload)
    assert len(runner.submit_requests) == (0 if phase == "intent" else 1)
    restarted = _durable(tmp_path, runner, auth)
    if phase == "intent":
        with pytest.raises(RuntimeError, match="unresolved"):
            _submit(restarted, payload)
    else:
        assert _submit(restarted, payload) == "run.cluster.adapter.001"
    assert len(runner.submit_requests) == (0 if phase == "intent" else 1)
