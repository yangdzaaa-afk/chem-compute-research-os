from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import time
from pathlib import Path

import pytest

pytest_plugins = ["test_daily_project_flow", "test_vasp_daily"]


def test_native_array_dispatch_has_separate_directories_and_startup_hashes(project, tmp_path):
    from project_array import render_array

    entries = []
    for i in range(2):
        path = tmp_path / str(i)
        path.mkdir()
        (path / "INCAR").write_text("test input")
        entries.append(
            (
                {"remote_root": str(tmp_path), "remote_workdir": str(path)},
                {
                    "slurm_script": f"#!/bin/bash\n#SBATCH --nodes=1\nset -euo pipefail\ncd '{path}'\nprintf ran > result\n",
                    "input_identity": {
                        "INCAR": {"sha256": hashlib.sha256(b"test input").hexdigest()}
                    },
                    "protected_outputs": ["result"],
                },
            )
        )
    script, _ = render_array(entries, 1)
    assert "#SBATCH --array=0-1%1" in script
    for index in (0, 1):
        outcome = subprocess.run(
            ["bash", "-c", script],
            env={**os.environ, "SLURM_ARRAY_TASK_ID": str(index)},
            capture_output=True,
        )
        assert outcome.returncode == 0, outcome.stderr
        assert (tmp_path / str(index) / "result").read_text() == "ran"
    assert (
        subprocess.run(
            ["bash", "-c", script],
            env={**os.environ, "SLURM_ARRAY_TASK_ID": "9"},
            capture_output=True,
        ).returncode
        != 0
    )
    (tmp_path / "0" / "result").unlink()
    (tmp_path / "0" / "INCAR").write_text("tampered")
    assert (
        subprocess.run(
            ["bash", "-c", script],
            env={**os.environ, "SLURM_ARRAY_TASK_ID": "0"},
            capture_output=True,
        ).returncode
        != 0
    )
    assert not (tmp_path / "0" / "result").exists()


def initial_task(args):
    from project_tasks import save_task_event

    root = Path(args["project_root"]) / args["task_id"]
    root.mkdir()
    for name in ("INCAR", "POSCAR", "KPOINTS"):
        (root / name).write_text(name)
    args = {**args, "workdir": str(root)}
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    return args


def worker_state(args):
    return {
        "deadline": time.time() + 60,
        "status": "running",
        "branches": [
            {
                "context": args,
                "index": 0,
                "status": "waiting",
                "stages": [
                    {
                        "task_id": args["task_id"],
                        "remote_workdir": args["remote_workdir"],
                        "stage": "relax",
                    },
                    {
                        "task_id": "next",
                        "remote_workdir": args["remote_root"] + "/next",
                        "stage": "static",
                        "stage_incar_overrides": {"IBRION": -1},
                    },
                ],
            }
        ],
    }


def observation(state="COMPLETED", exit_code="0:0"):
    return {
        "status": "observed",
        "scheduler_terminal_confirmed": True,
        "accounting": {"123": {"state": state, "exit_code": exit_code}},
    }


def test_worker_advances_completed_branch_and_never_repeats_after_crash(project, tmp_path):
    from project_tasks import save_task_event
    from project_worker import tick

    _, args, _ = project
    args = initial_task(args)
    args["scheduler_workdir"] = args["remote_root"] + "/array-control"
    state = worker_state(args)
    calls = []

    def collect(values):
        path = Path(values["local_dir"])
        path.mkdir(parents=True)
        for name in ("INCAR", "POSCAR", "KPOINTS"):
            (path / name).write_text(name)
        return {"status": "collected"}

    def advance(values):
        calls.append(values)
        save_task_event(
            {**args, "task_id": "next", "remote_workdir": args["remote_root"] + "/next"},
            action="submit",
            result={"status": "submitted", "job_id": "124"},
        )
        return {"submission_performed": True}

    updated = tick(
        tmp_path,
        state,
        {"collect": collect},
        {"reconcile": lambda _: observation(), "advance": advance},
    )
    assert updated["branches"][0]["index"] == 1
    assert len(calls) == 1
    state["branches"][0].update(index=0, status="advancing")
    tick(tmp_path, state, {}, {})
    assert state["branches"][0]["index"] == 1
    assert len(calls) == 1


