"""Current-source recovery with local SQLite and a strictly synthetic transport."""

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
from chem_compute_core.contracts import (
    CanonicalExecutionContext,
    DomainRef,
    RunnerCancelRequest,
    RunnerLogStreamKind,
    RunnerLogStreamRequest,
    RunnerPollRequest,
    RunnerQueueState,
)
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateWriteReceipt,
    DurableStateWriteStatus,
    durable_state_payload_sha256,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import (
    SSH_SLURM_RUN_STATE_VERSION,
    RemoteCommandResult,
    SshSlurmRunner,
)

from .test_ssh_slurm_runner import (
    RecordingRemoteExecutor,
    _authorization,
    _collection_request,
    _request,
    _transport_profile,
)


def _durable(tmp_path, executor, *, store=None, namespace="test.restart"):
    return SshSlurmRunner(
        transport_profile=executor.transport_profile,
        executor=executor,
        state_store=store or SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3"),
        state_namespace=namespace,
    )


def _submitted(tmp_path):
    auth = _authorization()
    request = _request(tmp_path, auth)
    executor = RecordingRemoteExecutor([RemoteCommandResult(0, "Submitted batch job 123\n")])
    runner = _durable(tmp_path, executor)
    result = runner.submit(request)
    return auth, request, result, executor, runner


def _key(run_id):
    return DurableStateKey(scope="ops.ssh_slurm_runs.test.restart", entity_id=run_id)


def _read(tmp_path, run_id):
    return SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3").read(_key(run_id))


def test_new_runner_continues_old_run(tmp_path):
    authorization, request, submitted, initial, _ = _submitted(tmp_path)
    restarted = RecordingRemoteExecutor([RemoteCommandResult(0, "RUNNING\n")])
    second = _durable(tmp_path, restarted)
    status = second.poll(
        RunnerPollRequest(run_handle=submitted.run_handle, authorization=authorization)
    )
    assert status.state == RunnerQueueState.RUNNING
    assert restarted.calls[0][2][0] == "squeue"
    assert initial.calls[0][:2] == restarted.calls[0][:2]
    assert (
        second.get_authorization_receipt(submitted.authorization_receipt_ref).action == "run.submit"
    )
    saved = _read(tmp_path, submitted.run_handle.run_id)
    assert saved.schema_ref == SSH_SLURM_RUN_STATE_VERSION
    assert saved.revision == 2
    assert saved.payload["request"] == request.model_dump(mode="json")
    assert saved.payload["result"] == submitted.model_dump(mode="json")


