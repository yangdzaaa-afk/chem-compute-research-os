from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

import pytest

pytest_plugins = ["test_daily_project_flow", "test_vasp_daily"]


def tool(name, executor, facade=None):
    from project_tasks import project_task_tools

    return next(
        t.handler
        for t in project_task_tools(executor, facade=facade)
        if t.name == "chem_compute_project_" + name
    )


def test_busy_nodes_queue_and_launcher_is_explicit(daily, monkeypatch):
    module, args, _, _ = daily
    monkeypatch.setattr(
        module.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a: (
            [
                {"node": "n1", "cpus": 52, "state": "allocated", "eligible_partitions": ["short"]},
                {"node": "n2", "cpus": 52, "state": "mixed", "eligible_partitions": ["short"]},
            ],
            [],
            {"node_status": {"status": "completed"}, "queue": {"status": "completed"}},
        ),
    )
    result = module.daily_vasp_submit({**args, "launcher": "mpirun", "authorized_nodes": ["n1"]})
    assert result["can_submit"], result
    assert "mpirun -np 2 vasp_std" in result["slurm_script"]
    assert "#SBATCH --exclude=n2" in result["slurm_script"]
    assert "#SBATCH --nodelist" not in result["slurm_script"]


@pytest.mark.parametrize(
    "changes,blocker",
    [
        ({"launcher": "srun; rm"}, "launcher_must_be_srun_or_mpirun"),
        ({"scheduler_dependency": "afterok:1\ncommand"}, "scheduler_dependency_invalid"),
        ({"array": "0-3%2"}, "array_requires_independent_task_workdirs_use_project_batch"),
    ],
)
def test_scheduler_options_cannot_be_silently_ignored(daily, changes, blocker):
    module, args, _, _ = daily
    assert blocker in module.daily_vasp_submit({**args, **changes})["blockers"]


def queue_dependency(tmp_path, rows, cap=2, requested=1):
    from chem_compute_core.slurm_queue import project_queue_guard

    guard = project_queue_guard(str(tmp_path), cap, requested)
    # Execute the exact cluster-compatible Python program embedded in the guard.
    command = shlex.split(guard[-1].split(" | ", 1)[1].removesuffix(")"))
    result = subprocess.run(
        [sys.executable, *command[1:]], input=rows, text=True, capture_output=True
    )
    return result


def test_project_queue_limits_total_nodes_and_includes_legacy_jobs(tmp_path):
    rows = "\n".join(f"{i}|{tmp_path}/legacy-{i}|1" for i in range(1, 5)) + "\n"
    result = queue_dependency(tmp_path, rows)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "afterany:1:2:3"
    assert queue_dependency(tmp_path, rows, requested=2).stdout.strip() == "afterany:1:2:3:4"
    assert queue_dependency(tmp_path, f"1|{tmp_path}-other/task|99\n").stdout.strip() == ""


def test_project_queue_rejects_incomplete_own_queue_evidence(tmp_path):
    assert queue_dependency(tmp_path, f"1_[1-3]|{tmp_path}/task|1\n").returncode != 0
    assert queue_dependency(tmp_path, f"1|{tmp_path}/task|unknown\n").returncode != 0


def test_project_queue_counts_jobs_running_at_project_root(tmp_path):
    result = queue_dependency(tmp_path, f"1|{tmp_path}|1\n", cap=1)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "afterany:1"


@pytest.mark.parametrize(
    "owner,path,accepted",
    [
        ("me", "/scratch/project/daily-1", True),
        ("other", "/scratch/project/daily-1", False),
        ("me", "/scratch/project/other", False),
    ],
)
def test_existing_ssh_job_adoption_checks_owner_and_exact_path(project, owner, path, accepted):
    _, args, _ = project

    def executor(**kwargs):
        return {
            "status": "completed",
            "stdout": f"OWNER=me\nWORKDIR={args['remote_workdir']}\n123|{owner}|{path}|RUNNING\n",
        }

    result = tool("adopt", executor)({**args, "job_id": "123", "execute": True})
    assert (result["status"] == "adopted") is accepted
    if accepted:
        from project_tasks import latest_task

        assert latest_task(args)["job_ids"] == ["123"]
        assert not result["history_is_authorization"]


