from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from chem_compute_ops.research_plan_store import ResearchPlanStore
from test_project_mcp_router import load_chem_mcp_server


@pytest.fixture
def entry(tmp_path, monkeypatch):
    server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    calls = []
    states = {"monitor": "running", "collect": "collected"}

    def invoke(_server, name, _tools, arguments, **_kwargs):
        stage = name.rsplit("_", 1)[-1]
        if stage == "status":
            stage = "monitor"
        calls.append((stage, dict(arguments)))
        return {
            "call_status": "ok",
            "payload": {
                "status": states.get(stage, "ok"),
                "job_id": "job-" + arguments.get("task_id", "fixture"),
                "scheduler_terminal_confirmed": stage == "monitor"
                and states.get(stage) == "completed",
                "side_effects_executed": stage in {"submit", "collect"},
            },
        }

    monkeypatch.setattr(server, "invoke_mcp_tool", invoke)
    args = {
        "research_question": "Compare adsorption energy on Cu surfaces.",
        "materials": ["cu.vasp"],
        "available_resources": {"project_root": str(tmp_path), "target": "test"},
        "execute": True,
    }
    return server, args, calls, states, ResearchPlanStore(tmp_path)


def _continue(entry, first, **overrides):
    server, args, *_ = entry
    return server.chem_compute_research_continue(
        {
            "project_root": args["available_resources"]["project_root"],
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
            **overrides,
        }
    )


def test_preview_execution_and_fresh_store_continue_share_identity(entry):
    server, args, calls, states, store = entry
    preview = server.chem_compute_research_orchestrate({**args, "execute": False})
    first = server.chem_compute_research_orchestrate(args)
    assert first["status"] == "waiting"
    assert first["plan_id"] == first["plan"]["plan_id"] == preview["plan"]["plan_id"]
    saved = ResearchPlanStore(store.project_root).read(first["plan_id"])
    assert saved["latest_receipt"]["resume_token"] == first["resume_token"]
    states["monitor"] = "completed"
    calls.clear()
    final = _continue(entry, first)
    assert final["status"] == "completed"
    assert [stage for stage, _ in calls] == ["monitor", "collect", "analyze"]
    assert all(arguments.get("execute") is True for _, arguments in calls)
    calls.clear()
    repeated = _continue(entry, first)
    assert repeated["status"] == "blocked"
    assert calls == []


def test_prepared_md_scope_survives_wait_and_resumes_without_submission_replay(entry):
    server, args, calls, states, store = entry
    args = {
        **args,
        "research_question": "Run classical molecular dynamics with GROMACS",
        "materials": [],
        "available_resources": {
            "project_root": str(store.project_root),
            "target": "test",
            "remote_workdir": "/isolated/md",
            "tpr_path": "short.tpr",
            "deffnm": "short",
            "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
            "module": "GROMACS/test",
            "analysis_kind": "energy",
            "analysis_source_path": "short.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
        },
    }
    first = server.chem_compute_research_orchestrate(args)
    assert first["status"] == "waiting"
    assert [stage for stage, _ in calls] == ["prepare", "submit", "monitor"]
    calls.clear()
    assert server.chem_compute_research_orchestrate(args)["status"] == "waiting"
    assert calls == []
    saved = ResearchPlanStore(store.project_root).read(first["plan_id"])
    assert saved["steps"][-1]["arguments"]["analysis_selection"] == "Potential"
    states["monitor"] = "completed"
    final = server.chem_compute_research_continue(
        {
            "project_root": str(store.project_root),
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
        }
    )
    assert final["status"] == "completed"
    assert [stage for stage, _ in calls] == ["monitor", "collect", "analyze"]
    assert calls[-1][1]["analysis_source_path"] == "short.edr"
    assert calls[-1][1]["analysis_selection"] == "Potential"
    assert final["publication_ready"] is False


