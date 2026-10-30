"""Complete original submission recovery with synthetic transport and local state."""

from __future__ import annotations

from copy import deepcopy
from datetime import timedelta

import pytest
from chem_compute_core.contracts import MaterializedInputFile, RunnerQueueState
from chem_compute_core.durable_state import DurableStateRecord
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult

from .test_ssh_slurm_restart import _durable, _operate
from .test_ssh_slurm_runner import RecordingRemoteExecutor, _authorization, _request


def _record(original, payload):
    return DurableStateRecord.issue(
        key=original.key,
        schema_ref=original.schema_ref,
        revision=original.revision,
        payload=payload,
        recorded_at=original.recorded_at,
    )


class SubmissionStore:
    """Inject validly hashed views without changing the SQLite authority."""

    def __init__(self, tmp_path):
        self.base = SqliteDurableStateStore(database_path=tmp_path / "state.sqlite3")
        self.view = lambda record: record
        self.writes = []

    def read(self, key):
        return self.view(self.base.read(key))

    def compare_and_set(self, request):
        receipt = self.base.compare_and_set(request)
        self.writes.append(receipt.record.model_copy(deep=True))
        return receipt


def _setup(tmp_path, *, pending=False):
    store = SubmissionStore(tmp_path)
    auth = _authorization()
    request = _request(tmp_path, auth)
    request.input_bundle.artifact_refs = ["artifact.original-input"]
    request.input_bundle.file_manifest = [
        MaterializedInputFile(
            relative_path="submit.sh",
            role="input",
            description="original script",
            write_mode="exclusive",
            would_write=False,
        )
    ]
    responses = [
        RemoteCommandResult(124, timed_out=True)
        if pending
        else RemoteCommandResult(0, "Submitted batch job 123\n")
    ]
    executor = RecordingRemoteExecutor(responses)
    runner = _durable(tmp_path, executor, store=store)
    result = runner.submit(request)
    return store, auth, request, result, executor, runner


def _changed(record, change):
    payload = deepcopy(record.payload)
    request = payload["request"]
    if change == "input_source":
        request["input_bundle"]["artifact_refs"] = ["artifact.different-input"]
    elif change == "local_workdir":
        request["input_bundle"]["workdir"] += "/different"
    elif change == "collect_policy":
        request["execution_package"]["collect_policy"] = "different collection policy"
    elif change == "request_time":
        # Replay may supply a new time; the persisted original must not change.
        request["requested_at"] = "2026-01-01T00:00:00Z"
    elif change == "manifest_type":
        request["input_bundle"]["file_manifest"][0]["would_write"] = 0
    elif change == "result_position":
        payload["result"]["queue_status"]["queue_position"] = 1
    elif change == "accepted_time":
        payload["result"]["queue_status"]["observed_at"] = "2026-01-01T00:00:00Z"
    else:
        raise AssertionError(change)
    return _record(record, payload)


@pytest.mark.parametrize("observer", ["submitter", "restarted"])
@pytest.mark.parametrize(
    "change",
    [
        "input_source",
        "local_workdir",
        "collect_policy",
        "request_time",
        "manifest_type",
        "result_position",
        "accepted_time",
    ],
)
def test_observed_context_cannot_change_under_the_same_handle(tmp_path, observer, change):
    store, auth, request, result, executor, runner = _setup(tmp_path)
    if observer == "restarted":
        executor = RecordingRemoteExecutor([])
        runner = _durable(tmp_path, executor, store=store)
        assert runner.submit(request) == result
    store.view = lambda record: _changed(record, change)
    executor.responses = [RemoteCommandResult(0, "RUNNING\n")]
    before = len(executor.calls)
    with pytest.raises(ValueError, match="observed submission"):
        _operate(runner, result.run_handle, auth, "poll")
    assert len(executor.calls) == before
    store.view = lambda record: record
    assert _operate(runner, result.run_handle, auth, "poll").state == RunnerQueueState.RUNNING
    assert len(executor.calls) == before + 1


@pytest.mark.parametrize("operation", ["poll", "logs", "cancel", "collect"])
def test_context_conflict_stops_each_lifecycle_before_transport(tmp_path, operation):
    store, auth, _, result, executor, runner = _setup(tmp_path)
    store.view = lambda record: _changed(record, "input_source")
    before = len(executor.calls)
    with pytest.raises(ValueError, match="observed submission"):
        _operate(runner, result.run_handle, auth, operation)
    assert len(executor.calls) == before