@pytest.mark.parametrize("operation", ["poll", "logs", "cancel", "collect"])
def test_each_lifecycle_restores_and_uses_current_authorization(tmp_path, operation):
    auth, _, result, _, _ = _submitted(tmp_path)
    # A newly issued, explicitly passed ticket is permitted by the original
    # operation gate. Historical submit authority is not substituted for it.
    current = auth.model_copy(deep=True)
    current.authorization_id = "ticket.current"
    current.authorization_ticket_ref = "ticket.current"
    responses = {
        "poll": [RemoteCommandResult(0, "RUNNING\n")],
        "logs": [RemoteCommandResult(0, "synthetic log\n")],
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
    executor = RecordingRemoteExecutor(responses[operation])
    restarted = _durable(tmp_path, executor)
    observed = _operate(restarted, result.run_handle, current, operation)
    refs = restarted.authorization_receipt_refs()
    receipts = [restarted.get_authorization_receipt(ref) for ref in refs]
    assert any(r.authorization_ticket_ref == "ticket.current" for r in receipts)
    assert all(call[2][0] != "sbatch" for call in executor.calls)
    if operation == "collect":
        assert observed.queue_status.state == RunnerQueueState.COMPLETED
        assert observed.artifact_bundle.artifacts[0].producing_run_id == result.run_handle.run_id
        assert observed.artifact_bundle.artifacts[0].sha256 == "a" * 64


def _operate(runner, handle, auth, operation, *, requested_at=None):
    if operation == "poll":
        return runner.poll(
            RunnerPollRequest(
                run_handle=handle,
                authorization=auth,
                requested_at=requested_at or datetime.now(UTC),
            )
        )
    if operation == "logs":
        return runner.stream_logs(
            RunnerLogStreamRequest(
                run_handle=handle, authorization=auth, stream=RunnerLogStreamKind.COMBINED
            )
        )
    if operation == "cancel":
        return runner.cancel(
            RunnerCancelRequest(
                request_id="cancel.current",
                run_handle=handle,
                authorization=auth,
                reason="synthetic test",
                requested_at=requested_at or datetime.now(UTC),
            )
        )
    status = runner.poll(RunnerPollRequest(run_handle=handle, authorization=auth))
    if status.failure is not None:
        return status
    return runner.collect_artifacts(_collection_request(handle, auth))


@pytest.mark.parametrize("operation", ["poll", "logs", "cancel", "collect"])
@pytest.mark.parametrize("denial", ["expired", "action", "profile", "target", "command"])
def test_restored_run_never_bypasses_current_operation_gate(tmp_path, operation, denial):
    auth, _, result, _, _ = _submitted(tmp_path)
    current = auth.model_copy(deep=True)
    if denial == "expired":
        current.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    elif denial == "action":
        current.allowed_actions = []
    elif denial == "profile":
        current.allowed_runner_profiles = ["other"]
    elif denial == "target":
        current.target_environment = "cluster:other"
    else:
        current.allowed_commands = ["sbatch *"]
    executor = RecordingRemoteExecutor([])
    restarted = _durable(tmp_path, executor)
    # Old timestamps cannot make expired current authority valid again.
    if operation == "logs":
        with pytest.raises(ValueError, match="log access blocked"):
            _operate(restarted, result.run_handle, current, operation)
        assert not executor.calls
        return
    observed = (
        restarted.collect_artifacts(_collection_request(result.run_handle, current))
        if operation == "collect"
        else _operate(
            restarted,
            result.run_handle,
            current,
            operation,
            requested_at=datetime.now(UTC) - timedelta(days=1),
        )
    )
    assert executor.calls == []
    if operation != "logs":
        assert observed.failure is not None


def test_completed_replay_never_submits_again_or_regresses_cached_state(tmp_path):
    auth, request, result, _, first = _submitted(tmp_path)
    executor = RecordingRemoteExecutor([RemoteCommandResult(0, "COMPLETED\n")])
    restarted = _durable(tmp_path, executor)
    assert _operate(restarted, result.run_handle, auth, "poll").state == RunnerQueueState.COMPLETED
    changed_time = request.model_copy(update={"requested_at": datetime.now(UTC)})
    assert restarted.submit(changed_time) == result
    assert restarted._runs[result.run_handle.run_id].state == RunnerQueueState.COMPLETED
    assert len(executor.calls) == 1
    assert first._runs[result.run_handle.run_id].state == RunnerQueueState.SUBMITTED


@pytest.mark.parametrize(
    "field", ["external_id", "task_id", "runner_profile_id", "remote_execution_binding"]
)
def test_foreign_handle_cannot_rehydrate_context(tmp_path, field):
    auth, _, result, _, _ = _submitted(tmp_path)
    handle = result.run_handle.model_copy(
        update={field: None if field == "remote_execution_binding" else "other"}
    )
    executor = RecordingRemoteExecutor([])
    with pytest.raises(ValueError):
        _operate(_durable(tmp_path, executor), handle, auth, "poll")
    assert not executor.calls


@pytest.mark.parametrize("change", ["target", "root", "timeout", "source", "namespace"])
def test_current_transport_and_namespace_must_match(tmp_path, change):
    auth, _, result, _, _ = _submitted(tmp_path)
    updates = {
        "target": {"ssh_target": "other"},
        "root": {"remote_root": "/other"},
        "timeout": {"command_timeout_seconds": 119},
        "source": {"source_profile_ref": "other.source"},
        "namespace": {},
    }
    executor = RecordingRemoteExecutor([], transport_profile=_transport_profile(**updates[change]))
    restarted = _durable(
        tmp_path, executor, namespace="other" if change == "namespace" else "test.restart"
    )
    with pytest.raises(ValueError):
        _operate(restarted, result.run_handle, auth, "poll")
    assert not executor.calls


@pytest.mark.parametrize("change", ["command", "authorization", "input", "execution", "binding"])
def test_same_run_with_changed_submission_is_rejected_without_transport(tmp_path, change):
    _, request, _, _, _ = _submitted(tmp_path)
    request = request.model_copy(deep=True)
    if change == "command":
        request.input_bundle.command_preview.append("other.sh")
    elif change == "authorization":
        request.authorization.purpose = "different purpose"
    elif change == "input":
        request.input_bundle.artifact_refs.append("other.input")
    elif change == "execution":
        request.execution_package.failure_policy = "other policy"
    else:
        request.remote_execution_binding = request.remote_execution_binding.model_copy(
            update={"remote_workdir": "/home/gengzi/yzw/other"}
        )
    executor = RecordingRemoteExecutor([])
    restarted = _durable(tmp_path, executor)
    with pytest.raises(ValueError):
        restarted.submit(request)
    assert not executor.calls


class FaultingStore:
    def __init__(self, base, *, fail_at, after=False):
        self.base = base
        self.fail_at = fail_at
        self.after = after
        self.writes = 0

    def read(self, key):
        return self.base.read(key)

    def compare_and_set(self, request):
        self.writes += 1
        fail = self.writes == self.fail_at
        if fail and not self.after:
            raise OSError("synthetic state write interruption")
        receipt = self.base.compare_and_set(request)
        if fail:
            raise OSError("synthetic state write interruption after commit")
        return receipt


@pytest.mark.parametrize("fail_at,after", [(1, False), (1, True), (2, False), (2, True)])
def test_write_interruption_never_causes_automatic_resubmit(tmp_path, fail_at, after):
    store = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")
    auth = _authorization()
    request = _request(tmp_path, auth)
    initial = RecordingRemoteExecutor([RemoteCommandResult(0, "Submitted batch job 123\n")])
    runner = _durable(tmp_path, initial, store=FaultingStore(store, fail_at=fail_at, after=after))
    with pytest.raises(OSError):
        runner.submit(request)
    assert len(initial.calls) == (1 if fail_at == 2 else 0)
    restarted_executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "Submitted batch job 123\n")]
    )
    restarted = _durable(tmp_path, restarted_executor)
    if fail_at == 1 and not after:
        assert restarted.submit(request).run_handle.external_id == "123"
        assert len(restarted_executor.calls) == 1
    elif fail_at == 2 and after:
        assert restarted.submit(request).run_handle.external_id == "123"
        assert not restarted_executor.calls
    else:
        with pytest.raises(RuntimeError, match="unresolved"):
            restarted.submit(request)
        assert not restarted_executor.calls


