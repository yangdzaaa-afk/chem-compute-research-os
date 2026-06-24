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
