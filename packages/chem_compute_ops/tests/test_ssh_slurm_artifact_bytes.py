"""Original completed manifests select bounded binary reads, with fake transport."""

import base64
import glob
import hashlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.contracts import RunnerPollRequest
from chem_compute_core.durable_state import DurableStateRecord, durable_state_payload_sha256
from chem_compute_ops.remote_artifact_bytes import artifact_bytes_command, parse_artifact_bytes
from chem_compute_ops.remote_artifact_manifest import artifact_manifest_command
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmArtifactReadError

from .test_ssh_slurm_restart import _durable, _submitted
from .test_ssh_slurm_runner import RecordingRemoteExecutor, _collection_request


def _ready(tmp_path, content=None, filename="slurm-123.out"):
    if content is None:
        content = bytes(range(256))
    auth, _, submitted, executor, runner = _submitted(tmp_path)
    digest = hashlib.sha256(content).hexdigest()
    executor.responses = [
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(
            0,
            json.dumps(
                {
                    "schema_version": "chem.compute.remote-artifact-manifest.v1",
                    "artifacts": [
                        {"filename": filename, "sha256": digest, "byte_size": len(content)}
                    ],
                }
            ),
        ),
    ]
    runner.poll(RunnerPollRequest(run_handle=submitted.run_handle, authorization=auth))
    request = _collection_request(submitted.run_handle, auth)
    request.collection_package.expected_required_files = [filename]
    request.collection_package.artifact_role_plan = {filename: "log"}
    collected = runner.collect_artifacts(request)
    payload = {
        "schema_version": "chem.compute.remote-artifact-bytes.v1",
        "filename": filename,
        "sha256": digest,
        "byte_size": len(content),
        "content_base64": base64.b64encode(content).decode("ascii"),
    }
    return request, collected, executor, runner, payload


def test_original_manifest_reads_full_binary_bytes_with_current_receipt(tmp_path):
    request, collected, executor, runner, payload = _ready(tmp_path)
    executor.responses = [RemoteCommandResult(0, json.dumps(payload))]
    result = runner.read_artifact_bytes(request, filename=payload["filename"], max_bytes=1024)
    assert result.content == bytes(range(256))
    assert result.artifact == collected.artifact_bundle.artifacts[0]
    assert result.collection_result_sha256 == durable_state_payload_sha256(
        collected.model_dump(mode="json")
    )
    receipt = runner.get_authorization_receipt(result.authorization_receipt_ref)
    assert receipt.action == "run.collect"
    assert receipt.gate_status == "pass"
    assert len(executor.calls) == 4


def test_new_instance_uses_saved_manifest_without_polling_or_recollection(tmp_path):
    request, collected, _, _, payload = _ready(tmp_path)
    executor = RecordingRemoteExecutor([RemoteCommandResult(0, json.dumps(payload))])
    runner = _durable(tmp_path, executor)
    before = (tmp_path / "state.sqlite3").read_bytes()
    result = runner.read_artifact_bytes(request, filename=payload["filename"], max_bytes=1024)
    assert result.content == bytes(range(256))
    assert result.artifact == collected.artifact_bundle.artifacts[0]
    assert len(executor.calls) == 1
    assert executor.calls[0][2][0] == "python3"
    assert (tmp_path / "state.sqlite3").read_bytes() == before


@pytest.mark.parametrize(
    "content",
    [b"", b"\0\xff\xfe\n", b"abc", bytes(range(256)) * 8193],
    ids=["empty", "binary", "text", "multiple-blocks"],
)
@pytest.mark.parametrize("filename", ["OUTCAR", "space '汉字 $`(touch marker)\\file"])
def test_fixed_program_returns_exact_actual_binary_files(tmp_path, content, filename):
    path = tmp_path / filename
    path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    command = artifact_bytes_command(filename, expected_sha256=digest, byte_size=len(content))
    result = subprocess.run(
        [sys.executable, *command[1:]], cwd=tmp_path, capture_output=True, text=True, timeout=15
    )
    assert result.returncode == 0, result.stderr
    assert (
        parse_artifact_bytes(
            result.stdout, filename=filename, expected_sha256=digest, byte_size=len(content)
        )
        == content
    )
    assert path.read_bytes() == content
    assert sorted(p.name for p in tmp_path.iterdir()) == [filename]