@pytest.mark.parametrize("outcome", ["timeout", "rejected", "invalid", "exception"])
def test_uncertain_transport_outcome_retains_intent(tmp_path, outcome):
    response = {
        "timeout": RemoteCommandResult(124, timed_out=True),
        "rejected": RemoteCommandResult(1, stderr="synthetic failure"),
        "invalid": RemoteCommandResult(0, "unknown scheduler reply"),
        "exception": RemoteCommandResult(0),
    }[outcome]
    executor = RecordingRemoteExecutor([response])
    runner = _durable(tmp_path, executor)
    request = _request(tmp_path, _authorization())
    if outcome == "exception":

        def interrupt(**kwargs):
            raise OSError("synthetic executor interruption")

        executor.run = interrupt
        with pytest.raises(OSError):
            runner.submit(request)
    else:
        assert runner.submit(request).failure is not None
    restarted_executor = RecordingRemoteExecutor([])
    with pytest.raises(RuntimeError, match="unresolved"):
        _durable(tmp_path, restarted_executor).submit(request)
    assert not restarted_executor.calls


def test_concurrent_instances_have_one_submit_owner(tmp_path):
    auth = _authorization()
    request = _request(tmp_path, auth)
    barrier = Barrier(2)
    stores = [SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3") for _ in range(2)]
    executors = [
        RecordingRemoteExecutor([RemoteCommandResult(0, "Submitted batch job 123\n")])
        for _ in range(2)
    ]

    class RacingStore:
        def __init__(self, base):
            self.base = base

        def read(self, key):
            return self.base.read(key)

        def compare_and_set(self, request):
            if request.expected_revision == 0:
                barrier.wait(timeout=10)
            return self.base.compare_and_set(request)

    runners = [
        _durable(tmp_path, executor, store=RacingStore(store))
        for executor, store in zip(executors, stores, strict=True)
    ]

    def submit(runner):
        try:
            return runner.submit(request)
        except RuntimeError:
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, runners))
    assert sum(len(executor.calls) for executor in executors) == 1
    assert sum(result is not None for result in results) == 1


