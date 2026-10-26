from __future__ import annotations

import json
from pathlib import Path

import chem_compute_campaign.research_decision as research_decision_module
import pytest
from chem_compute_campaign.research_decision import (
    RESEARCH_INPUT_PROVENANCE_CONTRACT_VERSION,
    CampaignSpecModel,
    CandidateWorkflowModel,
    CandidateWorkflowSetModel,
    MethodDecisionModel,
    MethodModelingParameterDecisionModel,
    ModelingDecisionModel,
    ParameterDecisionSetModel,
    ResearchContextPackageModel,
    ResearchDecisionContractAuditStatus,
    ResearchDecisionPackageModel,
    ResearchQuestionModel,
    WorkflowScoreMatrixModel,
    audit_research_decision_contracts,
    bind_research_decision_evidence,
    build_research_context_package,
    build_research_question_from_mission,
    compile_campaign_spec_from_research_decision,
    compile_research_decision_package,
    compile_task_graph_from_research_decision,
    generate_candidate_workflows,
    infer_source_needs_for_research_question,
    route_specs_for_question,
    score_candidate_workflows,
    select_candidate_workflow,
    select_method_and_parameters,
)
from chem_compute_campaign.task_graph import (
    DecisionAuthorityBindingModel,
    ResearchDecisionTaskGraphModel,
    compile_research_decision_task_graph,
)

from chem_compute_lit import (
    SourceQualityGate,
    SourceQualityGateRequest,
    build_source_route_package,
    evaluate_source_quality_gate,
)


def _intake_refs(mission_ref: str) -> dict[str, object]:
    return {
        "source_refs": [f"source:user-goal.{mission_ref}"],
        "operator_ref": "operator:test-suite",
        "method_refs": ["method:research-question-normalization.v1"],
        "evidence_refs": [f"evidence:intake.{mission_ref}"],
    }


def test_route_catalogue_returns_independent_previews() -> None:
    question = build_research_question_from_mission(
        {"mission_id": "mission.phonon", "user_goal_text": "计算声子色散", **_intake_refs("phonon")}
    )
    first = route_specs_for_question(question)
    first[0]["expected_artifacts"].append("untrusted_artifact")

    second = route_specs_for_question(question)

    assert second[0]["workflow_type"] == "vasp_phonon"
    assert "untrusted_artifact" not in second[0]["expected_artifacts"]
    assert "final_domain_input" in question.forbidden_outputs


@pytest.mark.parametrize(
    ("mission_ref", "goal", "expected_kind", "expected_properties"),
    [
        (
            "mission.adsorption.co2.ni111",
            "Calculate CO2 adsorption energy on Ni(111) and report adsorption sites.",
            "surface_adsorption",
            ["adsorption_energy", "adsorption_sites"],
        ),
        (
            "mission.diffusion.li",
            "Estimate Li diffusion barrier through a layered oxide cathode.",
            "diffusion",
            ["diffusion_barrier"],
        ),
        (
            "mission.thermochemistry.methanol",
            "Compare gas phase methanol formation thermochemistry for candidate mechanisms.",
            "thermochemistry",
            ["reaction_energy"],
        ),
        (
            "mission.defect.vo",
            "Evaluate oxygen vacancy defect stability in rutile TiO2.",
            "defect_stability",
            ["defect_formation_energy"],
        ),
        (
            "mission.ml.screening",
            "Screen catalyst candidates with an ML surrogate before expensive validation.",
            "ml_screening",
            ["candidate_ranking"],
        ),
    ],
)
def test_build_research_question_from_mission_normalizes_supported_goal_fixtures(
    mission_ref: str,
    goal: str,
    expected_kind: str,
    expected_properties: list[str],
) -> None:
    question = build_research_question_from_mission(
        {
            "mission_id": mission_ref,
            "user_goal_text": goal,
            **_intake_refs(mission_ref),
            "accuracy_expectation": "engineering_validation",
            "budget_constraints": {"max_walltime_minutes": 30},
            "required_outputs": ["table", "report"],
        }
    )

    assert isinstance(question, ResearchQuestionModel)
    assert question.research_question_id == f"rq.{mission_ref}"
    assert question.mission_ref == mission_ref
    assert question.user_goal_text == goal
    assert expected_kind in question.normalized_question
    assert question.target_system["research_task_kind"] == expected_kind
    assert question.target_properties == expected_properties
    assert question.accuracy_expectation == "engineering_validation"
    assert question.budget_constraints == {"max_walltime_minutes": 30}
    assert question.required_outputs == ["table", "report"]
    assert question.source_refs == [f"source:user-goal.{mission_ref}"]
    assert question.operator_ref == "operator:test-suite"
    assert question.method_refs == ["method:research-question-normalization.v1"]
    assert question.evidence_refs == [f"evidence:intake.{mission_ref}"]
    assert question.ambiguity_flags == []
    assert question.blocks_taskgraph_compilation is False
    assert question.forbidden_outputs == [
        "TaskGraphModel",
        "final_domain_input",
        "RunHandle",
        "remote_submit_receipt",
        "accepted_claim",
        "scientific_conclusion",
        "capability_promoted",
    ]


def test_audit_research_decision_objects_lists_design_gaps() -> None:
    audit = audit_research_decision_contracts()

    assert (
        getattr(research_decision_module, "SCIENTIFIC_DECISION_CONTRACT_VERSION", None)
        == "chem_compute_campaign.scientific_decision.v1"
    )
    assert (
        RESEARCH_INPUT_PROVENANCE_CONTRACT_VERSION
        == "chem_compute_campaign.research_input_provenance.v1"
    )
    assert isinstance(audit, ResearchDecisionContractAuditStatus)
    assert audit.qualification_ceiling == "audit_only"
    assert audit.no_execution_boundary is True
    assert "ResearchQuestion.target_system" in audit.implemented_decision_fields
    assert "ResearchQuestion.source_refs" in audit.implemented_decision_fields
    assert "ResearchQuestion.operator_ref" in audit.implemented_decision_fields
    assert "ResearchContextPackage.evidence_refs" in audit.implemented_decision_fields
    assert "CandidateWorkflow.research_context_ref" in audit.implemented_decision_fields
    assert "CandidateWorkflow.evidence_refs" in audit.implemented_decision_fields
    assert "CandidateWorkflow.score_breakdown" in audit.implemented_decision_fields
    assert (
        audit.semantic_field_bridges["MethodDecision.selected_method_profile"]
        == "MethodDecision.method_profile_ref"
    )
    assert audit.missing_decision_fields_by_object["MethodDecision"] == []
    assert audit.missing_decision_fields_by_object["ModelingDecision"] == []
    assert audit.missing_decision_fields_by_object["ParameterDecisionSet"] == []
    assert "SelectedWorkflowDecision.rationale_refs" in audit.provenance_link_gaps
    assert "CandidateWorkflow.source_route_refs" not in audit.provenance_link_gaps
    assert "WorkflowScoreMatrix.score_records_to_source_records" not in audit.provenance_link_gaps
    assert "ResearchDecisionPackage.evidence_package_refs" not in audit.provenance_link_gaps
    assert (
        "TaskGraph.domain_node_requires_method_modeling_parameter_decision_refs"
        in audit.downstream_taskgraph_input_gaps
    )
    assert audit.forbidden_outputs == [
        "TaskGraphModel",
        "final_domain_input",
        "RunHandle",
        "remote_submit_receipt",
        "accepted_claim",
        "scientific_conclusion",
        "capability_promoted",
    ]


def test_ambiguous_research_question_blocks_taskgraph_compilation() -> None:
    question = build_research_question_from_mission(
        {
            "mission_id": "mission.ambiguous",
            "user_goal_text": "Run the usual calculation for my system.",
            **_intake_refs("mission.ambiguous"),
        }
    )

    assert question.target_system["research_task_kind"] == "ambiguous"
    assert question.target_properties == []
    assert question.ambiguity_flags == [
        "target_system_missing",
        "target_property_missing",
        "research_task_kind_unclear",
    ]
    assert question.blocks_taskgraph_compilation is True
    assert question.clarification_required is True


