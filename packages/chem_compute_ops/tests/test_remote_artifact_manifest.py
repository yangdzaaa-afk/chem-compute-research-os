"""Fixed read program on synthetic files; runner transport always injected/fake."""

from __future__ import annotations

import copy
import json
import os
import runpy
import shlex
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactRole, RunnerFailureKind
from chem_compute_ops.remote_artifact_manifest import (
    ARTIFACT_MANIFEST_VERSION,
    artifact_manifest_command,
    parse_artifact_manifest,
    validate_manifest_request,
)
from chem_compute_ops.ssh_slurm_runner import OpenSshRemoteCommandExecutor, RemoteCommandResult

_runner_helpers = runpy.run_path(str(Path(__file__).with_name("test_ssh_slurm_runner.py")))
RecordingRemoteExecutor = _runner_helpers["RecordingRemoteExecutor"]
_authorization = _runner_helpers["_authorization"]
_collection_request = _runner_helpers["_collection_request"]
_request = _runner_helpers["_request"]
_runner = _runner_helpers["_runner"]
_transport_profile = _runner_helpers["_transport_profile"]


def _payload(name="slurm-123.out", data=b"scheduler log\n"):
    return {
        "schema_version": ARTIFACT_MANIFEST_VERSION,
        "artifacts": [
            {"filename": name, "sha256": sha256(data).hexdigest(), "byte_size": len(data)}
        ],
    }


def _local_read(root, names, budget):
    command = artifact_manifest_command(names, budget)
    assert command[0] == "python3"
    assert all(not any(c in arg for c in "\r\n\0") for arg in command)
    return subprocess.run(
        [sys.executable, *command[1:]],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )


def _collected(tmp_path, *, response=None, auth=None, profile=None, mutate=None):
    executor = RecordingRemoteExecutor(
        responses=[
            RemoteCommandResult(0, "Submitted batch job 123\n"),
            response or RemoteCommandResult(0, json.dumps(_payload())),
        ],
        transport_profile=profile or _transport_profile(),
    )
    runner = _runner(executor)
    authorization = auth or _authorization()
    submitted = runner.submit(_request(tmp_path, authorization))
    assert submitted.run_handle is not None
    request = _collection_request(submitted.run_handle, authorization)
    if mutate:
        mutate(request)
    result = runner.collect_artifacts(request)
    return result, runner, executor


@pytest.mark.parametrize(
    "name", ["OUTCAR", "space name", "-leading", "$(touch marker)", "quote'file", "汉字"]
)
@pytest.mark.parametrize(
    "data",
    [b"", b"synthetic\x00bytes\xff\n", b"a" * 1048581],
    ids=["empty", "binary", "multichunk"],
)
def test_program_reports_same_read_hash_and_size_without_writes(tmp_path, name, data):
    path = tmp_path / name
    path.write_bytes(data)
    before = path.stat().st_mtime_ns
    result = _local_read(tmp_path, [name], len(data))
    assert result.returncode == 0, result.stderr
    assert parse_artifact_manifest(result.stdout, filenames=[name], max_bytes=len(data)) == {
        name: (sha256(data).hexdigest(), len(data))
    }
    assert path.read_bytes() == data and path.stat().st_mtime_ns == before
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "kind", ["missing", "directory", "link", "fifo", "too_large", "cumulative"]
)
def test_program_rejects_bad_file_or_budget_without_partial_manifest(tmp_path, kind):
    (tmp_path / "first").write_bytes(b"a")
    target = tmp_path / "second"
    budget = 10
    if kind == "directory":
        target.mkdir()
    elif kind == "link":
        target.symlink_to(tmp_path / "first")
    elif kind == "fifo":
        os.mkfifo(target)
    elif kind == "too_large":
        target.write_bytes(b"x" * 20)
    elif kind == "cumulative":
        target.write_bytes(b"x" * 10)
    result = _local_read(tmp_path, ["first", "second"], budget)
    assert result.returncode != 0
    assert result.stdout == ""
    assert set(p.name for p in tmp_path.iterdir()).issubset({"first", "second"})


@pytest.mark.parametrize(
    "names",
    [
        [],
        ["OUTCAR", "OUTCAR"],
        ["../OUTCAR"],
        ["/OUTCAR"],
        ["a/b"],
        [""],
        ["."],
        [".."],
        ["new\nline"],
        ["null\0"],
    ],
)
def test_request_names_are_rejected(names):
    with pytest.raises(ValueError):
        validate_manifest_request(names, 100)