def test_worker_restores_current_stage_remote_hashes_instead_of_branch_initial_hashes(
    project, tmp_path
):
    from project_tasks import save_task_event
    from project_worker import tick

    _, args, _ = project
    old_hashes = {"POTCAR": "a" * 64}
    current_hashes = {"POTCAR": "b" * 64, "CHGCAR": "c" * 64}
    args = initial_task({**args, "expected_remote_hashes": old_hashes})
    current = {
        **args,
        "task_id": "next",
        "remote_workdir": args["remote_root"] + "/next",
        "expected_remote_hashes": current_hashes,
    }
    save_task_event(current, action="submit", result={"status": "submitted", "job_id": "124"})
    state = worker_state(args)
    source = tmp_path / "already-collected-current-stage"
    source.mkdir()
    state["branches"][0].update(index=1, source_dir=str(source))
    observed = []

    def reconcile(values):
        observed.append(("reconcile", dict(values)))
        return {
            **observation(),
            "accounting": {"124": {"state": "COMPLETED", "exit_code": "0:0"}},
        }

    def assess(values):
        observed.append(("assess", dict(values)))
        return {"status": "accepted"}

    updated = tick(tmp_path, state, {}, {"reconcile": reconcile, "vasp_assess": assess})
    assert updated["status"] == "completed"
    assert [name for name, _ in observed] == ["reconcile", "assess"]
    for _, values in observed:
        assert values["task_id"] == "next"
        assert values["job_id"] == "124"
        assert values["expected_remote_hashes"] == current_hashes
    assert state["branches"][0]["context"]["expected_remote_hashes"] == old_hashes


@pytest.mark.parametrize("scheduler,code", [("FAILED", "1:0"), ("COMPLETED", "1:0")])
def test_worker_failed_job_blocks_only_its_branch(project, tmp_path, scheduler, code):
    from project_worker import tick

    _, args, _ = project
    args = initial_task(args)
    state = worker_state(args)
    tick(tmp_path, state, {}, {"reconcile": lambda _: observation(scheduler, code)})
    assert state["status"] == "finished_with_blocks"
    assert state["branches"][0]["error"] == "upstream_scheduler_failed"


def test_worker_stop_and_deadline_perform_no_operations(tmp_path):
    from project_worker import tick

    state = {"deadline": time.time() - 1, "branches": []}
    assert tick(tmp_path, state, {}, {})["status"] == "expired"
    (tmp_path / "stop").touch()
    assert tick(tmp_path, state, {}, {})["status"] == "stopped"


def test_workflow_control_and_detached_process_exit_after_parent_session(project):
    from project_worker import workflow_control, workflow_directory

    _, args, _ = project
    args = initial_task(args)
    request = {
        **args,
        "workflow_id": "bounded",
        "max_seconds": 1,
        "poll_seconds": 1,
        "execute": True,
        "branches": [
            {
                "stages": [
                    {
                        "task_id": args["task_id"],
                        "remote_workdir": args["remote_workdir"],
                        "stage": "static",
                    }
                ]
            }
        ],
    }
    created = workflow_control({**request, "action": "create"})
    assert created["status"] == "created"
    directory = workflow_directory(request)
    state = json.loads((directory / "state.json").read_text())
    state["deadline"] = time.time() + 0.1
    (directory / "state.json").write_text(json.dumps(state))
    result = workflow_control({**request, "action": "start"})
    assert result["status"] == "started"
    # The child is bounded and starts its own session; no SSH occurs after expiry.
    end = time.time() + 15
    while time.time() < end:
        status = workflow_control({**request, "action": "status"})["workflow"]["status"]
        if status == "expired":
            break
        time.sleep(0.1)
    assert status == "expired", (directory / "worker.log").read_text()