def test_research_question_model_rejects_missing_required_scientific_fields() -> None:
    with pytest.raises(ValueError, match="target_system must be a non-empty mapping"):
        ResearchQuestionModel(
            research_question_id="rq.invalid",
            mission_ref="mission.invalid",
            user_goal_text="Calculate adsorption energy.",
            normalized_question="surface_adsorption question",
            target_system={},
            target_properties=["adsorption_energy"],
            **_intake_refs("mission.invalid"),
        )

    with pytest.raises(ValueError, match="target_properties must be non-empty"):
        ResearchQuestionModel(
            research_question_id="rq.invalid",
            mission_ref="mission.invalid",
            user_goal_text="Calculate adsorption energy.",
            normalized_question="surface_adsorption question",
            target_system={"research_task_kind": "surface_adsorption"},
            target_properties=[],
            **_intake_refs("mission.invalid"),
        )


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("source_refs", []),
        ("operator_ref", ""),
        ("method_refs", []),
        ("evidence_refs", []),
    ],
)
def test_research_question_intake_rejects_missing_provenance_refs(
    field_name: str,
    invalid_value: object,
) -> None:
    mission = {
        "mission_id": "mission.provenance-required",
        "user_goal_text": "Calculate CO2 adsorption energy on Ni(111).",
        **_intake_refs("mission.provenance-required"),
    }
    mission[field_name] = invalid_value

    with pytest.raises(ValueError, match=field_name):
        build_research_question_from_mission(mission)


def _adsorption_question() -> ResearchQuestionModel:
    return build_research_question_from_mission(
        {
            "mission_id": "mission.adsorption.co2.ni111",
            "user_goal_text": "Calculate CO2 adsorption energy on Ni(111) and report adsorption sites.",
            **_intake_refs("mission.adsorption.co2.ni111"),
        }
    )


def _source_quality_gate() -> SourceQualityGate:
    route_package = build_source_route_package(
        {
            "route_id": "source-route.co2.adsorption",
            "research_question_ref": "rq.mission.adsorption.co2.ni111",
            "query_intent": "Find method and parameter evidence for CO2 adsorption.",
            "provider_candidates": ["provider.crossref", "provider.openalex"],
            "source_candidates": [
                {
                    "source_ref": "doi:10.1038/s41929-023-01008-0",
                    "source_type": "journal-article",
                    "evidence_role": "method",
                },
                {
                    "source_ref": "doi:10.1021/example-editorial",
                    "source_type": "editorial",
                    "evidence_role": "background",
                },
                {
                    "source_ref": "docs:vasp-incar",
                    "source_type": "official-documentation",
                    "evidence_role": "parameter",
                },
            ],
            "tool_capability_refs": ["tool-audit:vasp", "tool-audit:crossref"],
            "old_project_refs": ["legacy.vasp.adsorption.templates"],
        }
    )
    return evaluate_source_quality_gate(SourceQualityGateRequest(route_package=route_package))


def _question_for_goal(mission_id: str, user_goal_text: str) -> ResearchQuestionModel:
    return build_research_question_from_mission(
        {
            "mission_id": mission_id,
            "user_goal_text": user_goal_text,
            **_intake_refs(mission_id),
        }
    )


def _source_quality_gate_for_question(question: ResearchQuestionModel) -> SourceQualityGate:
    return evaluate_source_quality_gate(
        SourceQualityGateRequest(
            route_package=build_source_route_package(
                {
                    "route_id": f"source-route.{question.research_question_id}",
                    "research_question_ref": question.research_question_id,
                    "query_intent": "Find method and parameter evidence.",
                    "provider_candidates": ["provider.crossref", "provider.openalex"],
                    "source_candidates": [
                        {
                            "source_ref": "doi:10.1038/s41929-023-01008-0",
                            "source_type": "journal-article",
                            "evidence_role": "method",
                        },
                        {
                            "source_ref": "docs:engine-method-parameters",
                            "source_type": "official-documentation",
                            "evidence_role": "parameter",
                        },
                    ],
                    "tool_capability_refs": [
                        "tool-audit:vasp",
                        "tool-audit:gaussian",
                        "tool-audit:md",
                        "tool-audit:ml",
                    ],
                    "old_project_refs": ["legacy.route.reference"],
                }
            )
        )
    )


def _context_for_question(question: ResearchQuestionModel) -> ResearchContextPackageModel:
    return build_research_context_package(
        {
            "research_question": question,
            "source_needs": infer_source_needs_for_research_question(question),
            "source_quality_gate": _source_quality_gate_for_question(question),
            "tool_capability_refs": [
                "tool-audit:vasp",
                "tool-audit:gaussian",
                "tool-audit:md",
                "tool-audit:ml",
            ],
            "old_project_refs": ["legacy.route.reference"],
        }
    )


def _source_route_package_for_context(context: ResearchContextPackageModel) -> object:
    return build_source_route_package(
        {
            "route_id": f"source-route.{context.context_id}",
            "research_question_ref": context.research_question_ref,
            "query_intent": "Capture research decision source refs.",
            "provider_candidates": ["provider.crossref", "provider.openalex"],
            "source_candidates": [
                {
                    "source_ref": source_ref,
                    "source_type": (
                        "official-documentation"
                        if source_ref.startswith("docs:")
                        else "journal-article"
                    ),
                    "evidence_role": "decision_source",
                }
                for source_ref in context.source_records
            ],
        }
    )


def test_infer_source_needs_for_research_question_separates_required_evidence() -> None:
    source_needs = infer_source_needs_for_research_question(_adsorption_question())

    assert source_needs.research_question_ref == "rq.mission.adsorption.co2.ni111"
    assert source_needs.provider_candidates == ["provider.crossref", "provider.openalex"]
    assert "official_software_documentation" in source_needs.required_source_types
    assert "method_evidence" in source_needs.required_evidence_roles
    assert "parameter_evidence" in source_needs.required_evidence_roles
    assert source_needs.no_claim_boundary is True
    assert source_needs.forbidden_outputs == [
        "TaskGraphModel",
        "final_domain_input",
        "RunHandle",
        "remote_submit_receipt",
        "accepted_claim",
        "scientific_conclusion",
        "capability_promoted",
    ]


def test_build_research_context_package_separates_evidence_and_tool_availability() -> None:
    question = _adsorption_question()
    source_needs = infer_source_needs_for_research_question(question)
    gate = _source_quality_gate()

    context = build_research_context_package(
        {
            "research_question": question,
            "source_needs": source_needs,
            "source_quality_gate": gate,
            "source_records": [
                "doi:10.1038/s41929-023-01008-0",
                "doi:10.1021/example-editorial",
                "docs:vasp-incar",
            ],
            "old_project_refs": ["legacy.vasp.adsorption.templates"],
            "tool_capability_refs": ["tool-audit:vasp", "tool-audit:crossref"],
        }
    )

    assert isinstance(context, ResearchContextPackageModel)
    assert context.context_id == "context.rq.mission.adsorption.co2.ni111"
    assert context.research_question_ref == question.research_question_id
    assert context.source_records == [
        *question.source_refs,
        "doi:10.1038/s41929-023-01008-0",
        "doi:10.1021/example-editorial",
        "docs:vasp-incar",
    ]
    assert context.background_evidence == [{"source_ref": "doi:10.1021/example-editorial"}]
    assert context.method_evidence == [{"source_ref": "doi:10.1038/s41929-023-01008-0"}]
    assert context.parameter_evidence == [{"source_ref": "docs:vasp-incar"}]
    assert context.operator_ref == question.operator_ref
    assert context.method_refs == question.method_refs
    assert context.evidence_refs == [*question.evidence_refs, gate.gate_id]
    assert context.tool_availability == [
        {"tool_ref": "tool-audit:vasp", "authority": "availability_only"},
        {"tool_ref": "tool-audit:crossref", "authority": "availability_only"},
    ]
    assert context.evidence_gaps == []
    assert context.blocks_candidate_workflows is False
    assert context.no_claim_boundary is True
    assert context.forbidden_outputs == source_needs.forbidden_outputs


