from __future__ import annotations

from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    AutonomousToolStep,
    build_autonomous_research_plan,
    orchestrate_autonomous_research,
)


def _request(*steps: AutonomousToolStep) -> AutonomousResearchRequest:
    return AutonomousResearchRequest(
        research_question="Compare adsorption energy on Cu and Ag surfaces.",
        characterization={"xps": "Cu and Ag signals observed"},
        materials=["structures/cu.vasp", "structures/ag.vasp"],
        available_resources={"cluster": "test-cluster", "partition": "short", "max_cpus": 8},
        steps=list(steps),
    )


def test_plan_is_stable_and_does_not_require_research_governance_objects() -> None:
    request = _request(
        AutonomousToolStep(step_id="prepare", tool_name="chem_compute_project_prepare"),
        AutonomousToolStep(
            step_id="submit",
            tool_name="chem_compute_project_batch",
            depends_on=["prepare"],
        ),
    )

    first = build_autonomous_research_plan(request)
    second = build_autonomous_research_plan(request)

    assert first.plan_id == second.plan_id
    assert first.research_task_kind == "surface_adsorption"
    assert first.blockers == []
    assert [step.step_id for step in first.steps] == ["prepare", "submit"]


def test_orchestrator_runs_dependencies_in_order_without_user_approval() -> None:
    request = _request(
        AutonomousToolStep(step_id="prepare", tool_name="chem_compute_project_prepare"),
        AutonomousToolStep(
            step_id="submit",
            tool_name="chem_compute_project_batch",
            depends_on=["prepare"],
        ),
        AutonomousToolStep(
            step_id="collect",
            tool_name="chem_compute_project_collect",
            depends_on=["submit"],
        ),
    )
    calls: list[str] = []

    def invoke(tool_name: str, arguments: dict[str, object]) -> dict[str, object]:
        calls.append(tool_name)
        assert "research_question" not in arguments
        return {"status": "ok", "tool": tool_name}

    receipt = orchestrate_autonomous_research(request, invoke)

    assert receipt.status == "completed"
    assert calls == [
        "chem_compute_project_prepare",
        "chem_compute_project_batch",
        "chem_compute_project_collect",
    ]


def test_orchestrator_stops_after_first_blocker() -> None:
    request = _request(
        AutonomousToolStep(step_id="prepare", tool_name="chem_compute_project_prepare"),
        AutonomousToolStep(
            step_id="submit",
            tool_name="chem_compute_project_batch",
            depends_on=["prepare"],
        ),
        AutonomousToolStep(
            step_id="collect",
            tool_name="chem_compute_project_collect",
            depends_on=["submit"],
        ),
    )
    calls: list[str] = []

    def invoke(tool_name: str, arguments: dict[str, object]) -> dict[str, object]:
        calls.append(tool_name)
        return {"status": "blocked"} if tool_name.endswith("batch") else {"status": "ok"}

    receipt = orchestrate_autonomous_research(request, invoke)

    assert receipt.status == "blocked"
    assert receipt.blocked_step == "submit"
    assert calls == ["chem_compute_project_prepare", "chem_compute_project_batch"]


def test_unknown_tool_is_blocked_before_invocation() -> None:
    request = _request(
        AutonomousToolStep(step_id="unsafe", tool_name="chem_compute_shell"),
    )
    calls: list[str] = []

    receipt = orchestrate_autonomous_research(
        request, lambda name, args: calls.append(name) or {"status": "ok"}
    )

    assert receipt.status == "blocked"
    assert receipt.blocked_step == "unsafe"
    assert calls == []


def test_ambiguous_question_reports_a_boundary_instead_of_guessing() -> None:
    request = AutonomousResearchRequest(
        research_question="Run the usual calculation for my system.",
        characterization="unknown",
        materials=["system.vasp"],
        available_resources={"cluster": "test-cluster"},
        steps=[],
    )

    plan = build_autonomous_research_plan(request)

    assert plan.research_task_kind == "ambiguous"
    assert "research_task_kind_unclear" in plan.blockers


def test_chinese_research_question_uses_the_same_internal_route() -> None:
    request = _request(
        AutonomousToolStep(step_id="prepare", tool_name="chem_compute_project_prepare"),
    ).model_copy(update={"research_question": "比较 Cu 和 Ag 表面的中间体吸附能。"})

    plan = build_autonomous_research_plan(request)

    assert plan.research_task_kind == "surface_adsorption"
    assert plan.blockers == []