def test_restart_inputs_are_allowed_only_with_verified_hashes(daily):
    module, args, _, _ = daily
    # Existing output protection cannot be disabled merely by naming a checkpoint.
    result = module.daily_vasp_submit(
        {**args, "restart_identity": {"WAVECAR": {"sha256": "a" * 64}}}
    )
    assert "restart_checkpoint_identity_changed:WAVECAR" in result["blockers"]


def test_shared_submit_transport_uses_its_actual_signature(daily, monkeypatch):
    import inspect

    from chem_mcp_shared import run_remote_process
    from daily_execution import submit_daily_script

    signature = inspect.signature(run_remote_process)

    def executor(**values):
        signature.bind(**values)
        return {"status": "completed", "stdout": "456\n"}

    result = submit_daily_script(
        target="test-cluster",
        workdir="/scratch/project/next",
        remote_root="/scratch/project",
        script="#!/bin/bash\nset -euo pipefail\ntrue\n",
        input_hashes={},
        protected_outputs=[],
        timeout_seconds=30,
        executor=executor,
    )
    assert result["job_id"] == "456"


def test_daily_automation_never_downgrades_controlled_mode(project):
    from project_array import submit_project_array
    from project_worker import workflow_control

    _, args, _ = project
    with pytest.raises(ValueError, match="controlled_daily_automation_not_supported"):
        submit_project_array({**args, "execution_mode": "controlled"}, None, {})
    with pytest.raises(ValueError, match="controlled_daily_automation_not_supported"):
        workflow_control(
            {
                **args,
                "workflow_id": "controlled",
                "action": "create",
                "execution_mode": "controlled",
            }
        )