def test_research_context_package_rejects_unverified_source_records() -> None:
    question = _adsorption_question()

    with pytest.raises(ValueError, match="source_records must be backed"):
        build_research_context_package(
            {
                "research_question": question,
                "source_needs": infer_source_needs_for_research_question(question),
                "source_quality_gate": _source_quality_gate_for_question(question),
                "source_records": ["source:unverified-context-input"],
            }
        )


def test_research_context_package_blocks_missing_parameter_evidence() -> None:
    question = _adsorption_question()
    route_package = build_source_route_package(
        {
            "route_id": "source-route.parameter-gap",
            "research_question_ref": question.research_question_id,
            "query_intent": "Find source records with no parameter evidence.",
            "provider_candidates": ["provider.crossref"],
            "source_candidates": [
                {
                    "source_ref": "doi:10.1021/background-review",
                    "source_type": "review",
                    "evidence_role": "parameter",
                }
            ],
        }
    )
    gate = evaluate_source_quality_gate(SourceQualityGateRequest(route_package=route_package))

    context = build_research_context_package(
        {
            "research_question": question,
            "source_needs": infer_source_needs_for_research_question(question),
            "source_quality_gate": gate,
            "source_records": ["doi:10.1021/background-review"],
        }
    )

    assert context.parameter_evidence == []
    assert "parameter_evidence_gap" in context.evidence_gaps
    assert context.blocks_candidate_workflows is True
    assert context.block_reasons == ["parameter_evidence_gap", "method_evidence_gap"]


@pytest.mark.parametrize(
    ("mission_id", "goal", "expected_route_types"),
    [
        (
            "mission.adsorption.routes",
            "Calculate CO2 adsorption energy on Ni(111) and report adsorption sites.",
            {"structure_preview_only", "vasp_surface_adsorption", "cross_domain_validation"},
        ),
        (
            "mission.diffusion.routes",
            "Estimate Li diffusion barrier through a layered oxide cathode.",
            {"structure_preview_only", "vasp_neb", "md_diffusion_or_stability"},
        ),
        (
            "mission.thermochemistry.routes",
            "Compare gas phase methanol formation thermochemistry for candidate mechanisms.",
            {"literature_only_review", "gaussian_sp_opt_freq", "cross_domain_validation"},
        ),
    ],
)
def test_generate_candidate_workflows_emits_multiple_plausible_routes(
    mission_id: str,
    goal: str,
    expected_route_types: set[str],
) -> None:
    question = _question_for_goal(mission_id, goal)
    context = _context_for_question(question)

    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )

    assert isinstance(workflow_set, CandidateWorkflowSetModel)
    assert workflow_set.research_question_ref == question.research_question_id
    assert workflow_set.research_context_ref == context.context_id
    assert workflow_set.manual_reproduction_mode is False
    assert workflow_set.blocked is False
    assert len(workflow_set.candidates) >= 3
    assert {candidate.workflow_type for candidate in workflow_set.candidates}.issuperset(
        expected_route_types
    )
    assert len({candidate.workflow_type for candidate in workflow_set.candidates}) > 1
    assert workflow_set.forbidden_outputs == context.forbidden_outputs

    for candidate in workflow_set.candidates:
        assert isinstance(candidate, CandidateWorkflowModel)
        assert candidate.workflow_id.startswith(f"candidate.{question.research_question_id}.")
        assert candidate.target_property in question.target_properties
        assert candidate.research_question_ref == question.research_question_id
        assert candidate.research_context_ref == context.context_id
        assert candidate.source_refs == context.source_records
        assert candidate.operator_ref == context.operator_ref
        assert candidate.method_refs == context.method_refs
        assert candidate.evidence_refs == context.evidence_refs
        assert candidate.modeling_assumptions
        assert candidate.method_profile_candidates
        assert candidate.parameter_decision_candidates
        assert candidate.required_capabilities
        assert candidate.required_tools
        assert candidate.expected_artifacts
        assert candidate.expected_evidence_level
        assert candidate.score_breakdown
        assert candidate.rejection_or_selection_rationale
        assert candidate.no_claim_boundary is True
        assert "scientific_conclusion" in candidate.forbidden_outputs
        if candidate.workflow_type == "md_diffusion_or_stability":
            assert set(candidate.parameter_decision_candidates).issuperset(
                {
                    "parameter.md.backend",
                    "parameter.md.force_field",
                    "parameter.md.temperature",
                    "parameter.md.pressure",
                    "parameter.md.timestep",
                    "parameter.md.thermostat",
                    "parameter.md.barostat",
                    "parameter.md.equilibration_length",
                    "parameter.md.production_length",
                    "parameter.md.trajectory_stride_steps",
                }
            )


def test_candidate_workflow_generation_blocks_context_evidence_gaps() -> None:
    question = _adsorption_question()
    route_package = build_source_route_package(
        {
            "route_id": "source-route.workflow-gap",
            "research_question_ref": question.research_question_id,
            "query_intent": "Find source records with no method or parameter evidence.",
            "provider_candidates": ["provider.crossref"],
            "source_candidates": [
                {
                    "source_ref": "doi:10.1021/background-review",
                    "source_type": "review",
                    "evidence_role": "background",
                }
            ],
        }
    )
    context = build_research_context_package(
        {
            "research_question": question,
            "source_needs": infer_source_needs_for_research_question(question),
            "source_quality_gate": evaluate_source_quality_gate(
                SourceQualityGateRequest(route_package=route_package)
            ),
            "source_records": ["doi:10.1021/background-review"],
        }
    )

    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )

    assert workflow_set.blocked is True
    assert workflow_set.candidates == []
    assert workflow_set.block_reasons == context.block_reasons
    assert "evidence gap blocks route generation" in workflow_set.generation_notes


def test_single_candidate_requires_manual_reproduction_mode() -> None:
    question = _adsorption_question()
    context = _context_for_question(question)

    with pytest.raises(ValueError, match="single fixed-template candidate"):
        generate_candidate_workflows(
            {
                "research_question": question,
                "research_context_package": context,
                "candidate_route_types": ["vasp_surface_adsorption"],
            }
        )

    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_route_types": ["vasp_surface_adsorption"],
            "manual_reproduction_mode": True,
        }
    )

    assert workflow_set.manual_reproduction_mode is True
    assert len(workflow_set.candidates) == 1
    assert workflow_set.candidates[0].workflow_type == "vasp_surface_adsorption"


def test_score_candidate_workflows_covers_required_dimensions() -> None:
    question = _adsorption_question()
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )

    score_matrix = score_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "user_constraints": {"max_compute_cost": "preview_or_single_dft"},
        }
    )

    assert isinstance(score_matrix, WorkflowScoreMatrixModel)
    assert score_matrix.candidate_workflow_set_ref == workflow_set.candidate_workflow_set_id
    assert score_matrix.no_claim_boundary is True
    assert "scientific_conclusion" in score_matrix.forbidden_outputs
    assert len(score_matrix.score_records) == len(workflow_set.candidates)
    assert score_matrix.ranking == [
        record.workflow_ref
        for record in sorted(
            score_matrix.score_records,
            key=lambda record: (
                -record.total_score,
                record.human_review_required,
                record.workflow_ref,
            ),
        )
    ]

    required_dimensions = {
        "scientific_fit",
        "evidence_strength",
        "compute_cost",
        "setup_risk",
        "execution_risk",
        "recovery_ease",
        "available_capability",
        "source_support",
        "user_constraint_fit",
    }
    candidates_by_ref = {candidate.workflow_id: candidate for candidate in workflow_set.candidates}
    for score_record in score_matrix.score_records:
        assert set(score_record.score_breakdown) == required_dimensions
        assert score_record.total_score > 0
        assert score_record.rationale
        assert (
            score_record.evidence_refs == candidates_by_ref[score_record.workflow_ref].evidence_refs
        )
        assert score_record.execution_approved is False

    high_cost_records = [
        record for record in score_matrix.score_records if record.compute_cost_label == "high"
    ]
    assert high_cost_records
    assert all(record.human_review_required for record in high_cost_records)


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("source_records", []),
        ("operator_ref", ""),
        ("method_refs", []),
        ("evidence_refs", []),
    ],
)
def test_score_candidate_workflows_revalidates_context_provenance(
    field_name: str,
    invalid_value: object,
) -> None:
    question = _adsorption_question()
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )
    invalid_context = context.model_copy(update={field_name: invalid_value})

    with pytest.raises(ValueError, match=field_name):
        score_candidate_workflows(
            {
                "research_question": question,
                "research_context_package": invalid_context,
                "candidate_workflow_set": workflow_set,
            }
        )


