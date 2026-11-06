from __future__ import annotations

import pytest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchPlan,
    AutonomousResearchRequest,
    AutonomousToolStep,
    ResearchClarificationAnswer,
    build_autonomous_research_plan,
    continue_autonomous_research,
    orchestrate_autonomous_research,
    replan_autonomous_research,
)


def _request(*steps: AutonomousToolStep) -> AutonomousResearchRequest:
    return AutonomousResearchRequest(
        research_question="Compare adsorption energy on Cu and Ag surfaces.",
        characterization={"xps": "Cu and Ag signals observed"},
        materials=["structures/cu.vasp", "structures/ag.vasp"],
        available_resources={"cluster": "test-cluster", "partition": "short", "max_cpus": 8},
        steps=list(steps),
    )


def test_replan_binds_answers_and_preserves_parent_identity() -> None:
    parent = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Calculate adsorption energy on a Cu surface",
            available_resources={"cluster": "test-cluster"},
        )
    )
    answer = ResearchClarificationAnswer(
        request_id="clarification.materials_or_structure_source",
        value=["structures/cu.vasp"],
    )

    child = replan_autonomous_research(parent, [answer])
    repeated = replan_autonomous_research(parent, [answer])

    assert child.plan_id == repeated.plan_id
    assert child.parent_plan_id == parent.plan_id
    assert child.replan_source == "clarification_answers"
    assert child.clarification_answer_digest == repeated.clarification_answer_digest
    assert child.resource_scope == parent.resource_scope
    assert parent.research_question == "Calculate adsorption energy on a Cu surface"
    assert child.research_question == parent.research_question
    assert child.research_task_kind == "surface_adsorption"
    assert child.normalized_question.startswith("surface_adsorption question:")
    assert child.steps
    assert child.steps[0].arguments["structure_path"] == "structures/cu.vasp"
    assert child.planning_status == "ready"
    assert parent.parent_plan_id is None
    assert parent.clarification_requests[0].request_id == answer.request_id


def test_replan_recovers_route_for_legacy_plan_without_raw_question() -> None:
    parent = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Calculate adsorption energy on a Cu surface",
            available_resources={"cluster": "test-cluster"},
        )
    )
    legacy_payload = parent.model_dump(mode="json")
    legacy_payload.pop("research_question")

    child = replan_autonomous_research(
        legacy_payload,
        [
            {
                "request_id": "clarification.materials_or_structure_source",
                "value": ["structures/cu.vasp"],
            }
        ],
    )

    assert child.research_task_kind == "surface_adsorption"
    assert child.steps
    assert child.steps[0].arguments["structure_path"] == "structures/cu.vasp"
    assert all(step.arguments["execute"] is False for step in child.steps)


def test_replan_preserves_parent_characterization_observations() -> None:
    parent = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Calculate adsorption energy on a Cu surface",
            characterization={"xps": "Cu 2p signal", "particle_size": {"value": 5.2, "unit": "nm"}},
            available_resources={"cluster": "test-cluster"},
        )
    )
    assert parent.observations

    child = replan_autonomous_research(
        parent,
        [
            {
                "request_id": "clarification.materials_or_structure_source",
                "value": ["structures/cu.vasp"],
            }
        ],
    )

    assert child.observations == parent.observations
    assert [item.source for item in child.observations] == [
        item.source for item in parent.observations
    ]


@pytest.mark.parametrize(
    ("answers", "message"),
    [
        ([{"request_id": "clarification.unknown", "value": "x"}], "unknown"),
        (
            [
                {"request_id": "clarification.materials_or_structure_source", "value": "x"},
                {"request_id": "clarification.materials_or_structure_source", "value": "y"},
            ],
            "duplicate",
        ),
        ([], "missing"),
        (
            [{"request_id": "clarification.materials_or_structure_source", "value": True}],
            "type_mismatch",
        ),
    ],
)
def test_replan_rejects_unbound_or_malformed_answers(answers, message) -> None:
    parent = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Calculate adsorption energy on a Cu surface",
            available_resources={"cluster": "test-cluster"},
        )
    )

    with pytest.raises(ValueError, match=message):
        replan_autonomous_research(parent, answers)


