from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module

pytest_plugins = ["test_daily_project_flow"]


def task_tool(server, name, executor):
    from project_host import project_task_tools

    return next(
        tool.handler
        for tool in project_task_tools(executor)
        if tool.name == "chem_compute_project_" + name
    )


def seed(args, *, job=True):
    from project_tasks import save_task_event

    workdir = Path(args["project_root"]) / "03_计算" / "Cu111_static_01"
    workdir.mkdir(parents=True, exist_ok=True)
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


def test_calculation_identity_survives_operations_and_changes_with_recorded_inputs(project):
    _, args, _ = project
    from project_tasks import latest_task, read_task_authority, save_task_event

    args = seed(args)
    first = latest_task(args)["calculation_id"]
    save_task_event(args, action="status", result={"status": "running", "run_id": "query.2"})
    assert latest_task(args)["calculation_id"] == first
    assert read_task_authority(args)["payload"]["calculation_id"] == first
    save_task_event(args, action="analyze", result={"status": "ok", "job_id": "124"})
    second = latest_task(args)["calculation_id"]
    assert second != first
    save_task_event(
        args,
        action="prepare",
        result={"status": "ok", "input_identity": {"INCAR": {"sha256": "b" * 64, "bytes": 1}}},
    )
    third = latest_task(args)["calculation_id"]
    assert third not in {first, second}
    save_task_event(
        {**args, "parameters": {"ENCUT": 520}}, action="prepare", result={"status": "ok"}
    )
    assert latest_task(args)["calculation_id"] != third


def test_projection_binds_exact_saved_event_even_if_a_later_call_finishes(project, monkeypatch):
    from project_host import project_task_call

    _, args, _ = project
    import project_tasks

    args = seed(args)
    original = project_tasks.save_task_event
    saved = []

    def interleaved(values, *, action, result, **kwargs):
        path = original(values, action=action, result=result, **kwargs)
        saved.append(project_tasks.read_task_record(path, values)["calculation_id"])
        original(values, action="status", result={"status": "running", "job_id": "999"})
        return path

    monkeypatch.setattr(project_tasks, "save_task_event", interleaved)

    @project_task_call
    def fake_project_analyze(values):
        return {"status": "ok", "run_id": "analysis.1"}

    result = fake_project_analyze({**args, "execute": True})
    assert result["calculation_id"] == saved[0]
    assert result["calculation_id"] != project_tasks.latest_task(args)["calculation_id"]
    projection = json.loads(
        (Path(args["project_root"]) / ".chem-compute/workbench/projection.json").read_text()
    )
    assert (
        projection["tasks"][0]["current_calculation_id"]
        == project_tasks.latest_task(args)["calculation_id"]
    )
    row = next(row for row in projection["raw_results"] if row["type"] == "operation_status")
    assert row["calculation_id"] == saved[0]


@pytest.mark.parametrize("execute", [False, True])
def test_task_preview_and_execution_restore_the_same_native_preparation_plan(
    project, monkeypatch, execute
):
    import project_tasks as tasks

    from chem_compute_ops import project_task_tracking as tracking

    _, args, _ = project
    plan = {
        "engine_adapter_version": "chem.compute.vasp.native.v1",
        "check": {"slurm_script_sha256": "a" * 64},
    }
    record = {"preparation_plan": plan, "job_ids": []}
    monkeypatch.setattr(tasks, "_task_authority_dsn", lambda: "postgresql://configured")
    hydrated_calls = []

    def hydrate(arguments, **_kwargs):
        hydrated_calls.append(arguments)
        return {**arguments, "_project_preparation_plan": plan}, record

    monkeypatch.setattr(tasks, "hydrate_task", hydrate)
    monkeypatch.setattr(tracking, "_reuse_submission", lambda *_, **__: None)
    # The tracking module imports the layout function at call time.
    import project_layout

    monkeypatch.setattr(project_layout, "bind_project_paths", lambda arguments, **_: arguments)
    monkeypatch.setattr(tracking, "_reserve_submission", lambda *_: object())
    monkeypatch.setattr(tracking, "_commit_execution_result", lambda _a, _b, result, *_: result)
    monkeypatch.setattr(tracking, "_register_monitor_result", lambda _a, _b, result, _c: result)
    monkeypatch.setattr(tracking, "_finish", lambda _action, _arguments, result: result)
    received = []

    def handler(arguments):
        received.append(arguments["_project_preparation_plan"])
        return {"status": "planned"}

    tracking.project_task_call(handler, action_name="submit")(
        {
            **args,
            "execute": execute,
            "reviewed_slurm_script": "#!/bin/bash\n#SBATCH --partition=compute\n",
            "reviewed_slurm_script_sha256": "b" * 64,
        }
    )

    assert len(hydrated_calls) == 1
    assert received == [plan]