def test_md_pending_slots_survive_redacted_plan_and_fresh_store(entry):
    server, args, calls, states, store = entry
    args = {
        **args,
        "research_question": "Run classical molecular dynamics with GROMACS",
        "materials": ["a/short.tpr", "b/short.tpr", "c/short.tpr"],
        "available_resources": {
            "project_root": str(store.project_root),
            "target": "test",
            "remote_workdir": "/isolated/md",
            "deffnm": "short",
            "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
        },
    }
    first = server.chem_compute_research_orchestrate(args)
    assert first["status"] == "waiting"
    assert [stage for stage, _ in calls] == ["prepare"] * 3 + ["submit", "monitor"]
    saved = ResearchPlanStore(store.project_root).read(first["plan_id"])
    assert set(saved["redacted_step_ids"]) == {"prepare-1", "prepare-2", "prepare-3"}
    calls.clear()
    states["monitor"] = "completed"
    final = server.chem_compute_research_continue(
        {
            "project_root": str(store.project_root),
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
        }
    )
    assert final["status"] == "completed", final.get("blockers")
    assert [stage for stage, _ in calls] == [
        "monitor",
        "collect",
        "submit",
        "monitor",
        "collect",
        "submit",
        "monitor",
        "collect",
    ]
    assert all("[redacted]" not in str(arguments) for _, arguments in calls)
    assert len({arguments["task_id"] for stage, arguments in calls if stage == "collect"}) == 3
    calls.clear()
    assert server.chem_compute_research_orchestrate(args)["status"] == "completed"
    assert calls == []


def test_repeated_execute_and_preview_preserve_progress_without_replay(entry):
    server, args, calls, _, store = entry
    first = server.chem_compute_research_orchestrate(args)
    before = store.read(first["plan_id"])
    calls.clear()
    repeated = server.chem_compute_research_orchestrate(args)
    assert repeated["status"] == "waiting"
    assert repeated["side_effects_executed"] is False
    assert calls == []
    server.chem_compute_research_orchestrate({**args, "execute": False})
    assert store.read(first["plan_id"]) == before


def test_continue_preview_does_not_call_tools_or_consume_token(entry):
    server, args, calls, _, store = entry
    first = server.chem_compute_research_orchestrate(args)
    calls.clear()
    before = store.read(first["plan_id"])
    result = _continue(entry, first, execute=False)
    assert result["status"] == "waiting"
    assert result["side_effects_executed"] is False
    assert calls == []
    assert store.read(first["plan_id"]) == before


@pytest.mark.parametrize("operation", ["write", "write_receipt"])
def test_initial_save_failure_prevents_every_project_tool(entry, monkeypatch, operation):
    server, args, calls, *_ = entry

    def fail(*_args, **_kwargs):
        raise OSError("simulated disk full")

    monkeypatch.setattr(ResearchPlanStore, operation, fail)
    result = server.chem_compute_research_orchestrate(args)
    assert result["status"] == "blocked"
    assert result["plan_persistence"]["recoverable"] is False
    assert calls == []


def test_preview_reports_save_error_but_still_returns_plan(entry, monkeypatch):
    server, args, calls, *_ = entry
    monkeypatch.setattr(ResearchPlanStore, "write", lambda *_: (_ for _ in ()).throw(OSError()))
    result = server.chem_compute_research_orchestrate({**args, "execute": False})
    assert result["status"] == "planned"
    assert result["plan"]["steps"]
    assert result["plan_persistence"]["recoverable"] is False
    assert calls == []


def test_uncertain_execution_is_not_automatically_repeated(entry):
    server, args, calls, _, store = entry
    preview = server.chem_compute_research_orchestrate({**args, "execute": False})
    plan_id = preview["plan"]["plan_id"]
    store.write_receipt(plan_id, {"status": "executing", "plan_id": plan_id})
    result = server.chem_compute_research_orchestrate(args)
    assert result["status"] == "blocked"
    assert "research_execution_requires_reconciliation" in result["blockers"]
    assert calls == []