@pytest.mark.parametrize(
    ("goal", "family", "route"),
    [
        ("计算铜表面的 PDOS 与能带", "electronic_structure", "vasp_electronic_structure"),
        ("Calculate phonons of Si", "phonon", "vasp_phonon"),
        ("计算晶体弹性常数", "elastic", "vasp_elastic"),
        ("Use AIMD to sample stability", "aimd", "vasp_aimd"),
        ("Calculate the Raman spectrum", "spectroscopy", "gaussian_ir_raman"),
        ("检查过渡态与 IRC 连通性", "transition_state_irc", "gaussian_ts_irc"),
        ("比较不同覆盖度吸附能", "surface_coverage", "vasp_surface_coverage"),
        ("研究显式溶剂的影响", "solvent_interface", "vasp_solvation_interface"),
        ("Calculate charged defect formation energy", "charged_defect", "vasp_charged_defect"),
        ("Analyze trajectory RDF", "md_trajectory_analysis", "md_trajectory_analysis"),
    ],
)
def test_unconnected_routes_are_informative_and_never_submit(goal, family, route) -> None:
    request = _request().model_copy(update={"research_question": goal})

    plan = build_autonomous_research_plan(request)

    assert plan.research_task_kind == family
    assert route in {item.workflow_type for item in plan.route_candidates}
    assert plan.steps == []
    assert f"execution_route_unavailable:{family}" in plan.needs_information
    assert not any(item.execution_available for item in plan.route_candidates)
    assert all(
        item.expected_artifacts and item.modeling_assumptions for item in plan.route_candidates
    )
    assert all(item.parameter_decision_candidates for item in plan.route_candidates)
    assert [step.stage_kind for step in plan.planning_steps[:2]] == [
        "identify_question",
        "review_characterization",
    ]
    assert len(plan.planning_steps) == 2 + 3 * len(plan.route_candidates)
    assert {step.stage_kind for step in plan.planning_steps[2:]} == {
        "candidate_route",
        "input_readiness",
        "decision_gate",
    }
    assert all(not step.execution_ready for step in plan.planning_steps)
    assert plan.planning_steps[4].depends_on == ["input-readiness-1"]
    assert AutonomousResearchPlan.model_validate_json(plan.model_dump_json()) == plan


@pytest.mark.parametrize("goal", ["Review circuit design", "Compare dosage", "Review XML files"])
def test_acronyms_do_not_match_inside_unrelated_words(goal) -> None:
    plan = build_autonomous_research_plan(_request().model_copy(update={"research_question": goal}))

    assert plan.research_task_kind == "ambiguous"
    assert plan.steps == []
    assert plan.route_candidates == []


def test_only_the_connected_route_advertises_project_chain_availability() -> None:
    plan = build_autonomous_research_plan(_request())

    assert [(item.workflow_type, item.execution_available) for item in plan.route_candidates] == [
        ("structure_preview_only", False),
        ("vasp_surface_adsorption", True),
        ("cross_domain_validation", False),
    ]
    assert plan.route_candidates[2].engine == "gaussian"
    assert (
        "not_backend_or_scientific_readiness"
        in plan.route_candidates[1].execution_availability_scope
    )


def _md_request(**scope_overrides) -> AutonomousResearchRequest:
    return AutonomousResearchRequest(
        research_question="Run classical molecular dynamics with GROMACS",
        available_resources={
            "project_root": "/project",
            "target": "test-cluster",
            "backend": "remote",
            "remote_workdir": "/remote/isolated-md",
            "tpr_path": "short.tpr",
            "deffnm": "short",
            "module": "GROMACS/test",
            "executable": "gmx_mpi",
            "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
            **scope_overrides,
        },
        execute_requested=True,
    )


def test_md_prepared_input_gets_a_collect_only_chain_without_guessed_analysis() -> None:
    plan = build_autonomous_research_plan(_md_request())

    assert plan.planning_status == "ready"
    assert [s.stage_kind for s in plan.steps] == ["prepare", "submit", "monitor", "collect"]
    assert any(c.execution_available for c in plan.route_candidates)
    assert "分析" in plan.automatic_boundary
    for step in plan.steps:
        assert step.arguments["tpr_path"] == "short.tpr"
        if step.stage_kind in {"prepare", "submit"}:
            assert step.arguments["remote_workdir"] == "/remote/isolated-md"
        else:
            assert "remote_workdir" not in step.arguments
        assert step.arguments["module"] == "GROMACS/test"
        assert step.arguments["executable"] == "gmx_mpi"
        assert "job_id" not in step.arguments
        assert "analysis_selection" not in step.arguments
    assert len({s.arguments["run_id"] for s in plan.steps}) == 1