@pytest.mark.parametrize("change", ["size", "hash", "symlink", "directory", "fifo"])
def test_fixed_program_refuses_drift_and_nonregular_files(tmp_path, change):
    content = b"original bytes"
    path = tmp_path / "OUTCAR"
    path.write_bytes(content)
    if change == "size":
        path.write_bytes(content + b"x")
    elif change == "hash":
        path.write_bytes(b"x" * len(content))
    else:
        path.unlink()
        if change == "symlink":
            (tmp_path / "target").write_bytes(content)
            path.symlink_to(tmp_path / "target")
        elif change == "directory":
            path.mkdir()
        else:
            os.mkfifo(path)
    command = artifact_bytes_command(
        "OUTCAR", expected_sha256=hashlib.sha256(content).hexdigest(), byte_size=len(content)
    )
    result = subprocess.run(
        [sys.executable, *command[1:]], cwd=tmp_path, capture_output=True, text=True, timeout=15
    )
    assert result.returncode != 0
    assert not result.stdout


@pytest.mark.parametrize(
    "change",
    [
        "version",
        "missing",
        "extra",
        "filename",
        "hash",
        "size",
        "boolean",
        "float",
        "string",
        "negative",
        "base64_type",
        "base64_invalid",
        "base64_short",
        "base64_long",
        "bytes",
        "duplicate",
        "nan",
        "list",
        "trailing",
        "envelope",
    ],
)
def test_response_cannot_replace_original_artifact_bytes(tmp_path, change):
    request, _, executor, runner, payload = _ready(tmp_path)
    if change in {"version", "filename", "hash", "size", "boolean", "float", "string", "negative"}:
        key, value = {
            "version": ("schema_version", "other"),
            "filename": ("filename", "other"),
            "hash": ("sha256", "f" * 64),
            "size": ("byte_size", 257),
            "boolean": ("byte_size", True),
            "float": ("byte_size", 256.0),
            "string": ("byte_size", "256"),
            "negative": ("byte_size", -1),
        }[change]
        payload[key] = value
    elif change == "missing":
        payload.pop("sha256")
    elif change == "extra":
        payload["unexpected"] = "x"
    elif change.startswith("base64_") or change == "bytes":
        payload["content_base64"] = {
            "base64_type": 1,
            "base64_invalid": "!" * len(payload["content_base64"]),
            "base64_short": "",
            "base64_long": payload["content_base64"] + "====",
            "bytes": base64.b64encode(b"x" * 256).decode(),
        }[change]
    raw = json.dumps(payload)
    if change == "duplicate":
        raw = raw[:-1] + ',"byte_size":256}'
    elif change == "nan":
        payload["byte_size"] = float("nan")
        raw = json.dumps(payload)
    elif change == "list":
        raw = "[]"
    elif change == "trailing":
        raw += "{}"
    elif change == "envelope":
        raw += " " * 2000
    executor.responses = [RemoteCommandResult(0, raw)]
    with pytest.raises(ValueError):
        runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=1024)
    assert len(executor.calls) == 4


@pytest.mark.parametrize(
    "change",
    ["expired", "action", "commands", "manifest_only", "target", "profile", "plugin", "storage"],
)
def test_current_authority_is_required_before_any_byte_transport(tmp_path, change):
    request, _, executor, runner, _ = _ready(tmp_path)
    if change == "expired":
        request.authorization.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    elif change == "action":
        request.authorization.allowed_actions = ["run.observe"]
    elif change == "commands":
        request.authorization.allowed_commands = ["squeue *"]
    elif change == "manifest_only":
        request.authorization.allowed_commands = [
            glob.escape(
                " ".join(
                    artifact_manifest_command(
                        request.collection_package.expected_required_files,
                        request.collection_package.max_transfer_bytes,
                    )
                )
            )
        ]
    elif change == "target":
        request.authorization.target_environment = "cluster:another"
    elif change == "profile":
        request.authorization.allowed_runner_profiles = ["another"]
    elif change == "plugin":
        request.authorization.allowed_plugins = ["another"]
    else:
        request.authorization.max_storage_gb = 0
    with pytest.raises(SshSlurmArtifactReadError) as failure:
        runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=1024)
    receipt = runner.get_authorization_receipt(failure.value.authorization_receipt_ref)
    assert receipt.gate_status == "fail"
    assert receipt.authorization_status == "refused"
    assert len(executor.calls) == 3


