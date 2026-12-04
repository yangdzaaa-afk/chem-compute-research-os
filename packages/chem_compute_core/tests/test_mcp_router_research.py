from __future__ import annotations

from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module


def test_research_orchestration_tool_dispatches_internal_project_steps(monkeypatch) -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )
    calls: list[str] = []

    def fake_invoke(server_name, tool_name, tools, arguments, **kwargs):
        calls.append(tool_name)
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {
                "status": "ok",
                "tool": tool_name,
                "side_effects_executed": tool_name.endswith("batch"),
            },
            "error": None,
        }

    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", fake_invoke)
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "invoke_mcp_tool", fake_invoke)
    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "characterization": "XPS indicates Cu and Ag are present.",
            "materials": ["cu.vasp", "ag.vasp"],
            "available_resources": {"cluster": "test-cluster", "partition": "short"},
            "steps": [
                {"step_id": "prepare", "tool_name": "chem_compute_project_prepare"},
                {
                    "step_id": "submit",
                    "tool_name": "chem_compute_project_batch",
                    "depends_on": ["prepare"],
                },
            ],
            "execute": True,
        }
    )

    assert result["status"] == "completed"
    assert calls == ["chem_compute_project_prepare", "chem_compute_project_batch"]
    assert result["side_effects_executed"] is True


def test_research_recipe_schema_matches_registered_recipe_registry() -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )
    from chem_compute_campaign.workflow_recipe_registry import (
        get_default_workflow_recipe_registry,
    )

    declared = tool.input_schema["properties"]["recipe_id"]["enum"]
    registered = [recipe.recipe_id for recipe in get_default_workflow_recipe_registry().recipes]
    assert declared == registered
    assert "ml.random-forest-compute.v1" in tool.description
    assert "gaussian.lifecycle.v1" in tool.description
    assert "md.gromacs-lifecycle.v1" in tool.description


def test_daily_profile_exposes_continuation_for_registered_recipes(monkeypatch) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "daily")
    tools = load_chem_mcp_server().build_tools("compute")
    assert {
        "chem_compute_research_orchestrate", "chem_compute_research_continue",
        "chem_compute_project_workflow", "chem_compute_project_batch",
        "chem_compute_real_run_qualify",
    } <= set(tools)


def test_research_orchestration_executes_generated_steps_when_steps_are_omitted(
    monkeypatch,
) -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )
    calls: list[str] = []

    def fake_invoke(server_name, tool_name, tools, arguments, **kwargs):
        calls.append(tool_name)
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {
                "status": "ok",
                "side_effects_executed": False,
            },
            "error": None,
        }

    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", fake_invoke)
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "invoke_mcp_tool", fake_invoke)
    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "characterization": "XPS indicates Cu and Ag are present.",
            "materials": ["cu.vasp", "ag.vasp"],
            "available_resources": {"cluster": "test-cluster", "partition": "short"},
            "execute": True,
        }
    )

    assert result["status"] == "completed"
    assert calls == [
        "chem_compute_project_prepare",
        "chem_compute_project_submit",
        "chem_compute_project_status",
        "chem_compute_project_collect",
        "chem_compute_project_analyze",
        "chem_compute_project_prepare",
        "chem_compute_project_submit",
        "chem_compute_project_status",
        "chem_compute_project_collect",
        "chem_compute_project_analyze",
    ]
    assert [step["step_id"] for step in result["completed_steps"]] == [
        "prepare-1",
        "submit-1",
        "monitor-1",
        "collect-1",
        "analyze-1",
        "prepare-2",
        "submit-2",
        "monitor-2",
        "collect-2",
        "analyze-2",
    ]


def test_research_orchestration_does_not_label_read_only_steps_as_side_effects(monkeypatch) -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )

    def fake_invoke(*args, **kwargs):
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {"status": "ok", "side_effects_executed": False},
            "error": None,
        }

    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", fake_invoke)
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "invoke_mcp_tool", fake_invoke)
    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "characterization": "XPS indicates Cu and Ag are present.",
            "materials": ["cu.vasp", "ag.vasp"],
            "available_resources": {"cluster": "test-cluster", "partition": "short"},
            "steps": [{"step_id": "status", "tool_name": "chem_compute_project_status"}],
            "execute": True,
        }
    )

    assert result["status"] == "completed"
    assert result["side_effects_executed"] is False