@pytest.mark.parametrize(
    "names,budget",
    [
        ([], 100),
        (["OUTCAR", "OUTCAR"], 100),
        (["../OUTCAR"], 100),
        (["/OUTCAR"], 100),
        (["a/b"], 100),
        ([""], 100),
        (["."], 100),
        ([".."], 100),
        (["new\nline"], 100),
        (["null\0"], 100),
        (["OUTCAR"], -1),
    ],
)
def test_invalid_request_never_reaches_collection_transport(tmp_path, names, budget):
    def update(request):
        request.collection_package.expected_required_files = names
        request.collection_package.max_transfer_bytes = budget

    result, _, executor = _collected(tmp_path, mutate=update)
    assert result.failure.kind == RunnerFailureKind.COLLECTION_FAILED
    assert result.artifact_bundle.artifacts == []
    assert len(executor.calls) == 1  # Only fake submit.


def test_fixed_program_and_filenames_survive_openssh_quoting_without_network(monkeypatch):
    profile = _transport_profile()
    command = artifact_manifest_command(
        ["space name", "$(touch marker)", "quote'file", "back\\slash", "汉字"], 100
    )
    observed = []

    def fake_run(argv, **kwargs):
        observed.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout="synthetic", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = OpenSshRemoteCommandExecutor(profile).run(
        target=profile.ssh_target,
        workdir=profile.remote_root + "/fixture",
        command=command,
        timeout_seconds=profile.command_timeout_seconds,
    )
    assert result.return_code == 0
    argv, kwargs = observed[0]
    words = shlex.split(argv[-1])
    assert words[:4] == ["cd", "--", profile.remote_root + "/fixture", "&&"]
    assert words[4:] == command
    assert kwargs["shell"] is False
    assert kwargs["stdin"] == subprocess.DEVNULL


@pytest.mark.parametrize(
    "change",
    [
        "version",
        "missing",
        "extra",
        "duplicate",
        "name",
        "hash",
        "upper_hash",
        "negative",
        "boolean",
        "float",
        "string",
        "budget",
        "unknown",
    ],
)
def test_strict_manifest_rejects_drift(tmp_path, change):
    payload = _payload()
    item = payload["artifacts"][0]
    if change == "version":
        payload["schema_version"] = "old"
    elif change == "missing":
        payload["artifacts"] = []
    elif change == "extra":
        payload["artifacts"].append({**item, "filename": "other"})
    elif change == "duplicate":
        payload["artifacts"].append(copy.deepcopy(item))
    elif change == "name":
        item["filename"] = "other"
    elif change == "hash":
        item["sha256"] = "bad"
    elif change == "upper_hash":
        item["sha256"] = "A" * 64
    elif change == "negative":
        item["byte_size"] = -1
    elif change == "boolean":
        item["byte_size"] = True
    elif change == "float":
        item["byte_size"] = 1.0
    elif change == "string":
        item["byte_size"] = "1"
    elif change == "budget":
        item["byte_size"] = 4097
    else:
        item["unknown"] = True
    result, _, _ = _collected(tmp_path, response=RemoteCommandResult(0, json.dumps(payload)))
    assert result.failure.kind == RunnerFailureKind.COLLECTION_FAILED
    assert result.artifact_bundle.artifacts == []


@pytest.mark.parametrize(
    "text",
    [
        "bad",
        "",
        "[]",
        "null",
        '{"schema_version":"x","schema_version":"y"}',
        '{"schema_version":"x","artifacts":NaN}',
        "a" * 64 + "  slurm-123.out\n",
    ],
)
def test_malformed_and_legacy_output_fails_closed(tmp_path, text):
    result, _, _ = _collected(tmp_path, response=RemoteCommandResult(0, text))
    assert result.failure.kind == RunnerFailureKind.COLLECTION_FAILED
    assert result.artifact_bundle.artifacts == []


def test_deeply_nested_manifest_fails_without_runner_crash(tmp_path):
    result, _, _ = _collected(tmp_path, response=RemoteCommandResult(0, "[" * 2000 + "]" * 2000))
    assert result.failure.kind == RunnerFailureKind.COLLECTION_FAILED
    assert result.artifact_bundle.artifacts == []


def test_complete_looking_duplicate_file_manifest_is_rejected():
    payload = _payload("first")
    payload["artifacts"].append(copy.deepcopy(payload["artifacts"][0]))
    with pytest.raises(ValueError):
        parse_artifact_manifest(json.dumps(payload), filenames=["first", "second"], max_bytes=100)