def test_score_candidate_workflows_rejects_missing_and_tampered_chain_refs() -> None:
    question = _adsorption_question()
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )

    with pytest.raises(ValueError, match="research_question"):
        score_candidate_workflows({"candidate_workflow_set": workflow_set})

    tampered_candidate = workflow_set.candidates[0].model_copy(
        update={"evidence_refs": ["evidence:tampered"]}
    )
    tampered_workflow_set = workflow_set.model_copy(
        update={"candidates": [tampered_candidate, *workflow_set.candidates[1:]]}
    )
    with pytest.raises(ValueError, match="candidate evidence_refs must match research context"):
        score_candidate_workflows(
            {
                "research_question": question,
                "research_context_package": context,
                "candidate_workflow_set": tampered_workflow_set,
            }
        )


def test_select_candidate_workflow_returns_selected_and_rejected_rationale() -> None:
    question = _question_for_goal(
        "mission.diffusion.scoring",
        "Estimate Li diffusion barrier through a layered oxide cathode.",
    )
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )
    score_matrix = score_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
        }
    )

    decision = select_candidate_workflow({"workflow_score_matrix": score_matrix})

    assert decision.selected_workflow_ref in {
        candidate.workflow_id for candidate in workflow_set.candidates
    }
    assert decision.selected_rationale
    assert decision.selected_evidence_refs
    assert decision.rejected_workflows
    assert {rejected.workflow_ref for rejected in decision.rejected_workflows}.isdisjoint(
        {decision.selected_workflow_ref}
    )
    assert all(rejected.rationale for rejected in decision.rejected_workflows)
    assert all(rejected.evidence_refs for rejected in decision.rejected_workflows)
    records_by_ref = {record.workflow_ref: record for record in score_matrix.score_records}
    assert all(
        records_by_ref[rejected.workflow_ref].rationale in rejected.rationale
        for rejected in decision.rejected_workflows
    )
    assert all(
        rejected.review_reasons == records_by_ref[rejected.workflow_ref].review_reasons
        for rejected in decision.rejected_workflows
    )
    assert decision.execution_approved is False
    assert decision.no_claim_boundary is True
    assert "accepted_claim" in decision.forbidden_outputs


def test_scope_conflict_requires_human_review_instead_of_auto_execution() -> None:
    question = _question_for_goal(
        "mission.thermochemistry.scope",
        "Compare gas phase methanol formation thermochemistry for candidate mechanisms.",
    )
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )
    score_matrix = score_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "scientific_scope_conflicts": ["cross_domain_validation"],
        }
    )

    conflict_record = next(
        record
        for record in score_matrix.score_records
        if record.workflow_type == "cross_domain_validation"
    )
    assert conflict_record.human_review_required is True
    assert "scientific_scope_conflict" in conflict_record.review_reasons
    assert conflict_record.execution_approved is False

    decision = select_candidate_workflow({"workflow_score_matrix": score_matrix})

    assert decision.execution_approved is False
    assert decision.human_review_required is True
    assert "approval_or_scoring_review_required" in decision.decision_notes


def _selected_adsorption_decision_inputs() -> tuple[
    ResearchContextPackageModel,
    CandidateWorkflowSetModel,
    CandidateWorkflowModel,
    object,
]:
    question = _adsorption_question()
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )
    score_matrix = score_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
        }
    )
    selected_workflow = select_candidate_workflow({"workflow_score_matrix": score_matrix})
    selected_candidate = next(
        candidate
        for candidate in workflow_set.candidates
        if candidate.workflow_id == selected_workflow.selected_workflow_ref
    )
    return context, workflow_set, selected_candidate, selected_workflow


def _versioned_method_profile_ref(profile_ref: str) -> str:
    version = profile_ref.rsplit(".v", maxsplit=1)
    return profile_ref if len(version) == 2 and version[1].isdigit() else f"{profile_ref}.v1"


def _explicit_scientific_decisions(
    *,
    context: ResearchContextPackageModel,
    selected_candidate: CandidateWorkflowModel,
    parameter_source_overrides: dict[str, dict[str, object]] | None = None,
    unresolved_choices: list[str] | None = None,
) -> dict[str, object]:
    method_profile_ref = _versioned_method_profile_ref(
        selected_candidate.method_profile_candidates[0]
    )
    rejected_method_profiles = [
        _versioned_method_profile_ref(profile_ref)
        for profile_ref in selected_candidate.method_profile_candidates[1:]
    ]
    method_source_refs = [
        str(record["source_ref"]) for record in context.method_evidence if record.get("source_ref")
    ]
    parameter_source_ref = str(context.parameter_evidence[0]["source_ref"])
    parameter_sources: dict[str, dict[str, object]] = {
        parameter_ref: {
            "source_ref": parameter_source_ref,
            "decision_ref": f"decision:test-suite.{parameter_ref}.v1",
        }
        for parameter_ref in selected_candidate.parameter_decision_candidates
    }
    parameter_sources.update(parameter_source_overrides or {})
    parameter_values: dict[str, object] = {
        parameter_ref: f"explicit-value:{parameter_ref}"
        for parameter_ref in selected_candidate.parameter_decision_candidates
    }
    missing_parameter_sources = [
        parameter_ref
        for parameter_ref, source_record in parameter_sources.items()
        if not any(
            source_record.get(key)
            for key in (
                "source_ref",
                "rule_ref",
                "default_profile_ref",
                "human_decision_ref",
            )
        )
    ]
    unresolved = list(unresolved_choices or [])
    is_ml = selected_candidate.workflow_type == "ml_screening"
    is_md = selected_candidate.workflow_type.startswith("md_")
    is_gaussian = selected_candidate.workflow_type.startswith("gaussian_")
    if is_ml:
        system_model_type = "dataset"
        domain = "ml"
        method_family = "ml"
    elif is_md:
        system_model_type = "trajectory"
        domain = "md"
        method_family = "md"
    elif is_gaussian:
        system_model_type = "molecular"
        domain = "gaussian"
        method_family = "gaussian"
    elif method_profile_ref.startswith("method.vasp."):
        system_model_type = "slab"
        domain = "vasp"
        method_family = "vasp"
    elif method_profile_ref.startswith("method.literature."):
        system_model_type = "molecular"
        domain = "lit"
        method_family = "literature"
    else:
        system_model_type = "slab"
        domain = "structure"
        method_family = "structure_preview"

    method_decision = MethodDecisionModel(
        method_decision_id=f"method-decision.{selected_candidate.workflow_id}",
        selected_workflow_ref=selected_candidate.workflow_id,
        selected_workflow_type=selected_candidate.workflow_type,
        method_profile_ref=method_profile_ref,
        method_family=method_family,
        method_source_refs=method_source_refs,
        decision_basis=["selected_workflow_decision", "explicit_method_decision"],
        rejected_method_profiles=rejected_method_profiles,
        approval_required=False,
        forbidden_outputs=selected_candidate.forbidden_outputs,
    )
    modeling_decision = ModelingDecisionModel(
        modeling_decision_id=f"modeling-decision.{selected_candidate.workflow_id}",
        selected_workflow_ref=selected_candidate.workflow_id,
        selected_workflow_type=selected_candidate.workflow_type,
        system_model_type=system_model_type,
        structure_refs=([] if is_ml else ["structure:fixture.explicit-system.v1"]),
        charge_spin=({"charge": 0, "multiplicity": 1} if system_model_type == "molecular" else {}),
        surface_model=(
            {"slab_ref": "structure:fixture.explicit-system.v1"}
            if system_model_type == "slab"
            else {}
        ),
        defect_model={},
        md_system_model=(
            {
                "topology_ref": "topology:fixture.explicit-system.v1",
                "force_field_ref": "force-field:fixture.explicit-system.v1",
            }
            if is_md
            else {}
        ),
        ml_data_model=(
            {
                "dataset_ref": "dataset:fixture.explicit-candidates.v1",
                "split_ref": "split:fixture.explicit-candidates.v1",
            }
            if is_ml
            else {}
        ),
        modeling_assumptions=selected_candidate.modeling_assumptions,
        modeling_basis_refs=[*method_source_refs, method_profile_ref],
        unresolved_choices=unresolved,
        blocks_real_execution=bool(unresolved),
        blocks_final_input_compilation=bool(unresolved),
        downstream_validation_required=is_ml,
        ml_prediction_replaces_validation=False,
        proposed_downstream_validation_nodes=(
            [
                "vasp_validation_candidate",
                "gaussian_validation_candidate",
                "md_validation_candidate",
            ]
            if is_ml
            else []
        ),
        forbidden_outputs=selected_candidate.forbidden_outputs,
    )
    parameter_decision_set = ParameterDecisionSetModel(
        parameter_decision_set_id=f"parameter-decisions.{selected_candidate.workflow_id}",
        selected_workflow_ref=selected_candidate.workflow_id,
        selected_workflow_type=selected_candidate.workflow_type,
        domain=domain,
        parameter_values=parameter_values,
        parameter_sources=parameter_sources,
        confidence="medium",
        requires_preflight=True,
        requires_approval=False,
        forbidden_auto_upgrade=[
            "final_input_compilation",
            "execution_approval",
            "scientific_claim",
        ],
        missing_parameter_sources=missing_parameter_sources,
        block_reasons=(["missing_parameter_source"] if missing_parameter_sources else []),
        blocks_real_execution=bool(missing_parameter_sources),
        blocks_final_input_compilation=bool(missing_parameter_sources),
        forbidden_outputs=selected_candidate.forbidden_outputs,
    )
    return {
        "method_decision": method_decision,
        "modeling_decision": modeling_decision,
        "parameter_decision_set": parameter_decision_set,
    }