@pytest.mark.parametrize(
    "change",
    [
        "hash",
        "schema",
        "key",
        "transport",
        "request",
        "receipt",
        "result",
        "job",
        "revision",
        "extra",
    ],
)
def test_corrupt_or_rebound_store_refuses_cached_and_restarted_operations(tmp_path, change):
    auth, _, result, executor, runner = _submitted(tmp_path)
    record = _read(tmp_path, result.run_handle.run_id)
    payload = record.payload
    if change == "transport":
        payload["transport_profile"]["ssh_target"] = "other"
    elif change == "request":
        payload["request"]["input_bundle"]["task_id"] = "other"
    elif change == "receipt":
        payload["authorization_receipt"]["action"] = "run.cancel"
    elif change == "result":
        payload["result"]["request_id"] = "other"
    elif change == "job":
        payload["result"]["run_handle"]["external_id"] = "bad; job"
    elif change == "extra":
        payload["unrecognized"] = True
    with sqlite3.connect(tmp_path / "state.sqlite3") as db:
        db.execute(
            "update durable_state_records set payload_json=?, payload_sha256=?, schema_ref=?, revision=?",
            (
                json.dumps(payload),
                "0" * 64 if change == "hash" else durable_state_payload_sha256(payload),
                "other" if change == "schema" else record.schema_ref,
                3 if change == "revision" else record.revision,
            ),
        )
    if change == "key":
        # A port returning a valid record for a foreign key must be rejected.
        original = runner._state_store.read
        runner._state_store.read = lambda key: original(key).model_copy(
            update={"key": DurableStateKey(scope="other", entity_id=key.entity_id)}
        )
    before = len(executor.calls)
    with pytest.raises(ValueError):
        _operate(runner, result.run_handle, auth, "poll")
    assert len(executor.calls) == before
    if change != "key":
        restarted_executor = RecordingRemoteExecutor([])
        with pytest.raises(ValueError):
            _operate(_durable(tmp_path, restarted_executor), result.run_handle, auth, "poll")
        assert not restarted_executor.calls


@pytest.mark.parametrize(
    "options",
    [
        {"state_namespace": "test"},
        {"state_store": object()},
        {"state_namespace": " "},
        {"state_namespace": "bad\nnamespace"},
    ],
)
def test_partial_or_invalid_persistence_config_rejected(options):
    executor = RecordingRemoteExecutor([])
    with pytest.raises(ValueError):
        SshSlurmRunner(transport_profile=executor.transport_profile, executor=executor, **options)