def test_array_uses_real_scoped_tickets_and_strict_transport_signature(project, monkeypatch):
    import project_background
    from project_array import submit_project_array
    from project_tasks import latest_task
    from servers import authorization, vasp_daily

    _, args, _ = project
    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "engines": ["vasp"],
            "allowed_operations": ["prepare", "submit"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "max_concurrent_nodes": 1,
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    monitor_calls = []

    def register_monitor(monitor_arguments, result):
        monitor_calls.append((dict(monitor_arguments), dict(result)))
        return {
            "status": "registered",
            "monitor_id": "monitor.array",
            "thread_id": "thread.array",
        }

    monkeypatch.setattr(project_background, "register_submission_monitor", register_monitor)
    values = {
        **args,
        "project_lease_path": lease["lease_path"],
        "execute": True,
        "background_monitor": True,
        "codex_thread_id": "thread.array",
        "array_concurrency": 1,
        "array_workdir": args["remote_root"] + "/control",
        "tasks": [
            {"task_id": "a", "remote_workdir": args["remote_root"] + "/a"},
            {"task_id": "b", "remote_workdir": args["remote_root"] + "/b"},
        ],
    }

    def preview(request, *, render_only):
        assert render_only
        checked = authorization.validate_authorization_ticket_scope(
            ticket_path=request["authorization_ticket_path"],
            command_candidates=["submit_canonical_vasp_task"],
            target=request["target"],
            remote_paths=[request["workdir"]],
            resources=request["resources"],
            expected_artifacts=["OUTCAR", "OSZICAR", "vasprun.xml", "CONTCAR"],
        )
        assert checked["status"] == "authorized", checked
        return {
            "can_submit": True,
            "authorization": checked,
            "input_identity": {"INCAR": {"sha256": "a" * 64}},
            "slurm_script": "#!/bin/bash\n#SBATCH --nodes=1\nset -euo pipefail\ntrue\n",
        }

    def executor(
        *, target, remote_command, timeout_seconds, tool_id, side_effect_level, expected_outputs
    ):
        return {"status": "completed", "stdout": "999\n" if tool_id == "sbatch" else ""}

    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", preview)
    result = submit_project_array(values, executor, {"prepare": lambda _: {"status": "prepared"}})
    assert result["submission_performed"], result
    assert [row["job_id"] for row in result["tasks"]] == ["999_0", "999_1"]
    assert len(monitor_calls) == 1
    monitor_arguments, monitor_result = monitor_calls[0]
    assert monitor_arguments["codex_thread_id"] == "thread.array"
    assert monitor_result["job_ids"] == ["999_0", "999_1"]
    assert monitor_arguments["task_record_path"] == result["task_record_paths"][0]
    assert monitor_arguments["task_refs"] == result["task_record_paths"]
    assert monitor_result["task_record_paths"] == result["task_record_paths"]
    assert result["background_monitor"]["monitor_id"] == "monitor.array"
    assert latest_task({**args, "task_id": "a"})["job_ids"] == ["999_0"]
    assert (
        latest_task({**args, "task_id": "a"})["background_monitor"]["monitor_id"]
        == "monitor.array"
    )
    assert (
        latest_task({**args, "task_id": "b"})["background_monitor"]["monitor_id"]
        == "monitor.array"
    )

    def raise_register_monitor(_monitor_arguments, _result):
        raise RuntimeError("monitor start failed")

    monkeypatch.setattr(
        project_background, "register_submission_monitor", raise_register_monitor
    )
    failed_registration = submit_project_array(
        {
            **values,
            "array_workdir": args["remote_root"] + "/control-second",
            "tasks": [
                {"task_id": "c", "remote_workdir": args["remote_root"] + "/c"},
                {"task_id": "d", "remote_workdir": args["remote_root"] + "/d"},
            ],
        },
        executor,
        {"prepare": lambda _: {"status": "prepared"}},
    )
    assert failed_registration["submission_performed"] is True
    assert failed_registration["background_monitor"]["status"] == "failed"
    assert failed_registration["background_monitor"]["submission_preserved"] is True
    assert [row["job_id"] for row in failed_registration["tasks"]] == ["999_0", "999_1"]


def test_array_reconcile_and_cancel_bind_only_recorded_child(project):
    from project_tasks import project_task_tools, save_task_event
    from servers.authorization import authorization_create_project_lease

    _, args, _ = project
    args = initial_task({**args, "scheduler_workdir": args["remote_root"] + "/control"})
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "999_1"})
    calls = []

    def executor(**values):
        calls.append(values)
        return {
            "status": "completed",
            "stdout": "WORKDIR="
            + args["remote_workdir"]
            + "\n"
            + "999_0|"
            + args["scheduler_workdir"]
            + "\n"
            + "ACCOUNT|999_1|COMPLETED|0:0\n",
        }

    tools = {
        tool.name.removeprefix("chem_compute_project_"): tool.handler
        for tool in project_task_tools(executor)
    }
    result = tools["reconcile"]({**args, "execute": True})
    assert result["scheduler_terminal_confirmed"]
    assert not result["matching_active_job_ids"]
    assert "JobID%64" in calls[0]["remote_command"]
    assert tools["cancel"]({**args, "job_id": "999", "execute": True})["status"] == "blocked"
    assert len(calls) == 1
    lease = authorization_create_project_lease(
        {
            **args,
            "engines": ["vasp"],
            "allowed_operations": ["cancel"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    assert lease["status"] == "ok"
    assert tools["cancel"]({**args, "execute": True})["status"] == "cancel_requested"
    assert "job='999_1'" in shlex.split(calls[-1]["remote_command"])[2]
    assert args["scheduler_workdir"] in calls[-1]["remote_command"]


def test_array_uncertain_task_stops_before_preparation_or_remote_calls(project):
    from project_array import submit_project_array
    from project_tasks import save_task_event

    _, args, _ = project
    save_task_event(args, action="submit_intent", result={"submission_uncertain": True})
    with pytest.raises(ValueError, match="already_submitted_or_uncertain"):
        submit_project_array(
            {
                **args,
                "execute": True,
                "array_concurrency": 1,
                "tasks": [{"task_id": args["task_id"]}],
            },
            lambda **values: pytest.fail("no remote call after uncertain submit"),
            {"prepare": lambda values: pytest.fail("no preparation after uncertain submit")},
        )


@pytest.mark.parametrize("active", [False, True])
def test_array_lost_reply_recovers_exact_child_from_control_lock(project, active):
    from project_tasks import latest_task, project_task_tools, save_task_event

    _, args, _ = project
    args = {**args, "scheduler_workdir": args["remote_root"] + "/control", "array_task_index": 1}
    save_task_event(args, action="submit_intent", result={"submission_uncertain": True})

    def executor(**values):
        assert (
            args["scheduler_workdir"] + "/.chem-compute-daily-submit.lock/job-id"
            in values["remote_command"]
        )
        return {
            "status": "completed",
            "stdout": "WORKDIR="
            + args["remote_workdir"]
            + "\nLOCK_JOB=999_1\n999_0|"
            + args["scheduler_workdir"]
            + "\n"
            + (
                "999_1|" + args["scheduler_workdir"] + "\n"
                if active
                else "ACCOUNT|999_1|COMPLETED|0:0\n"
            ),
        }

    reconcile = next(
        t.handler
        for t in project_task_tools(executor)
        if t.name == "chem_compute_project_reconcile"
    )
    result = reconcile({**args, "execute": True})
    assert result["job_ids"] == ["999_1"]
    assert result["scheduler_terminal_confirmed"] is not active
    assert not latest_task(args)["submission_uncertain"]
    assert latest_task(args)["job_ids"] == ["999_1"]


def test_worker_rechecks_revoked_lease_at_successor_submission(project, tmp_path):
    from project_worker import tick
    from servers.authorization import (
        authorization_create_project_lease,
        authorization_revoke_project_lease,
    )

    server, args, _ = project
    args = initial_task(args)
    lease = authorization_create_project_lease(
        {
            **args,
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    args["project_lease_path"] = lease["lease_path"]
    state = worker_state(args)
    authorization_revoke_project_lease(
        {**args, "lease_path": lease["lease_path"], "reason": "test"}
    )

    def collect(values):
        path = Path(values["local_dir"])
        path.mkdir(parents=True)
        for name in ("INCAR", "POSCAR", "KPOINTS"):
            (path / name).write_text(name)
        return {"status": "collected"}

    def advance(values):
        return server.chem_compute_project_submit(
            {
                **args,
                "execute": True,
                "task_id": values["new_task_id"],
                "remote_workdir": values["new_remote_workdir"],
            }
        )

    tick(
        tmp_path,
        state,
        {"collect": collect},
        {"reconcile": lambda values: observation(), "advance": advance},
    )
    branch = state["branches"][0]
    assert branch["status"] == "blocked"
    assert "project_lease_revoked" in branch["last_advance"]["blockers"]
    assert not branch["last_advance"]["execution_performed"]


@pytest.mark.parametrize("filename", ["INCAR", "POSCAR", "KPOINTS", "POTCAR"])
def test_checkpoint_input_changes_are_rejected_before_submission(daily, filename):
    module, args, workdir, snapshot = daily
    (workdir / "WAVECAR").write_bytes(b"checkpoint")
    digest = hashlib.sha256(b"checkpoint").hexdigest()
    snapshot["remote"]["files"].append({"name": "WAVECAR", "sha256": digest})
    binding = {
        row["name"]: row["sha256"]
        for row in snapshot["remote"]["files"]
        if row["name"] != "WAVECAR"
    }
    binding[filename] = "0" * 64
    result = module.daily_vasp_submit(
        {
            **args,
            "restart_identity": {
                "WAVECAR": {
                    "sha256": digest,
                    "target_input_sha256": binding,
                }
            },
        }
    )
    assert "restart_target_inputs_changed:WAVECAR" in result["blockers"]
    assert not result.get("submit_executed")
