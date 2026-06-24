from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_lit import SourceQualityGate

_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS: Final = [
    "TaskGraphModel",
    "final_domain_input",
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
]
_SCORE_DIMENSIONS: Final = (
    "scientific_fit",
    "evidence_strength",
    "compute_cost",
    "setup_risk",
    "execution_risk",
    "recovery_ease",
    "available_capability",
    "source_support",
    "user_constraint_fit",
)


class SourceNeedSet(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_need_id: str
    research_question_ref: str
    provider_candidates: list[str]
    required_source_types: list[str]
    required_evidence_roles: list[str]
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_source_needs(self) -> SourceNeedSet:
        _require_non_empty(self.source_need_id, "source_need_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty_list(self.provider_candidates, "provider_candidates")
        _require_non_empty_list(self.required_source_types, "required_source_types")
        _require_non_empty_list(self.required_evidence_roles, "required_evidence_roles")
        return self


class ResearchContextPackageModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    context_id: str
    research_question_ref: str
    source_records: list[str]
    old_project_refs: list[str] = Field(default_factory=list)
    tool_capability_refs: list[str] = Field(default_factory=list)
    background_evidence: list[dict[str, object]] = Field(default_factory=list)
    method_evidence: list[dict[str, object]] = Field(default_factory=list)
    parameter_evidence: list[dict[str, object]] = Field(default_factory=list)
    conflicting_evidence: list[dict[str, object]] = Field(default_factory=list)
    tool_availability: list[dict[str, object]] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)
    block_reasons: list[str] = Field(default_factory=list)
    evidence_ceiling: str = "method_or_parameter_reference_only"
    blocks_candidate_workflows: bool = False
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_context(self) -> ResearchContextPackageModel:
        _require_non_empty(self.context_id, "context_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty_list(self.source_records, "source_records")
        return self


class CandidateWorkflowModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    workflow_id: str
    workflow_type: str
    target_property: str
    modeling_assumptions: list[str]
    method_profile_candidates: list[str]
    parameter_decision_candidates: list[str]
    required_capabilities: list[str]
    required_tools: list[str]
    required_authorizations: list[str] = Field(default_factory=list)
    expected_artifacts: list[str]
    expected_evidence_level: str
    score_breakdown: dict[str, object]
    rejection_or_selection_rationale: str
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_candidate(self) -> CandidateWorkflowModel:
        _require_non_empty(self.workflow_id, "workflow_id")
        _require_non_empty(self.workflow_type, "workflow_type")
        _require_non_empty(self.target_property, "target_property")
        _require_non_empty_list(self.modeling_assumptions, "modeling_assumptions")
        _require_non_empty_list(self.method_profile_candidates, "method_profile_candidates")
        _require_non_empty_list(self.parameter_decision_candidates, "parameter_decision_candidates")
        _require_non_empty_list(self.required_capabilities, "required_capabilities")
        _require_non_empty_list(self.required_tools, "required_tools")
        _require_non_empty_list(self.expected_artifacts, "expected_artifacts")
        _require_non_empty(self.expected_evidence_level, "expected_evidence_level")
        if not self.score_breakdown:
            raise ValueError("score_breakdown must be non-empty")
        _require_non_empty(
            self.rejection_or_selection_rationale,
            "rejection_or_selection_rationale",
        )
        return self


class CandidateWorkflowSetModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    candidate_workflow_set_id: str
    research_question_ref: str
    research_context_ref: str
    candidates: list[CandidateWorkflowModel]
    manual_reproduction_mode: bool = False
    blocked: bool = False
    block_reasons: list[str] = Field(default_factory=list)
    generation_notes: list[str] = Field(default_factory=list)
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_candidate_set(self) -> CandidateWorkflowSetModel:
        _require_non_empty(self.candidate_workflow_set_id, "candidate_workflow_set_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty(self.research_context_ref, "research_context_ref")
        if not self.blocked and not self.candidates:
            raise ValueError("candidates must be non-empty when not blocked")
        if self.blocked and not self.block_reasons:
            raise ValueError("block_reasons must be non-empty when blocked")
        if not self.blocked and not self.manual_reproduction_mode and len(self.candidates) == 1:
            raise ValueError("single fixed-template candidate requires manual_reproduction_mode")
        return self


class WorkflowScoreRecordModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    workflow_ref: str
    workflow_type: str
    score_breakdown: dict[str, int]
    total_score: int
    compute_cost_label: str
    human_review_required: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    execution_approved: bool = False
    rationale: str

    @model_validator(mode="after")
    def _validate_score_record(self) -> WorkflowScoreRecordModel:
        _require_non_empty(self.workflow_ref, "workflow_ref")
        _require_non_empty(self.workflow_type, "workflow_type")
        _require_non_empty(self.compute_cost_label, "compute_cost_label")
        _require_non_empty(self.rationale, "rationale")
        if set(self.score_breakdown) != set(_SCORE_DIMENSIONS):
            raise ValueError("score_breakdown must include all workflow score dimensions")
        if self.execution_approved:
            raise ValueError("workflow scoring cannot approve execution")
        if self.human_review_required and not self.review_reasons:
            raise ValueError("review_reasons must be non-empty when review is required")
        return self


class WorkflowScoreMatrixModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    workflow_score_matrix_id: str
    candidate_workflow_set_ref: str
    score_records: list[WorkflowScoreRecordModel]
    scoring_dimensions: list[str] = Field(default_factory=list)
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_score_matrix(self) -> WorkflowScoreMatrixModel:
        _require_non_empty(self.workflow_score_matrix_id, "workflow_score_matrix_id")
        _require_non_empty(self.candidate_workflow_set_ref, "candidate_workflow_set_ref")
        if not self.score_records:
            raise ValueError("score_records must be non-empty")
        if self.scoring_dimensions and self.scoring_dimensions != list(_SCORE_DIMENSIONS):
            raise ValueError("scoring_dimensions must match workflow score dimensions")
        return self


class RejectedWorkflowRecordModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    workflow_ref: str
    workflow_type: str
    total_score: int
    rationale: str
    human_review_required: bool = False
    review_reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_rejected_workflow(self) -> RejectedWorkflowRecordModel:
        _require_non_empty(self.workflow_ref, "workflow_ref")
        _require_non_empty(self.workflow_type, "workflow_type")
        _require_non_empty(self.rationale, "rationale")
        return self


class SelectedWorkflowDecisionModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    selected_workflow_ref: str
    selected_workflow_type: str
    selected_rationale: str
    rejected_workflows: list[RejectedWorkflowRecordModel]
    human_review_required: bool = False
    decision_notes: list[str] = Field(default_factory=list)
    execution_approved: bool = False
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_selected_decision(self) -> SelectedWorkflowDecisionModel:
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        _require_non_empty(self.selected_rationale, "selected_rationale")
        if self.execution_approved:
            raise ValueError("workflow selection cannot approve execution")
        if self.human_review_required and not self.decision_notes:
            raise ValueError("decision_notes must be non-empty when review is required")
        return self


class ResearchQuestionModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    research_question_id: str
    mission_ref: str
    user_goal_text: str
    normalized_question: str
    target_system: dict[str, object]
    target_properties: list[str]
    accuracy_expectation: str | None = None
    budget_constraints: dict[str, object] = Field(default_factory=dict)
    required_outputs: list[str] = Field(default_factory=list)
    ambiguity_flags: list[str] = Field(default_factory=list)
    blocks_taskgraph_compilation: bool = False
    clarification_required: bool = False
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_research_question(self) -> ResearchQuestionModel:
        _require_non_empty(self.research_question_id, "research_question_id")
        _require_non_empty(self.mission_ref, "mission_ref")
        _require_non_empty(self.user_goal_text, "user_goal_text")
        _require_non_empty(self.normalized_question, "normalized_question")
        if not self.target_system:
            raise ValueError("target_system must be a non-empty mapping")
        if not self.target_properties and not self.ambiguity_flags:
            raise ValueError("target_properties must be non-empty")
        return self


def infer_source_needs_for_research_question(question: ResearchQuestionModel) -> SourceNeedSet:
    required_source_types = [
        "primary_literature",
        "official_software_documentation",
        "legacy_behavior_reference",
        "tool_availability_audit",
    ]
    if question.target_system.get("research_task_kind") == "ml_screening":
        required_source_types.append("dataset_metadata")
    return SourceNeedSet(
        source_need_id=f"source-needs.{question.research_question_id}",
        research_question_ref=question.research_question_id,
        provider_candidates=["provider.crossref", "provider.openalex"],
        required_source_types=required_source_types,
        required_evidence_roles=["background_evidence", "method_evidence", "parameter_evidence"],
    )


def build_research_context_package(request: Mapping[str, Any]) -> ResearchContextPackageModel:
    question = request.get("research_question")
    if not isinstance(question, ResearchQuestionModel):
        raise ValueError("research_question must be a ResearchQuestionModel")
    source_needs = request.get("source_needs")
    if not isinstance(source_needs, SourceNeedSet):
        raise ValueError("source_needs must be a SourceNeedSet")
    source_quality_gate = request.get("source_quality_gate")
    if not isinstance(source_quality_gate, SourceQualityGate):
        raise ValueError("source_quality_gate must be a SourceQualityGate")

    source_records = _optional_str_list(request, "source_records")
    if not source_records:
        source_records = [
            *source_quality_gate.accepted_source_refs,
            *source_quality_gate.background_only_source_refs,
        ]
    method_evidence = _evidence_records(source_quality_gate.method_evidence_source_refs)
    parameter_evidence = _evidence_records(source_quality_gate.parameter_evidence_source_refs)
    background_evidence = _evidence_records(source_quality_gate.background_only_source_refs)
    evidence_gaps = [flag for flag in source_quality_gate.quality_flags if flag.endswith("_gap")]
    if not method_evidence:
        evidence_gaps.append("method_evidence_gap")
    if not parameter_evidence and "parameter_evidence_gap" not in evidence_gaps:
        evidence_gaps.append("parameter_evidence_gap")
    block_reasons = list(dict.fromkeys(evidence_gaps))
    return ResearchContextPackageModel(
        context_id=f"context.{question.research_question_id}",
        research_question_ref=question.research_question_id,
        source_records=source_records,
        old_project_refs=_optional_str_list(request, "old_project_refs"),
        tool_capability_refs=_optional_str_list(request, "tool_capability_refs"),
        background_evidence=background_evidence,
        method_evidence=method_evidence,
        parameter_evidence=parameter_evidence,
        conflicting_evidence=_optional_dict_list(request, "conflicting_evidence"),
        tool_availability=_tool_availability_records(
            _optional_str_list(request, "tool_capability_refs")
        ),
        evidence_gaps=block_reasons,
        block_reasons=block_reasons,
        blocks_candidate_workflows=bool(block_reasons),
    )


def generate_candidate_workflows(
    request: Mapping[str, Any],
) -> CandidateWorkflowSetModel:
    question = request.get("research_question")
    if not isinstance(question, ResearchQuestionModel):
        raise ValueError("research_question must be a ResearchQuestionModel")
    context = request.get("research_context_package")
    if not isinstance(context, ResearchContextPackageModel):
        raise ValueError("research_context_package must be a ResearchContextPackageModel")
    if context.research_question_ref != question.research_question_id:
        raise ValueError("research_context_package must match research_question")

    manual_reproduction_mode = bool(request.get("manual_reproduction_mode", False))
    requested_route_types = _optional_str_list(request, "candidate_route_types")
    if context.blocks_candidate_workflows:
        return CandidateWorkflowSetModel(
            candidate_workflow_set_id=f"candidate-workflows.{question.research_question_id}",
            research_question_ref=question.research_question_id,
            research_context_ref=context.context_id,
            candidates=[],
            manual_reproduction_mode=manual_reproduction_mode,
            blocked=True,
            block_reasons=context.block_reasons,
            generation_notes=["evidence gap blocks route generation"],
            forbidden_outputs=context.forbidden_outputs,
        )

    route_specs = _route_specs_for_question(question)
    if requested_route_types:
        route_specs = [
            route_spec
            for route_spec in route_specs
            if route_spec["workflow_type"] in requested_route_types
        ]
        if not route_specs:
            raise ValueError("candidate_route_types did not match available routes")

    target_property = question.target_properties[0]
    candidates = [
        _candidate_from_route_spec(
            route_spec=route_spec,
            question=question,
            context=context,
            target_property=target_property,
            sequence=index,
        )
        for index, route_spec in enumerate(route_specs, start=1)
    ]
    if len(candidates) == 1 and not manual_reproduction_mode:
        raise ValueError("single fixed-template candidate requires manual_reproduction_mode")

    return CandidateWorkflowSetModel(
        candidate_workflow_set_id=f"candidate-workflows.{question.research_question_id}",
        research_question_ref=question.research_question_id,
        research_context_ref=context.context_id,
        candidates=candidates,
        manual_reproduction_mode=manual_reproduction_mode,
        generation_notes=[
            "candidate workflows are planning records only",
            "score fields are placeholders for TASK-C2-004",
        ],
        forbidden_outputs=context.forbidden_outputs,
    )


def score_candidate_workflows(request: Mapping[str, Any]) -> WorkflowScoreMatrixModel:
    workflow_set = request.get("candidate_workflow_set")
    if not isinstance(workflow_set, CandidateWorkflowSetModel):
        raise ValueError("candidate_workflow_set must be a CandidateWorkflowSetModel")
    if workflow_set.blocked:
        raise ValueError("blocked candidate workflow sets cannot be scored")
    user_constraints = _optional_mapping(request, "user_constraints")
    scientific_scope_conflicts = set(_optional_str_list(request, "scientific_scope_conflicts"))
    score_records = [
        _score_candidate_workflow(
            candidate=candidate,
            user_constraints=user_constraints,
            scientific_scope_conflicts=scientific_scope_conflicts,
        )
        for candidate in workflow_set.candidates
    ]
    return WorkflowScoreMatrixModel(
        workflow_score_matrix_id=f"workflow-scores.{workflow_set.candidate_workflow_set_id}",
        candidate_workflow_set_ref=workflow_set.candidate_workflow_set_id,
        score_records=score_records,
        scoring_dimensions=list(_SCORE_DIMENSIONS),
        forbidden_outputs=workflow_set.forbidden_outputs,
    )


def select_candidate_workflow(request: Mapping[str, Any]) -> SelectedWorkflowDecisionModel:
    score_matrix = request.get("workflow_score_matrix")
    if not isinstance(score_matrix, WorkflowScoreMatrixModel):
        raise ValueError("workflow_score_matrix must be a WorkflowScoreMatrixModel")
    selected = max(
        score_matrix.score_records,
        key=lambda record: (record.total_score, not record.human_review_required),
    )
    rejected_workflows = [
        RejectedWorkflowRecordModel(
            workflow_ref=record.workflow_ref,
            workflow_type=record.workflow_type,
            total_score=record.total_score,
            rationale=(
                "lower score or higher review burden than selected workflow"
                if record.workflow_ref != selected.workflow_ref
                else "selected"
            ),
            human_review_required=record.human_review_required,
            review_reasons=record.review_reasons,
        )
        for record in score_matrix.score_records
        if record.workflow_ref != selected.workflow_ref
    ]
    human_review_required = any(
        record.human_review_required for record in score_matrix.score_records
    )
    decision_notes = ["approval_or_scoring_review_required"] if human_review_required else []
    return SelectedWorkflowDecisionModel(
        selected_workflow_ref=selected.workflow_ref,
        selected_workflow_type=selected.workflow_type,
        selected_rationale=(
            "highest transparent fixture score; pending downstream method and "
            "parameter decisions before any execution"
        ),
        rejected_workflows=rejected_workflows,
        human_review_required=human_review_required,
        decision_notes=decision_notes,
        forbidden_outputs=score_matrix.forbidden_outputs,
    )


def build_research_question_from_mission(mission: Mapping[str, Any]) -> ResearchQuestionModel:
    mission_ref = _mapping_str(mission, "mission_id")
    user_goal_text = _mapping_str(mission, "user_goal_text")
    classification = _classify_goal(user_goal_text)
    ambiguity_flags = _ambiguity_flags(classification)
    blocks_taskgraph = bool(ambiguity_flags)
    return ResearchQuestionModel(
        research_question_id=f"rq.{mission_ref}",
        mission_ref=mission_ref,
        user_goal_text=user_goal_text,
        normalized_question=classification.normalized_question,
        target_system={
            "research_task_kind": classification.research_task_kind,
            **classification.target_system,
        },
        target_properties=classification.target_properties,
        accuracy_expectation=_optional_mapping_str(mission, "accuracy_expectation"),
        budget_constraints=_optional_mapping(mission, "budget_constraints"),
        required_outputs=_optional_str_list(mission, "required_outputs"),
        ambiguity_flags=ambiguity_flags,
        blocks_taskgraph_compilation=blocks_taskgraph,
        clarification_required=blocks_taskgraph,
    )


@dataclass(frozen=True)
class _GoalClassification:
    research_task_kind: str
    normalized_question: str
    target_system: Mapping[str, object]
    target_properties: list[str]


def _classify_goal(user_goal_text: str) -> _GoalClassification:
    goal = user_goal_text.lower()
    if "adsorption" in goal or "adsorb" in goal:
        return _GoalClassification(
            research_task_kind="surface_adsorption",
            normalized_question="surface_adsorption question: adsorption energy and site comparison",
            target_system={"system_class": "surface"},
            target_properties=["adsorption_energy", "adsorption_sites"],
        )
    if "diffusion" in goal or "barrier" in goal:
        return _GoalClassification(
            research_task_kind="diffusion",
            normalized_question="diffusion question: migration barrier estimation",
            target_system={"system_class": "solid_state"},
            target_properties=["diffusion_barrier"],
        )
    if "thermochemistry" in goal or "reaction energy" in goal or "formation" in goal:
        return _GoalClassification(
            research_task_kind="thermochemistry",
            normalized_question="thermochemistry question: reaction energy comparison",
            target_system={"system_class": "molecular_or_reaction"},
            target_properties=["reaction_energy"],
        )
    if "defect" in goal or "vacancy" in goal:
        return _GoalClassification(
            research_task_kind="defect_stability",
            normalized_question="defect_stability question: defect formation energy comparison",
            target_system={"system_class": "defect"},
            target_properties=["defect_formation_energy"],
        )
    if "ml" in goal or "machine learning" in goal or "screen" in goal or "surrogate" in goal:
        return _GoalClassification(
            research_task_kind="ml_screening",
            normalized_question="ml_screening question: candidate ranking before validation",
            target_system={"system_class": "dataset_or_candidate_set"},
            target_properties=["candidate_ranking"],
        )
    return _GoalClassification(
        research_task_kind="ambiguous",
        normalized_question="ambiguous question: clarification required before route planning",
        target_system={"system_class": "unknown"},
        target_properties=[],
    )


def _ambiguity_flags(classification: _GoalClassification) -> list[str]:
    if classification.research_task_kind != "ambiguous":
        return []
    return [
        "target_system_missing",
        "target_property_missing",
        "research_task_kind_unclear",
    ]


def _route_specs_for_question(question: ResearchQuestionModel) -> list[dict[str, object]]:
    research_task_kind = question.target_system.get("research_task_kind")
    if research_task_kind == "surface_adsorption":
        return [
            _route_spec(
                workflow_type="structure_preview_only",
                modeling_assumptions=[
                    "surface slab and adsorbate geometry need inspection before DFT",
                    "preview cannot establish adsorption energy",
                ],
                method_profile_candidates=["method.structure_preview.surface_adsorbate"],
                parameter_decision_candidates=[
                    "parameter.preview.slab_size",
                    "parameter.preview.adsorption_site_grid",
                ],
                required_capabilities=[
                    "capability.structure.preview",
                    "capability.research.modeling_decision",
                ],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["structure_preview_report", "candidate_site_table"],
                expected_evidence_level="engineering_preview",
            ),
            _route_spec(
                workflow_type="vasp_surface_adsorption",
                modeling_assumptions=[
                    "periodic slab represents exposed surface",
                    "adsorbate binding site alternatives must remain explicit",
                ],
                method_profile_candidates=["method.vasp.surface_adsorption.relax_static"],
                parameter_decision_candidates=[
                    "parameter.vasp.exchange_correlation",
                    "parameter.vasp.kpoints",
                    "parameter.vasp.energy_cutoff",
                    "parameter.vasp.slab_vacuum",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "vasp_input_set",
                    "relaxed_structure",
                    "adsorption_energy_table",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="cross_domain_validation",
                modeling_assumptions=[
                    "independent molecular or cluster calculation can challenge site ordering",
                    "cross-domain result is validation evidence, not a replacement for slab DFT",
                ],
                method_profile_candidates=["method.gaussian.cluster_sp_opt_freq"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.cluster_model_boundary",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.output_parsing",
                    "capability.research.evidence_binding",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["gaussian_input_deck", "cluster_energy_summary"],
                expected_evidence_level="cross_check_candidate",
            ),
        ]
    if research_task_kind == "diffusion":
        return [
            _route_spec(
                workflow_type="structure_preview_only",
                modeling_assumptions=[
                    "diffusion endpoints and path topology need inspection before barrier work",
                    "preview cannot establish a migration barrier",
                ],
                method_profile_candidates=["method.structure_preview.diffusion_path"],
                parameter_decision_candidates=[
                    "parameter.preview.endpoint_selection",
                    "parameter.preview.path_images",
                ],
                required_capabilities=[
                    "capability.structure.preview",
                    "capability.research.modeling_decision",
                ],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["path_preview_report", "endpoint_structure_refs"],
                expected_evidence_level="engineering_preview",
            ),
            _route_spec(
                workflow_type="vasp_neb",
                modeling_assumptions=[
                    "migration path can be represented by discrete NEB images",
                    "solid-state cell and defect/ion positions require explicit modeling decision",
                ],
                method_profile_candidates=["method.vasp.neb.migration_barrier"],
                parameter_decision_candidates=[
                    "parameter.vasp.neb_images",
                    "parameter.vasp.spring_constant",
                    "parameter.vasp.kpoints",
                    "parameter.vasp.energy_cutoff",
                ],
                required_capabilities=[
                    "capability.vasp.neb_input_rendering",
                    "capability.vasp.neb_output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:vtst", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["neb_input_set", "neb_barrier_summary"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="md_diffusion_or_stability",
                modeling_assumptions=[
                    "finite-temperature dynamics can probe mobility or stability",
                    "force field, ensemble, and sampling length require later parameter decision",
                ],
                method_profile_candidates=["method.md.diffusion_sampling"],
                parameter_decision_candidates=[
                    "parameter.md.backend",
                    "parameter.md.force_field",
                    "parameter.md.temperature",
                    "parameter.md.production_length",
                ],
                required_capabilities=[
                    "capability.md.protocol_compile",
                    "capability.md.trajectory_analysis",
                    "capability.authorization.compute_gate",
                ],
                required_tools=[
                    "tool-audit:openmm",
                    "tool-audit:gromacs",
                    "tool-audit:mdanalysis",
                ],
                required_authorizations=["authorization.md_compute"],
                expected_artifacts=["md_protocol_manifest", "diffusion_analysis_report"],
                expected_evidence_level="sampling_candidate",
            ),
        ]
    if research_task_kind == "thermochemistry":
        return [
            _route_spec(
                workflow_type="literature_only_review",
                modeling_assumptions=[
                    "published method and parameter evidence may narrow calculation options",
                    "review output cannot become an accepted claim by itself",
                ],
                method_profile_candidates=["method.literature.review.thermochemistry"],
                parameter_decision_candidates=[
                    "parameter.source_scope.primary_methods",
                    "parameter.source_scope.official_docs",
                ],
                required_capabilities=[
                    "capability.lit.source_route_and_quality",
                    "capability.research.context_package",
                ],
                required_tools=["tool-audit:crossref", "tool-audit:openalex"],
                required_authorizations=[],
                expected_artifacts=["source_summary_table", "method_parameter_gap_report"],
                expected_evidence_level="background_or_method_reference",
            ),
            _route_spec(
                workflow_type="gaussian_sp_opt_freq",
                modeling_assumptions=[
                    "molecular stationary points can represent gas-phase thermochemistry",
                    "functional, basis set, charge, spin, and frequency treatment need explicit decisions",
                ],
                method_profile_candidates=["method.gaussian.opt_freq.thermochemistry"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.gaussian.charge_spin",
                    "parameter.gaussian.frequency_scaling",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["gaussian_input_deck", "thermochemistry_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="cross_domain_validation",
                modeling_assumptions=[
                    "periodic or higher-level calculation can challenge molecular thermochemistry",
                    "cross-domain validation must be scored before selection",
                ],
                method_profile_candidates=[
                    "method.vasp.static_reference",
                    "method.gaussian.reaction_profile",
                ],
                parameter_decision_candidates=[
                    "parameter.vasp.reference_state",
                    "parameter.gaussian.reaction_coordinate",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.gaussian.reaction_profile",
                    "capability.research.evidence_binding",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:gaussian"],
                required_authorizations=[
                    "authorization.vasp_compute",
                    "authorization.gaussian_compute",
                ],
                expected_artifacts=["cross_domain_energy_comparison"],
                expected_evidence_level="cross_check_candidate",
            ),
        ]
    return [
        _route_spec(
            workflow_type="literature_only_review",
            modeling_assumptions=[
                "unsupported fixture kind requires additional research before route expansion"
            ],
            method_profile_candidates=["method.literature.review.unsupported_kind"],
            parameter_decision_candidates=["parameter.source_scope.primary_methods"],
            required_capabilities=[
                "capability.lit.source_route_and_quality",
                "capability.research.context_package",
            ],
            required_tools=["tool-audit:crossref", "tool-audit:openalex"],
            required_authorizations=[],
            expected_artifacts=["source_summary_table"],
            expected_evidence_level="background_or_method_reference",
        ),
        _route_spec(
            workflow_type="structure_preview_only",
            modeling_assumptions=[
                "unsupported fixture kind can only receive structural preview planning"
            ],
            method_profile_candidates=["method.structure_preview.generic"],
            parameter_decision_candidates=["parameter.preview.system_resolution"],
            required_capabilities=["capability.structure.preview"],
            required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
            required_authorizations=[],
            expected_artifacts=["structure_preview_report"],
            expected_evidence_level="engineering_preview",
        ),
    ]


def _route_spec(
    *,
    workflow_type: str,
    modeling_assumptions: list[str],
    method_profile_candidates: list[str],
    parameter_decision_candidates: list[str],
    required_capabilities: list[str],
    required_tools: list[str],
    required_authorizations: list[str],
    expected_artifacts: list[str],
    expected_evidence_level: str,
) -> dict[str, object]:
    return {
        "workflow_type": workflow_type,
        "modeling_assumptions": modeling_assumptions,
        "method_profile_candidates": method_profile_candidates,
        "parameter_decision_candidates": parameter_decision_candidates,
        "required_capabilities": required_capabilities,
        "required_tools": required_tools,
        "required_authorizations": required_authorizations,
        "expected_artifacts": expected_artifacts,
        "expected_evidence_level": expected_evidence_level,
    }


def _candidate_from_route_spec(
    *,
    route_spec: Mapping[str, object],
    question: ResearchQuestionModel,
    context: ResearchContextPackageModel,
    target_property: str,
    sequence: int,
) -> CandidateWorkflowModel:
    workflow_type = _spec_str(route_spec, "workflow_type")
    return CandidateWorkflowModel(
        workflow_id=(f"candidate.{question.research_question_id}.{sequence:02d}.{workflow_type}"),
        workflow_type=workflow_type,
        target_property=target_property,
        modeling_assumptions=_spec_str_list(route_spec, "modeling_assumptions"),
        method_profile_candidates=_spec_str_list(route_spec, "method_profile_candidates"),
        parameter_decision_candidates=_spec_str_list(route_spec, "parameter_decision_candidates"),
        required_capabilities=_spec_str_list(route_spec, "required_capabilities"),
        required_tools=_spec_str_list(route_spec, "required_tools"),
        required_authorizations=_spec_str_list(route_spec, "required_authorizations"),
        expected_artifacts=_spec_str_list(route_spec, "expected_artifacts"),
        expected_evidence_level=_spec_str(route_spec, "expected_evidence_level"),
        score_breakdown={
            "scientific_fit": "pending_workflow_score_matrix",
            "evidence_strength": context.evidence_ceiling,
            "source_support": {
                "method_refs": len(context.method_evidence),
                "parameter_refs": len(context.parameter_evidence),
            },
        },
        rejection_or_selection_rationale="pending TASK-C2-004 scoring and selection",
        forbidden_outputs=context.forbidden_outputs,
    )


def _score_candidate_workflow(
    *,
    candidate: CandidateWorkflowModel,
    user_constraints: Mapping[str, object],
    scientific_scope_conflicts: set[str],
) -> WorkflowScoreRecordModel:
    compute_cost = _compute_cost_score(candidate.workflow_type)
    score_breakdown = {
        "scientific_fit": _scientific_fit_score(candidate.workflow_type),
        "evidence_strength": _evidence_strength_score(candidate.expected_evidence_level),
        "compute_cost": compute_cost,
        "setup_risk": _setup_risk_score(candidate.workflow_type),
        "execution_risk": _execution_risk_score(candidate.workflow_type),
        "recovery_ease": _recovery_ease_score(candidate.workflow_type),
        "available_capability": _available_capability_score(candidate.required_tools),
        "source_support": _source_support_score(candidate),
        "user_constraint_fit": _user_constraint_fit_score(
            candidate.workflow_type, user_constraints
        ),
    }
    review_reasons = _review_reasons(
        candidate=candidate,
        compute_cost_label=_compute_cost_label(candidate.workflow_type),
        scientific_scope_conflicts=scientific_scope_conflicts,
    )
    return WorkflowScoreRecordModel(
        workflow_ref=candidate.workflow_id,
        workflow_type=candidate.workflow_type,
        score_breakdown=score_breakdown,
        total_score=sum(score_breakdown.values()),
        compute_cost_label=_compute_cost_label(candidate.workflow_type),
        human_review_required=bool(review_reasons),
        review_reasons=review_reasons,
        rationale=(
            "transparent fixture score over scientific fit, evidence, cost, "
            "risk, capability, source support, and user constraints"
        ),
    )


def _scientific_fit_score(workflow_type: str) -> int:
    if workflow_type in {
        "vasp_surface_adsorption",
        "vasp_neb",
        "gaussian_sp_opt_freq",
    }:
        return 5
    if workflow_type in {"cross_domain_validation", "md_diffusion_or_stability"}:
        return 4
    if workflow_type == "structure_preview_only":
        return 3
    return 2


def _evidence_strength_score(expected_evidence_level: str) -> int:
    if expected_evidence_level == "calculation_candidate":
        return 5
    if expected_evidence_level in {"cross_check_candidate", "sampling_candidate"}:
        return 4
    if expected_evidence_level == "engineering_preview":
        return 3
    return 2


def _compute_cost_score(workflow_type: str) -> int:
    label = _compute_cost_label(workflow_type)
    if label == "low":
        return 5
    if label == "medium":
        return 3
    return 1


def _compute_cost_label(workflow_type: str) -> str:
    if workflow_type in {"literature_only_review", "structure_preview_only"}:
        return "low"
    if workflow_type in {"md_diffusion_or_stability", "ml_screening"}:
        return "medium"
    return "high"


def _setup_risk_score(workflow_type: str) -> int:
    if workflow_type in {"literature_only_review", "structure_preview_only"}:
        return 5
    if workflow_type in {"cross_domain_validation", "vasp_neb"}:
        return 2
    return 3


def _execution_risk_score(workflow_type: str) -> int:
    if workflow_type in {"literature_only_review", "structure_preview_only"}:
        return 5
    if workflow_type in {"vasp_neb", "md_diffusion_or_stability"}:
        return 2
    return 3


def _recovery_ease_score(workflow_type: str) -> int:
    if workflow_type in {"literature_only_review", "structure_preview_only"}:
        return 5
    if workflow_type == "vasp_neb":
        return 2
    return 3


def _available_capability_score(required_tools: list[str]) -> int:
    if not required_tools:
        return 1
    if all(tool_ref.startswith("tool-audit:") for tool_ref in required_tools):
        return 4
    return 2


def _source_support_score(candidate: CandidateWorkflowModel) -> int:
    if candidate.required_authorizations:
        return 4
    return 3


def _user_constraint_fit_score(workflow_type: str, user_constraints: Mapping[str, object]) -> int:
    max_compute_cost = user_constraints.get("max_compute_cost")
    if max_compute_cost == "preview_or_single_dft" and _compute_cost_label(workflow_type) == "high":
        return 2
    return 4


def _review_reasons(
    *,
    candidate: CandidateWorkflowModel,
    compute_cost_label: str,
    scientific_scope_conflicts: set[str],
) -> list[str]:
    reasons = []
    if compute_cost_label == "high":
        reasons.append("high_compute_cost")
    if candidate.workflow_type in scientific_scope_conflicts:
        reasons.append("scientific_scope_conflict")
    return reasons


def _mapping_str(payload: Mapping[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _optional_mapping_str(payload: Mapping[str, Any], key: str) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string when provided")
    return value


def _optional_mapping(payload: Mapping[str, Any], key: str) -> Mapping[str, object]:
    value = payload.get(key, {})
    if not isinstance(value, Mapping):
        raise ValueError(f"{key} must be an object")
    return dict(value)


def _optional_str_list(payload: Mapping[str, Any], key: str) -> list[str]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be a list of strings")
    return list(value)


def _optional_dict_list(payload: Mapping[str, Any], key: str) -> list[dict[str, object]]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, Mapping) for item in value):
        raise ValueError(f"{key} must be a list of objects")
    return [dict(item) for item in value]


def _spec_str(route_spec: Mapping[str, object], key: str) -> str:
    value = route_spec.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _spec_str_list(route_spec: Mapping[str, object], key: str) -> list[str]:
    value = route_spec.get(key)
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be a list of strings")
    return list(value)


def _evidence_records(source_refs: list[str]) -> list[dict[str, object]]:
    return [{"source_ref": source_ref} for source_ref in source_refs]


def _tool_availability_records(tool_refs: list[str]) -> list[dict[str, object]]:
    return [{"tool_ref": tool_ref, "authority": "availability_only"} for tool_ref in tool_refs]


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_non_empty_list(value: list[str], field_name: str) -> None:
    if not value:
        raise ValueError(f"{field_name} must be non-empty")