@pytest.mark.parametrize(
    ("fixture_name", "expected_blocks"),
    [
        ("method_modeling_parameter_adsorption.json", False),
        ("parameter_missing_source_blocked.json", True),
    ],
)
def test_scientific_decision_fixtures_validate_explicit_contract(
    fixture_name: str,
    expected_blocks: bool,
) -> None:
    fixture_path = Path(__file__).resolve().parents[3] / "fixtures" / "campaign" / fixture_name
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))["payload"]

    decision = MethodModelingParameterDecisionModel.model_validate(payload)

    assert decision.blocks_real_execution is expected_blocks
    assert decision.blocks_final_input_compilation is expected_blocks
    assert decision.method_decision.method_profile_ref.endswith(".v1")
    assert decision.parameter_decision_set.forbidden_auto_upgrade


def test_candidate_method_profile_refs_are_versioned() -> None:
    _context, workflow_set, _selected_candidate, _selected_workflow = (
        _selected_adsorption_decision_inputs()
    )

    for candidate in workflow_set.candidates:
        assert candidate.method_profile_candidates
        assert all(
            profile_ref.rsplit(".v", maxsplit=1)[-1].isdigit()
            for profile_ref in candidate.method_profile_candidates
        )


@pytest.mark.parametrize(
    "missing_decision_key",
    ["method_decision", "modeling_decision", "parameter_decision_set"],
)
def test_select_method_and_parameters_requires_explicit_decisions(
    missing_decision_key: str,
) -> None:
    context, workflow_set, selected_candidate, selected_workflow = (
        _selected_adsorption_decision_inputs()
    )
    explicit_decisions = _explicit_scientific_decisions(
        context=context,
        selected_candidate=selected_candidate,
    )
    explicit_decisions.pop(missing_decision_key)

    with pytest.raises(ValueError, match=missing_decision_key):
        select_method_and_parameters(
            {
                "research_context_package": context,
                "candidate_workflow_set": workflow_set,
                "selected_workflow_decision": selected_workflow,
                **explicit_decisions,
            }
        )


def test_select_method_and_parameters_rejects_unversioned_method_profile_copy() -> None:
    context, workflow_set, selected_candidate, selected_workflow = (
        _selected_adsorption_decision_inputs()
    )
    explicit_decisions = _explicit_scientific_decisions(
        context=context,
        selected_candidate=selected_candidate,
    )
    method_decision = explicit_decisions["method_decision"]
    assert isinstance(method_decision, MethodDecisionModel)
    explicit_decisions["method_decision"] = method_decision.model_copy(
        update={"method_profile_ref": "method.structure_preview.unversioned"}
    )

    with pytest.raises(ValueError, match="versioned method profile"):
        select_method_and_parameters(
            {
                "research_context_package": context,
                "candidate_workflow_set": workflow_set,
                "selected_workflow_decision": selected_workflow,
                **explicit_decisions,
            }
        )


def test_select_method_and_parameters_revalidates_copied_modeling_decision() -> None:
    context, workflow_set, selected_candidate, selected_workflow = (
        _selected_adsorption_decision_inputs()
    )
    explicit_decisions = _explicit_scientific_decisions(
        context=context,
        selected_candidate=selected_candidate,
    )
    modeling_decision = explicit_decisions["modeling_decision"]
    assert isinstance(modeling_decision, ModelingDecisionModel)
    explicit_decisions["modeling_decision"] = modeling_decision.model_copy(
        update={"modeling_assumptions": []}
    )

    with pytest.raises(ValueError, match="modeling_assumptions"):
        select_method_and_parameters(
            {
                "research_context_package": context,
                "candidate_workflow_set": workflow_set,
                "selected_workflow_decision": selected_workflow,
                **explicit_decisions,
            }
        )


def test_select_method_and_parameters_rejects_unrecorded_parameter_source_gap() -> None:
    context, workflow_set, selected_candidate, selected_workflow = (
        _selected_adsorption_decision_inputs()
    )
    explicit_decisions = _explicit_scientific_decisions(
        context=context,
        selected_candidate=selected_candidate,
    )
    parameter_decision_set = explicit_decisions["parameter_decision_set"]
    assert isinstance(parameter_decision_set, ParameterDecisionSetModel)
    parameter_sources = {
        key: dict(value) for key, value in parameter_decision_set.parameter_sources.items()
    }
    parameter_sources[selected_candidate.parameter_decision_candidates[0]] = {}
    explicit_decisions["parameter_decision_set"] = parameter_decision_set.model_copy(
        update={"parameter_sources": parameter_sources}
    )

    with pytest.raises(ValueError, match="missing_parameter_sources"):
        select_method_and_parameters(
            {
                "research_context_package": context,
                "candidate_workflow_set": workflow_set,
                "selected_workflow_decision": selected_workflow,
                **explicit_decisions,
            }
        )


def test_unresolved_modeling_choices_block_execution_and_final_inputs() -> None:
    context, workflow_set, selected_candidate, selected_workflow = (
        _selected_adsorption_decision_inputs()
    )
    explicit_decisions = _explicit_scientific_decisions(
        context=context,
        selected_candidate=selected_candidate,
        unresolved_choices=["surface_coverage_requires_operator_decision"],
    )

    decision = select_method_and_parameters(
        {
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "selected_workflow_decision": selected_workflow,
            **explicit_decisions,
        }
    )

    assert decision.modeling_decision.unresolved_choices == [
        "surface_coverage_requires_operator_decision"
    ]
    assert decision.blocks_real_execution is True
    assert decision.blocks_final_input_compilation is True
    assert "unresolved_modeling_choice" in decision.block_reasons