@pytest.mark.parametrize("phase", ["intent", "accepted"])
@pytest.mark.parametrize("fault", ["conflict", "foreign", "readback", "none"])
def test_bad_storage_receipt_or_readback_never_reports_success(tmp_path, phase, fault):
    base = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")

    class BadStore:
        def __init__(self):
            self.broken_read = False

        def read(self, key):
            if self.broken_read:
                return None
            return base.read(key)

        def compare_and_set(self, request):
            receipt = base.compare_and_set(request)
            selected = request.expected_revision == (0 if phase == "intent" else 1)
            if not selected:
                return receipt
            if fault == "none":
                return None
            if fault == "conflict":
                return DurableStateWriteReceipt(
                    status=DurableStateWriteStatus.CONFLICT,
                    current_revision=receipt.current_revision,
                    record=receipt.record,
                    blockers=("synthetic_conflict",),
                )
            if fault == "foreign":
                foreign = DurableStateRecord.issue(
                    key=DurableStateKey(scope="foreign", entity_id=request.key.entity_id),
                    schema_ref=request.schema_ref,
                    revision=receipt.current_revision,
                    payload=request.payload,
                    recorded_at=request.recorded_at,
                )
                return receipt.model_copy(update={"record": foreign})
            self.broken_read = True
            return receipt

    executor = RecordingRemoteExecutor([RemoteCommandResult(0, "Submitted batch job 123\n")])
    request = _request(tmp_path, _authorization())
    runner = _durable(tmp_path, executor, store=BadStore())
    with pytest.raises((ValueError, RuntimeError, AttributeError)):
        runner.submit(request)
    assert len(executor.calls) == (1 if phase == "accepted" else 0)
    retry_executor = RecordingRemoteExecutor([])
    restarted = _durable(tmp_path, retry_executor)
    if phase == "accepted":
        assert restarted.submit(request).run_handle.external_id == "123"
    else:
        with pytest.raises(RuntimeError, match="unresolved"):
            restarted.submit(request)
    assert not retry_executor.calls


def test_archived_submit_authority_may_expire_but_current_observe_must_be_valid(tmp_path):
    auth, _, result, _, _ = _submitted(tmp_path)
    # Simulate a later current host clock. The historic gate is evaluated at
    # its original receipt time; only the new action uses the current clock.
    import chem_compute_ops.ssh_slurm_runner as module

    current_time = auth.expires_at + timedelta(hours=1)

    class LaterClock:
        @staticmethod
        def now(zone=None):
            return current_time

    current = auth.model_copy(deep=True)
    current.expires_at = current_time + timedelta(hours=1)
    executor = RecordingRemoteExecutor([RemoteCommandResult(0, "RUNNING\n")])
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, "datetime", LaterClock)
        runner = _durable(tmp_path, executor)
        assert (
            _operate(runner, result.run_handle, current, "poll").state == RunnerQueueState.RUNNING
        )
        assert _operate(runner, result.run_handle, auth, "poll").failure is not None
    assert len(executor.calls) == 1


def test_controlled_execution_chain_survives_restart_without_becoming_authority(tmp_path):
    auth = _authorization()
    request = _request(tmp_path, auth)
    request.canonical_execution_context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="decision.synthetic", ref_type="research_decision_package"
        ),
        task_graph_ref=request.execution_package.task_graph_ref,
        task_ref=DomainRef(ref_id=request.input_bundle.task_id, ref_type="task"),
        submission_request_ref=DomainRef(
            ref_id=request.request_id, ref_type="runner_submit_request"
        ),
    )
    first_executor = RecordingRemoteExecutor([RemoteCommandResult(0, "Submitted batch job 123\n")])
    submitted = _durable(tmp_path, first_executor).submit(request)
    executor = RecordingRemoteExecutor([RemoteCommandResult(0, "RUNNING\n")])
    runner = _durable(tmp_path, executor)
    assert runner.submit(request) == submitted
    assert _operate(runner, submitted.run_handle, auth, "poll").state == RunnerQueueState.RUNNING
    saved = _read(tmp_path, submitted.run_handle.run_id)
    assert saved.payload["result"][
        "canonical_execution_chain"
    ] == submitted.canonical_execution_chain.model_dump(mode="json")
    foreign = submitted.run_handle.model_copy(update={"canonical_execution_chain": None})
    with pytest.raises(ValueError, match="handle mismatch"):
        _operate(runner, foreign, auth, "poll")
    assert len(executor.calls) == 1