def test_waiting_token_is_rotated_and_only_current_steps_count_as_side_effects(entry):
    server, args, calls, *_ = entry
    first = server.chem_compute_research_orchestrate(args)
    calls.clear()
    second = _continue(entry, first)
    assert second["status"] == "waiting"
    assert second["resume_token"] != first["resume_token"]
    assert second["side_effects_executed"] is False
    assert [stage for stage, _ in calls] == ["monitor"]
    calls.clear()
    assert _continue(entry, first)["status"] == "blocked"
    assert calls == []


def test_two_callers_with_one_token_advance_only_once(entry, monkeypatch):
    server, args, calls, states, _ = entry
    first = server.chem_compute_research_orchestrate(args)
    states["monitor"] = "completed"
    calls.clear()
    entered, release = Event(), Event()
    invoke = server.invoke_mcp_tool

    def bounded_invoke(*invoke_args, **kwargs):
        if invoke_args[1].endswith("status"):
            entered.set()
            assert release.wait(5)
        return invoke(*invoke_args, **kwargs)

    monkeypatch.setattr(server, "invoke_mcp_tool", bounded_invoke)
    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(_continue, entry, first)
        assert entered.wait(5)
        two = pool.submit(_continue, entry, first)
        release.set()
        results = [one.result(timeout=10), two.result(timeout=10)]
    assert sorted(result["status"] for result in results) == ["blocked", "completed"]
    assert [stage for stage, _ in calls] == ["monitor", "collect", "analyze"]


def test_in_progress_marker_exists_before_first_project_call(entry, monkeypatch):
    server, args, _, _, store = entry
    invoke = server.invoke_mcp_tool

    def inspect(*invoke_args, **kwargs):
        files = list(store.directory.glob("*.json"))
        assert len(files) == 1
        saved = store.read(files[0].stem)
        assert saved["latest_receipt"]["status"] == "executing"
        return invoke(*invoke_args, **kwargs)

    monkeypatch.setattr(server, "invoke_mcp_tool", inspect)
    assert server.chem_compute_research_orchestrate(args)["status"] == "waiting"


@pytest.mark.parametrize("legacy_wait_list", [False, True])
def test_redacted_execution_argument_is_never_used_as_a_real_path(entry, legacy_wait_list):
    server, args, calls, _, store = entry
    args["steps"] = [
        {
            "step_id": "monitor",
            "stage_kind": "monitor",
            "tool_name": "chem_compute_project_status",
            "arguments": {"remote_workdir": "/private/remote/job"},
        }
    ]
    first = server.chem_compute_research_orchestrate(args)
    if legacy_wait_list:
        receipt = store.read(first["plan_id"])["latest_receipt"]
        store.write_receipt(first["plan_id"], {**receipt, "waiting_stages": []})
    calls.clear()
    result = _continue(entry, first)
    assert result["status"] == "blocked"
    assert "research_execution_context_redacted" in result["blockers"]
    assert calls == []


def test_removed_secret_on_a_pending_step_still_prevents_continuation(entry):
    server, args, calls, _, _ = entry
    args["steps"] = [
        {
            "step_id": "monitor",
            "stage_kind": "monitor",
            "tool_name": "chem_compute_project_status",
            "arguments": {"password": "private"},
        }
    ]
    first = server.chem_compute_research_orchestrate(args)
    calls.clear()
    result = _continue(entry, first)
    assert result["status"] == "blocked"
    assert "research_execution_context_redacted" in result["blockers"]
    assert calls == []


def test_conflicting_project_roots_block_before_execution(entry, tmp_path):
    server, args, calls, *_ = entry
    other = tmp_path / "other"
    other.mkdir()
    result = server.chem_compute_research_orchestrate({**args, "project_root": str(other)})
    assert result["status"] == "blocked"
    assert "research_project_root_conflict" in result["blockers"]
    assert calls == []