def test_select_method_and_parameters_returns_provenance_bound_decisions() -> None:
    context, workflow_set, selected_candidate, selected_workflow = (
        _selected_adsorption_decision_inputs()
    )

    explicit_decisions = _explicit_scientific_decisions(
        context=context,
        selected_candidate=selected_candidate,
    )
    decision = select_method_and_parameters(
        {
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "selected_workflow_decision": selected_workflow,
            **explicit_decisions,
        }
    )

    assert isinstance(decision, MethodModelingParameterDecisionModel)
    assert isinstance(decision.method_decision, MethodDecisionModel)
    assert isinstance(decision.modeling_decision, ModelingDecisionModel)
    assert isinstance(decision.parameter_decision_set, ParameterDecisionSetModel)
    assert decision.selected_workflow_ref == selected_workflow.selected_workflow_ref
    assert decision.method_decision == explicit_decisions["method_decision"]
    assert decision.modeling_decision == explicit_decisions["modeling_decision"]
    assert decision.parameter_decision_set == explicit_decisions["parameter_decision_set"]
    assert decision.method_decision.selected_workflow_ref == selected_candidate.workflow_id
    assert decision.method_decision.method_profile_ref.endswith(".v1")
    assert decision.method_decision.rejected_method_profiles == []
    assert decision.method_decision.approval_required is False
    assert (
        decision.modeling_decision.modeling_assumptions == selected_candidate.modeling_assumptions
    )
    assert decision.modeling_decision.system_model_type == "slab"
    assert decision.modeling_decision.surface_model
    assert decision.modeling_decision.unresolved_choices == []
    assert set(decision.parameter_decision_set.parameter_values) == set(
        selected_candidate.parameter_decision_candidates
    )
    for parameter_ref, source_record in decision.parameter_decision_set.parameter_sources.items():
        assert parameter_ref in decision.parameter_decision_set.parameter_values
        assert source_record.get("source_ref")
    assert decision.parameter_decision_set.domain == "structure"
    assert decision.parameter_decision_set.confidence == "medium"
    assert decision.parameter_decision_set.requires_preflight is True
    assert decision.parameter_decision_set.requires_approval is False
    assert decision.parameter_decision_set.forbidden_auto_upgrade
    assert decision.blocks_real_execution is False
    assert decision.blocks_final_input_compilation is False
    assert decision.execution_approved is False
    assert "TaskGraphModel" in decision.forbidden_outputs
    assert "final_domain_input" in decision.forbidden_outputs
    assert "scientific_conclusion" in decision.forbidden_outputs


def test_missing_parameter_source_blocks_execution_and_final_input_compilation() -> None:
    context, workflow_set, selected_candidate, selected_workflow = (
        _selected_adsorption_decision_inputs()
    )
    missing_parameter_ref = selected_candidate.parameter_decision_candidates[0]

    explicit_decisions = _explicit_scientific_decisions(
        context=context,
        selected_candidate=selected_candidate,
        parameter_source_overrides={missing_parameter_ref: {}},
    )
    decision = select_method_and_parameters(
        {
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "selected_workflow_decision": selected_workflow,
            **explicit_decisions,
        }
    )

    assert decision.parameter_decision_set.missing_parameter_sources == [missing_parameter_ref]
    assert decision.parameter_decision_set.blocks_real_execution is True
    assert decision.parameter_decision_set.blocks_final_input_compilation is True
    assert decision.blocks_real_execution is True
    assert decision.blocks_final_input_compilation is True
    assert "missing_parameter_source" in decision.parameter_decision_set.block_reasons
    assert decision.execution_approved is False


def test_ml_method_decision_only_proposes_downstream_validation() -> None:
    question = _question_for_goal(
        "mission.ml.boundary",
        "Screen catalyst candidates with an ML surrogate before expensive validation.",
    )
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_route_types": ["ml_screening"],
            "manual_reproduction_mode": True,
        }
    )
    score_matrix = score_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
        }
    )
    selected_workflow = select_candidate_workflow({"workflow_score_matrix": score_matrix})
    selected_candidate = workflow_set.candidates[0]

    decision = select_method_and_parameters(
        {
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "selected_workflow_decision": selected_workflow,
            **_explicit_scientific_decisions(
                context=context,
                selected_candidate=selected_candidate,
            ),
        }
    )

    assert decision.selected_workflow_type == "ml_screening"
    assert decision.method_decision.method_family == "ml"
    assert decision.modeling_decision.downstream_validation_required is True
    assert decision.modeling_decision.ml_prediction_replaces_validation is False
    assert decision.modeling_decision.proposed_downstream_validation_nodes == [
        "vasp_validation_candidate",
        "gaussian_validation_candidate",
        "md_validation_candidate",
    ]
    assert decision.execution_approved is False


def _research_decision_chain_for_adsorption() -> tuple[
    ResearchQuestionModel,
    ResearchContextPackageModel,
    CandidateWorkflowSetModel,
    object,
    object,
    MethodModelingParameterDecisionModel,
]:
    question = _adsorption_question()
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )
    score_matrix = score_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
        }
    )
    selected_workflow = select_candidate_workflow({"workflow_score_matrix": score_matrix})
    selected_candidate = next(
        candidate
        for candidate in workflow_set.candidates
        if candidate.workflow_id == selected_workflow.selected_workflow_ref
    )
    method_parameter_decision = select_method_and_parameters(
        {
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "selected_workflow_decision": selected_workflow,
            **_explicit_scientific_decisions(
                context=context,
                selected_candidate=selected_candidate,
            ),
        }
    )
    return (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    )


def _evidence_bound_research_decision_package() -> ResearchDecisionPackageModel:
    (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()
    package = compile_research_decision_package(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "workflow_score_matrix": score_matrix,
            "selected_workflow_decision": selected_workflow,
            "method_modeling_parameter_decision": method_parameter_decision,
        }
    )
    return bind_research_decision_evidence(
        {
            "research_decision_package": package,
            "research_context_package": context,
            "method_modeling_parameter_decision": method_parameter_decision,
            "source_route_packages": [_source_route_package_for_context(context)],
            "evidence_package_refs": ["evidence-package.research-decision.adsorption"],
            "evidence_record_refs": ["evidence-record.research-decision.adsorption"],
            "claim_qualification_ref": "claim.qualification.research-decision.adsorption",
            "recovery_refs": ["recovery-plan.research-decision.adsorption.v1"],
            "provenance_refs": ["provenance-graph.research-decision.adsorption.v1"],
        }
    )


