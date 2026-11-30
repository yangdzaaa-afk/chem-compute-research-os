from __future__ import annotations

import ast
import json
import os
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import ROOT
from _remote_mutation_cases import write_ticket


@pytest.fixture
def server(monkeypatch, tmp_path):
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_COMMAND_SSH", sys.executable)
    module = load_mcp_module("mcp_gaussian_submission")
    # Import shared modules under the suite configuration before scoping this
    # test, so their import-time defaults cannot leak a temporary remote root.
    monkeypatch.setenv("CHEM_REMOTE_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(recovery(), "REMOTE_PROJECT_ROOT", str(tmp_path))
    return module


def recovery():
    return load_mcp_module("mcp_gaussian_recovery")


def arguments(tmp_path, *, ledger_backend="local"):
    workdir = str(tmp_path / "h2-sp")
    return {
        "backend": "remote",
        "target": "fixture-cluster",
        "workdir": workdir,
        "input_file": "h2.gjf",
        "logical_task_id": "h2_sp",
        "authorization_ticket_path": str(
            write_ticket(
                tmp_path / "authorization.yaml",
                command="submit_canonical_slurm",
                scope=str(tmp_path),
                target="fixture-cluster",
                resource_budget="max_nodes=1 max_ntasks=8 max_mem=240GB max_walltime=00:10:00",
            )
        ),
        "authorized_nodes": ["cn10"],
        "partition_candidates": ["104cores"],
        "queue_allowed": True,
        "resources": {
            "nodes": 1,
            "ntasks": 1,
            "slurm_allocated_cpus": 104,
            "gaussian_nprocshared": 64,
            "mem": "240GB",
            "partition": "104cores",
            "exclusive": True,
        },
        "local_or_remote_ledger_path": str(tmp_path / "records" / "recovery.json"),
        "ledger_backend": ledger_backend,
        "supersedes_job_ids": ["800"],
        "recovery_reason": "explicit bounded recovery",
        "recovery_proposal": {
            "proposal_id": "proposal.fixture",
            "parent_task_id": "parent-task",
            "parent_run_id": "parent-run",
            "parent_attempt_id": "parent-attempt",
            "failure_class": "fixture_failure",
            "suggested_action": "submit_new_attempt",
            "expected_side_effects": ["scheduler submission in isolated fixture scope"],
            "admitted_scopes": [workdir],
            "max_attempts": 2,
            "attempts_used": 0,
            "correction_budget": 1,
            "corrections_used": 0,
            "evidence_ceiling": "recovery_advice_only",
            "failure_snapshot_id": "snapshot.fixture",
            "failure_snapshot_sha256": "0" * 64,
        },
        "recovery_parent_task_id": "parent-task",
        "recovery_parent_run_id": "parent-run",
        "recovery_parent_attempt_id": "parent-attempt",
        "recovery_parent_state": "failed",
        "recovery_isolated_scope": workdir,
        "recovery_authorization_ref": str(tmp_path / "authorization.yaml"),
        "recovery_snapshot_id": "snapshot.fixture",
        "recovery_snapshot_sha256": "0" * 64,
        "recovery_snapshot_fresh": True,
        "recovery_new_attempt_id": "h2-sp",
        "recovery_prior_attempt_ids": ["parent-attempt"],
        "recovery_attempts_used": 0,
        "recovery_corrections_used": 0,
        "fixture_recovery_input_sha256": "1" * 64,
        "fixture_sinfo_stdout": "cn10|alloc|104|104/0/0/104|\n",
        "fixture_squeue_stdout": "",
        "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
        "fixture_link0_text": "%nprocshared=64\n%mem=240GB\n#p hf/sto-3g sp\n",
        "fixture_sbatch_stdout": "Submitted batch job 900\n",
        "fixture_scontrol_stdout": (
            f"JobId=900 JobName=h2_sp JobState=PENDING Partition=104cores "
            f"NodeList=(null) ReqNodeList=cn10 NumNodes=1-1 NumCPUs=104 NumTasks=1 "
            f"MinCPUsNode=104 OverSubscribe=NO Command={workdir}/chem_compute_gaussian_submit.sbatch WorkDir={workdir}\n"
        ),
    }


def entry(job_id="900"):
    return {
        "replacement_job_id": job_id,
        "target": "fixture-cluster",
        "workdir": "/task",
        "supersedes_job_ids": ["800"],
        "recovery_reason": "test",
        "logical_task_id": "logical",
        "submitted_at": "2026-10-27T00:00:00Z",
    }


def helper():
    if str(ROOT / "tools" / "mcp") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import gaussian_recovery_ledger

    return gaussian_recovery_ledger


def test_posix_local_record_never_contacts_remote(server, tmp_path, monkeypatch):
    monkeypatch.setattr(recovery(), "run_remote_process", lambda **_: pytest.fail("unexpected SSH"))
    args = arguments(tmp_path)
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "submitted", json.dumps(result)
    ledger = json.loads(Path(args["local_or_remote_ledger_path"]).read_text())
    assert ledger["entries"][0]["replacement_job_id"] == "900"
    assert result["recovery_lineage"]["backend"] == "local"
    attempt = result["recovery_attempt_receipt"]
    assert attempt["attempt_id"] == "h2-sp"
    assert attempt["previous_attempt_id"] == "parent-attempt"
    assert attempt["scheduler_job_id"] == "900"
    assert attempt["input_sha256"] == "1" * 64
    assert attempt["input_hash_source"] == "fixture_observed"
    assert attempt["output_hash_status"] == "pending"
    assert attempt["output_sha256"] == {}
    assert result["recovery_action"]["status"] == "authorized"


@pytest.mark.parametrize(
    ("mutation", "expected_blocker"),
    [
        (lambda args: args.pop("recovery_proposal"), "recovery_proposal_required_or_invalid"),
        (lambda args: args.update(recovery_snapshot_fresh=False), "failure_snapshot_stale_or_mismatched"),
        (lambda args: args.update(recovery_isolated_scope="/tmp/other"), "recovery_scope_must_match_workdir"),
        (lambda args: args.update(recovery_new_attempt_id="parent-attempt"), "new_attempt_identity_required"),
        (lambda args: args.update(recovery_attempts_used=2), "recovery_attempt_limit_reached"),
        (lambda args: args.update(recovery_parent_state="unknown"), "parent_state_unresolved"),
        (lambda args: args.update(recovery_parent_state="cancelled"), "parent_cancelled"),
    ],
)
def test_recovery_submit_admission_fails_before_preflight(
    server, tmp_path, monkeypatch, mutation, expected_blocker
):
    args = arguments(tmp_path)
    mutation(args)
    monkeypatch.setattr(
        server,
        "build_gaussian_submit_preflight",
        lambda *_, **__: pytest.fail("recovery admission must run before preflight"),
    )

    result = server.remote_submit_canonical_gaussian_task(args)

    assert result["status"] == "BLOCK"
    assert expected_blocker in result["blockers"]
    assert result["remote_preflight_performed"] is False
    assert result["remote_mutation_performed"] is False


def test_remote_uses_same_source_and_readonly_preflight(server, tmp_path, monkeypatch):
    calls = []

    def transport(**kwargs):
        calls.append(kwargs)
        command = shlex.split(kwargs["remote_command"])
        assert command[:2] == ["python3", "-c"]
        completed = subprocess.run(
            [sys.executable, *command[1:]], capture_output=True, text=True, check=True
        )
        return {"status": "completed", "stdout": completed.stdout}

    monkeypatch.setattr(recovery(), "run_remote_process", transport)
    args = arguments(tmp_path, ledger_backend="remote")
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "submitted", json.dumps(result)
    assert [call["side_effect_level"] for call in calls] == ["P0_readonly", "P3_remote_file_write"]
    assert result["recovery_lineage"]["entry"]["target"] == "fixture-cluster"


@pytest.mark.parametrize(
    "backend,location,path,expected",
    [
        ("local", None, "records.json", "local"),
        ("remote", None, "/remote/records.json", "remote"),
        ("remote", "local", "records.json", "local"),
        ("local", "remote", "/remote/records.json", "remote"),
    ],
)
def test_location_semantics(server, tmp_path, monkeypatch, backend, location, path, expected):
    monkeypatch.setattr(recovery(), "remote_read_path_blocker", lambda *_, **__: None)
    args = {"local_or_remote_ledger_path": path}
    if location:
        args["ledger_backend"] = location
    result = recovery().gaussian_recovery_ledger_destination(args, backend=backend)
    assert result["backend"] == expected
    if expected == "local":
        assert Path(result["ledger_path"]).is_relative_to(tmp_path)


@pytest.mark.parametrize(
    "change",
    [
        {"ledger_backend": "invalid"},
        {"local_or_remote_ledger_path": "../escape.json"},
        {"local_or_remote_ledger_path": "/outside/recovery.json"},
        {"local_or_remote_ledger_path": str(ROOT / "forbidden-recovery.json")},
        {"ledger_backend": "remote", "local_or_remote_ledger_path": "/outside/recovery.json"},
        {"ledger_backend": "remote", "local_or_remote_ledger_path": "$HOME/recovery.json"},
        {"local_or_remote_ledger_path": ""},
    ],
)
def test_invalid_destination_blocks_before_submit_or_remote_probe(
    server, tmp_path, monkeypatch, change
):
    args = arguments(tmp_path)
    args.update(change)
    monkeypatch.setattr(recovery(), "run_remote_process", lambda **_: pytest.fail("unexpected SSH"))
    monkeypatch.setattr(
        server,
        "build_gaussian_submit_preflight",
        lambda *_, **__: pytest.fail("submit path reached"),
    )
    before = sorted(tmp_path.rglob("*"))
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "BLOCK"
    assert result["job_id"] is None
    assert result["remote_mutation_performed"] is False
    assert sorted(tmp_path.rglob("*")) == before


def test_remote_authorization_scope_checked_before_ssh(server, tmp_path, monkeypatch):
    args = arguments(tmp_path, ledger_backend="remote")
    args["authorization_ticket_path"] = str(
        write_ticket(
            tmp_path / "authorization.yaml",
            command="submit_canonical_slurm",
            scope=args["workdir"],
            target="fixture-cluster",
            resource_budget="max_nodes=1 max_ntasks=8 max_mem=240GB max_walltime=00:10:00",
        )
    )
    monkeypatch.setattr(recovery(), "run_remote_process", lambda **_: pytest.fail("unexpected SSH"))
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "BLOCK"
    assert result["recovery_lineage"]["error"] == "recovery_ledger_outside_authorized_remote_scope"


@pytest.mark.skipif(os.name == "nt", reason="POSIX host rejects Windows client paths")
def test_legacy_windows_path_never_becomes_a_remote_mutation(server):
    with pytest.raises(ValueError, match="windows_path_on_posix"):
        recovery().gaussian_recovery_ledger_destination(
            {"local_or_remote_ledger_path": r"C:\records\ledger.json"}, backend="remote"
        )


@pytest.mark.parametrize(
    "kind",
    [
        "symlink",
        "parent_symlink",
        "lock_symlink",
        "hardlink",
        "corrupt",
        "schema",
        "directory",
        "oversize",
    ],
)
def test_bad_existing_record_is_preserved_and_blocks_before_submit(
    server, tmp_path, monkeypatch, kind
):
    args = arguments(tmp_path)
    path = Path(args["local_or_remote_ledger_path"])
    path.parent.mkdir()
    original = tmp_path / "original.json"
    original.write_text('{"entries": []}')
    if kind == "symlink":
        path.symlink_to(original)
    elif kind == "parent_symlink":
        path.parent.rmdir()
        path.parent.symlink_to(tmp_path, target_is_directory=True)
    elif kind == "lock_symlink":
        path.with_name(f".{path.name}.lock").symlink_to(original)
    elif kind == "hardlink":
        os.link(original, path)
    elif kind == "corrupt":
        path.write_text("{broken")
    elif kind == "schema":
        path.write_text('{"unrelated": true}')
    elif kind == "directory":
        path.mkdir()
    else:
        with path.open("wb") as stream:
            stream.truncate(8 * 1024 * 1024 + 1)
    monkeypatch.setattr(recovery(), "run_remote_process", lambda **_: pytest.fail("unexpected SSH"))
    monkeypatch.setattr(
        server,
        "build_gaussian_submit_preflight",
        lambda *_, **__: pytest.fail("submit path reached"),
    )
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "BLOCK", result
    assert original.read_text() == '{"entries": []}'


def test_write_failure_preserves_submitted_id_and_pending_entry(server, tmp_path, monkeypatch):
    operation = recovery().recovery_ledger_operation

    def fail_write(path, scope, entry=None):
        if entry is not None:
            raise PermissionError("simulated disk failure")
        return operation(path, scope)

    monkeypatch.setattr(recovery(), "recovery_ledger_operation", fail_write)
    args = arguments(tmp_path)
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "REVIEW", json.dumps(result)
    assert result["job_id"] == "900"
    assert result["blockers"] == ["recovery_lineage_write_failed"]
    pending = result["recovery_lineage"]
    assert pending["entry"]["replacement_job_id"] == "900"
    assert pending["retry_submission_allowed"] is False
    monkeypatch.setattr(recovery(), "recovery_ledger_operation", operation)
    # Repair the record alone; neither submitting nor querying another job.
    saved = operation(pending["ledger_path"], str(tmp_path), pending["entry"])
    assert saved["appended"] is True


def test_readonly_check_does_not_create_parents_or_locks(tmp_path):
    path = tmp_path / "missing" / "records.json"
    assert helper().recovery_ledger_operation(str(path), str(tmp_path))["status"] == "PASS"
    assert list(tmp_path.iterdir()) == []


def test_remote_script_supports_cluster_python36_grammar():
    ast.parse(helper().remote_ledger_script(), feature_version=(3, 6))


def test_native_lock_is_released_after_process_crash(tmp_path):
    path = tmp_path / "records.json"
    operation = helper().recovery_ledger_operation
    operation(str(path), str(tmp_path), entry("1"))
    lock_path = path.with_name(f".{path.name}.lock")
    script = (
        "import os,sys,time\nf=open(sys.argv[1], 'r+b')\n"
        "if os.name == 'nt':\n"
        "    import msvcrt\n    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)\n"
        "else:\n    import fcntl\n    fcntl.flock(f.fileno(),fcntl.LOCK_EX)\n"
        "print('locked',flush=True)\ntime.sleep(30)\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(lock_path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert process.stdout.readline().strip() == "locked"
    finally:
        process.kill()
        process.wait(timeout=5)
        process.stdout.close()
    assert operation(str(path), str(tmp_path), entry("2"))["appended"] is True


@pytest.mark.parametrize("failure", ["transport", "protocol", "exception"])
def test_remote_record_failure_keeps_submitted_job(server, tmp_path, monkeypatch, failure):
    def transport(**kwargs):
        if kwargs["side_effect_level"] == "P0_readonly":
            argv = shlex.split(kwargs["remote_command"])
            completed = subprocess.run(
                [sys.executable, *argv[1:]], capture_output=True, text=True, check=True
            )
            return {"status": "completed", "stdout": completed.stdout}
        if failure == "exception":
            raise TimeoutError("lost reply after append")
        if failure == "protocol":
            return {"status": "completed", "stdout": "not JSON"}
        return {"status": "failed", "stderr": "unavailable"}

    monkeypatch.setattr(recovery(), "run_remote_process", transport)
    result = server.remote_submit_canonical_gaussian_task(
        arguments(tmp_path, ledger_backend="remote")
    )
    assert result["status"] == "REVIEW", json.dumps(result)
    assert result["job_id"] == "900"
    assert result["blockers"] == ["recovery_lineage_write_failed"]
    assert result["recovery_lineage"]["retry_submission_allowed"] is False


def test_remote_symlink_blocks_during_readonly_preflight(server, tmp_path, monkeypatch):
    args = arguments(tmp_path, ledger_backend="remote")
    path = Path(args["local_or_remote_ledger_path"])
    path.parent.mkdir()
    sentinel = tmp_path / "sentinel.json"
    sentinel.write_text('{"entries": []}')
    path.symlink_to(sentinel)

    def transport(**kwargs):
        assert kwargs["side_effect_level"] == "P0_readonly"
        argv = shlex.split(kwargs["remote_command"])
        completed = subprocess.run(
            [sys.executable, *argv[1:]], capture_output=True, text=True, check=True
        )
        return {"status": "completed", "stdout": completed.stdout}

    monkeypatch.setattr(recovery(), "run_remote_process", transport)
    monkeypatch.setattr(
        server,
        "build_gaussian_submit_preflight",
        lambda *_, **__: pytest.fail("submit path reached"),
    )
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "BLOCK"
    assert result["job_id"] is None
    assert sentinel.read_text() == '{"entries": []}'


def test_dry_run_does_not_write_requested_ledger(server, tmp_path, monkeypatch):
    monkeypatch.setattr(recovery(), "run_remote_process", lambda **_: pytest.fail("unexpected SSH"))
    args = {**arguments(tmp_path), "dry_run": True}
    result = server.remote_submit_canonical_gaussian_task(args)
    assert result["status"] == "dry_run", json.dumps(result)
    assert not Path(args["local_or_remote_ledger_path"]).parent.exists()


def test_atomic_write_failure_preserves_existing_bytes_and_releases_lock(tmp_path, monkeypatch):
    path = tmp_path / "records.json"
    operation = helper().recovery_ledger_operation
    operation(str(path), str(tmp_path), entry("1"))
    before = path.read_bytes()
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "replace", lambda *_, **__: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(OSError, match="disk"):
            operation(str(path), str(tmp_path), entry("2"))
    assert path.read_bytes() == before
    assert not list(tmp_path.glob("*.tmp"))
    assert operation(str(path), str(tmp_path), entry("2"))["appended"] is True


def test_process_concurrency_and_idempotent_replay(tmp_path):
    path = tmp_path / "records.json"
    script = helper().remote_ledger_script()

    def append(index):
        done = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                json.dumps([str(path), str(tmp_path), entry(str(index % 6))]),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(done.stdout)
        assert result["status"] == "ok", result

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(append, range(18)))
    payload = json.loads(path.read_text())
    assert {item["replacement_job_id"] for item in payload["entries"]} == {str(i) for i in range(6)}
    assert len(payload["entries"]) == 6
    with pytest.raises(ValueError, match="entry_conflict"):
        helper().recovery_ledger_operation(
            str(path), str(tmp_path), {**entry("1"), "supersedes_job_ids": ["different"]}
        )
    assert len(json.loads(path.read_text())["entries"]) == 6
