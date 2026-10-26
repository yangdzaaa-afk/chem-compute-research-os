from __future__ import annotations

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    build_autonomous_research_plan,
    orchestrate_autonomous_research,
)


def energy_request(goal="Analyze energy from existing GROMACS output", **overrides):
    return AutonomousResearchRequest(
        research_question=goal,
        available_resources={
            "project_root": "/project",
            "target": "test-cluster",
            "backend": "remote",
            "remote_workdir": "/remote/md",
            "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
            "analysis_kind": "energy",
            "analysis_source_path": "short.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            **overrides,
        },
        execute_requested=False,
    )


@pytest.mark.parametrize(
    "goal",
    [
        "Analyze energy from existing GROMACS output",
        "Analyse GROMACS energy time series",
        "Run energy analysis on existing GROMACS output",
        "Run GROMACS energy analysis on existing output",
        "运行 GROMACS 能量分析,使用已有文件",
        "分析已有 GROMACS 输出的能量",
        "分析已有分子动力学的能量时间序列",
        "绘制 short.edr 的势能曲线",
    ],
)
def test_existing_energy_needs_no_tpr_materials_or_handwritten_steps(goal):
    plan = build_autonomous_research_plan(energy_request(goal))
    assert plan.planning_status == "ready", plan.needs_information
    assert plan.research_task_kind == "md_trajectory_analysis"
    assert plan.research_task_kinds == ["md_trajectory_analysis"]
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.tool_name == "chem_compute_project_analyze"
    assert step.stage_kind == "analyze"
    assert step.arguments["analysis_source_path"] == "short.edr"
    assert step.arguments["analysis_selection"] == "Potential"
    assert "tpr_path" not in step.arguments
    assert step.arguments["execute"] is False
    connected = [c for c in plan.route_candidates if c.execution_available]
    assert [c.workflow_type for c in connected] == ["gromacs_energy_analysis"]
    assert "energy_curve" in connected[0].expected_artifacts


@pytest.mark.parametrize(
    ("overrides", "missing"),
    [
        ({"analysis_source_path": ""}, "gromacs_analysis_source_path_required"),
        ({"analysis_selection": ""}, "gromacs_analysis_selection_required"),
        ({"analysis_output_name": ""}, "gromacs_analysis_output_name_required"),
        ({"target": ""}, "target_required"),
        ({"resources": {}}, "md_resources_required"),
        ({"remote_workdir": ""}, "gromacs_remote_workdir_required"),
        ({"backend": "local"}, "md_gromacs_remote_backend_required"),
        ({"analysis_kind": "msd"}, "gromacs_existing_output_analysis_route_required"),
        ({"analysis_kind": "unknown"}, "gromacs_existing_output_analysis_route_required"),
        ({"analysis_kind": "rdf"}, "gromacs_tpr_path_required"),
    ],
)
def test_missing_analysis_scope_never_invokes_tools(overrides, missing):
    request = energy_request(**overrides).model_copy(update={"execute_requested": True})
    plan = build_autonomous_research_plan(request)
    calls = []
    orchestrate_autonomous_research(
        request.model_copy(update={"steps": plan.steps}), lambda *a: calls.append(a)
    )
    assert plan.planning_status == "needs_information"
    assert missing in plan.needs_information
    assert plan.steps == []
    assert not calls
    assert "md_prepared_tpr_required" not in plan.needs_information


@pytest.mark.parametrize(
    "goal",
    [
        "Run classical molecular dynamics with GROMACS and analyze energy",
        "Run GROMACS and analyze energy",
        "运行 GROMACS 分子动力学模拟并分析能量",
        "运行 GROMACS 并分析能量",
    ],
)
def test_new_simulation_with_energy_postprocessing_keeps_full_chain(goal):
    request = energy_request(goal, tpr_path="short.tpr", deffnm="short")
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready", plan.needs_information
    assert [s.stage_kind for s in plan.steps] == [
        "prepare",
        "submit",
        "monitor",
        "collect",
        "analyze",
    ]


def test_other_research_topics_remain_visible_and_do_not_execute_half_a_request():
    request = energy_request("Analyze existing GROMACS energy and calculate phonons")
    plan = build_autonomous_research_plan(request)
    assert set(plan.research_task_kinds) == {"md_trajectory_analysis", "phonon"}
    assert "composite_execution_route_unavailable" in plan.needs_information
    assert plan.steps == []
    assert not any(c.execution_available for c in plan.route_candidates)


def test_energy_fields_alone_do_not_change_an_adsorption_or_simulation_question():
    plan = build_autonomous_research_plan(energy_request("Calculate adsorption energy"))
    assert plan.research_task_kind == "surface_adsorption"
    assert all(s.stage_kind != "analyze" for s in plan.steps)


def test_analysis_preview_invokes_nothing():
    plan = build_autonomous_research_plan(energy_request())
    calls = []
    receipt = orchestrate_autonomous_research(energy_request(), lambda *a: calls.append(a))
    assert receipt.status == "planned"
    assert plan.planning_status == "ready"
    assert not calls
