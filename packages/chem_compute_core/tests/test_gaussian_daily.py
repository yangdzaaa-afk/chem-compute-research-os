from __future__ import annotations

import importlib
import os
import shlex
import subprocess

import pytest
from _mcp_test_helpers import import_vasp_server

_INPUT = "%chk=water.chk\n%mem=1GB\n%nprocshared=2\n#p hf/sto-3g sp\n\nWater\n\n0 1\nO 0.0 0.0 0.0\nH 0.0 0.0 1.0\nH 0.0 1.0 0.0\n\n"


@pytest.fixture
def daily(monkeypatch, tmp_path):
    import_vasp_server()
    module = importlib.import_module("servers.gaussian_daily")
    workdir = tmp_path / "remote project" / "gaussian task"
    workdir.mkdir(parents=True)
    source = workdir / "water.gjf"
    source.write_text(_INPUT)

    def snapshot(**kwargs):
        (kwargs["destination"] / "water.gjf").write_bytes(source.read_bytes())
        return {"status": "completed"}

    monkeypatch.setattr(module, "fetch_remote_file_snapshot", snapshot)
    monkeypatch.setattr(
        module, "validate_authorization_ticket_scope", lambda **k: {"status": "authorized"}
    )
    monkeypatch.setattr(
        module.remote_cluster,
        "remote_slurm_queue",
        lambda _: {"execution": {"status": "completed"}, "jobs": []},
    )
    args = {
        "target": "cluster",
        "workdir": str(workdir),
        "remote_root": str(workdir.parent),
        "input_file": "water.gjf",
        "authorization_ticket_path": str(tmp_path / "ticket.yaml"),
        "resources": {
            "nodes": 1,
            "ntasks": 2,
            "mem": "1G",
            "walltime": "00:05:00",
            "partition": "short",
        },
    }
    return module, args, workdir


def test_gaussian_daily_preview_without_molecule_or_research_tickets(daily, monkeypatch):
    module, args, _ = daily
    monkeypatch.setattr(
        module, "validate_authorization_ticket_scope", lambda **k: pytest.fail("ticket")
    )
    result = module.daily_gaussian_submit(args)
    assert result["status"] == "planned", result
    assert "--exclusive" not in result["slurm_script"]
    assert "--nodelist" not in result["slurm_script"]
    assert "--time=00:05:00" in result["slurm_script"]
    assert "--mem=1024M" in result["slurm_script"]
    assert not result["publication_ready"]


def test_gaussian_daily_submitted_job_records_completed_execution(daily, monkeypatch):
    module, args, _ = daily
    recorded = []
    monkeypatch.setattr(module, "validate_project_lease_scope", lambda *a, **k: {"status": "authorized"})
    monkeypatch.setattr(
        module, "record_project_execution",
        lambda values: recorded.append(values) or {"status": "ok"},
    )
    monkeypatch.setattr(module, "submit_daily_script", lambda **k: {
        "status": "submitted", "submission_performed": True, "job_id": "23456",
    })

    result = module.daily_gaussian_submit({
        **args, "dry_run": False, "project_lease_path": "/tmp/lease.json",
    })

    assert result["status"] == "submitted", result
    assert recorded[-1]["event"] == "completed"
    assert recorded[-1]["status"] == "submitted"
    assert recorded[-1]["job_ids"] == ["23456"]


def test_gaussian_daily_rejects_input_changed_since_prepare(daily, monkeypatch):
    module, args, _ = daily
    monkeypatch.setattr(module, "submit_daily_script", lambda **_: pytest.fail("changed input submitted"))
    result = module.daily_gaussian_submit({
        **args, "dry_run": False, "expected_input_identity": {"water.gjf": {"sha256": "a" * 64}},
    })
    assert result["blockers"] == ["gaussian_prepared_input_identity_mismatch"]
    assert result["submission_performed"] is False


