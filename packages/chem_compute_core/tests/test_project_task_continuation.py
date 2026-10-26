from __future__ import annotations

from pathlib import Path

import pytest

pytest_plugins = ["test_daily_project_flow"]


def task_tool(server, name, executor):
    from project_tasks import project_task_tools

    return next(
        tool.handler
        for tool in project_task_tools(executor)
        if tool.name == "chem_compute_project_" + name
    )


def seed(args, *, job=True):
    from project_tasks import save_task_event

    workdir = Path(args["project_root"]) / args["task_id"]
    workdir.mkdir(exist_ok=True)
    (workdir / "INCAR").write_text("NSW = 0\nEDIFF = 1E-6\n")
    (workdir / "POSCAR").write_text("original geometry")
    args = {**args, "workdir": str(workdir)}
    save_task_event(
        args,
        action="submit_intent",
        result={"status": "submitted", "job_id": "123"}
        if job
        else {"status": "started", "submission_uncertain": True},
    )
    return args


def test_new_session_status_restores_engine_target_job_and_input_context(project, monkeypatch):
    server, args, _ = project
    args = seed(args)
    seen = []
    monkeypatch.setattr(
        server,
        "chem_compute_real_run_status",
        lambda values: seen.append(values) or {"status": "ok"},
    )
    result = server.chem_compute_project_status(
        {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    )
    assert result["context_restored"]
    assert seen[0]["job_ids"] == ["123"] and seen[0]["target"] == args["target"]
    from project_tasks import latest_task

    assert latest_task(args)["input_identity"]["INCAR"]["text"].startswith("NSW = 0")
    (Path(args["workdir"]) / "INCAR").write_text("NSW=999")
    server.chem_compute_project_status(
        {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    )
    assert latest_task(args)["input_identity"]["INCAR"]["text"].startswith("NSW = 0")


def test_context_conflict_cannot_redirect_existing_task(project):
    server, args, _ = project
    seed(args)
    result = server.chem_compute_project_status(
        {**args, "target": "another-cluster", "execute": True}
    )
    assert result["blockers"] == ["task_context_conflict:target"]


def test_interrupted_submission_keeps_durable_intent_and_blocks_replay(project):
    _, args, _ = project
    from project_tasks import latest_task, project_task_call

    @project_task_call
    def fake_project_submit(arguments):
        raise RuntimeError("transport lost after submission")

    with pytest.raises(RuntimeError):
        fake_project_submit({**args, "execute": True})
    assert latest_task(args)["submission_uncertain"]
    result = fake_project_submit({**args, "execute": True})
    assert result["retry_permitted"] is False


def test_project_task_operation_updates_workbench_projection(project):
    _, args, _ = project
    from project_tasks import project_task_call

    @project_task_call
    def fake_project_analyze(arguments):
        assert arguments["project_root"] == args["project_root"]
        return {
            "status": "ok",
            "run_id": "run.project-task-test",
            "analysis_result": {"energy_ev": -4.25},
        }

    result = fake_project_analyze({**args, "execute": False})
    projection_path = Path(args["project_root"]) / ".chem-compute" / "workbench" / "projection.json"

    assert result["status"] == "ok"
    assert projection_path.is_file()
    from chem_compute_ops.workbench_projection import ResearchWorkbenchProjection

    projection = ResearchWorkbenchProjection.model_validate_json(
        projection_path.read_text(encoding="utf-8")
    )
    assert projection.tasks[0].task_id == "vasp:daily-1"
    assert projection.figures[0].series[0].points[0].y == -4.25


def test_project_task_projection_failure_does_not_change_operation_outcome(project, monkeypatch):
    _, args, _ = project
    from project_tasks import project_task_call

    from chem_compute_ops import workbench_projection

    @project_task_call
    def fake_project_status(arguments):
        return {"status": "running", "run_id": "run.status-test"}

    def fail_projection(**_kwargs):
        raise ValueError("existing_projection_invalid")

    monkeypatch.setattr(workbench_projection, "record_project_operation_result", fail_projection)
    result = fake_project_status({**args, "execute": False})

    assert result["status"] == "running"
    assert result["workbench_projection_error"] == "existing_projection_invalid"


@pytest.mark.parametrize("engine", ["vasp", "gaussian", "md", "ml"])
def test_cancel_revalidates_lease_and_binds_owner_and_exact_workdir(project, engine):
    server, args, _ = project
    args = seed({**args, "engine": engine})
    from servers.authorization import authorization_create_project_lease

    lease = authorization_create_project_lease(
        {
            **args,
            "engines": [engine],
            "allowed_operations": ["cancel"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    assert lease["status"] == "ok"
    calls = []

    def executor(**kw):
        calls.append(kw)
        return {"status": "completed", "stdout": ""}

    result = task_tool(server, "cancel", executor)(
        {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    )
    assert result["status"] == "cancel_requested", result
    command = calls[0]["remote_command"]
    assert "JOB_OWNER_OR_WORKDIR_MISMATCH" in command and "scancel" in command
    assert not result["scheduler_terminal_confirmed"]


def test_cancel_does_not_widen_existing_submit_only_lease(project):
    server, args, _ = project
    args = seed(args)
    from servers.authorization import authorization_create_project_lease

    authorization_create_project_lease(
        {
            **args,
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    result = task_tool(server, "cancel", lambda **kw: pytest.fail("must not cancel"))(
        {**args, "execute": True}
    )
    assert result["status"] != "cancel_requested"
    assert result["blockers"]


def test_recovery_uses_new_directory_and_hash_verified_original_inputs(project):
    from project_tasks import latest_task

    server, args, _ = project
    args = seed({**args, "scheduler_workdir": args["remote_root"] + "/array-control"})
    recover = task_tool(server, "recover", lambda **kw: pytest.fail("recovery never submits"))
    result = recover(
        {
            **args,
            "new_task_id": "retry-1",
            "new_remote_workdir": "/scratch/project/retry-1",
            "execute": True,
        }
    )
    assert result["status"] == "inputs_recovered", result
    assert not result["submission_performed"]
    assert "scheduler_workdir" not in latest_task({**args, "task_id": "retry-1"})["context"]
    assert (Path(result["workdir"]) / "POSCAR").read_text() == "original geometry"
    assert (
        recover(
            {
                **args,
                "new_task_id": "retry-1",
                "new_remote_workdir": "/scratch/project/retry-1",
                "execute": True,
            }
        )["status"]
        == "blocked"
    )
    (Path(args["workdir"]) / "POSCAR").write_text("changed")
    assert recover(
        {
            **args,
            "new_task_id": "retry-2",
            "new_remote_workdir": "/scratch/project/retry-2",
            "execute": True,
        }
    )["blockers"] == ["recovery_input_identity_changed"]


def test_uncertain_reconciliation_is_read_only_and_never_enables_retry(project):
    server, args, _ = project
    seed(args, job=False)

    def executor(**kw):
        assert kw["side_effect_level"] == "P3_remote_probe"
        assert "sbatch" not in kw["remote_command"] and "scancel" not in kw["remote_command"]
        return {
            "status": "completed",
            "stdout": "WORKDIR=/scratch/project/daily-1\n123|/scratch/project/daily-1\nLOCK_JOB=123\n",
        }

    result = task_tool(server, "reconcile", executor)({**args, "execute": True})
    assert result["matching_active_job_ids"] == ["123"]
    assert not result["retry_permitted"]


def test_saved_static_input_is_used_after_local_collection(project, monkeypatch):
    server, args, _ = project
    args = seed(args)
    output = Path(args["project_root"]) / "results"
    output.mkdir()
    captured = []
    original = server.lifecycle_delegate_tool

    def delegate(**kw):
        if kw.get("tool") == "vasp_diagnose_convergence":
            captured.append(kw["arguments"])
        return original(**kw)

    monkeypatch.setattr(server, "lifecycle_delegate_tool", delegate)
    server.chem_compute_project_analyze(
        {
            "project_root": args["project_root"],
            "task_id": args["task_id"],
            "backend": "local",
            "vasp_output_dir": str(output),
            "execute": True,
        }
    )
    assert captured[0]["task_type"] == "static"
    assert captured[0]["incar_text"] == "NSW = 0\nEDIFF = 1E-6\n"