def test_remote_only_potcar_staging_is_scoped_and_hash_verified(project, monkeypatch, tmp_path):
    _, args, _ = project
    import project_vasp

    root = tmp_path / "remote"
    root.mkdir()
    (root / "potential").write_text("test fixture; no licensed potential\n")
    local = Path(args["project_root"]) / "inputs"
    local.mkdir()
    for name in ("POSCAR", "INCAR", "KPOINTS"):
        (local / name).write_text(name + "\n")
    values = {
        **args,
        "remote_root": str(root),
        "remote_workdir": str(root / "fresh"),
        "local_bundle_dir": str(local),
        "remote_input_sources": {"POTCAR": str(root / "potential")},
        "execute": True,
    }

    def mutation(arguments, executor, command, **kwargs):
        p = subprocess.run(["bash", "-c", command], text=True, capture_output=True)
        return {
            "status": "completed" if p.returncode == 0 else "failed",
            "stdout": p.stdout,
            "stderr": p.stderr,
        }

    # macOS lacks GNU readlink -m; stage itself is validated against GNU backend in live smoke.
    preview = project_vasp.stage_remote_inputs({**values, "execute": False}, None)
    assert (
        "POTCAR" in preview["remote_command"]
        and "sha256sum --status -c" in preview["remote_command"]
    )
    monkeypatch.setattr(project_vasp, "mutation", mutation)
    with pytest.raises(ValueError, match="outside_project"):
        project_vasp.stage_remote_inputs(
            {**values, "remote_input_sources": {"POTCAR": "/other/POTCAR"}}, None
        )


def test_public_batch_requires_independent_task_directories(project):
    _, args, _ = project
    result = tool("batch", None, facade={})({**args, "tasks": [args, args]})
    assert result["status"] == "blocked"


def test_public_prepare_accepts_cluster_only_potcar_and_runs_preflight(project, monkeypatch):
    import project_vasp
    from servers import vasp_daily

    server, args, _ = project
    seen = []
    monkeypatch.setattr(
        project_vasp,
        "stage_remote_inputs",
        lambda values, executor: (
            seen.append(values) or {"status": "prepared", "readback_verified": True}
        ),
    )
    monkeypatch.setattr(
        vasp_daily,
        "daily_vasp_submit",
        lambda values: {"status": "planned", "can_submit": True, "blockers": []},
    )
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_prepare",
        server.build_tools("compute"),
        {
            **args,
            "remote_input_sources": {"POTCAR": "/scratch/project/reference/POTCAR"},
            "launcher": "mpirun",
            "execute": True,
        },
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    assert seen[0]["launcher"] == "mpirun"
    assert not result["payload"].get("blockers"), result


def test_public_tools_are_discoverable_in_assist_mode(project):
    server, _, _ = project
    names = set(server.build_tools("compute"))
    assert {
        "chem_compute_project_adopt",
        "chem_compute_project_advance",
        "chem_compute_project_free_energy",
        "chem_compute_project_batch",
    } <= names
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_route",
        server.build_tools("compute"),
        {},
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result


def scientific_source(args):
    from project_tasks import save_task_event

    path = Path(args["project_root"]) / args["task_id"]
    path.mkdir()
    geometry = "H\n1\n10 0 0\n0 10 0\n0 0 10\nH\n1\nSelective dynamics\nCartesian\n0 0 0 T T T\n"
    for name in ("POSCAR", "CONTCAR"):
        (path / name).write_text(geometry)
    (path / "OUTCAR").write_text(
        "Iteration 1( 1)\nEDIFF is reached\nTOTAL-FORCE\n---\n0 0 0 .04 0 0\n\nreached required accuracy\nGeneral timing and accounting informations\n"
    )
    (path / "INCAR").write_text("NSW=800\nIBRION=2\nISTART=0\nICHARG=2\n")
    for name in ("KPOINTS", "POTCAR"):
        (path / name).write_text("fixture\n")
    args = {
        **args,
        "workdir": str(path),
        "scientific_spec": {
            "method_profile": "test",
            "method_version": "1",
            "force_threshold_ev_per_ang": 0.05,
        },
    }
    save_task_event(args, action="submit_intent", result={"status": "submitted", "job_id": "123"})
    return args, path