def test_final_save_failure_keeps_uncertain_marker_and_never_replays(entry, monkeypatch):
    server, args, calls, _, store = entry
    original = ResearchPlanStore.write_receipt
    writes = []

    def fail_final(self, plan_id, receipt):
        writes.append(receipt["status"])
        if len(writes) == 2:
            raise OSError("simulated final save failure")
        return original(self, plan_id, receipt)

    monkeypatch.setattr(ResearchPlanStore, "write_receipt", fail_final)
    result = server.chem_compute_research_orchestrate(args)
    assert result["status"] == "blocked"
    assert result["execution_skipped_reason"] == "research_receipt_persistence_failed"
    assert result["needs_user_intervention"] is True
    assert result["qualification_ceiling"] == "engineering_check"
    assert result["execution_outcome"] == "waiting"
    assert result["side_effects_executed"] is True
    assert result["resume_token"] is None
    assert store.read(result["plan_id"])["latest_receipt"]["status"] == "executing"
    calls.clear()
    repeated = server.chem_compute_research_orchestrate(args)
    assert repeated["status"] == "blocked"
    assert calls == []


def test_continue_save_failure_leaves_original_token_usable(entry, monkeypatch):
    server, args, calls, _, store = entry
    first = server.chem_compute_research_orchestrate(args)
    before = store.read(first["plan_id"])
    calls.clear()

    def fail(*_args, **_kwargs):
        raise OSError("disk full before observation")

    monkeypatch.setattr(ResearchPlanStore, "write_receipt", fail)
    assert _continue(entry, first)["status"] == "blocked"
    assert calls == []
    assert store.read(first["plan_id"]) == before


def test_corrupt_receipt_with_empty_token_never_reaches_tools(entry):
    server, args, calls, _, store = entry
    preview = server.chem_compute_research_orchestrate({**args, "execute": False})
    plan_id = preview["plan"]["plan_id"]
    store.write_receipt(plan_id, {"plan_id": plan_id, "status": "completed", "resume_token": None})
    result = _continue(entry, {"plan_id": plan_id, "resume_token": ""})
    assert result["status"] == "blocked"
    assert calls == []


def test_blocked_research_response_keeps_plan_and_recovery_boundary(entry):
    server, args, calls, _, _ = entry
    first = server.chem_compute_research_orchestrate({**args, "execute": False})
    result = server.chem_compute_research_continue(
        {
            "project_root": args["available_resources"]["project_root"],
            "plan_id": first["plan_id"],
            "resume_token": "resume.invalid-token",
        }
    )
    assert result["status"] == "blocked"
    assert result["plan_id"] == first["plan_id"]
    assert result["planning_status"] == first["planning_status"]
    assert result["execution_skipped_reason"] == "research_resume_token_invalid"
    assert result["resume_token"] is None
    assert result["needs_continuation"] is False
    assert result["needs_user_intervention"] is True
    assert result["qualification_ceiling"] == "not_qualified"
    assert result["information_requests"] == []
    assert calls == []


def test_missing_research_plan_block_is_explicitly_non_resumable(entry):
    server, args, calls, *_ = entry
    result = server.chem_compute_research_continue(
        {
            "project_root": args["available_resources"]["project_root"],
            "plan_id": "research-plan.12345678abcdef12",
            "resume_token": "resume.1234567890abcdef",
        }
    )
    assert result["status"] == "blocked"
    assert result["plan_id"] is None
    assert result["planning_status"] is None
    assert result["execution_skipped_reason"] == "research_plan_missing"
    assert result["resume_token"] is None
    assert result["needs_continuation"] is False
    assert result["needs_user_intervention"] is True
    assert result["qualification_ceiling"] == "not_qualified"
    assert calls == []


def test_published_schema_accepts_resumable_internal_steps(entry):
    from jsonschema import Draft202012Validator

    server, args, *_ = entry
    tool = next(
        tool
        for tool in server.compute_router_tools()
        if tool.name == "chem_compute_research_orchestrate"
    )
    arguments = {
        **args,
        "project_root": args["available_resources"]["project_root"],
        "steps": [
            {
                "step_id": "monitor",
                "tool_name": "chem_compute_project_status",
                "stage_kind": "monitor",
                "after_terminal": [],
                "resume_policy": "continue_until_terminal",
                "terminal_statuses": ["completed"],
                "poll_after_seconds": 30,
                "result_requirements": ["scheduler_or_engine_terminal_observation"],
            }
        ],
    }
    Draft202012Validator(tool.input_schema).validate(arguments)
    assert tool.handler(arguments)["status"] == "waiting"