@pytest.mark.parametrize("drift", ["append", "replace", "truncate"])
def test_program_detects_changes_during_actual_read(tmp_path, monkeypatch, capsys, drift):
    import hashlib

    from chem_compute_ops.remote_artifact_manifest import _READ_MANIFEST_PROGRAM

    target = tmp_path / "source"
    target.write_bytes(b"synthetic content")
    original_sha = hashlib.sha256
    changed = False

    class HashDuringChange:
        def __init__(self):
            self.inner = original_sha()

        def update(self, block):
            nonlocal changed
            self.inner.update(block)
            if not changed:
                changed = True
                if drift == "append":
                    with target.open("ab") as stream:
                        stream.write(b"new")
                elif drift == "truncate":
                    target.write_bytes(b"x")
                else:
                    replacement = tmp_path / "replacement"
                    replacement.write_bytes(b"synthetic content")
                    replacement.replace(target)

        def hexdigest(self):
            return self.inner.hexdigest()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["-c", "100", "source"])
    monkeypatch.setattr(hashlib, "sha256", HashDuringChange)
    with pytest.raises(ValueError):
        exec(compile(_READ_MANIFEST_PROGRAM, "<fixed-collection-program>", "exec"), {})
    assert changed
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("kind", ["timeout", "nonzero"])
def test_transport_failure_produces_no_collection_artifacts(tmp_path, kind):
    response = RemoteCommandResult(
        124 if kind == "timeout" else 2, stderr="synthetic failure", timed_out=kind == "timeout"
    )
    result, _, _ = _collected(tmp_path, response=response)
    assert result.failure.kind == RunnerFailureKind.COLLECTION_FAILED
    assert result.failure.retryable is True
    assert result.artifact_bundle.artifacts == []


@pytest.mark.parametrize("scope", ["profile", "authorization"])
def test_new_command_requires_existing_explicit_scope_before_transport(tmp_path, scope):
    profile = _transport_profile()
    auth = _authorization()
    if scope == "profile":
        profile = _transport_profile(
            allowed_commands=[x for x in profile.allowed_commands if x != "python3"]
        )
    else:
        auth.allowed_commands = [x for x in auth.allowed_commands if not x.startswith("python3")]
    result, runner, executor = _collected(tmp_path, auth=auth, profile=profile)
    assert result.failure.kind == RunnerFailureKind.AUTHORIZATION_DENIED
    assert len(executor.calls) == 1  # Only fake submit; collect never reaches transport.
    assert (
        runner.get_authorization_receipt(result.authorization_receipt_ref).authorization_status
        == "refused"
    )


def test_fake_collection_retains_real_size_run_role_and_authorization(tmp_path):
    result, runner, executor = _collected(tmp_path)
    assert result.failure is None
    artifact = result.artifact_bundle.artifacts[0]
    assert artifact.byte_size == len(b"scheduler log\n")
    assert artifact.producing_run_id == result.artifact_bundle.run_id
    assert artifact.role == ArtifactRole.LOG
    assert artifact.artifact_id.endswith(".slurm-123.out")
    assert executor.calls[-1][2] == artifact_manifest_command(["slurm-123.out"], 4096)
    receipt = runner.get_authorization_receipt(result.authorization_receipt_ref)
    assert receipt.action == "run.collect" and receipt.authorization_status == "approved"


def test_collection_bundle_connects_to_existing_vasp_binding(tmp_path):
    helpers = runpy.run_path(
        str(
            Path(__file__).parents[2]
            / "chem_compute_vasp/tests/test_collected_electrochemical_states.py"
        )
    )
    original = helpers["_request"](tmp_path)
    root = Path(original.output_directory)
    names = ["OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR"]
    local = _local_read(root, names, 100000)
    assert local.returncode == 0

    def update(request):
        request.collection_package.expected_required_files = names
        request.collection_package.artifact_role_plan = {
            name: ArtifactRole.RENDERED_INPUT if name == "POSCAR" else ArtifactRole.RAW_OUTPUT
            for name in names
        }
        request.collection_package.max_transfer_bytes = 100000

    result, _, _ = _collected(
        tmp_path, response=RemoteCommandResult(0, local.stdout), mutate=update
    )
    assert result.failure is None
    from chem_compute_vasp import modeling

    data = original.model_dump(mode="json")
    run = result.artifact_bundle.run_id
    data["run_id"] = run
    data["artifact_bundle"] = result.artifact_bundle.model_dump(mode="json")
    data["file_artifact_ids"] = {
        name: a.artifact_id for name, a in zip(names, result.artifact_bundle.artifacts, strict=True)
    }
    source = modeling.VaspCollectedEnergySource.model_validate(
        {k: v for k, v in data.items() if k not in {"convergence_gate", "structure_identity_gate"}}
    )
    refs = [
        data["task_id"],
        run,
        data["collection_evidence_ref"],
        data["execution_evidence_ref"],
        data["method_profile_ref"],
        *data["reference_state_refs"],
        *data["file_artifact_ids"].values(),
        modeling.vasp_collected_energy_review_ref(source),
    ]
    data["convergence_gate"]["evidence_refs"] = refs
    data["structure_identity_gate"]["evidence_refs"] = [*refs, data["structure_identity_ref"]]
    request = modeling.VaspCollectedEnergyRequest.model_validate(data)
    bound = modeling.bind_vasp_collected_energy_state(request)
    assert bound.state.total_energy_ev == -20
    assert modeling.validate_vasp_collected_energy_receipt(bound) == bound
