"""Terminal collection history survives a runner restart without remote reads."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from chem_compute_core.contracts import RunnerPollRequest, RunnerQueueState
from chem_compute_core.durable_state import DurableStateRecord
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult

from .test_ssh_slurm_restart import _durable, _submitted
from .test_ssh_slurm_runner import RecordingRemoteExecutor, _collection_request


def _collected(tmp_path):
    auth, _, submitted, executor, runner = _submitted(tmp_path)
    executor.responses = [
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
    ]
    runner.poll(RunnerPollRequest(run_handle=submitted.run_handle, authorization=auth))
    request = _collection_request(submitted.run_handle, auth)
    result = runner.collect_artifacts(request)
    return request, result, executor, runner


def test_completed_collection_can_be_read_after_restart_without_transport(tmp_path):
    request, result, original, _ = _collected(tmp_path)
    executor = RecordingRemoteExecutor([])
    restarted = _durable(tmp_path, executor)
    recovered = restarted.read_artifact_collection(request)
    assert recovered == result
    assert recovered.artifact_bundle.artifacts[0].sha256 == "a" * 64
    assert recovered.artifact_bundle.artifacts[0].byte_size == 12
    assert len(original.calls) == 3
    assert not executor.calls


def test_returned_collection_history_is_detached(tmp_path):
    request, result, executor, runner = _collected(tmp_path)
    recovered = runner.read_artifact_collection(request)
    recovered.artifact_bundle.artifacts[0].sha256 = "b" * 64
    assert runner.read_artifact_collection(request) == result
    assert len(executor.calls) == 3


def test_repeat_checks_current_authority_and_reuses_first_collection(tmp_path):
    request, result, executor, runner = _collected(tmp_path)
    assert runner.collect_artifacts(request) == result
    assert len(executor.calls) == 3
    current = request.model_copy(deep=True)
    current.authorization.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    denied = runner.collect_artifacts(current)
    assert denied.failure is not None
    assert denied.queue_status.state == RunnerQueueState.BLOCKED
    assert len(executor.calls) == 3
    # Historical read access is not a new collect action and grants no authority.
    assert runner.read_artifact_collection(current) == result


@pytest.mark.parametrize("state", ["RUNNING", "FAILED", "CANCELLED"])
def test_noncompleted_collection_never_becomes_completed_history(tmp_path, state):
    auth, _, submitted, executor, runner = _submitted(tmp_path)
    executor.responses = [RemoteCommandResult(0, state + "\n")]
    runner.poll(RunnerPollRequest(run_handle=submitted.run_handle, authorization=auth))
    executor.responses = [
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
        )
    ]
    request = _collection_request(submitted.run_handle, auth)
    result = runner.collect_artifacts(request)
    assert result.queue_status.state != RunnerQueueState.COMPLETED
    assert runner.read_artifact_collection(request) is None


@pytest.mark.parametrize("fault", ["before", "after", "receipt", "readback", "missing"])
def test_collection_persistence_failure_never_returns_success(tmp_path, fault):
    auth, _, submitted, executor, runner = _submitted(tmp_path)
    base = runner._state_store

    class FaultStore:
        broken = False

        def read(self, key):
            raw = base.read(key)
            if self.broken and "collections" in key.scope:
                if fault == "missing":
                    return None
                data = deepcopy(raw.payload)
                data["result"]["artifact_bundle"]["artifacts"][0]["byte_size"] = 12.0
                return DurableStateRecord.issue(
                    key=raw.key,
                    schema_ref=raw.schema_ref,
                    revision=raw.revision,
                    payload=data,
                    recorded_at=raw.recorded_at,
                )
            return raw

        def compare_and_set(self, request):
            if "collections" not in request.key.scope:
                return base.compare_and_set(request)
            if fault == "before":
                raise RuntimeError("synthetic before collection write")
            receipt = base.compare_and_set(request)
            if fault == "after":
                raise RuntimeError("synthetic lost collection confirmation")
            self.broken = fault in {"readback", "missing"}
            if fault == "receipt":
                data = deepcopy(receipt.record.payload)
                data["result"]["artifact_bundle"]["artifacts"][0]["byte_size"] = 12.0
                record = DurableStateRecord.issue(
                    key=receipt.record.key,
                    schema_ref=receipt.record.schema_ref,
                    revision=1,
                    payload=data,
                    recorded_at=receipt.record.recorded_at,
                )
                return receipt.model_copy(update={"record": record})
            return receipt

    runner._state_store = FaultStore()
    executor.responses = [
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
    ]
    runner.poll(RunnerPollRequest(run_handle=submitted.run_handle, authorization=auth))
    request = _collection_request(submitted.run_handle, auth)
    with pytest.raises((RuntimeError, ValueError)):
        runner.collect_artifacts(request)
    assert len(executor.calls) == 3  # The earlier read is not rolled back.
    restarted = _durable(tmp_path, RecordingRemoteExecutor([]))
    recovered = restarted.read_artifact_collection(request)
    assert (recovered is None) == (fault == "before")


@pytest.mark.parametrize("fault", ["missing", "bytes", "time"])
def test_observed_collection_cannot_disappear_or_change(tmp_path, fault):
    request, result, executor, runner = _collected(tmp_path)
    base_read = runner._state_store.read
    key = runner._collection_key(request)

    def read(asked):
        record = base_read(asked)
        if asked != key:
            return record
        if fault == "missing":
            return None
        payload = deepcopy(record.payload)
        if fault == "bytes":
            payload["result"]["artifact_bundle"]["artifacts"][0]["sha256"] = "b" * 64
        else:
            payload["result"]["queue_status"]["observed_at"] = "2026-01-01T00:00:00Z"
        return DurableStateRecord.issue(
            key=key,
            schema_ref=record.schema_ref,
            revision=1,
            payload=payload,
            recorded_at=record.recorded_at,
        )

    runner._state_store.read = read
    with pytest.raises(ValueError, match="collection receipt"):
        runner.read_artifact_collection(request)
    assert len(executor.calls) == 3
    runner._state_store.read = base_read
    assert runner.read_artifact_collection(request) == result


@pytest.mark.parametrize("fault", ["submission", "request", "uri", "role", "authorization"])
def test_restarted_history_revalidates_original_bindings(tmp_path, fault):
    request, _, _, _ = _collected(tmp_path)
    executor = RecordingRemoteExecutor([])
    runner = _durable(tmp_path, executor)
    read_original = runner._state_store.read

    def read(key):
        record = read_original(key)
        if "collections" not in key.scope:
            return record
        payload = deepcopy(record.payload)
        if fault == "submission":
            payload["submission_payload_sha256"] = "0" * 64
        elif fault == "request":
            payload["request"]["collection_package"]["missing_file_policy"] = "other"
        elif fault == "authorization":
            payload["request"]["authorization"]["purpose"] = "other"
        else:
            payload["result"]["artifact_bundle"]["artifacts"][0][fault] = "other"
        return DurableStateRecord.issue(
            key=key,
            schema_ref=record.schema_ref,
            revision=1,
            payload=payload,
            recorded_at=record.recorded_at,
        )

    runner._state_store.read = read
    with pytest.raises((ValueError, KeyError)):
        runner.read_artifact_collection(request)
    assert not executor.calls


def test_fresh_source_process_reads_collection_without_any_transport(tmp_path):
    request, result, _, _ = _collected(tmp_path)
    (tmp_path / "collection-request.json").write_text(request.model_dump_json())
    script = tmp_path / "read-collection.py"
    script.write_text("""import sys,subprocess