def test_advance_prepares_and_submits_only_after_independent_science_gate(project):
    _, args, _ = project
    args, path = scientific_source(args)
    calls = []
    facade = {
        "prepare": lambda values: calls.append(("prepare", values)) or {"status": "prepared"},
        "submit": lambda values: (
            calls.append(("submit", values)) or {"status": "submitted", "submit_executed": True}
        ),
    }
    values = {
        **args,
        "new_task_id": "static-next",
        "new_remote_workdir": "/scratch/project/static-next",
        "execute": True,
        "submit_next": True,
        "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
    }
    result = tool("advance", None, facade)(values)
    assert result["submission_performed"], result
    assert [action for action, _ in calls] == ["prepare", "submit"]
    assert calls[-1][1]["scheduler_dependency"] == "afterok:123"
    assert calls[-1][1]["scientific_spec"] == args["scientific_spec"]
    assert (Path(args["project_root"]) / "static-next" / "POSCAR").read_text() == (
        path / "CONTCAR"
    ).read_text()


def test_advance_failed_science_creates_no_next_task(project):
    _, args, _ = project
    args, path = scientific_source(args)
    (path / "OUTCAR").write_text("incomplete calculation\n")
    result = tool("advance", None)(
        {
            **args,
            "new_task_id": "blocked-next",
            "new_remote_workdir": "/scratch/project/blocked-next",
            "execute": True,
        }
    )
    assert result["status"] == "blocked"
    assert not (Path(args["project_root"]) / "blocked-next").exists()


def test_reusing_accepted_terminal_source_does_not_depend_on_retired_slurm_id(project):
    from project_tasks import save_task_event

    _, args, _ = project
    args, _ = scientific_source(args)
    save_task_event(
        args,
        action="reconcile",
        result={"status": "observed", "scheduler_terminal_confirmed": True},
    )
    result = tool("advance", None)(
        {
            **args,
            "new_task_id": "historical-static",
            "new_remote_workdir": "/scratch/project/historical-static",
            "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
        }
    )
    assert result["status"] == "planned", result
    assert "scheduler_dependency" not in result["next_task"]


def test_geometry_recovery_uses_contcar_and_preserves_source(project, monkeypatch):
    import base64

    import project_vasp
    from servers import vasp

    _, args, _ = project
    args, path = scientific_source(args)
    monkeypatch.setattr(
        vasp, "vasp_validate_input_set", lambda _: {"status": "ok", "snapshot_workdir": str(path)}
    )
    staged = []
    monkeypatch.setattr(
        project_vasp,
        "stage_remote_inputs",
        lambda values, executor: staged.append(values) or {"status": "planned"},
    )

    def executor(**kwargs):
        return {
            "status": "completed",
            "stdout": base64.b64encode((path / "CONTCAR").read_bytes()).decode(),
        }

    result = tool("recover", executor)(
        {
            **args,
            "recovery_mode": "final_geometry",
            "new_task_id": "restart",
            "new_remote_workdir": "/scratch/project/restart",
        }
    )
    assert result["status"] == "planned", result
    assert staged[0]["remote_input_sources"]["POSCAR"] == args["remote_workdir"] + "/CONTCAR"
    assert staged[0]["expected_remote_hashes"]["POSCAR"]


def test_project_concurrency_limit_comes_from_lease_not_call(project):
    from servers.authorization import (
        authorization_create_project_lease,
        issue_project_operation_ticket,
        validate_authorization_ticket_scope,
    )

    _, args, _ = project
    lease = authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=2; ntasks<=104",
            "walltime_budget": "01:00:00",
            "max_concurrent_nodes": 1,
            "ttl_seconds": 600,
        }
    )
    derived = issue_project_operation_ticket(
        {**args, "project_lease_path": lease["lease_path"], "max_concurrent_nodes": 99},
        action="submit_canonical_vasp_task",
        engine="vasp",
        operation="submit",
        target=args["target"],
        remote_paths=[args["remote_workdir"]],
    )
    from servers.authorization import project_authorization_scope

    with project_authorization_scope(args["project_root"]):
        checked = validate_authorization_ticket_scope(
            ticket_path=derived["ticket_path"],
            command_candidates=["submit_canonical_vasp_task"],
            target=args["target"],
            remote_paths=[args["remote_workdir"]],
            resources=args["resources"],
        )
    assert checked["status"] == "authorized", checked
    assert checked["resource_limits"]["max_concurrent_nodes"] == 1