@pytest.mark.parametrize(
    ("replacement", "blocker"),
    [
        (("%nprocshared=2", "%nprocshared=8"), "link0_cpu_mismatch"),
        (("%mem=1GB", "%mem=4GB"), "link0_memory_mismatch"),
        (("%mem=1GB", "%mem=1G"), "gaussian_memory_requires_byte_unit"),
        (("%chk=water.chk", "%chk=../../other.chk"), "checkpoint_must_be_task_local_basename"),
        (("0 1", "0 0"), "invalid_multiplicity"),
        (("O 0.0 0.0 0.0", "O NaN 0.0 0.0"), "daily_explicit_cartesian_geometry_required"),
        (
            ("#p hf/sto-3g sp", "#p hf/sto-3g geom=allcheck guess=read"),
            "daily_external_or_restart_input_requires_specialized_path",
        ),
    ],
)
def test_gaussian_daily_keeps_technical_input_checks(daily, replacement, blocker):
    module, args, workdir = daily
    (workdir / "water.gjf").write_text(_INPUT.replace(*replacement))
    assert blocker in module.daily_gaussian_submit(args)["blockers"]


def test_gaussian_daily_scope_denial_precedes_remote_read(daily, monkeypatch):
    module, args, _ = daily
    args["dry_run"] = False
    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **k: {"status": "denied", "blockers": ["authorization_resource_budget_exceeded"]},
    )
    monkeypatch.setattr(module, "fetch_remote_file_snapshot", lambda **k: pytest.fail("read"))
    assert module.daily_gaussian_submit(args)["blockers"] == [
        "authorization_resource_budget_exceeded"
    ]