def test_exact_current_byte_command_is_sufficient_without_old_ticket_permissions(tmp_path):
    request, collected, executor, runner, payload = _ready(tmp_path)
    artifact = collected.artifact_bundle.artifacts[0]
    command = artifact_bytes_command(
        "slurm-123.out", expected_sha256=artifact.sha256, byte_size=artifact.byte_size
    )
    request.authorization.authorization_id = "current.byte.read"
    request.authorization.authorization_ticket_ref = "current.byte.read"
    request.authorization.allowed_actions = ["run.collect"]
    request.authorization.allowed_commands = [glob.escape(" ".join(command))]
    executor.responses = [RemoteCommandResult(0, json.dumps(payload))]
    result = runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=256)
    assert result.content == bytes(range(256))
    receipt = runner.get_authorization_receipt(result.authorization_receipt_ref)
    assert receipt.authorization_ticket_ref == "current.byte.read"
    assert receipt.command == " ".join(command)


@pytest.mark.parametrize("filename", ["other", "../slurm-123.out", "/slurm-123.out", "", "a\nfile"])
def test_only_original_declared_file_can_be_selected(tmp_path, filename):
    request, _, executor, runner, _ = _ready(tmp_path)
    with pytest.raises(ValueError):
        runner.read_artifact_bytes(request, filename=filename, max_bytes=1024)
    assert len(executor.calls) == 3


@pytest.mark.parametrize("budget", [-1, False, 0, 255])
def test_invalid_or_insufficient_caller_budget_never_reads_bytes(tmp_path, budget):
    request, _, executor, runner, _ = _ready(tmp_path)
    with pytest.raises(ValueError):
        runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=budget)
    assert len(executor.calls) == 3


@pytest.mark.parametrize("change", ["missing", "handle", "plan", "request"])
def test_history_and_complete_original_request_are_required(tmp_path, change):
    request, _, executor, runner, _ = _ready(tmp_path)
    if change == "missing":
        original = runner._state_store.read
        runner._state_store.read = lambda key: None if "collections" in key.scope else original(key)
    elif change == "handle":
        request.run_handle.external_id = "999"
    elif change == "plan":
        request.collection_package.missing_file_policy = "another"
    else:
        request.request_id = "another"
    with pytest.raises(ValueError):
        runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=1024)
    assert len(executor.calls) == 3


@pytest.mark.parametrize("when", ["authority", "transport"])
def test_history_drift_before_or_during_read_never_returns_bytes(tmp_path, monkeypatch, when):
    request, _, executor, runner, payload = _ready(tmp_path)
    read = runner._state_store.read
    changed = False

    def drifting(key):
        record = read(key)
        if changed and "collections" in key.scope:
            raw = deepcopy(record.payload)
            raw["result"]["queue_status"]["observed_at"] = "2026-01-01T00:00:00Z"
            return DurableStateRecord.issue(
                key=key,
                schema_ref=record.schema_ref,
                revision=record.revision,
                payload=raw,
                recorded_at=record.recorded_at,
            )
        return record

    monkeypatch.setattr(runner._state_store, "read", drifting)
    if when == "authority":
        gate = runner._authorization_decision

        def decision(**kwargs):
            nonlocal changed
            result = gate(**kwargs)
            changed = True
            return result

        monkeypatch.setattr(runner, "_authorization_decision", decision)
    else:
        run = executor.run

        def transport(**kwargs):
            nonlocal changed
            result = run(**kwargs)
            changed = True
            return result

        monkeypatch.setattr(executor, "run", transport)
    executor.responses = [RemoteCommandResult(0, json.dumps(payload))]
    with pytest.raises(ValueError, match="collection receipt"):
        runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=1024)
    assert len(executor.calls) == (3 if when == "authority" else 4)


@pytest.mark.parametrize(
    "result",
    [
        RemoteCommandResult(1, stderr="synthetic read failure"),
        RemoteCommandResult(124, timed_out=True),
    ],
)
def test_transport_failure_retains_current_receipt_and_original_history(tmp_path, result):
    request, collected, executor, runner, _ = _ready(tmp_path)
    executor.responses = [result]
    with pytest.raises(SshSlurmArtifactReadError) as failure:
        runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=1024)
    assert (
        runner.get_authorization_receipt(failure.value.authorization_receipt_ref).gate_status
        == "pass"
    )
    assert runner.read_artifact_collection(request) == collected


def test_empty_artifact_with_zero_budget_is_a_valid_exact_read(tmp_path):
    request, _, executor, runner, payload = _ready(tmp_path, content=b"")
    request.authorization.max_storage_gb = 0
    executor.responses = [RemoteCommandResult(0, json.dumps(payload))]
    assert runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=0).content == b""