def test_missing_accepted_store_record_blocks_even_cached_handle(tmp_path):
    auth, _, result, executor, runner = _submitted(tmp_path)
    with sqlite3.connect(tmp_path / "state.sqlite3") as db:
        db.execute("delete from durable_state_records")
    with pytest.raises(ValueError, match="accepted submission not found"):
        _operate(runner, result.run_handle, auth, "cancel")
    assert len(executor.calls) == 1


def test_expired_submit_replay_writes_and_submits_nothing(tmp_path):
    _, request, _, _, _ = _submitted(tmp_path)
    executor = RecordingRemoteExecutor([])
    request.authorization.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    old_time = datetime.now(UTC) - timedelta(days=1)
    request.requested_at = old_time
    result = _durable(tmp_path, executor).submit(request)
    assert result.failure is not None
    assert not executor.calls


def test_invalid_port_and_namespace_rejected_before_transport(tmp_path):
    executor = RecordingRemoteExecutor([])
    with pytest.raises(ValueError, match="DurableStateStorePort"):
        _durable(tmp_path, executor, store=object())
    base = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")
    with pytest.raises(ValueError, match="normalized"):
        _durable(tmp_path, executor, store=base, namespace="bad\nnamespace")
    assert not executor.calls


def test_fresh_source_subprocess_restores_without_submit_or_ssh(tmp_path):
    _, request, result, _, _ = _submitted(tmp_path)
    (tmp_path / "request.json").write_text(request.model_dump_json())
    (tmp_path / "handle.json").write_text(result.run_handle.model_dump_json())
    child = tmp_path / "restart.py"
    child.write_text("""import json,sys,subprocess
from pathlib import Path
from chem_compute_core.contracts import RunnerSubmitRequest,RunHandle,RunnerPollRequest
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile,RemoteCommandResult
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
def forbidden(*a,**kw): raise AssertionError("No real process/SSH or scheduler submit")
subprocess.run=forbidden
root=Path(sys.argv[1])
request=RunnerSubmitRequest.model_validate_json((root/"request.json").read_text())
handle=RunHandle.model_validate_json((root/"handle.json").read_text())
store=SqliteDurableStateStore(database_path=root/"state.sqlite3")
from chem_compute_core.durable_state import DurableStateKey
saved=store.read(DurableStateKey(scope="ops.ssh_slurm_runs.test.restart",entity_id=handle.run_id))
class Fake:
 transport_profile=SshSlurmTransportProfile.model_validate(saved.payload["transport_profile"])
 def run(self,**kw):
  assert kw["command"][0]=="squeue"
  assert kw["command"][3]=="123"
  return RemoteCommandResult(0,"RUNNING\\n")
fake=Fake()
runner=SshSlurmRunner(transport_profile=fake.transport_profile,executor=fake,state_store=store,state_namespace="test.restart")
runner.submit=forbidden
status=runner.poll(RunnerPollRequest(run_handle=handle,authorization=request.authorization))
print(json.dumps({"state":status.state.value,"run_id":status.run_id}))
""")
    run = subprocess.run(
        [sys.executable, str(child), str(tmp_path)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(run.stdout) == {"state": "running", "run_id": result.run_handle.run_id}
    # Recovery and observation do not rewrite the immutable submission archive.
    assert _read(tmp_path, result.run_handle.run_id).revision == 2