def test_compile_research_decision_package_revalidates_copied_decisions() -> None:
    (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()
    tampered_modeling_decision = method_parameter_decision.modeling_decision.model_copy(
        update={"modeling_assumptions": []}
    )
    tampered_decision = method_parameter_decision.model_copy(
        update={"modeling_decision": tampered_modeling_decision}
    )

    with pytest.raises(ValueError, match="modeling_assumptions"):
        compile_research_decision_package(
            {
                "research_question": question,
                "research_context_package": context,
                "candidate_workflow_set": workflow_set,
                "workflow_score_matrix": score_matrix,
                "selected_workflow_decision": selected_workflow,
                "method_modeling_parameter_decision": tampered_decision,
            }
        )


def test_compile_research_decision_package_binds_full_c2_chain() -> None:
    (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()

    package = compile_research_decision_package(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "workflow_score_matrix": score_matrix,
            "selected_workflow_decision": selected_workflow,
            "method_modeling_parameter_decision": method_parameter_decision,
        }
    )

    assert isinstance(package, ResearchDecisionPackageModel)
    assert package.research_question_ref == question.research_question_id
    assert package.context_package_ref == context.context_id
    assert package.candidate_workflow_set_ref == workflow_set.candidate_workflow_set_id
    assert package.score_matrix_ref == score_matrix.workflow_score_matrix_id
    assert package.selected_workflow_ref == selected_workflow.selected_workflow_ref
    assert (
        package.method_decision_ref == method_parameter_decision.method_decision.method_decision_id
    )
    assert (
        package.modeling_decision_ref
        == method_parameter_decision.modeling_decision.modeling_decision_id
    )
    assert package.parameter_decision_set_refs == [
        method_parameter_decision.parameter_decision_set.parameter_decision_set_id
    ]
    assert package.decision_approved_for_taskgraph is True
    assert package.execution_approved is False
    assert "TaskGraphModel" not in package.allowed_outputs
    assert "final_domain_input" in package.forbidden_outputs


def test_bind_research_decision_evidence_attaches_captured_sources_and_claim_refs() -> None:
    (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()
    package = compile_research_decision_package(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "workflow_score_matrix": score_matrix,
            "selected_workflow_decision": selected_workflow,
            "method_modeling_parameter_decision": method_parameter_decision,
        }
    )
    source_route_package = _source_route_package_for_context(context)

    bound_package = bind_research_decision_evidence(
        {
            "research_decision_package": package,
            "research_context_package": context,
            "method_modeling_parameter_decision": method_parameter_decision,
            "source_route_packages": [source_route_package],
            "evidence_package_refs": ["evidence-package.research-decision.adsorption"],
            "evidence_record_refs": ["evidence-record.research-decision.adsorption"],
            "claim_qualification_ref": "claim.qualification.research-decision.adsorption",
            "recovery_refs": ["recovery-plan.research-decision.adsorption.v1"],
            "provenance_refs": ["provenance-graph.research-decision.adsorption.v1"],
        }
    )

    assert bound_package.evidence_binding_ref == (
        f"evidence-binding.{package.research_decision_package_id}"
    )
    assert len(bound_package.evidence_binding_sha256 or "") == 64
    assert bound_package.source_route_refs == [source_route_package.source_route_package_id]
    assert bound_package.captured_source_refs == context.source_records
    assert set(context.source_records).issubset(bound_package.decision_source_refs)
    assert bound_package.evidence_package_refs == ["evidence-package.research-decision.adsorption"]
    assert bound_package.evidence_record_refs == ["evidence-record.research-decision.adsorption"]
    assert (
        bound_package.claim_qualification_ref == "claim.qualification.research-decision.adsorption"
    )
    assert bound_package.recovery_refs == ["recovery-plan.research-decision.adsorption.v1"]
    assert bound_package.provenance_refs == ["provenance-graph.research-decision.adsorption.v1"]
    assert bound_package.execution_approved is False
    assert bound_package.final_input_compilation_approved is False


def test_bind_research_decision_evidence_rejects_uncaptured_source_refs() -> None:
    (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()
    package = compile_research_decision_package(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "workflow_score_matrix": score_matrix,
            "selected_workflow_decision": selected_workflow,
            "method_modeling_parameter_decision": method_parameter_decision,
        }
    )
    partial_route_package = _source_route_package_for_context(
        context.model_copy(update={"source_records": context.source_records[:1]})
    )

    with pytest.raises(ValueError, match="uncaptured source refs"):
        bind_research_decision_evidence(
            {
                "research_decision_package": package,
                "research_context_package": context,
                "method_modeling_parameter_decision": method_parameter_decision,
                "source_route_packages": [partial_route_package],
                "evidence_package_refs": ["evidence-package.research-decision.adsorption"],
                "evidence_record_refs": ["evidence-record.research-decision.adsorption"],
                "claim_qualification_ref": ("claim.qualification.research-decision.adsorption"),
                "recovery_refs": ["recovery-plan.research-decision.adsorption.v1"],
                "provenance_refs": ["provenance-graph.research-decision.adsorption.v1"],
            }
        )


def test_compile_task_graph_requires_research_decision_package() -> None:
    (
        _question,
        _context,
        workflow_set,
        _score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()

    with pytest.raises(ValueError, match="ResearchDecisionPackageModel"):
        compile_task_graph_from_research_decision(
            {
                "candidate_workflow_set": workflow_set,
                "selected_workflow_decision": selected_workflow,
                "method_modeling_parameter_decision": method_parameter_decision,
            }
        )


def test_compile_task_graph_rejects_evidence_unbound_package() -> None:
    (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()
    package = compile_research_decision_package(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "workflow_score_matrix": score_matrix,
            "selected_workflow_decision": selected_workflow,
            "method_modeling_parameter_decision": method_parameter_decision,
        }
    )

    with pytest.raises(ValueError, match="evidence-bound"):
        compile_task_graph_from_research_decision({"research_decision_package": package})


def test_compile_evidence_bound_package_to_durable_task_graph() -> None:
    package = _evidence_bound_research_decision_package()

    task_graph = compile_task_graph_from_research_decision({"research_decision_package": package})

    assert isinstance(task_graph, ResearchDecisionTaskGraphModel)
    assert task_graph.contract_version == "chem_compute_campaign.research_decision_task_graph.v2"
    assert task_graph.research_decision_package_ref == package.research_decision_package_id
    assert len(task_graph.source_package_sha256) == 64
    assert len(task_graph.graph_sha256) == 64
    expected_decision_refs = {
        package.research_question_ref,
        package.context_package_ref,
        package.candidate_workflow_set_ref,
        package.score_matrix_ref,
        package.selected_workflow_ref,
        package.method_decision_ref,
        package.modeling_decision_ref,
        *package.parameter_decision_set_refs,
        *package.approval_request_refs,
    }
    expected_evidence_refs = {
        package.evidence_binding_ref,
        *package.source_route_refs,
        *package.captured_source_refs,
        *package.decision_source_refs,
        *package.evidence_package_refs,
        *package.evidence_record_refs,
        package.claim_qualification_ref,
    }
    for node in task_graph.nodes:
        assert node.is_executable is (node.node_type == "engine_task_plan")
        assert set(node.decision_refs) == expected_decision_refs
        assert set(node.evidence_refs) == expected_evidence_refs
        assert node.recovery_refs == package.recovery_refs
        assert node.provenance_refs == package.provenance_refs
        assert node.final_domain_input_ready is False
        assert node.execution_approved is False
    for edge in task_graph.edges:
        assert edge.artifact_or_evidence_role
        assert edge.readiness_condition
        assert edge.invalidation_condition

    serialized = task_graph.model_dump_json()
    assert ResearchDecisionTaskGraphModel.model_validate_json(serialized) == task_graph


def test_evidence_bound_fixture_replays_to_durable_task_graph() -> None:
    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "campaign"
        / "research_decision_package_adsorption.json"
    )
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    package = ResearchDecisionPackageModel.model_validate(fixture["payload"])

    graph = compile_task_graph_from_research_decision({"research_decision_package": package})

    assert graph.contract_version == "chem_compute_campaign.research_decision_task_graph.v2"
    assert graph.research_decision_package_ref == package.research_decision_package_id
    assert graph.execution_approved is False
    assert graph.final_input_compilation_approved is False
    assert fixture["boundaries"]["no_real_compute"] is True


def test_task_graph_persists_explicit_decision_authority_bindings() -> None:
    package = _evidence_bound_research_decision_package()
    bindings = {
        "research_decision_package": DecisionAuthorityBindingModel(
            decision_kind="research_decision_package",
            decision_ref=package.research_decision_package_id,
            version=3,
            content_sha256="a" * 64,
        ),
        "method_decision": DecisionAuthorityBindingModel(
            decision_kind="method_decision",
            decision_ref=package.method_decision_ref,
            version=4,
            content_sha256="b" * 64,
        ),
        "modeling_decision": DecisionAuthorityBindingModel(
            decision_kind="modeling_decision",
            decision_ref=package.modeling_decision_ref,
            version=5,
            content_sha256="c" * 64,
        ),
        "parameter_decision_sets": [
            DecisionAuthorityBindingModel(
                decision_kind="parameter_decision_set",
                decision_ref=package.parameter_decision_set_refs[0],
                version=6,
                content_sha256="d" * 64,
            )
        ],
    }
    graph = compile_task_graph_from_research_decision(
        {
            "research_decision_package": package,
            "decision_authority_bindings": bindings,
        }
    )

    assert graph.research_decision_package_version == 3
    assert graph.research_decision_package_sha256 == "a" * 64
    assert graph.method_decision_version == 4
    assert graph.method_decision_sha256 == "b" * 64
    assert graph.modeling_decision_version == 5
    assert graph.modeling_decision_sha256 == "c" * 64
    assert graph.parameter_decision_set_versions == [6]
    assert graph.parameter_decision_set_sha256 == ["d" * 64]
    assert graph.decision_authority_source == "durable_authority"
    assert graph.method_decision_ref == package.method_decision_ref
    assert graph.modeling_decision_ref == package.modeling_decision_ref
    assert graph.parameter_decision_set_refs == package.parameter_decision_set_refs


def test_task_graph_fixture_projection_is_not_durable_authority() -> None:
    graph = compile_task_graph_from_research_decision(
        {"research_decision_package": _evidence_bound_research_decision_package()}
    )

    assert graph.decision_authority_source == "fixture_projection"


def test_task_graph_rejects_decision_authority_binding_ref_drift() -> None:
    package = _evidence_bound_research_decision_package()
    with pytest.raises(ValueError, match="does not match method_decision"):
        compile_task_graph_from_research_decision(
            {
                "research_decision_package": package,
                "decision_authority_bindings": {
                    "research_decision_package": {
                        "decision_kind": "research_decision_package",
                        "decision_ref": package.research_decision_package_id,
                        "version": 1,
                        "content_sha256": "a" * 64,
                    },
                    "method_decision": {
                        "decision_kind": "method_decision",
                        "decision_ref": "method-decision.unrelated.v1",
                        "version": 1,
                        "content_sha256": "b" * 64,
                    },
                    "modeling_decision": {
                        "decision_kind": "modeling_decision",
                        "decision_ref": package.modeling_decision_ref,
                        "version": 1,
                        "content_sha256": "c" * 64,
                    },
                    "parameter_decision_sets": [
                        {
                            "decision_kind": "parameter_decision_set",
                            "decision_ref": package.parameter_decision_set_refs[0],
                            "version": 1,
                            "content_sha256": "d" * 64,
                        }
                    ],
                },
            }
        )


@pytest.mark.parametrize("field", ["recovery_refs", "provenance_refs"])
def test_compile_task_graph_revalidates_bound_package_refs(field: str) -> None:
    package = _evidence_bound_research_decision_package()
    tampered = package.model_copy(update={field: []})

    with pytest.raises(ValueError, match=field):
        compile_task_graph_from_research_decision({"research_decision_package": tampered})


def test_compile_task_graph_rejects_nonempty_bound_package_tampering() -> None:
    package = _evidence_bound_research_decision_package()
    tampered = package.model_copy(update={"method_decision_ref": "method-decision.tampered.v1"})

    with pytest.raises(ValueError, match="evidence_binding_sha256"):
        compile_task_graph_from_research_decision({"research_decision_package": tampered})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("method_decision_version", 2),
        ("method_decision_sha256", "f" * 64),
        ("decision_authority_source", "durable_authority"),
        ("parameter_decision_set_versions", [2]),
        ("parameter_decision_set_sha256", ["f" * 64]),
    ],
)
def test_task_graph_hash_covers_decision_authority_bindings(
    field: str,
    value: object,
) -> None:
    graph = compile_task_graph_from_research_decision(
        {"research_decision_package": _evidence_bound_research_decision_package()}
    )
    payload = graph.model_dump(mode="python")
    payload[field] = value

    with pytest.raises(ValueError, match="graph_sha256"):
        ResearchDecisionTaskGraphModel.model_validate(payload)