@pytest.mark.parametrize("pending", [False, True])
def test_observed_record_disappearance_never_resubmits(tmp_path, pending):
    store, _, request, _, executor, runner = _setup(tmp_path, pending=pending)
    store.view = lambda record: None
    executor.responses = [RemoteCommandResult(0, "Submitted batch job 456\n")]
    before = len(executor.calls)
    with pytest.raises(ValueError, match="observed submission"):
        runner.submit(request)
    assert len(executor.calls) == before


def test_pending_can_be_accepted_but_observed_acceptance_cannot_roll_back(tmp_path):
    store, _, request, result, _, _ = _setup(tmp_path)
    pending, accepted = store.writes
    store.view = lambda record: pending
    executor = RecordingRemoteExecutor([])
    runner = _durable(tmp_path, executor, store=store)
    with pytest.raises(RuntimeError, match="unresolved"):
        runner.submit(request)
    store.view = lambda record: accepted
    assert runner.submit(request) == result
    store.view = lambda record: pending
    with pytest.raises(ValueError, match="observed submission"):
        runner.submit(request)
    assert not executor.calls


@pytest.mark.parametrize("stage", ["pending", "accepted"])
def test_observed_pending_intent_cannot_be_replaced_on_acceptance(tmp_path, stage):
    store, _, request, result, _, _ = _setup(tmp_path)
    pending, accepted = store.writes
    store.view = lambda record: pending
    executor = RecordingRemoteExecutor([])
    runner = _durable(tmp_path, executor, store=store)
    with pytest.raises(RuntimeError, match="unresolved"):
        runner.submit(request)
    store.view = lambda record: _changed(
        pending if stage == "pending" else accepted, "input_source"
    )
    with pytest.raises(ValueError, match="observed submission"):
        runner.submit(request)
    store.view = lambda record: accepted
    assert runner.submit(request) == result
    assert not executor.calls


@pytest.mark.parametrize("phase", ["intent", "accepted"])
@pytest.mark.parametrize("fault", ["receipt", "readback", "mutated_write_input"])
def test_write_confirmation_binds_original_json_before_port_callback(tmp_path, phase, fault):
    store = SubmissionStore(tmp_path)
    original_write = store.compare_and_set

    def write(request):
        if request.expected_revision != (0 if phase == "intent" else 1):
            return original_write(request)
        if fault == "mutated_write_input":
            request.payload["request"]["input_bundle"]["file_manifest"][0]["would_write"] = 0
        receipt = original_write(request)
        if fault == "receipt":
            return receipt.model_copy(update={"record": _changed(receipt.record, "manifest_type")})
        if fault == "readback":
            store.view = lambda record: _changed(record, "manifest_type")
        return receipt

    store.compare_and_set = write
    executor = RecordingRemoteExecutor([RemoteCommandResult(0, "Submitted batch job 123\n")])
    runner = _durable(tmp_path, executor, store=store)
    request = _request(tmp_path, _authorization())
    request.input_bundle.file_manifest = [
        MaterializedInputFile(
            relative_path="submit.sh",
            role="input",
            description="original script",
            write_mode="exclusive",
            would_write=False,
        )
    ]
    original = request.model_dump_json()
    with pytest.raises((ValueError, RuntimeError), match=r"write|observed submission"):
        runner.submit(request)
    assert request.model_dump_json() == original
    assert len(executor.calls) == (0 if phase == "intent" else 1)


def test_key_order_and_new_replay_time_preserve_original_and_terminal_cache(tmp_path):
    store, auth, request, result, executor, runner = _setup(tmp_path)

    def reorder(value):
        if isinstance(value, dict):
            return {key: reorder(item) for key, item in reversed(list(value.items()))}
        if isinstance(value, list):
            return [reorder(item) for item in value]
        return value

    store.view = lambda record: _record(record, reorder(record.payload))
    executor.responses = [RemoteCommandResult(0, "COMPLETED\n")]
    assert _operate(runner, result.run_handle, auth, "poll").state == RunnerQueueState.COMPLETED
    replay = request.model_copy(
        update={"requested_at": request.requested_at + timedelta(seconds=1)}
    )
    assert runner.submit(replay) == result
    assert runner._runs[result.run_handle.run_id].state == RunnerQueueState.COMPLETED
    assert len(executor.calls) == 2