@pytest.mark.parametrize(
    "damage",
    ["normal", "output", "checkpoint", "broken_link", "changed_input", "duplicate", "symlink"],
)
def test_gaussian_daily_executes_real_guard_with_fake_scheduler(
    daily, monkeypatch, tmp_path, damage
):
    module, args, workdir = daily
    args["dry_run"] = False
    if damage == "output":
        (workdir / "water.log").write_text("preserve\n")
    if damage == "checkpoint":
        (workdir / "water.chk").write_text("preserve\n")
    if damage == "broken_link":
        (workdir / "water.chk").symlink_to(tmp_path / "absent")
    if damage == "duplicate":
        (workdir / ".chem-compute-daily-submit.lock").mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    sbatch = bindir / "sbatch"
    sbatch.write_text("#!/bin/sh\ncat >/dev/null\nprintf '23456;cluster\\n'\n")
    sbatch.chmod(0o755)

    def execute(**kwargs):
        if damage == "changed_input":
            (workdir / "water.gjf").write_text("changed after validation")
        if damage == "symlink":
            outside = tmp_path / "outside"
            workdir.rename(outside)
            workdir.symlink_to(outside, target_is_directory=True)
        completed = subprocess.run(
            ["bash", "-c", shlex.split(kwargs["remote_command"])[2]],
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": str(bindir) + ":" + os.environ["PATH"]},
        )
        return {
            "status": "completed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }

    monkeypatch.setattr(module, "run_remote_process", execute)
    result = module.daily_gaussian_submit(args)
    assert result["submission_performed"] is (damage == "normal"), result
    if damage == "normal":
        assert result["job_id"] == "23456"
        second = module.daily_gaussian_submit(args)
        assert second["status"] == "uncertain"
        assert second["retry_permitted"] is False
    elif damage == "duplicate":
        assert result["status"] == "uncertain"
        assert result["retry_permitted"] is False
    else:
        assert result["status"] == "blocked"
        assert result["submission_attempted"] is False
        assert not (workdir / ".chem-compute-daily-submit.lock").exists()
    if damage == "output":
        assert (workdir / "water.log").read_text() == "preserve\n"


def test_gaussian_daily_failed_queue_does_not_submit(daily, monkeypatch):
    module, args, _ = daily
    monkeypatch.setattr(
        module.remote_cluster,
        "remote_slurm_queue",
        lambda _: {"execution": {"status": "failed"}, "jobs": []},
    )
    assert "scheduler_observation_failed" in module.daily_gaussian_submit(args)["blockers"]


@pytest.mark.parametrize("damage", ["normal", "input_changed", "scratch_symlink"])
def test_gaussian_job_start_rechecks_inputs_and_scratch(daily, monkeypatch, tmp_path, damage):
    module, args, workdir = daily
    args["dry_run"] = False
    monkeypatch.setattr(
        module, "run_remote_process", lambda **k: {"status": "completed", "stdout": "1234\n"}
    )
    result = module.daily_gaussian_submit(args)
    assert result["submission_performed"]
    outside = tmp_path / "outside"
    outside.mkdir()
    if damage == "input_changed":
        (workdir / "water.gjf").write_text("modified while waiting in queue")
    elif damage == "scratch_symlink":
        (workdir / ".scratch").symlink_to(outside, target_is_directory=True)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    program = bindir / "g16"
    program.write_text("#!/bin/sh\ntouch EXECUTED\n")
    program.chmod(0o755)
    completed = subprocess.run(
        ["bash", "-c", result["slurm_script"]],
        cwd=workdir,
        capture_output=True,
        text=True,
        env={**os.environ, "SLURM_JOB_ID": "1234", "PATH": str(bindir) + ":" + os.environ["PATH"]},
    )
    assert (completed.returncode == 0) is (damage == "normal"), completed.stderr
    assert (workdir / "EXECUTED").exists() is (damage == "normal")
    assert not (outside / "1234").exists()


@pytest.mark.parametrize("route", ["#p hf/sto-3g sp Output=WFN", "#p hf/sto-3g sp\n Output=WFX"])
def test_gaussian_explicit_output_cannot_escape_task(daily, route):
    module, args, workdir = daily
    text = _INPUT.replace("#p hf/sto-3g sp", route) + "/outside/task.wfx\n\n"
    (workdir / "water.gjf").write_text(text)
    assert (
        "daily_explicit_output_requires_specialized_path"
        in module.daily_gaussian_submit(args)["blockers"]
    )


def test_gaussian_output_in_title_does_not_block_normal_task(daily):
    module, args, workdir = daily
    (workdir / "water.gjf").write_text(_INPUT.replace("Water", "Water output comparison"))
    assert module.daily_gaussian_submit(args)["status"] == "planned"


@pytest.mark.parametrize("integer", ["0", "+1", "-2"])
def test_gaussian_daily_rejects_ambiguous_integer_first_coordinate_without_rewriting(
    daily, integer
):
    module, args, workdir = daily
    source = workdir / "water.gjf"
    text = _INPUT.replace("O 0.0 0.0 0.0", f"O {integer} 0.0 0.0")
    source.write_text(text)
    result = module.daily_gaussian_submit(args)
    assert "gaussian_cartesian_first_coordinate_requires_float" in result["blockers"]
    assert "0.0 or 1e-3" in result["input_audit"]["geometry_hint"]
    assert source.read_text() == text


@pytest.mark.parametrize("coordinate", ["1e-3", "-2E+1", "0.0", ".5", "1."])
def test_gaussian_daily_accepts_explicit_float_and_exponent_coordinates(daily, coordinate):
    module, args, workdir = daily
    (workdir / "water.gjf").write_text(_INPUT.replace("O 0.0 0.0 0.0", f"O {coordinate} 0.0 0.0"))
    result = module.daily_gaussian_submit(args)
    assert result["status"] == "planned", result


def test_gaussian_daily_preview_exposes_exact_checked_input_identity(daily):
    import hashlib

    module, args, workdir = daily
    result = module.daily_gaussian_submit(args)
    assert result["can_submit"], result
    assert (
        result["input_identity"]["water.gjf"]["sha256"]
        == hashlib.sha256((workdir / "water.gjf").read_bytes()).hexdigest()
    )