def test_low_level_task_graph_compiler_rejects_handwritten_campaign_mapping() -> None:
    package = _evidence_bound_research_decision_package()

    with pytest.raises(ValueError, match="CampaignSpecModel"):
        compile_research_decision_task_graph(
            package,
            campaign_spec={"domain_nodes": []},
        )


@pytest.mark.parametrize(
    ("field", "value", "error_match"),
    [
        ("method_decision_ref", "", "method_decision_ref"),
        ("modeling_decision_ref", "", "modeling_decision_ref"),
        ("parameter_decision_set_refs", [], "parameter_decision_set_refs"),
    ],
)
def test_compile_task_graph_rejects_missing_decision_refs(
    field: str,
    value: object,
    error_match: str,
) -> None:
    (
        question,
        context,
        workflow_set,
        score_matrix,
        selected_workflow,
        method_parameter_decision,
    ) = _research_decision_chain_for_adsorption()
    package = compile_research_decision_package(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "workflow_score_matrix": score_matrix,
            "selected_workflow_decision": selected_workflow,
            "method_modeling_parameter_decision": method_parameter_decision,
        }
    )
    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    tampered = package.model_copy(update={field: value})

    with pytest.raises(ValueError, match=error_match):
        compile_research_decision_task_graph(
            tampered,
            campaign_spec=campaign_spec,
        )


def test_compile_campaign_spec_and_task_graph_attach_decision_refs() -> None:
    package = _evidence_bound_research_decision_package()

    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    typed_task_graph = compile_research_decision_task_graph(
        package,
        campaign_spec=campaign_spec,
    )
    task_graph = compile_task_graph_from_research_decision({"research_decision_package": package})

    assert isinstance(campaign_spec, CampaignSpecModel)
    assert isinstance(typed_task_graph, ResearchDecisionTaskGraphModel)
    assert campaign_spec.research_decision_package_ref == package.research_decision_package_id
    assert campaign_spec.campaign_id.startswith("campaign.")
    assert campaign_spec.execution_approved is False
    assert campaign_spec.final_input_compilation_approved is False
    assert campaign_spec.domain_nodes
    for node_spec in campaign_spec.domain_nodes:
        assert node_spec["research_decision_package_ref"] == package.research_decision_package_id
        assert node_spec["method_decision_ref"] == package.method_decision_ref
        assert node_spec["modeling_decision_ref"] == package.modeling_decision_ref
        assert node_spec["parameter_decision_set_refs"] == package.parameter_decision_set_refs
        assert node_spec["approval_refs"]
        assert node_spec["preflight_gate_refs"]
        assert node_spec["expected_artifacts"]
        assert node_spec["expected_evidence_level"]
        assert node_spec["final_domain_input_ready"] is False
        assert node_spec["execution_approved"] is False

    assert task_graph.task_graph_id == campaign_spec.task_graph_ref
    assert [node.node_id for node in task_graph.nodes] == [
        "research_decision_package",
        "preflight_gate",
        "domain_task_plan",
        "artifact_evidence_plan",
        "qualification_boundary",
    ]
    assert task_graph.nodes[2].task_ref_id == campaign_spec.domain_nodes[0]["node_id"]

    engine_nodes = [node for node in typed_task_graph.nodes if node.node_type == "engine_task_plan"]
    assert [node.node_id for node in engine_nodes] == ["domain_task_plan"]
    engine_node = engine_nodes[0]
    assert engine_node.engine_family == "structure_preview"
    assert engine_node.owner_package == "chem_compute_campaign"
    assert engine_node.research_decision_package_ref == package.research_decision_package_id
    assert engine_node.selected_workflow_ref == package.selected_workflow_ref
    assert engine_node.selected_workflow_type == package.selected_workflow_type
    assert engine_node.method_decision_ref == package.method_decision_ref
    assert engine_node.modeling_decision_ref == package.modeling_decision_ref
    assert engine_node.parameter_decision_set_refs == package.parameter_decision_set_refs
    assert engine_node.preflight_gate_refs
    assert engine_node.artifact_expectation_refs
    assert engine_node.evidence_expectation_refs
    assert engine_node.final_domain_input_ready is False
    assert engine_node.execution_approved is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("decision_refs", []),
        ("evidence_refs", []),
        ("recovery_refs", []),
        ("provenance_refs", []),
    ],
)
def test_task_graph_revalidates_copied_node_contract_fields(
    field: str,
    value: object,
) -> None:
    graph = compile_task_graph_from_research_decision(
        {"research_decision_package": _evidence_bound_research_decision_package()}
    )
    payload = graph.model_dump(mode="python")
    payload["nodes"][0][field] = value

    with pytest.raises(ValueError, match=field):
        ResearchDecisionTaskGraphModel.model_validate(payload)


@pytest.mark.parametrize(
    ("node_index", "value"),
    [(0, True), (2, False)],
)
def test_task_graph_rejects_copied_executable_role_tampering(
    node_index: int,
    value: bool,
) -> None:
    graph = compile_task_graph_from_research_decision(
        {"research_decision_package": _evidence_bound_research_decision_package()}
    )
    payload = graph.model_dump(mode="python")
    payload["nodes"][node_index]["is_executable"] = value

    with pytest.raises(ValueError, match="executable"):
        ResearchDecisionTaskGraphModel.model_validate(payload)


def test_task_graph_rejects_edge_missing_readiness_contract() -> None:
    graph = compile_task_graph_from_research_decision(
        {"research_decision_package": _evidence_bound_research_decision_package()}
    )
    payload = graph.model_dump(mode="python")
    payload["edges"][0].pop("readiness_condition")

    with pytest.raises(ValueError, match="readiness_condition"):
        ResearchDecisionTaskGraphModel.model_validate(payload)