def test_md_analysis_settings_reach_only_the_analysis_stage() -> None:
    plan = build_autonomous_research_plan(
        _md_request(
            analysis_kind="energy",
            analysis_source_path="short.edr",
            analysis_output_name="potential.xvg",
            analysis_selection="Potential",
            artifact_names=["short.edr", "short.log"],
            run_id="explicit-run",
        )
    )

    assert plan.planning_status == "ready"
    assert len(plan.steps) == 5
    assert plan.steps[-1].depends_on == ["collect"]
    assert plan.steps[-1].arguments["analysis_selection"] == "Potential"
    assert plan.steps[-1].arguments["analysis_source_path"] == "short.edr"
    assert plan.steps[3].arguments["artifact_names"] == ["short.edr", "short.log"]
    assert all("analysis_kind" not in s.arguments for s in plan.steps[:-1])
    assert all(s.arguments["run_id"] == "explicit-run" for s in plan.steps)


@pytest.mark.parametrize(
    ("overrides", "missing"),
    [
        ({"tpr_path": ""}, "md_prepared_tpr_required"),
        ({"tpr_path": "structure.gro"}, "md_prepared_tpr_required"),
        ({"remote_workdir": ""}, "remote_workdir_required"),
        ({"target": ""}, "target_required"),
        ({"resources": {}}, "md_resources_required"),
        ({"backend": "local"}, "md_gromacs_remote_backend_required"),
        ({"materials": ["a.tpr", "b.tpr"]}, "md_independent_workdirs_required"),
        ({"analysis_kind": "energy"}, "gromacs_analysis_selection_required"),
    ],
)
def test_md_incomplete_scope_never_calls_a_tool(overrides, missing) -> None:
    plan = build_autonomous_research_plan(_md_request(**overrides))

    assert plan.planning_status == "needs_information"
    assert missing in plan.needs_information
    assert plan.steps == []


def test_compound_question_keeps_both_topics_without_executing_half_the_request() -> None:
    plan = build_autonomous_research_plan(
        _request().model_copy(update={"research_question": "计算吸附能和 PDOS,并比较声子稳定性"})
    )

    assert set(plan.research_task_kinds) == {"electronic_structure", "phonon", "surface_adsorption"}
    assert {item.task_family for item in plan.route_candidates} == set(plan.research_task_kinds)
    assert plan.steps == []
    assert "composite_execution_route_unavailable" in plan.needs_information
    assert not any(item.execution_available for item in plan.route_candidates)


def test_defect_formation_is_not_misclassified_as_molecular_thermochemistry() -> None:
    plan = build_autonomous_research_plan(
        _request().model_copy(
            update={"research_question": "Compare oxygen vacancy defect formation energy"}
        )
    )

    assert plan.research_task_kind == "defect_stability"
    assert plan.steps[0].arguments["engine"] == "vasp"
    assert plan.route_candidates[0].workflow_type == "vasp_defect_formation_energy"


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
    assert plan.blockers == []
    assert plan.planning_status == "needs_information"
    assert "research_task_kind_unclear" in plan.needs_information
    assert plan.planning_steps[-1].stage_kind == "route_selection"
    assert plan.planning_steps[-1].required_information == plan.needs_information


def test_planning_steps_are_read_only_and_separate_from_executable_steps() -> None:
    plan = build_autonomous_research_plan(_request().model_copy(update={"materials": []}))

    assert plan.steps == []
    assert [step.stage_kind for step in plan.planning_steps] == [
        "identify_question",
        "review_characterization",
        "candidate_route",
        "input_readiness",
        "decision_gate",
        "candidate_route",
        "input_readiness",
        "decision_gate",
        "candidate_route",
        "input_readiness",
        "decision_gate",
    ]
    assert all(not step.execution_ready for step in plan.planning_steps)