@pytest.mark.parametrize("size,value", [(1, True), (0, False), (1, 1.0), (0, 0.0)])
def test_response_size_must_keep_integer_type_even_when_values_compare_equal(size, value):
    content = b"x" * size
    digest = hashlib.sha256(content).hexdigest()
    raw = json.dumps(
        {
            "schema_version": "chem.compute.remote-artifact-bytes.v1",
            "filename": "OUTCAR",
            "sha256": digest,
            "byte_size": value,
            "content_base64": base64.b64encode(content).decode(),
        }
    )
    with pytest.raises(ValueError):
        parse_artifact_bytes(raw, filename="OUTCAR", expected_sha256=digest, byte_size=size)


@pytest.mark.parametrize("change", ["open_link", "replace", "grow"])
def test_fixed_program_refuses_changes_between_path_and_descriptor_observations(tmp_path, change):
    content = b"original bytes"
    (tmp_path / "OUTCAR").write_bytes(content)
    (tmp_path / "replacement").write_bytes(content)
    command = artifact_bytes_command(
        "OUTCAR", expected_sha256=hashlib.sha256(content).hexdigest(), byte_size=len(content)
    )
    wrapper = tmp_path / "synthetic-race.py"
    wrapper.write_text("""import os,sys
from pathlib import Path
original_open, original_fstat = os.open, os.fstat
changed = False
case = sys.argv.pop(1)
def opening(path, flags):
    if case == "open_link":
        Path("OUTCAR").unlink()
        Path("OUTCAR").symlink_to("replacement")
    return original_open(path, flags)
def observing(fd):
    global changed
    value = original_fstat(fd)
    if not changed:
        changed = True
        if case == "replace":
            os.replace("replacement", "OUTCAR")
        elif case == "grow":
            with open("OUTCAR", "ab") as stream:
                stream.write(b"x")
    return value
os.open, os.fstat = opening, observing
program = sys.argv.pop(1)
exec(program)
""")
    result = subprocess.run(
        [sys.executable, str(wrapper), change, command[2], *command[3:]],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode != 0
    assert not result.stdout


def test_repeated_reads_detach_artifacts_and_keep_original_receipts(tmp_path):
    request, collected, executor, runner, payload = _ready(tmp_path)
    before = (tmp_path / "state.sqlite3").read_bytes()
    executor.responses = [RemoteCommandResult(0, json.dumps(payload))] * 2
    first = runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=256)
    first.artifact.role = "raw_output"
    second = runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=256)
    assert second.artifact == collected.artifact_bundle.artifacts[0]
    assert second.content == first.content
    assert runner.read_artifact_collection(request) == collected
    assert (tmp_path / "state.sqlite3").read_bytes() == before
    assert len(executor.calls) == 5


@pytest.mark.parametrize("content", [b"", b"\xff\0actual fixture\xfe"])
def test_runner_reads_actual_fixture_through_its_fixed_program(tmp_path, monkeypatch, content):
    request, collected, executor, runner, payload = _ready(tmp_path, content=content)
    (tmp_path / payload["filename"]).write_bytes(content)
    calls = []

    def local_transport(*, target, workdir, command, timeout_seconds):
        assert target == runner.target
        assert workdir == request.run_handle.remote_execution_binding.remote_workdir
        assert command[0] == "python3"
        calls.append(command)
        result = subprocess.run(
            [sys.executable, *command[1:]],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        return RemoteCommandResult(result.returncode, result.stdout, result.stderr)

    monkeypatch.setattr(executor, "run", local_transport)
    result = runner.read_artifact_bytes(
        request, filename=payload["filename"], max_bytes=len(content)
    )
    assert result.content == content
    assert result.artifact == collected.artifact_bundle.artifacts[0]
    assert len(calls) == 1


def test_byte_budget_uses_existing_submission_storage_unit_at_exact_boundary(tmp_path):
    request, _, executor, runner, payload = _ready(tmp_path)
    request.authorization.max_storage_gb = 256 / 1024**3
    executor.responses = [RemoteCommandResult(0, json.dumps(payload))]
    result = runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=256)
    assert len(result.content) == 256
    request.authorization.max_storage_gb = 255 / 1024**3
    with pytest.raises(SshSlurmArtifactReadError):
        runner.read_artifact_bytes(request, filename="slurm-123.out", max_bytes=256)
    assert len(executor.calls) == 4