from pathlib import Path
from chem_compute_core.contracts import RunnerArtifactCollectionRequest
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_core.durable_state import DurableStateKey
def forbidden(*a,**kw): raise AssertionError("no transport or process allowed")
subprocess.run=forbidden
root=Path(sys.argv[1])
request=RunnerArtifactCollectionRequest.model_validate_json((root/"collection-request.json").read_text())
store=SqliteDurableStateStore(database_path=root/"state.sqlite3")
saved=store.read(DurableStateKey(scope="ops.ssh_slurm_runs.test.restart",entity_id=request.run_handle.run_id))
class Executor:
    transport_profile=SshSlurmTransportProfile.model_validate(saved.payload["transport_profile"])
    run=forbidden
runner=SshSlurmRunner(transport_profile=Executor.transport_profile,executor=Executor(),state_store=store,state_namespace="test.restart")
print(runner.read_artifact_collection(request).model_dump_json())
""")
    child = subprocess.run(
        [sys.executable, str(script), str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert child.returncode == 0, child.stderr
    assert json.loads(child.stdout) == result.model_dump(mode="json")


@pytest.mark.parametrize("different_bytes", [False, True])
def test_competing_collection_receipts_preserve_one_first_manifest(tmp_path, different_bytes):
    auth, _, submitted, _, original = _submitted(tmp_path)
    barrier = Barrier(2)

    class RacingStore:
        def read(self, key):
            return original._state_store.read(key)

        def compare_and_set(self, request):
            if "collections" in request.key.scope:
                barrier.wait(timeout=10)
            return original._state_store.compare_and_set(request)

    runners = []
    for index in range(2):
        executor = RecordingRemoteExecutor(
            [
                RemoteCommandResult(0, "COMPLETED\n"),
                RemoteCommandResult(
                    0,
                    json.dumps(
                        {
                            "schema_version": "chem.compute.remote-artifact-manifest.v1",
                            "artifacts": [
                                {
                                    "filename": "slurm-123.out",
                                    "sha256": ("b" * 64 if index and different_bytes else "a" * 64),
                                    "byte_size": 12,
                                }
                            ],
                        }
                    ),
                ),
            ]
        )
        runners.append(_durable(tmp_path, executor, store=RacingStore()))

    request = _collection_request(submitted.run_handle, auth)

    def collect(runner):
        runner.poll(RunnerPollRequest(run_handle=submitted.run_handle, authorization=auth))
        try:
            return runner.collect_artifacts(request)
        except ValueError as error:
            assert "manifest changed" in str(error)
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(collect, runners))
    stored = _durable(tmp_path, RecordingRemoteExecutor([])).read_artifact_collection(request)
    assert sum(result is not None for result in results) == (1 if different_bytes else 2)
    assert all(result == stored for result in results if result is not None)
    assert all(
        [call[2][0] for call in runner.executor.calls] == ["squeue", "python3"]
        for runner in runners
    )