def test_multiple_waiting_branches_survive_store_and_resume_without_resubmission(entry):
    server, args, calls, states, store = entry
    args["materials"] = ["cu.vasp", "ag.vasp"]
    first = server.chem_compute_research_orchestrate(args)
    assert first["waiting_stages"] == ["monitor-1", "monitor-2"]
    saved = ResearchPlanStore(store.project_root).read(first["plan_id"])
    assert saved["latest_receipt"]["waiting_stages"] == first["waiting_stages"]
    calls.clear()
    states["monitor"] = "completed"
    final = _continue(entry, first)
    assert final["status"] == "completed"
    assert [stage for stage, _ in calls] == [
        "monitor",
        "collect",
        "analyze",
        "monitor",
        "collect",
        "analyze",
    ]


def test_redacted_unused_scope_hint_does_not_block_resolvable_project_tools(entry):
    server, args, calls, states, store = entry
    args["available_resources"]["remote_root"] = "/private/cluster/project"
    first = server.chem_compute_research_orchestrate(args)
    saved = store.read(first["plan_id"])
    assert saved["resource_scope"]["remote_root"] == "[redacted]"
    calls.clear()
    states["monitor"] = "completed"
    assert _continue(entry, first)["status"] == "completed"
    assert all("[redacted]" not in str(arguments) for _, arguments in calls)


def test_failed_md_branch_is_persisted_while_other_branches_continue(entry, monkeypatch):
    server, args, calls, _, store = entry
    args = {
        **args,
        "research_question": "Run classical molecular dynamics with GROMACS",
        "materials": [f"case-{i}/short.tpr" for i in range(1, 4)],
        "available_resources": {
            "project_root": str(store.project_root),
            "target": "test",
            "task_id": "md",
            "remote_workdir": "/isolated/md",
            "max_concurrent_tasks": 2,
            "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
        },
    }
    done = False

    def invoke(_server, name, _tools, arguments, **_kwargs):
        stage, task = name.rsplit("_", 1)[-1], arguments["task_id"]
        calls.append((stage, task))
        payload = {"status": "ok", "job_id": "job-" + task}
        if stage == "status":
            state = "failed" if task == "md-1" else ("completed" if done else "running")
            payload.update(
                {
                    "scheduler_terminal_confirmed": state != "running",
                    "details": {"scheduler": {"status": state, "job_id": "job-" + task}},
                }
            )
        return {"call_status": "ok", "payload": payload}

    monkeypatch.setattr(server, "invoke_mcp_tool", invoke)
    first = server.chem_compute_research_orchestrate(args)
    assert first["status"] == "waiting"
    assert first["failed_steps"] == ["monitor-1"]
    assert first["waiting_stages"] == ["monitor-2", "monitor-3"]
    saved = ResearchPlanStore(store.project_root).read(first["plan_id"])
    assert saved["latest_receipt"]["failed_steps"] == ["monitor-1"]
    calls.clear()
    assert _continue(entry, first, execute=False)["status"] == "waiting"
    assert not calls
    done = True
    final = _continue(entry, first)
    assert final["status"] == "partial_failed"
    assert set(calls) == {
        ("status", "md-2"),
        ("collect", "md-2"),
        ("status", "md-3"),
        ("collect", "md-3"),
    }
    assert not final["publication_ready"]
    calls.clear()
    repeated = server.chem_compute_research_orchestrate(args)
    assert repeated["status"] == "partial_failed"
    assert repeated["failed_steps"] == ["monitor-1"]
    assert repeated["side_effects_executed"] is False and not calls