def test_chinese_research_question_uses_the_same_internal_route() -> None:
    request = _request(
        AutonomousToolStep(step_id="prepare", tool_name="chem_compute_project_prepare"),
    ).model_copy(update={"research_question": "比较 Cu 和 Ag 表面的中间体吸附能。"})

    plan = build_autonomous_research_plan(request)

    assert plan.research_task_kind == "surface_adsorption"
    assert plan.blockers == []


def test_recognized_question_gets_a_conservative_internal_plan_without_steps() -> None:
    request = _request().model_copy(update={"steps": []})

    plan = build_autonomous_research_plan(request)

    assert plan.blockers == []
    assert [step.tool_name for step in plan.steps] == [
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
    assert plan.steps[1].depends_on == ["prepare-1"]
    assert plan.steps[2].stage_kind == "monitor"
    assert plan.steps[2].resume_policy == "continue_until_terminal"
    assert all(step.tool_name.startswith("chem_compute_project_") for step in plan.steps)
    assert plan.steps[0].arguments["task_family"] == "surface_adsorption"


def test_chinese_question_gets_the_same_default_plan() -> None:
    request = _request().model_copy(
        update={
            "research_question": "比较 Cu 和 Ag 表面的中间体吸附能。",
            "steps": [],
        }
    )

    plan = build_autonomous_research_plan(request)

    assert plan.blockers == []
    assert plan.research_task_kind == "surface_adsorption"
    assert [step.step_id for step in plan.steps] == [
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


def test_missing_materials_is_a_structured_information_request() -> None:
    request = _request().model_copy(update={"materials": [], "steps": []})

    plan = build_autonomous_research_plan(request)

    assert plan.blockers == []
    assert plan.planning_status == "needs_information"
    assert "materials_or_structure_source" in plan.needs_information
    assert plan.steps == []


def test_missing_information_has_a_user_answerable_clarification_request() -> None:
    request = _request().model_copy(update={"materials": [], "steps": []})

    plan = build_autonomous_research_plan(request)

    assert [item.reason_code for item in plan.clarification_requests] == [
        "materials_or_structure_source"
    ]
    request_item = plan.clarification_requests[0]
    assert request_item.question
    assert request_item.answer_type == "path"
    assert request_item.blocking is True
    assert any(stage.startswith("input-readiness") for stage in request_item.required_for)
    assert request_item.auto_inference_allowed is False


def test_characterization_is_exposed_as_observations_and_route_candidates() -> None:
    request = _request().model_copy(
        update={"characterization": {"particle_size": {"value": 5.2, "unit": "nm"}}}
    )

    plan = build_autonomous_research_plan(request)

    assert [(item.key, item.value, item.unit) for item in plan.observations] == [
        ("particle_size", 5.2, "nm")
    ]
    assert plan.candidate_methods[0].method_id == "method.vasp.surface_adsorption.v1"
    assert plan.candidate_methods[0].evidence_level == "route_candidate"


def test_material_source_in_resource_scope_can_seed_a_preview_plan() -> None:
    request = _request().model_copy(
        update={
            "materials": [],
            "available_resources": {
                "project_root": "/project",
                "structure_path": "structures/cu.vasp",
            },
            "steps": [],
        }
    )

    plan = build_autonomous_research_plan(request)

    assert plan.needs_information == []
    assert plan.steps[0].arguments["structure_path"] == "structures/cu.vasp"


def test_continue_reinvokes_waiting_stage_but_keeps_prerequisites() -> None:
    request = _request(
        AutonomousToolStep(step_id="prepare", tool_name="chem_compute_project_prepare"),
        AutonomousToolStep(
            step_id="monitor",
            tool_name="chem_compute_project_status",
            depends_on=["prepare"],
            stage_kind="monitor",
        ),
    )
    request = request.model_copy(update={"execute_requested": True})
    calls: list[str] = []
    first = orchestrate_autonomous_research(
        request,
        lambda name, _args: (
            calls.append(name) or {"status": "ok" if name.endswith("prepare") else "running"}
        ),
    )
    calls.clear()

    second = continue_autonomous_research(
        request,
        first,
        lambda name, _args: calls.append(name) or {"status": "completed"},
    )

    assert first.status == "waiting"
    assert second.status == "completed"
    assert calls == ["chem_compute_project_status"]


def test_default_plan_uses_one_project_directory_per_material() -> None:
    request = _request().model_copy(
        update={
            "materials": ["structures/cu.vasp", "structures/ag.vasp"],
            "available_resources": {
                "project_root": "/project",
                "target": "cluster-a",
                "resources": {"max_cpus": 8},
            },
            "steps": [],
        }
    )

    plan = build_autonomous_research_plan(request)

    assert [step.step_id for step in plan.steps] == [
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
    assert plan.steps[0].arguments["task_id"].endswith("-1")
    assert plan.steps[5].arguments["task_id"].endswith("-2")
    assert plan.steps[0].arguments["structure_path"] == "structures/cu.vasp"
    assert plan.steps[5].arguments["structure_path"] == "structures/ag.vasp"
    assert "workdir" not in plan.steps[0].arguments
    assert plan.steps[0].arguments["resources"] == {"max_cpus": 8}
    assert any(step.tool_name == "chem_compute_project_submit" for step in plan.steps)


def test_orchestrator_pauses_before_collection_when_monitoring_is_still_running() -> None:
    request = _request(
        AutonomousToolStep(step_id="prepare", tool_name="chem_compute_project_prepare"),
        AutonomousToolStep(
            step_id="submit",
            tool_name="chem_compute_project_submit",
            depends_on=["prepare"],
        ),
        AutonomousToolStep(
            step_id="monitor",
            tool_name="chem_compute_project_status",
            depends_on=["submit"],
            stage_kind="monitor",
        ),
        AutonomousToolStep(
            step_id="collect",
            tool_name="chem_compute_project_collect",
            depends_on=["monitor"],
        ),
    )
    calls: list[str] = []

    def invoke(tool_name: str, arguments: dict[str, object]) -> dict[str, object]:
        calls.append(tool_name)
        if tool_name.endswith("status"):
            return {
                "status": "ok",
                "details": {"target_status": "RUNNING"},
                "job_id": "job-1",
            }
        return {"status": "submitted"} if tool_name.endswith("submit") else {"status": "ok"}

    receipt = orchestrate_autonomous_research(request, invoke)

    assert receipt.status == "waiting"
    assert receipt.needs_continuation is True
    assert receipt.current_stage == "monitor"
    assert receipt.next_stage == "collect"
    assert receipt.resume_token and receipt.resume_token.startswith("resume.")
    assert calls == [
        "chem_compute_project_prepare",
        "chem_compute_project_submit",
        "chem_compute_project_status",
    ]


def test_default_execution_flag_is_only_forwarded_to_generated_project_steps() -> None:
    request = _request().model_copy(update={"steps": [], "execute_requested": True})

    plan = build_autonomous_research_plan(request)

    assert all(step.arguments["execute"] is True for step in plan.steps)


def test_execution_switches_do_not_change_logical_plan_identity() -> None:
    request = _request()
    preview = build_autonomous_research_plan(request)
    execute = build_autonomous_research_plan(request.model_copy(update={"execute_requested": True}))
    assert preview.plan_id == execute.plan_id
    assert preview.steps[0].arguments["task_id"] == execute.steps[0].arguments["task_id"]
    different = build_autonomous_research_plan(
        request.model_copy(update={"materials": ["si.vasp"]})
    )
    assert different.plan_id != preview.plan_id


def test_independent_materials_wait_together_and_finish_incrementally() -> None:
    request = _request().model_copy(update={"execute_requested": True})
    plan = build_autonomous_research_plan(request)
    request = request.model_copy(update={"steps": plan.steps})
    calls = []
    finished = set()

    def invoke(name, arguments):
        stage = name.rsplit("_", 1)[-1]
        material = arguments["task_id"].rsplit("-", 1)[-1]
        calls.append((stage, material))
        if stage == "status":
            return {"status": "completed" if material in finished else "running"}
        return {"status": "collected" if stage == "collect" else "ok"}

    first = orchestrate_autonomous_research(request, invoke, plan_id=plan.plan_id)
    assert first.status == "waiting"
    assert first.waiting_stages == ["monitor-1", "monitor-2"]
    assert calls == [
        ("prepare", "1"),
        ("submit", "1"),
        ("status", "1"),
        ("prepare", "2"),
        ("submit", "2"),
        ("status", "2"),
    ]

    calls.clear()
    finished.add("1")
    second = continue_autonomous_research(request, first, invoke)
    assert second.status == "waiting"
    assert second.waiting_stages == ["monitor-2"]
    assert calls == [("status", "1"), ("collect", "1"), ("analyze", "1"), ("status", "2")]
    assert first.resume_token != second.resume_token

    calls.clear()
    finished.add("2")
    third = continue_autonomous_research(request, second, invoke)
    assert third.status == "completed"
    assert third.waiting_stages == []
    assert calls == [("status", "2"), ("collect", "2"), ("analyze", "2")]


def test_legacy_single_wait_receipt_remains_resumable() -> None:
    request = _request(
        AutonomousToolStep(
            step_id="monitor", tool_name="chem_compute_project_status", stage_kind="monitor"
        )
    )
    first = orchestrate_autonomous_research(request, lambda *_: {"status": "running"})
    from chem_compute_campaign.autonomous_orchestration import AutonomousRunReceipt

    legacy = first.model_dump()
    legacy.pop("waiting_stages", None)
    first = AutonomousRunReceipt.model_validate(legacy)
    final = continue_autonomous_research(
        request.model_copy(update={"execute_requested": True}),
        first,
        lambda *_: {"status": "completed"},
    )
    assert final.status == "completed"


@pytest.mark.parametrize(
    "corruption", ["duplicate_wait", "omitted_wait", "wrong_tool", "premature_child"]
)
def test_corrupt_multi_wait_receipt_cannot_invoke_tools(corruption) -> None:
    from chem_compute_campaign.autonomous_orchestration import AutonomousStepResult

    request = _request().model_copy(update={"execute_requested": True})
    plan = build_autonomous_research_plan(request)
    request = request.model_copy(update={"steps": plan.steps})
    first = orchestrate_autonomous_research(
        request,
        lambda name, _: {"status": "running" if name.endswith("status") else "ok"},
        plan_id=plan.plan_id,
    )
    if corruption == "duplicate_wait":
        first = first.model_copy(update={"waiting_stages": ["monitor-1", "monitor-1"]})
    elif corruption == "omitted_wait":
        first = first.model_copy(update={"waiting_stages": ["monitor-1"]})
    elif corruption == "wrong_tool":
        first = first.model_copy(
            update={
                "completed_steps": [
                    step.model_copy(update={"tool_name": "chem_compute_project_submit"})
                    if step.step_id == "monitor-2"
                    else step
                    for step in first.completed_steps
                ]
            }
        )
    else:
        child = AutonomousStepResult(
            step_id="collect-1",
            tool_name="chem_compute_project_collect",
            status="collected",
            result={"status": "collected"},
        )
        first = first.model_copy(update={"completed_steps": [*first.completed_steps, child]})
    calls = []
    result = continue_autonomous_research(
        request, first, lambda *args: calls.append(args) or {"status": "completed"}
    )
    assert result.status == "blocked"
    assert calls == []


def test_join_waits_for_every_prerequisite_without_repeating_completed_monitor() -> None:
    request = _request(
        AutonomousToolStep(
            step_id="a",
            tool_name="chem_compute_project_status",
            stage_kind="monitor",
            arguments={"task_id": "a"},
        ),
        AutonomousToolStep(
            step_id="b",
            tool_name="chem_compute_project_status",
            stage_kind="monitor",
            arguments={"task_id": "b"},
        ),
        AutonomousToolStep(
            step_id="join", tool_name="chem_compute_project_analyze", depends_on=["a", "b"]
        ),
    ).model_copy(update={"execute_requested": True})
    calls = []

    def invoke(name, arguments):
        calls.append(arguments.get("task_id", "join"))
        return {"status": "completed" if arguments.get("task_id") == "a" else "running"}

    first = orchestrate_autonomous_research(request, invoke)
    assert first.waiting_stages == ["b"]
    assert calls == ["a", "b"]
    calls.clear()
    final = continue_autonomous_research(
        request,
        first,
        lambda name, arguments: (
            calls.append(arguments.get("task_id", "join")) or {"status": "completed"}
        ),
    )
    assert final.status == "completed"
    assert calls == ["b", "join"]


@pytest.mark.parametrize("status", ["completed", "failed", "executing", "blocked"])
def test_terminal_receipt_cannot_replay_last_stage(status) -> None:
    from chem_compute_campaign.autonomous_orchestration import AutonomousRunReceipt

    request = _request(
        AutonomousToolStep(step_id="analyze", tool_name="chem_compute_project_analyze")
    )
    calls = []
    previous = AutonomousRunReceipt(status=status, current_stage="analyze", next_action="done")
    result = continue_autonomous_research(request, previous, lambda *args: calls.append(args))
    assert result.status == "blocked"
    assert calls == []


@pytest.mark.parametrize("lifecycle", ["failed", "cancelled", "review", "blocked"])
def test_failed_monitor_inside_ok_envelope_does_not_allow_collection(lifecycle) -> None:
    request = _request(
        AutonomousToolStep(
            step_id="monitor", tool_name="chem_compute_project_status", stage_kind="monitor"
        ),
        AutonomousToolStep(
            step_id="collect", tool_name="chem_compute_project_collect", depends_on=["monitor"]
        ),
    )
    calls = []
    result = orchestrate_autonomous_research(
        request,
        lambda name, _: calls.append(name) or {"status": "ok", "lifecycle_status": lifecycle},
    )
    assert result.status in {"blocked", "failed"}
    assert calls == ["chem_compute_project_status"]


@pytest.mark.parametrize(
    "material", ["smiles:O", "molecules/water.xyz", "molecules/water.mol", "molecules/water.sdf"]
)
def test_gaussian_molecule_source_enters_automatic_project_chain(material, tmp_path):
    request = AutonomousResearchRequest(
        research_question="Calculate molecular thermochemistry using Gaussian",
        materials=[material],
        available_resources={
            "project_root": str(tmp_path),
            "task_id": "molecule",
            "backend": "remote",
            "target": "test-cluster",
            "remote_root": "/remote/project",
            "material_settings": {
                material: {
                    "remote_workdir": "/remote/project/molecule",
                    "scientific_spec": {
                        "method": "HF",
                        "basis": "STO-3G",
                        "charge": 0,
                        "multiplicity": 1,
                    },
                }
            },
        },
        execute_requested=True,
    )
    plan = build_autonomous_research_plan(request)
    assert plan.steps, plan.needs_information
    prepare = plan.steps[0]
    assert prepare.arguments["input_file"] == "input.gjf"
    assert prepare.arguments["scientific_spec"]["basis"] == "STO-3G"
    assert prepare.arguments["input_bundle_arguments"] == (
        {"smiles": "O"} if material.startswith("smiles:") else {"structure_path": material}
    )
    assert [step.stage_kind for step in plan.steps] == [
        "prepare",
        "submit",
        "monitor",
        "collect",
        "analyze",
    ]
    # Submit restores the exact input name from the durable prepare record.
    assert "input_file" not in plan.steps[1].arguments
    assert "input_bundle_arguments" not in plan.steps[1].arguments


@pytest.mark.parametrize(
    "question",
    ["Single-point energy of water with Gaussian", "用 Gaussian 算水分子的单点能"],
)
def test_single_point_energy_question_enters_gaussian_sp_chain(question, tmp_path):
    request = AutonomousResearchRequest(
        research_question=question,
        materials=["smiles:O"],
        available_resources={
            "project_root": str(tmp_path),
            "task_id": "molecule",
            "backend": "remote",
            "target": "test-cluster",
            "remote_root": "/remote/project",
            "material_settings": {
                "smiles:O": {
                    "remote_workdir": "/remote/project/molecule",
                    "scientific_spec": {
                        "method": "HF",
                        "basis": "STO-3G",
                        "charge": 0,
                        "multiplicity": 1,
                    },
                }
            },
        },
        execute_requested=True,
    )
    plan = build_autonomous_research_plan(request)
    assert not plan.needs_information
    assert plan.steps[0].arguments["engine"] == "gaussian"
    assert plan.steps[0].arguments["task_family"] == "single_point_energy"
    assert [step.stage_kind for step in plan.steps] == [
        "prepare",
        "submit",
        "monitor",
        "collect",
        "analyze",
    ]