def test_research_route_preview_is_persisted_and_unavailable_execution_never_dispatches(
    tmp_path,
    monkeypatch,
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    result = server.chem_compute_research_orchestrate(
        {
            "research_question": "计算声子色散",
            "materials": ["si.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )

    assert result["status"] == "needs_information"
    assert calls == []
    assert result["plan"]["route_candidates"][0]["workflow_type"] == "vasp_phonon"
    assert result["clarification_requests"]
    assert result["clarification_requests"] == result["plan"]["clarification_requests"]
    saved = ResearchPlanStore(tmp_path).read(result["plan"]["plan_id"])
    assert saved["route_candidates"] == result["plan"]["route_candidates"]
    assert saved["research_task_kinds"] == ["phonon"]
    assert saved["planning_steps"] == result["plan"]["planning_steps"]
    assert saved["planning_steps"][-1]["stage_kind"] == "decision_gate"
    assert saved["clarification_requests"] == result["clarification_requests"]


def test_research_information_response_exposes_persisted_identity_and_next_action(
    tmp_path,
    monkeypatch,
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    result = server.chem_compute_research_orchestrate(
        {
            "research_question": "计算声子色散",
            "materials": ["si.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )

    assert result["status"] == "needs_information"
    assert result["plan_id"] == result["plan"]["plan_id"]
    assert result["planning_status"] == "needs_information"
    assert result["execution_skipped_reason"] == "needs_information"
    assert result["next_action"]
    assert "information_requests" in result["next_action"]
    assert calls == []
    saved = ResearchPlanStore(tmp_path).read(result["plan_id"])
    assert saved["plan_id"] == result["plan_id"]
    assert saved["planning_steps"] == result["plan"]["planning_steps"]


def test_research_replan_persists_child_lineage_without_dispatching_tools(
    tmp_path, monkeypatch
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    parent_result = server.chem_compute_research_orchestrate(
        {
            "research_question": "Calculate adsorption energy on a Cu surface",
            "characterization": {
                "xps": "Cu 2p signal",
                "particle_size": {"value": 5.2, "unit": "nm"},
            },
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )
    parent_id = parent_result["plan_id"]
    child_result = server.chem_compute_research_replan(
        {
            "project_root": str(tmp_path),
            "parent_plan_id": parent_id,
            "answers": [
                {
                    "request_id": "clarification.materials_or_structure_source",
                    "value": ["structures/cu.vasp"],
                }
            ],
        }
    )

    assert child_result["status"] == "planned"
    assert child_result["planning_status"] == "ready"
    assert child_result["parent_plan_id"] == parent_id
    assert child_result["plan"]["parent_plan_id"] == parent_id
    assert child_result["plan"]["research_task_kind"] == "surface_adsorption"
    assert (
        child_result["plan"]["research_question"] == "Calculate adsorption energy on a Cu surface"
    )
    assert child_result["plan"]["steps"]
    assert child_result["plan"]["steps"][0]["arguments"]["structure_path"] == "structures/cu.vasp"
    assert child_result["plan"]["observations"]
    assert child_result["plan_id"] != parent_id
    assert child_result["resume_token"] is None
    assert child_result["side_effects_executed"] is False
    assert calls == []
    store = ResearchPlanStore(tmp_path)
    parent = store.read(parent_id)
    child = store.read(child_result["plan_id"])
    assert parent["parent_plan_id"] is None
    assert child["parent_plan_id"] == parent_id
    assert child["observations"] == parent["observations"]


def test_research_replan_rejects_unknown_answer_and_execute(tmp_path, monkeypatch) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    monkeypatch.setattr(
        load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError())
    )
    parent_result = server.chem_compute_research_orchestrate(
        {
            "research_question": "Calculate adsorption energy on a Cu surface",
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )
    parent_id = parent_result["plan_id"]
    invalid = server.chem_compute_research_replan(
        {
            "project_root": str(tmp_path),
            "parent_plan_id": parent_id,
            "answers": [{"request_id": "clarification.unknown", "value": "x"}],
        }
    )
    assert invalid["status"] == "blocked"
    assert invalid["side_effects_executed"] is False
    assert "clarification_answer_request_id_unknown" in invalid["blockers"]
    rejected = server.chem_compute_research_replan(
        {
            "project_root": str(tmp_path),
            "parent_plan_id": parent_id,
            "answers": [],
            "execute": True,
        }
    )
    assert rejected["status"] == "blocked"
    assert "clarification_replan_execution_not_supported" in rejected["blockers"]
    assert ResearchPlanStore(tmp_path).list_summaries()["total"] == 1


def test_research_preview_response_exposes_plan_identity_and_preview_boundary(tmp_path) -> None:
    server = load_chem_mcp_server()
    result = server.chem_compute_research_orchestrate(
        {
            "research_question": "Compare adsorption energy on Cu surfaces.",
            "materials": ["cu.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert result["plan_id"] == result["plan"]["plan_id"]
    assert result["planning_status"] == "ready"
    assert result["execution_skipped_reason"] == "preview_only"
    assert result["next_action"]
    assert "execute=true" in result["next_action"]


def test_research_plan_discovery_lists_persisted_waiting_plan_without_execution(
    tmp_path, monkeypatch
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    preview = server.chem_compute_research_orchestrate(
        {
            "research_question": "Compare adsorption energy on Cu surfaces.",
            "materials": ["cu.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": False,
        }
    )
    plan_id = preview["plan_id"]
    store = ResearchPlanStore(tmp_path)
    store.write_receipt(
        plan_id,
        {
            "plan_id": plan_id,
            "status": "waiting",
            "current_stage": "monitor",
            "waiting_stages": ["monitor"],
            "needs_continuation": True,
            "resume_token": "resume.abcdef1234567890",
        },
    )

    result = server.chem_compute_research_list_plans(
        {"project_root": str(tmp_path), "status": "waiting"}
    )

    assert result["status"] == "ok"
    assert result["total"] == 1
    assert result["plans"][0]["plan_id"] == plan_id
    assert result["plans"][0]["resume_token"] == "resume.abcdef1234567890"
    assert result["plans"][0]["waiting_stages"] == ["monitor"]
    assert result["side_effects_executed"] is False
    assert calls == []


def test_research_plan_discovery_is_read_only_and_fail_closed_for_bad_filter(tmp_path) -> None:
    server = load_chem_mcp_server()

    result = server.chem_compute_research_list_plans(
        {"project_root": str(tmp_path), "status": "not-a-status"}
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["research_plan_status_invalid"]
    assert result["plans"] == []
    assert result["side_effects_executed"] is False


def test_research_orchestration_returns_structured_block_for_invalid_request() -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )

    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "available_resources": {},
        }
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["invalid_research_orchestration_request"]
    assert result["side_effects_executed"] is False
