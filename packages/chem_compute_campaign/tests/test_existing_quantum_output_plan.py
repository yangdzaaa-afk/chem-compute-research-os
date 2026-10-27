from __future__ import annotations

from copy import deepcopy

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    build_autonomous_research_plan,
)


def request(goal, **scope):
    return AutonomousResearchRequest(
        research_question=goal,
        available_resources={"project_root": "/project", **scope},
        execute_requested=True,
    )


@pytest.mark.parametrize(
    "goal,engine,source,kind",
    [
        ("分析已有 VASP 输出", "vasp", {"vasp_output_dir": "/archive/vasp"}, "output"),
        (
            "Plot VASP convergence from existing outputs",
            "vasp",
            {"vasp_output_dir": "results"},
            "convergence",
        ),
        ("查看 OUTCAR 的收敛曲线", "vasp", {"vasp_output_dir": "results"}, "convergence"),
        ("帮我看看已有VASP结果", "vasp", {"vasp_output_dir": "results"}, "output"),
        ("Plot PDOS from existing VASP outputs", "vasp", {"vasp_output_dir": "results"}, "dos"),
        ("解析已有 Gaussian 日志", "gaussian", {"log_path": "/archive/input.log"}, "log"),
        (
            "Analyze existing Gaussian optimization output",
            "gaussian",
            {"log_path": "input.log"},
            "log",
        ),
        ("查看 Gaussian 输出的几何收敛", "gaussian", {"log_path": "input.log"}, "convergence"),
        (
            "分析已有量化计算输出",
            "gaussian",
            {"engine": "gaussian", "log_path": "input.log"},
            "log",
        ),
    ],
)
def test_existing_output_requires_neither_materials_nor_new_compute_resources(
    goal, engine, source, kind
):
    plan = build_autonomous_research_plan(request(goal, **source))
    assert plan.research_task_kind == "quantum_output_analysis"
    assert plan.planning_status == "ready", plan.needs_information
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.tool_name == "chem_compute_project_analyze"
    assert step.arguments["engine"] == engine
    assert step.arguments["analysis_kind"] == kind
    assert step.arguments["backend"] == "local"
    assert step.arguments["execute"] is True
    assert "resources" not in step.arguments
    assert plan.route_candidates[0].execution_available
    assert plan.route_candidates[0].engine == engine


def test_all_existing_analysis_settings_survive_without_mutating_request():
    settings = dict(
        engine="vasp",
        task_id="existing",
        run_id="run-1",
        workdir="analysis",
        vasp_output_dir="outputs",
        analysis_kind="dos",
        parser="vasp",
        dos_projection="element_spd",
        dos_elements=["Cu", "O"],
        timeout_seconds=42,
        execution_mode="reproducible",
        analyze_arguments={"max_bytes": 10000},
    )
    req = request("Plot DOS from existing VASP output", **settings)
    before = deepcopy(req.model_dump())
    plan = build_autonomous_research_plan(req)
    args = plan.steps[0].arguments
    for key, value in settings.items():
        assert args[key] == value
    args["dos_elements"].append("H")
    args["analyze_arguments"]["max_bytes"] = 1
    assert req.model_dump() == before


def test_nested_existing_source_and_parser_are_used_for_planning():
    req = request(
        "分析已有量化计算输出",
        analyze_arguments={"engine": "gaussian", "log_path": "a.log", "parser": "text_summary"},
    )
    plan = build_autonomous_research_plan(req)
    assert plan.planning_status == "ready", plan.needs_information
    args = plan.steps[0].arguments
    assert args["engine"] == "gaussian"
    assert args["log_path"] == "a.log"
    assert args["analyze_arguments"]["parser"] == "text_summary"