def test_inflight_analysis_cannot_inherit_a_concurrent_new_job(project):
    _, args, _ = project
    from project_host import project_task_call
    from project_tasks import latest_task, save_task_event

    args = seed(args)

    @project_task_call
    def fake_project_analyze(values):
        save_task_event(values, action="submit", result={"status": "submitted", "job_id": "999"})
        return {"status": "ok", "analysis_result": {"energy_ev": -10}}

    result = fake_project_analyze({**args, "execute": True})
    assert result["recording_error"] == "task_context_changed_during_operation"
    assert result["workbench_projection_error"] == "task_record_not_committed"
    assert "calculation_id" not in result
    assert latest_task(args)["job_ids"] == ["999"]


def test_new_session_status_restores_engine_target_job_and_input_context(project, monkeypatch):
    server, args, _ = project
    args = seed(args)
    seen = []
    monkeypatch.setattr(
        load_mcp_module('mcp_project_observation'),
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


def test_status_with_only_task_id_restores_project_root_for_scheduler_observation(project, monkeypatch):
    server, args, _ = project
    args = seed(args)
    from project_tasks import latest_task

    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", args["project_root"])
    monkeypatch.setattr(
        load_mcp_module('mcp_project_observation'),
        "chem_compute_real_run_status",
        lambda values: {"status": "ok", "scheduler_observation": {"status": "pending"}},
    )
    result = server.chem_compute_project_status(
        {"task_id": args["task_id"], "execute": True, "include_progress": False}
    )
    assert result["project_root"] == args["project_root"]
    assert result["task_id"] == args["task_id"]
    (Path(args["workdir"]) / "INCAR").write_text("NSW=999")
    server.chem_compute_project_status(
        {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    )
    assert latest_task(args)["input_identity"]["INCAR"]["text"].startswith("NSW = 0")


def test_prepare_revision_restores_original_goal_and_next_action(project, monkeypatch):
    server, args, evidence = project
    from project_tasks import latest_task

    digest = "a" * 64

    def prepare(values, **kwargs):
        return (
            {"status": "planned"},
            {"input_identity": {"POSCAR": {"sha256": digest, "bytes": 128}}},
            None,
        )

    monkeypatch.setattr(load_mcp_module("mcp_project_preparation"), "_project_facade_vasp_prepare", prepare)
    intent = {
        "goal": "修正输入后继续提交纯 Cu 与修饰 Cu 优化",
        "deliverables": ["Slurm 作业号"],
        "stop_after": "submitted",
        "stop_conditions": ["两个模型已提交"],
        "review_questions": ["核对底部四层固定掩码"],
    }
    tools = server.build_tools("compute")

    def call(name, values):
        outcome = server.invoke_mcp_tool("compute", "chem_compute_project_" + name, tools, values)
        assert outcome["call_status"] == "ok", outcome.get("error") or outcome
        return outcome["payload"]

    key = {"project_root": args["project_root"], "task_id": args["task_id"]}
    first = call("prepare", {**args, "execute": True, "task_intent": intent})
    assert first["task_card"]["input_revision"] == 1
    digest = "b" * 64
    corrected = call(
        "prepare", {**key, "engine": "vasp", "execute": True, "input_revision_reason": "清理速度段"}
    )
    assert corrected["task_card"]["next_action"] == "submit"
    latest = latest_task(key)
    assert latest["input_revision_change"] == {
        "reason": "清理速度段",
        "affected_stage": "prepare",
        "next_action": "submit",
        "files": {"POSCAR": {"previous_sha256": "a" * 64, "sha256": "b" * 64}},
    }

    # Rebuild public tool instances and verify that this lookup performs no writes.
    fresh_server = load_chem_mcp_server()
    events = set((evidence / "daily-tasks" / args["task_id"]).glob("*.json"))
    recovered = fresh_server.invoke_mcp_tool(
        "compute", "chem_compute_project_tasks", fresh_server.build_tools("compute"), key
    )
    assert recovered["call_status"] == "ok", recovered
    recovery = recovered["payload"]["task"]
    assert set((evidence / "daily-tasks" / args["task_id"]).glob("*.json")) == events
    assert recovery["task_id"] == args["task_id"]
    assert recovery["stage"] == "prepared"
    assert recovery["next_action"] == "submit"
    assert recovery["input_revision"] == 2
    assert recovery["job_ids"] == []
    assert all(recovery[field] == value for field, value in intent.items())
    assert recovery["authorization_scope"]["target"] == args["target"]

    submit_calls = []

    def submit(values, **kwargs):
        submit_calls.append(values)
        return {"status": "submitted", "job_id": "123"}

    monkeypatch.setattr(load_mcp_module("mcp_project_submission"), "_project_facade_daily_submit", submit)
    submitted = call("submit", {**key, "engine": "vasp", "execute": True})
    assert submitted["task_card"]["stage"] == "submitted"
    assert submitted["task_card"]["next_action"] == "done"
    assert submitted["task_card"]["input_revision"] == 2
    assert submitted["task_card"]["job_ids"] == ["123"]
    assert len(submit_calls) == 1
    assert call("prepare", {**key, "engine": "vasp", "execute": True})["blockers"] == [
        "task_submission_requires_reconciliation"
    ]
    assert latest_task(key)["job_ids"] == ["123"]


def test_submit_reconciliation_block_uses_project_facade_output_contract(project):
    server, args, _ = project
    args = seed(args, job=False)
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_submit",
        server.build_tools("compute"),
        {**args, "execute": True},
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    payload = result["payload"]
    assert payload["contract_version"] == "chem.mcp.project-facade.v1"
    assert payload["action"] == "submit"
    assert payload["status"] == "uncertain"
    assert payload["execution_mode"] == "assist"
    assert payload["execution_performed"] is False
    assert "task_submission_requires_reconciliation" in payload["blockers"]
    assert payload["details"]["job_ids"] == []


def test_explicit_task_intent_update_overrides_old_goal_and_omission_preserves_it(project):
    _, args, _ = project
    from project_tasks import latest_task, save_task_event

    old_intent = {"goal": "旧目标", "deliverables": ["旧交付物"], "stop_after": "submitted"}
    new_intent = {"goal": "修正后的目标", "deliverables": ["新交付物"], "stop_after": "collected"}

    save_task_event(
        {**args, "task_intent": old_intent},
        action="status",
        result={"status": "running"},
    )
    save_task_event(
        {**args, "task_intent": new_intent},
        action="status",
        result={"status": "running"},
    )
    assert latest_task(args)["task_intent"] == new_intent

    save_task_event(args, action="status", result={"status": "running"})
    assert latest_task(args)["task_intent"] == new_intent


def test_blocked_scientific_assessment_restores_review_action(project):
    _, args, _ = project
    args = seed(args)

    from project_tasks import latest_task, save_task_event, task_recovery_card

    save_task_event(
        args,
        action="assess",
        result={"status": "blocked", "blockers": ["scientific_assessment_failed"]},
    )

    recovery = task_recovery_card(latest_task(args))

    assert recovery["stage"] == "submitted"
    assert recovery["next_action"] == "review"


@pytest.mark.parametrize(
    ("scheduler_state", "terminal", "stage", "next_action"),
    [
        ("COMPLETED", True, "completed", "collect"),
        ("FAILED", True, "failed", "review"),
        ("CANCELLED", True, "cancelled", "review"),
        ("TIMEOUT", True, "timeout", "review"),
        ("RUNNING", False, "running", "monitor"),
    ],
)
def test_ssh_fallback_scheduler_state_persists_and_restores_action(
    project, scheduler_state, terminal, stage, next_action
):
    _, args, _ = project
    args = seed(args)

    from project_tasks import latest_task, save_task_event, task_recovery_card

    save_task_event(
        args,
        action="record_ssh_fallback",
        result={
            "status": "observed",
            "job_id": "123",
            "scheduler_terminal_confirmed": terminal,
            "ssh_fallback_execution": {
                "execution_source": "ssh_fallback",
                "scheduler_state": scheduler_state,
            },
        },
    )

    saved = latest_task(args)
    assert saved["scheduler_terminal_confirmed"] is terminal
    recovery = task_recovery_card(saved)
    assert recovery["stage"] == stage
    assert recovery["next_action"] == next_action


@pytest.mark.parametrize(
    ("scheduler_state", "terminal", "stage", "next_action"),
    [
        ("COMPLETED", True, "completed", "collect"),
        ("FAILED", True, "failed", "review"),
        ("NODE_FAIL", True, "failed", "review"),
        ("BOOT_FAIL", True, "failed", "review"),
        ("OUT_OF_MEMORY", True, "failed", "review"),
        ("PREEMPTED", True, "failed", "review"),
        ("TIMEOUT", True, "timeout", "review"),
        ("DEADLINE", True, "timeout", "review"),
        ("CANCELLED", True, "cancelled", "review"),
        ("PENDING", False, "submitted", "monitor"),
    ],
)
def test_reconcile_accounting_state_persists_and_restores_action(
    project, scheduler_state, terminal, stage, next_action
):
    _, args, _ = project
    args = seed(args)

    from project_tasks import latest_task, save_task_event, task_recovery_card

    save_task_event(
        args,
        action="reconcile",
        result={
            "status": "observed",
            "job_ids": ["123"],
            "matching_active_job_ids": [],
            "scheduler_terminal_confirmed": terminal,
            "accounting": {"123": {"state": scheduler_state, "exit_code": "1:0"}},
        },
    )

    saved = latest_task(args)
    assert saved["scheduler_terminal_confirmed"] is terminal
    recovery = task_recovery_card(saved)
    assert recovery["stage"] == stage
    assert recovery["next_action"] == next_action


def test_terminal_scheduler_observation_is_not_cleared_by_later_running_read(project):
    _, args, _ = project
    from project_tasks import latest_task, save_task_event, task_recovery_card

    args = seed(args)
    save_task_event(
        args,
        action="reconcile",
        result={
            "status": "observed",
            "job_ids": ["123"],
            "scheduler_terminal_confirmed": True,
            "accounting": {"123": {"state": "COMPLETED", "exit_code": "0:0"}},
        },
    )
    save_task_event(
        args,
        action="status",
        result={
            "status": "running",
            "job_ids": ["123"],
            "scheduler_terminal_confirmed": False,
        },
    )

    saved = latest_task(args)
    assert saved["scheduler_terminal_confirmed"] is True
    assert task_recovery_card(saved)["stage"] == "completed"


@pytest.mark.parametrize("terminal_stage", ["failed", "timeout", "cancelled"])
def test_failed_terminal_scheduler_observation_is_not_cleared_by_later_running_read(
    project, terminal_stage
):
    _, args, _ = project
    from project_tasks import latest_task, save_task_event, task_recovery_card

    args = seed(args)
    save_task_event(
        args,
        action="reconcile",
        result={
            "status": "observed",
            "job_ids": ["123"],
            "scheduler_terminal_confirmed": True,
            "accounting": {"123": {"state": terminal_stage.upper(), "exit_code": "1:0"}},
        },
    )
    save_task_event(
        args,
        action="status",
        result={
            "status": "running",
            "job_ids": ["123"],
            "scheduler_terminal_confirmed": False,
        },
    )

    saved = latest_task(args)
    assert saved["scheduler_terminal_confirmed"] is True
    assert task_recovery_card(saved)["stage"] == terminal_stage


def test_read_only_observation_cannot_clear_pending_submission(project, monkeypatch):
    server, args, _ = project
    from project_tasks import latest_task

    args = seed(args, job=False)
    monkeypatch.setattr(load_mcp_module('mcp_project_observation'), "chem_compute_real_run_status", lambda _: {"status": "unknown"})
    response = server.chem_compute_project_status({**args, "execute": True})
    assert latest_task(args)["submission_uncertain"] is True
    assert response["task_card"]["next_action"] == "reconcile"


def test_submit_does_not_use_prepare_record_revised_after_hydration(project, monkeypatch):
    server, args, evidence = project
    import project_tasks

    save_event = project_tasks.save_task_event
    save_event(args, action="prepare", result={"status": "planned"})

    def revise_before_intent(values, *, action, result, **kwargs):
        if action == "submit_intent":
            save_event(
                {**values, "remote_workdir": args["remote_workdir"] + "-new"},
                action="prepare", result={"status": "planned"},
            )
        return save_event(values, action=action, result=result, **kwargs)

    monkeypatch.setattr(project_tasks, "save_task_event", revise_before_intent)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit",
        lambda *a, **k: pytest.fail("stale plan reached submit"),
    )

    result = server.chem_compute_project_submit({**args, "execute": True})

    assert result["blockers"] == ["task_context_changed_during_operation"]
    assert project_tasks.latest_task(args)["context"]["remote_workdir"].endswith("-new")
    assert not (evidence / "daily-tasks" / args["task_id"] / "submit-reservation").exists()


def test_compact_hook_resumes_only_tasks_from_its_own_codex_session(project, monkeypatch):
    server, args, evidence = project
    from project_background import sdk_monitor_thread_binding
    from project_tasks import save_task_event

    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "_project_facade_vasp_prepare",
        lambda *a, **k: ({"status": "planned"}, {}, None),
    )
    fresh_tools = server.build_tools("compute")
    app = SimpleNamespace(request_context=SimpleNamespace(meta={"threadId": "compact.session"}))
    prepared = anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool,
        app,
        "compute",
        fresh_tools,
        "chem_compute_project_prepare",
        {**args, "execute": True, "task_intent": {"goal": "this text stays in the task record"}},
    )
    assert prepared.structuredContent["task_card"]["next_action"] == "submit"
    with sdk_monitor_thread_binding("different.session"):
        save_task_event(
            {**args, "task_id": "other-task"},
            action="submit",
            result={"status": "submitted", "job_id": "456"},
        )

    before = set(evidence.rglob("*.json"))
    output = anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool,
        app,
        "compute",
        fresh_tools,
        "chem_compute_project_tasks",
        {"project_root": args["project_root"], "view": "compact", "session_id": "compact.session"},
    ).structuredContent["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    cards = json.loads(output["additionalContext"].removeprefix("Chem Compute 持久任务恢复 "))
    assert len(cards) == 1
    assert cards[0]["task_id"] == args["task_id"]
    assert cards[0]["stage"] == "prepared"
    assert cards[0]["next_action"] == "submit"
    assert cards[0]["input_revision"] == 0
    assert cards[0]["job_ids"] == []
    assert cards[0]["input_identity"] == {}
    assert set(evidence.rglob("*.json")) == before


def test_recovery_card_contains_short_input_identity(project):
    _, args, _ = project
    args = seed(args)
    from project_tasks import latest_task, task_recovery_card

    identity = task_recovery_card(latest_task(args))["input_identity"]
    assert set(identity) == {"INCAR", "POSCAR"}
    assert all(
        set(details) == {"sha256", "bytes"}
        and len(details["sha256"]) == 64
        for details in identity.values()
    )


def test_context_conflict_cannot_redirect_existing_task(project):
    server, args, _ = project
    seed(args)
    result = server.chem_compute_project_status(
        {**args, "target": "another-cluster", "execute": True}
    )
    assert result["blockers"] == ["task_context_conflict:target"]


def test_interrupted_submission_keeps_durable_intent_and_blocks_replay(project):
    _, args, _ = project
    from project_host import project_task_call
    from project_tasks import latest_task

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
    from project_host import project_task_call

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


def test_daily_task_authority_round_trip_redacts_context_and_survives_new_store(project):
    _, args, _evidence = project
    from project_tasks import read_task_authority, save_task_event, task_directory

    save_task_event(
        args,
        action="status",
        result={
            "status": "running",
            "job_id": "123",
            "input_identity": {
                "INCAR": {
                    "sha256": "a" * 64,
                    "bytes": 18,
                    "text": "secret-like input text must not enter authority",
                }
            },
        },
    )

    authority = read_task_authority(args)
    assert authority is not None
    assert authority["revision"] >= 1
    payload = authority["payload"]
    assert payload["status"] == "running"
    assert payload["job_ids"] == ["123"]
    assert payload["input_identity"] == {"INCAR": {"sha256": "a" * 64, "bytes": 18}}
    assert "remote_workdir" not in payload
    assert "text" not in payload["input_identity"]["INCAR"]
    task_path, _ = task_directory(args)
    if not os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_DSN"):
        # SQLite is the default backend; PostgreSQL keeps no local database file.
        assert (task_path.parent / "authority.sqlite3").is_file()

    restored = read_task_authority({**args})
    assert restored == authority


def test_authority_rebuilds_a_clean_workbench_projection(project):
    _, args, _evidence = project
    from project_tasks import save_task_event

    save_task_event(
        {**args, "engine": "vasp", "task_family": "static"},
        action="status",
        result={"status": "running", "job_id": "123"},
    )
    rebuild = task_tool(_, "rebuild_projection", lambda **_kwargs: pytest.fail("no remote call"))

    result = rebuild({"project_root": args["project_root"]})

    assert result["status"] == "ok"
    assert result["projection_is_derived"] is True
    from chem_compute_ops.workbench_projection import ResearchWorkbenchProjection

    projection_path = Path(args["project_root"]) / ".chem-compute" / "workbench" / "projection.json"
    projection = ResearchWorkbenchProjection.model_validate_json(
        projection_path.read_text(encoding="utf-8")
    )
    assert projection.projection_state == "live"
    assert projection.tasks[0].task_id == "vasp:daily-1"
    assert projection.tasks[0].stages[0].status == "running"


def test_failure_explanation_survives_authority_rebuild_without_raw_diagnostics(project):
    _, args, _evidence = project
    from chem_compute_ops.workbench_projection import (
        ResearchWorkbenchProjection,
        rebuild_project_projection_from_authority,
    )
    from project_tasks import read_task_authority, save_task_event

    save_task_event(
        {**args, "engine": "md"},
        action="status",
        result={
            "status": "failed",
            "job_id": "123",
            "scheduler_terminal_confirmed": True,
            "blockers": ["scheduler_failure"],
            "warnings": ["/scratch/private output token=secret"],
            "next_actions": ["核查续算文件"],
            "qualification_ceiling": "engineering_validation",
            "details": {
                "failure_diagnosis": {
                    "schema_version": "chem.compute.md.failure-diagnosis.v1",
                    "job_id": "123",
                    "observations": [
                        {"code": "gromacs_segmentation_fault", "message": "secret raw log"}
                    ],
                    "logs": [{"status": "observed", "truncated": True}],
                    "expected_log_count": 3,
                    "log_observation": "scheduler_workdir_conflict",
                }
            },
        },
    )

    authority = read_task_authority(args)
    assert authority is not None
    payload = authority["payload"]
    assert payload["blockers"] == ["scheduler_failure"]
    assert payload["warnings"] == ["[path] output token=[redacted]"]
    assert payload["next_actions"] == ["核查续算文件"]
    assert payload["qualification_ceiling"] == "not_qualified"
    diagnosis = payload["failure_diagnosis"]
    assert diagnosis["observations"] == [{"code": "gromacs_segmentation_fault"}]
    assert diagnosis["logs"] == [{"status": "observed", "truncated": True}]
    assert "secret" not in json.dumps(payload, ensure_ascii=False)

    path = rebuild_project_projection_from_authority(
        project_root=args["project_root"], authority_records=[authority]
    )
    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    task = projection.tasks[0]
    stage = task.stages[0]
    assert task.status == "failed"
    assert task.needs_attention is True
    assert stage.blockers == ["scheduler_failure"]
    assert stage.result_note is not None
    assert "段错误" in " ".join(stage.result_note.findings)
    assert "末尾" in " ".join(stage.result_note.findings)
    assert projection.qualification_ceiling == "not_qualified"
    assert "secret" not in path.read_text(encoding="utf-8")


def test_assessment_from_untrusted_output_origin_cannot_raise_authority_qualification(project):
    _, args, _evidence = project
    from project_tasks import latest_task, read_task_authority, save_task_event

    args = seed(args)
    save_task_event(
        args,
        action="assess",
        result={
            "status": "accepted",
            "scientific_qualification_passed": True,
            "qualification_ceiling": "engineering_validation",
            "publication_ready": False,
            "output_origin": "fixture",
        },
    )

    record = latest_task(args)
    authority = read_task_authority(args)
    assert authority is not None
    assert record["assessment"] is None
    assert record["qualification_ceiling"] == "not_qualified"
    assert record["scientific_qualification_passed"] is False
    assert record["publication_ready"] is False
    assert record["lifecycle_stage"] != "scientifically_qualified"
    assert authority["payload"]["qualification_ceiling"] == "not_qualified"
    assert authority["payload"]["scientific_qualification_passed"] is False
    assert authority["payload"]["assessment"] is None


def test_non_vasp_assessment_cannot_raise_authority_qualification(project):
    _, args, _evidence = project
    from project_tasks import latest_task, read_task_authority, save_task_event

    args = seed({**args, "engine": "gaussian"})
    save_task_event(
        args,
        action="assess",
        result={
            "status": "accepted",
            "scientific_qualification_passed": True,
            "qualification_ceiling": "engineering_validation",
            "publication_ready": False,
            "output_origin": "collected",
        },
    )

    record = latest_task(args)
    authority = read_task_authority(args)
    assert authority is not None
    assert record["assessment"] is None
    assert record["qualification_ceiling"] == "not_qualified"
    assert authority["payload"]["assessment"] is None


def test_status_event_cannot_raise_qualification_without_persisted_assessment(project):
    _, args, _evidence = project
    from project_tasks import latest_task, read_task_authority, save_task_event

    args = seed(args)
    save_task_event(
        args,
        action="status",
        result={
            "status": "completed",
            "scientific_qualification_passed": True,
            "qualification_ceiling": "engineering_validation",
            "publication_ready": False,
            "output_origin": "collected",
        },
    )

    record = latest_task(args)
    authority = read_task_authority(args)
    assert authority is not None
    assert record["assessment"] is None
    assert record["qualification_ceiling"] == "not_qualified"
    assert record["scientific_qualification_passed"] is False
    assert record["publication_ready"] is False
    assert record["lifecycle_stage"] != "scientifically_qualified"
    assert authority["payload"]["qualification_ceiling"] == "not_qualified"
    assert authority["payload"]["scientific_qualification_passed"] is False
    assert authority["payload"]["assessment"] is None


@pytest.mark.parametrize("failure_code", ["scheduler_boot_failure", "vasp_launcher_missing"])
def test_cluster_environment_failure_is_persisted_as_review_without_retry(project, failure_code):
    _, args, _evidence = project
    from chem_compute_ops.workbench_result_notes import build_status_note
    from project_tasks import latest_task, read_task_authority, save_task_event, task_recovery_card

    diagnosis = {
        "schema_version": "chem.compute.vasp.failure-diagnosis.v1",
        "job_id": "123",
        "observations": [{"code": failure_code, "source": "scheduler", "certainty": "observed"}],
        "logs": [],
        "expected_log_count": 3,
        "failure_domain": "cluster_environment",
        "retry_performed": False,
        "root_cause_confirmed": False,
    }
    save_task_event(
        args,
        action="status",
        result={
            "status": "failed",
            "job_id": "123",
            "scheduler_terminal_confirmed": True,
            "failure_diagnosis": diagnosis,
        },
    )

    saved = latest_task(args)
    assert saved["failure_diagnosis"]["observations"] == [{"code": failure_code}]
    assert saved["failure_diagnosis"]["failure_domain"] == "cluster_environment"
    assert saved["failure_diagnosis"].get("retry_performed") is None
    recovery = task_recovery_card(saved)
    assert recovery["failure_domain"] == "cluster_environment"
    assert recovery["failure_codes"] == [failure_code]
    assert recovery["next_action"] == "review"

    note = build_status_note(
        status="failed",
        diagnosis=diagnosis,
        job_id="123",
        source_id="status:test",
        recorded_at="2026-11-26T00:00:00Z",
    )
    assert [item.code for item in note.diagnostics] == [failure_code]
    assert "不直接" in " ".join(note.next_actions)
    if failure_code == "vasp_launcher_missing":
        actions = " ".join(note.next_actions)
        assert "授权范围内选择可用节点" in actions
        assert "同一输入快照重新准备并提交" in actions
        assert "MCP 不自动盲重投" in actions
    assert "不触发重投" in note.use_limit

    authority = read_task_authority(args)
    assert authority is not None
    assert authority["payload"]["failure_diagnosis"]["observations"] == [
        {"code": failure_code}
    ]


def test_stale_daily_task_event_cannot_replace_newer_authority(project):
    _, args, _ = project
    from project_tasks import _persist_task_authority, read_task_authority, save_task_event

    save_task_event(args, action="status", result={"status": "completed", "job_id": "123"})
    current = read_task_authority(args)
    assert current is not None
    stale = {
        "project_root_sha256": current["payload"]["project_root_sha256"],
        "task_id": args["task_id"],
        "event_id": "stale-event",
        "recorded_at_ns": current["payload"]["event_recorded_at_ns"] - 1,
        "action": "status",
        "status": "running",
        "context": {"engine": "vasp", "backend": "remote", "task_family": "static"},
        "job_ids": ["999"],
        "input_identity": {},
    }

    outcome = _persist_task_authority(args, stale)
    assert outcome["status"] == "superseded"
    assert read_task_authority(args)["payload"]["status"] == "completed"
    assert read_task_authority(args)["payload"]["job_ids"] == ["123"]


def test_failed_authority_commit_never_restores_uncommitted_event(project, monkeypatch):
    _, args, _ = project
    import project_tasks

    monkeypatch.setattr(
        project_tasks,
        "_persist_task_authority",
        lambda *_, **__: (_ for _ in ()).throw(OSError("disk failure")),
    )
    with pytest.raises(OSError, match="disk failure"):
        project_tasks.save_task_event(args, action="status", result={"status": "running"})
    assert project_tasks.latest_task(args) is None
    directory, _ = project_tasks.task_directory(args)
    assert not list(directory.glob("*.json"))


def test_failed_followup_keeps_last_committed_event(project, monkeypatch):
    _, args, _ = project
    import project_tasks

    project_tasks.save_task_event(
        args, action="status", result={"status": "running", "job_id": "123"}
    )
    committed = project_tasks.latest_task(args)

    def fail(*_, **__):
        raise OSError("disk failure")

    monkeypatch.setattr(project_tasks, "_persist_task_authority", fail)
    with pytest.raises(OSError):
        project_tasks.save_task_event(args, action="status", result={"status": "completed"})
    assert project_tasks.latest_task(args) == committed


def test_committed_database_payload_integrity_is_checked(project):
    _, args, _ = project
    import sqlite3

    from project_tasks import _task_authority_database, latest_task, save_task_event

    save_task_event(args, action="status", result={"status": "running"})
    with sqlite3.connect(_task_authority_database(args)) as connection:
        connection.execute(
            "update durable_state_records set payload_json = replace(payload_json, 'running', 'failed')"
        )
    with pytest.raises(ValueError, match="integrity"):
        latest_task(args)


def test_same_named_tasks_in_two_projects_share_evidence_safely(project):
    server, args, _ = project
    from project_tasks import latest_task, save_task_event

    other = Path(args["project_root"]).with_name("another-project")
    other.mkdir()
    other_args = {**args, "project_root": str(other)}
    a = save_task_event(args, action="status", result={"status": "running", "job_id": "123"})
    b = save_task_event(
        other_args, action="status", result={"status": "completed", "job_id": "456"}
    )
    assert Path(a).parent != Path(b).parent
    assert latest_task(args)["job_ids"] == ["123"]
    assert latest_task(other_args)["job_ids"] == ["456"]
    listing = task_tool(server, "tasks", lambda **_: pytest.fail("no remote call"))
    assert [r["job_ids"] for r in listing({"project_root": args["project_root"]})["tasks"]] == [
        ["123"]
    ]


def test_concurrent_writes_and_fresh_process_readback(project, tmp_path):
    _, args, _ = project
    import project_tasks

    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(
            pool.map(
                lambda i: project_tasks.save_task_event(
                    args, action="status", result={"status": "running", "job_id": str(i + 100)}
                ),
                range(12),
            )
        )
    records = [project_tasks.read_task_record(path, args) for path in paths]
    newest = max(records, key=lambda record: record["recorded_at_ns"])
    assert project_tasks.latest_task(args) == newest
    assert len({record["recorded_at_ns"] for record in records}) == 12
    probe = tmp_path / "authority_probe.py"
    probe.write_text(
        "import json,sys\nfrom project_tasks import latest_task\nprint(json.dumps(latest_task({'project_root':sys.argv[1], 'task_id':sys.argv[2]})['job_ids']))\n"
    )
    env = dict(os.environ)
    # The child process needs the MCP tools and every workspace package source.
    repo = Path(__file__).resolve().parents[3]
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(repo / "tools" / "mcp"),
            *(str(src) for src in sorted((repo / "packages").glob("*/src"))),
            env.get("PYTHONPATH", ""),
        ]
    )
    result = subprocess.run(
        [sys.executable, str(probe), args["project_root"], args["task_id"]],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout) == newest["job_ids"]

    writer = tmp_path / "authority_writer.py"
    writer.write_text(
        "import sys\nfrom project_tasks import save_task_event\nfor i in range(3):\n save_task_event({'project_root':sys.argv[1], 'task_id':sys.argv[2]}, action='status', result={'status':'running','job_id':sys.argv[3]})\n"
    )
    children = [
        subprocess.Popen(
            [sys.executable, str(writer), args["project_root"], args["task_id"], str(i + 200)],
            env=env,
            cwd=tmp_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for i in range(2)
    ]
    for child in children:
        _, stderr = child.communicate(timeout=30)
        assert child.returncode == 0, stderr
    directory, _ = project_tasks.task_directory(args)
    assert not list(directory.glob("*.json"))
    events = project_tasks._task_authority_store(args, read_only=True).read_history(
        project_tasks._task_authority_key(args)
    )
    assert 14 <= len(events) <= 18
    assert project_tasks.latest_task(args)["job_ids"] in (["200"], ["201"])


@pytest.mark.parametrize("with_authority", [False, True])
def test_legacy_event_can_upgrade_to_hash_bound_authority(project, with_authority):
    _, args, _ = project
    from project_tasks import (
        _persist_task_authority,
        latest_task,
        read_task_authority,
        save_task_event,
        task_directory,
    )

    directory, project_root = task_directory(args)
    directory.mkdir(parents=True)
    event = {
        "task_id": args["task_id"],
        "project_root": str(project_root),
        "event_id": "a" * 32,
        "recorded_at_ns": 1,
        "context": {"engine": "vasp"},
        "action": "status",
        "status": "running",
        "job_ids": ["123"],
    }
    (directory / f"{1:020d}-{'a' * 32}.json").write_text(json.dumps(event))
    if with_authority:
        _persist_task_authority(args, event)
    assert latest_task(args)["job_ids"] == ["123"]
    save_task_event(args, action="status", result={"status": "completed"})
    assert read_task_authority(args)["payload"]["record"]["status"] == "completed"
    assert latest_task(args)["status"] == "completed"


def test_project_task_projection_failure_does_not_change_operation_outcome(project, monkeypatch):
    _, args, _ = project
    from project_host import project_task_call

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


def test_batch_cancel_isolates_missing_task_and_skips_running_jobs(project):
    server, args, _ = project
    args = seed(args)
    from servers.authorization import authorization_create_project_lease

    lease = authorization_create_project_lease({
        **args, "engines": ["vasp"], "allowed_operations": ["cancel"],
        "resource_budget": "nodes<=1; ntasks<=2", "walltime_budget": "00:02:00",
        "ttl_seconds": 600,
    })
    assert lease["status"] == "ok"
    calls = []

    def executor(**values):
        calls.append(values)
        return {"status": "completed", "stdout": "SKIPPED_NOT_PENDING\n"}

    result = task_tool(server, "cancel", executor)({
        "project_root": args["project_root"], "execute": True, "only_pending": True,
        "tasks": [
            {"task_id": "missing", "job_id": "999"},
            {"task_id": args["task_id"], "job_id": "123"},
        ],
    })
    assert result["status"] == "partial"
    assert [row["status"] for row in result["tasks"]] == ["blocked", "skipped"]
    assert result["side_effects_executed"] is False
    assert len(calls) == 1
    assert "--state=PENDING" in calls[0]["remote_command"]
    assert "JOB_OWNER_OR_WORKDIR_MISMATCH" in calls[0]["remote_command"]


def test_recovery_uses_new_directory_and_hash_verified_original_inputs(project):
    from project_tasks import latest_task

    server, args, _ = project
    args = seed({**args, "scheduler_workdir": args["remote_root"] + "/array-control"})
    recover = task_tool(server, "recover", lambda **kw: pytest.fail("recovery never submits"))
    result = recover(
        {
            **args,
            "new_task_id": "retry-1",
            "new_remote_workdir": "/scratch/project/calculations/Cu111_static_02",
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
                "new_remote_workdir": "/scratch/project/calculations/Cu111_static_02",
                "execute": True,
            }
        )["status"]
        == "inputs_recovered"
    )
    (Path(args["workdir"]) / "POSCAR").write_text("changed")
    assert recover(
        {
            **args,
            "new_task_id": "retry-2",
            "new_remote_workdir": "/scratch/project/calculations/Cu111_static_03",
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
            "stdout": "WORKDIR=/scratch/project/calculations/Cu111_static_01\n123|/scratch/project/calculations/Cu111_static_01\nLOCK_JOB=123\n",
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

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate)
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