@pytest.mark.parametrize(
    "goal,scope,missing",
    [
        ("分析已有量化计算输出", {}, "quantum_output_engine_required"),
        ("分析已有VASP输出", {}, "vasp_output_dir_required"),
        ("分析已有Gaussian日志", {}, "gaussian_log_path_required"),
        (
            "分析已有VASP输出",
            {"engine": "gaussian", "log_path": "a.log"},
            "quantum_output_engine_conflict",
        ),
        (
            "分析已有VASP和Gaussian输出",
            {"vasp_output_dir": "a", "log_path": "b.log"},
            "multiple_quantum_output_engines_required",
        ),
        (
            "绘制已有Gaussian输出的DOS与收敛曲线",
            {"log_path": "a.log"},
            "multiple_quantum_output_analyses_required",
        ),
        (
            "绘制已有VASP输出的DOS与收敛曲线",
            {"vasp_output_dir": "a", "analysis_kind": "convergence"},
            "quantum_joint_output_requires_dos_analysis",
        ),
        (
            "绘制已有VASP输出的DOS",
            {"vasp_output_dir": "a", "analysis_kind": "output"},
            "quantum_requested_observable_conflicts_with_analysis_kind",
        ),
        (
            "分析已有VASP输出",
            {"vasp_output_dir": "a", "analyze_arguments": {"vasp_output_dir": "b"}},
            "quantum_analysis_argument_conflict:vasp_output_dir",
        ),
        (
            "分析已有Gaussian日志",
            {"log_path": "a.log", "analysis_kind": "dos"},
            "gaussian_output_analysis_kind_required",
        ),
        (
            "分析已有VASP输出",
            {"vasp_output_dir": "a", "remote_workdir": "/remote/a"},
            "quantum_output_source_scope_conflict",
        ),
        (
            "分析已有VASP输出",
            {"backend": "remote", "remote_workdir": "/remote/a", "artifact_names": ["OUTCAR"]},
            "target_required",
        ),
        (
            "分析已有VASP输出",
            {"backend": "remote", "target": "cluster", "remote_workdir": "/remote/a"},
            "vasp_artifact_names_required_for_read_only_collection",
        ),
    ],
)
def test_missing_conflicting_or_composite_scope_never_dispatches_partial_analysis(
    goal, scope, missing
):
    plan = build_autonomous_research_plan(request(goal, **scope))
    assert missing in plan.needs_information
    assert plan.planning_status == "needs_information"
    assert plan.steps == []
    assert not any(item.execution_available for item in plan.route_candidates)


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_remote_analysis_preserves_read_scope_without_requesting_new_compute_budget(engine):
    source = (
        {"artifact_names": ["OUTCAR", "OSZICAR"]}
        if engine == "vasp"
        else {"gaussian_log_name": "input.log"}
    )
    plan = build_autonomous_research_plan(
        request(
            f"Analyze existing {engine} outputs",
            backend="remote",
            target="cluster",
            remote_workdir="/isolated/existing",
            execution_mode="assist",
            local_dir="collected",
            **source,
        )
    )
    assert plan.planning_status == "ready", plan.needs_information
    args = plan.steps[0].arguments
    assert args["remote_workdir"] == "/isolated/existing"
    assert args["target"] == "cluster"
    assert args["local_dir"] == "collected"
    assert "resources" not in args


@pytest.mark.parametrize(
    "goal",
    [
        "Analyze existing VASP DOS output and calculate phonons",
        "分析已有VASP输出,并研究缺陷形成能",
        "Analyze existing VASP output and band structure",
    ],
)
def test_independent_scientific_targets_remain_visible(goal):
    plan = build_autonomous_research_plan(request(goal, vasp_output_dir="results"))
    assert plan.planning_status == "needs_information"
    assert plan.steps == []
    assert any(kind != "quantum_output_analysis" for kind in plan.research_task_kinds)


def test_new_calculation_and_analysis_keep_original_calculation_route():
    plan = build_autonomous_research_plan(
        request("Calculate free energy using Gaussian and analyze the output")
    )
    assert plan.research_task_kind == "thermochemistry"
    assert plan.steps == []
    assert "quantum_output_analysis" not in plan.research_task_kinds
    assert "materials_or_structure_source" in plan.needs_information


@pytest.mark.parametrize(
    "goal",
    [
        "Analyze existing Gaussian output without running Gaussian again",
        "分析已有Gaussian日志,不重新计算",
    ],
)
def test_analysis_without_recalculation_is_not_a_new_run(goal):
    plan = build_autonomous_research_plan(request(goal, log_path="a.log"))
    assert plan.planning_status == "ready", plan.needs_information
    assert len(plan.steps) == 1


def test_output_route_catalogue_works_without_autonomous_scope_injection():
    from chem_compute_campaign.research_decision import (
        build_research_question_from_mission,
        route_specs_for_question,
    )

    question = build_research_question_from_mission(
        {
            "mission_id": "inspect",
            "user_goal_text": "Analyze existing Gaussian output",
            "source_refs": ["source:user"],
            "operator_ref": "operator:codex",
            "method_refs": ["method:inspection"],
            "evidence_refs": ["evidence:input"],
        }
    )
    routes = route_specs_for_question(question)
    assert routes[0]["workflow_type"] == "gaussian_existing_output_analysis"
    assert routes[0]["required_authorizations"] == []


@pytest.mark.parametrize(
    "goal",
    [
        "绘制已有VASP输出的DOS与收敛曲线",
        "Check convergence and plot DOS from existing VASP results",
    ],
)
def test_joint_dos_and_convergence_reuses_one_source_snapshot(goal):
    req = request(goal, vasp_output_dir="a", dos_projection="spd")
    before = deepcopy(req.model_dump())
    plan = build_autonomous_research_plan(req)
    assert plan.planning_status == "ready", plan.needs_information
    assert len(plan.steps) == 1
    assert plan.steps[0].tool_name == "chem_compute_project_analyze"
    assert plan.steps[0].arguments["analysis_kind"] == "dos"
    assert plan.steps[0].arguments["dos_projection"] == "spd"
    assert plan.route_candidates[0].execution_available
    assert req.model_dump() == before
