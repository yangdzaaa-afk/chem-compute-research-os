"""Existing research decision contracts and their field validation.

The public module identity is retained for historical authority validation and
Python object restoration. The public module explicitly re-exports these classes.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.research_decision_constraints import (
    _FORBIDDEN_RESEARCH_QUESTION_OUTPUTS,
    _SCORE_DIMENSIONS,
)
from chem_compute_campaign.research_decision_values import (
    _evidence_bound_package_sha256,
    _has_parameter_authority,
    _require_non_empty,
    _require_non_empty_list,
    _require_sha256,
    _require_unique_refs,
    _require_versioned_ref,
)

RESEARCH_INPUT_PROVENANCE_CONTRACT_VERSION: Final = (
    "chem_compute_campaign.research_input_provenance.v1"
)


SCIENTIFIC_DECISION_CONTRACT_VERSION: Final = "chem_compute_campaign.scientific_decision.v1"


class SourceNeedSet(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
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
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    context_id: str
    research_question_ref: str
    source_records: list[str]
    operator_ref: str
    method_refs: list[str]
    evidence_refs: list[str]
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
        _require_unique_refs(self.source_records, "source_records")
        _require_non_empty(self.operator_ref, "operator_ref")
        _require_unique_refs(self.method_refs, "method_refs")
        _require_unique_refs(self.evidence_refs, "evidence_refs")
        return self


class CandidateWorkflowModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    workflow_id: str
    workflow_type: str
    target_property: str
    research_question_ref: str
    research_context_ref: str
    source_refs: list[str]
    operator_ref: str
    method_refs: list[str]
    evidence_refs: list[str]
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
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty(self.research_context_ref, "research_context_ref")
        _require_unique_refs(self.source_refs, "source_refs")
        _require_non_empty(self.operator_ref, "operator_ref")
        _require_unique_refs(self.method_refs, "method_refs")
        _require_unique_refs(self.evidence_refs, "evidence_refs")
        _require_non_empty_list(self.modeling_assumptions, "modeling_assumptions")
        _require_non_empty_list(self.method_profile_candidates, "method_profile_candidates")
        for profile_ref in self.method_profile_candidates:
            _require_versioned_ref(profile_ref, "candidate method profile")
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
    __module__ = "chem_compute_campaign.research_decision"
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
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    workflow_ref: str
    workflow_type: str
    score_breakdown: dict[str, int]
    total_score: int
    compute_cost_label: str
    evidence_refs: list[str]
    human_review_required: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    execution_approved: bool = False
    rationale: str

    @model_validator(mode="after")
    def _validate_score_record(self) -> WorkflowScoreRecordModel:
        _require_non_empty(self.workflow_ref, "workflow_ref")
        _require_non_empty(self.workflow_type, "workflow_type")
        _require_non_empty(self.compute_cost_label, "compute_cost_label")
        _require_non_empty_list(self.evidence_refs, "evidence_refs")
        _require_non_empty(self.rationale, "rationale")
        if set(self.score_breakdown) != set(_SCORE_DIMENSIONS):
            raise ValueError("score_breakdown must include all workflow score dimensions")
        if self.execution_approved:
            raise ValueError("workflow scoring cannot approve execution")
        if self.human_review_required and not self.review_reasons:
            raise ValueError("review_reasons must be non-empty when review is required")
        return self


class WorkflowScoreMatrixModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    workflow_score_matrix_id: str
    candidate_workflow_set_ref: str
    score_records: list[WorkflowScoreRecordModel]
    scoring_dimensions: list[str] = Field(default_factory=list)
    ranking: list[str]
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
        _require_non_empty_list(self.ranking, "ranking")
        score_record_refs = {record.workflow_ref for record in self.score_records}
        if set(self.ranking) != score_record_refs:
            raise ValueError("ranking must contain exactly the scored workflow refs")
        if self.scoring_dimensions and self.scoring_dimensions != list(_SCORE_DIMENSIONS):
            raise ValueError("scoring_dimensions must match workflow score dimensions")
        return self


class RejectedWorkflowRecordModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    workflow_ref: str
    workflow_type: str
    total_score: int
    rationale: str
    evidence_refs: list[str]
    human_review_required: bool = False
    review_reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_rejected_workflow(self) -> RejectedWorkflowRecordModel:
        _require_non_empty(self.workflow_ref, "workflow_ref")
        _require_non_empty(self.workflow_type, "workflow_type")
        _require_non_empty(self.rationale, "rationale")
        _require_non_empty_list(self.evidence_refs, "evidence_refs")
        return self


class SelectedWorkflowDecisionModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    selected_workflow_ref: str
    selected_workflow_type: str
    selected_rationale: str
    selected_evidence_refs: list[str]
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
        _require_non_empty_list(self.selected_evidence_refs, "selected_evidence_refs")
        if self.execution_approved:
            raise ValueError("workflow selection cannot approve execution")
        if self.human_review_required and not self.decision_notes:
            raise ValueError("decision_notes must be non-empty when review is required")
        return self


class MethodDecisionModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True, extra="forbid")

    method_decision_id: str
    selected_workflow_ref: str
    selected_workflow_type: str
    method_profile_ref: str
    method_family: str
    method_source_refs: list[str]
    decision_basis: list[str]
    rejected_method_profiles: list[str]
    approval_required: bool
    execution_approved: bool = False
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_method_decision(self) -> MethodDecisionModel:
        _require_non_empty(self.method_decision_id, "method_decision_id")
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty(self.method_family, "method_family")
        _require_non_empty_list(self.method_source_refs, "method_source_refs")
        _require_non_empty_list(self.decision_basis, "decision_basis")
        _require_versioned_ref(self.method_profile_ref, "versioned method profile")
        if len(self.rejected_method_profiles) != len(set(self.rejected_method_profiles)):
            raise ValueError("rejected_method_profiles must not contain duplicates")
        for profile_ref in self.rejected_method_profiles:
            _require_versioned_ref(profile_ref, "rejected method profile")
        if self.method_profile_ref in self.rejected_method_profiles:
            raise ValueError("selected method profile cannot also be rejected")
        if self.execution_approved:
            raise ValueError("method decision cannot approve execution")
        return self


class ModelingDecisionModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True, extra="forbid")

    modeling_decision_id: str
    selected_workflow_ref: str
    selected_workflow_type: str
    system_model_type: str
    structure_refs: list[str] = Field(default_factory=list)
    charge_spin: dict[str, object] = Field(default_factory=dict)
    surface_model: dict[str, object] = Field(default_factory=dict)
    defect_model: dict[str, object] = Field(default_factory=dict)
    md_system_model: dict[str, object] = Field(default_factory=dict)
    ml_data_model: dict[str, object] = Field(default_factory=dict)
    modeling_assumptions: list[str]
    modeling_basis_refs: list[str]
    unresolved_choices: list[str] = Field(default_factory=list)
    blocks_real_execution: bool = False
    blocks_final_input_compilation: bool = False
    downstream_validation_required: bool = False
    ml_prediction_replaces_validation: bool = False
    proposed_downstream_validation_nodes: list[str] = Field(default_factory=list)
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_modeling_decision(self) -> ModelingDecisionModel:
        _require_non_empty(self.modeling_decision_id, "modeling_decision_id")
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        _require_non_empty(self.system_model_type, "system_model_type")
        if self.system_model_type not in {
            "periodic",
            "molecular",
            "slab",
            "defect",
            "trajectory",
            "dataset",
        }:
            raise ValueError("system_model_type is unsupported")
        _require_non_empty_list(self.modeling_assumptions, "modeling_assumptions")
        _require_non_empty_list(self.modeling_basis_refs, "modeling_basis_refs")
        if self.system_model_type in {
            "periodic",
            "molecular",
            "slab",
            "defect",
            "trajectory",
        }:
            _require_non_empty_list(self.structure_refs, "structure_refs")
        required_model_fields = {
            "molecular": ("charge_spin", self.charge_spin),
            "slab": ("surface_model", self.surface_model),
            "defect": ("defect_model", self.defect_model),
            "trajectory": ("md_system_model", self.md_system_model),
            "dataset": ("ml_data_model", self.ml_data_model),
        }
        required_model = required_model_fields.get(self.system_model_type)
        if required_model is not None and not required_model[1]:
            raise ValueError(
                f"{required_model[0]} must be non-empty for {self.system_model_type} models"
            )
        if any(not choice.strip() for choice in self.unresolved_choices):
            raise ValueError("unresolved_choices must contain non-empty strings")
        if len(self.unresolved_choices) != len(set(self.unresolved_choices)):
            raise ValueError("unresolved_choices must not contain duplicates")
        expected_block = bool(self.unresolved_choices)
        if self.blocks_real_execution != expected_block:
            raise ValueError("unresolved choices must determine execution blocking")
        if self.blocks_final_input_compilation != expected_block:
            raise ValueError("unresolved choices must determine final input blocking")
        if self.ml_prediction_replaces_validation:
            raise ValueError("ML prediction cannot replace VASP/Gaussian/MD validation")
        if self.downstream_validation_required and not self.proposed_downstream_validation_nodes:
            raise ValueError(
                "proposed_downstream_validation_nodes must be non-empty when "
                "downstream validation is required"
            )
        return self


class ParameterDecisionSetModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True, extra="forbid")

    parameter_decision_set_id: str
    selected_workflow_ref: str
    selected_workflow_type: str
    domain: str
    parameter_values: dict[str, object]
    parameter_sources: dict[str, dict[str, object]]
    confidence: str
    requires_preflight: bool
    requires_approval: bool
    forbidden_auto_upgrade: list[str]
    missing_parameter_sources: list[str] = Field(default_factory=list)
    block_reasons: list[str] = Field(default_factory=list)
    blocks_real_execution: bool = False
    blocks_final_input_compilation: bool = False
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_parameter_decision_set(self) -> ParameterDecisionSetModel:
        _require_non_empty(self.parameter_decision_set_id, "parameter_decision_set_id")
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        if self.domain not in {"vasp", "gaussian", "md", "ml", "lit", "structure"}:
            raise ValueError("domain is unsupported")
        if not self.parameter_values:
            raise ValueError("parameter_values must be non-empty")
        if set(self.parameter_sources) != set(self.parameter_values):
            raise ValueError("parameter_sources must match parameter_values")
        if self.confidence not in {"high", "medium", "low"}:
            raise ValueError("confidence must be high, medium, or low")
        _require_non_empty_list(self.forbidden_auto_upgrade, "forbidden_auto_upgrade")
        if len(self.forbidden_auto_upgrade) != len(set(self.forbidden_auto_upgrade)):
            raise ValueError("forbidden_auto_upgrade must not contain duplicates")
        derived_missing_sources = [
            parameter_ref
            for parameter_ref, source_record in self.parameter_sources.items()
            if not _has_parameter_authority(source_record)
        ]
        if self.missing_parameter_sources != derived_missing_sources:
            raise ValueError(
                "missing_parameter_sources must exactly match parameters without authority"
            )
        for parameter_ref, source_record in self.parameter_sources.items():
            default_profile_ref = source_record.get("default_profile_ref")
            if default_profile_ref is not None:
                if not isinstance(default_profile_ref, str):
                    raise ValueError(f"default_profile_ref for {parameter_ref} must be a string")
                _require_versioned_ref(
                    default_profile_ref,
                    f"default_profile_ref for {parameter_ref}",
                )
        missing_without_block = bool(self.missing_parameter_sources) and not (
            self.blocks_real_execution and self.blocks_final_input_compilation
        )
        if missing_without_block:
            raise ValueError("missing parameter sources must block execution and final inputs")
        if self.missing_parameter_sources and "missing_parameter_source" not in self.block_reasons:
            raise ValueError("missing_parameter_source must be recorded in block_reasons")
        if not self.missing_parameter_sources and (
            self.blocks_real_execution or self.blocks_final_input_compilation
        ):
            raise ValueError("parameter blockers require a missing parameter source")
        if not self.requires_preflight and not self.blocks_real_execution:
            raise ValueError("requires_preflight must be true unless execution is blocked")
        return self


class MethodModelingParameterDecisionModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: str
    selected_workflow_ref: str
    selected_workflow_type: str
    method_decision: MethodDecisionModel
    modeling_decision: ModelingDecisionModel
    parameter_decision_set: ParameterDecisionSetModel
    block_reasons: list[str] = Field(default_factory=list)
    blocks_real_execution: bool = False
    blocks_final_input_compilation: bool = False
    execution_approved: bool = False
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_method_modeling_parameter_decision(
        self,
    ) -> MethodModelingParameterDecisionModel:
        _require_non_empty(self.decision_id, "decision_id")
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        if self.execution_approved:
            raise ValueError("method/modeling/parameter decision cannot approve execution")
        if self.method_decision.selected_workflow_ref != self.selected_workflow_ref:
            raise ValueError("method decision must match selected workflow")
        if self.method_decision.selected_workflow_type != self.selected_workflow_type:
            raise ValueError("method decision type must match selected workflow")
        if self.modeling_decision.selected_workflow_ref != self.selected_workflow_ref:
            raise ValueError("modeling decision must match selected workflow")
        if self.modeling_decision.selected_workflow_type != self.selected_workflow_type:
            raise ValueError("modeling decision type must match selected workflow")
        if self.parameter_decision_set.selected_workflow_ref != self.selected_workflow_ref:
            raise ValueError("parameter decision set must match selected workflow")
        if self.parameter_decision_set.selected_workflow_type != self.selected_workflow_type:
            raise ValueError("parameter decision type must match selected workflow")
        approval_required = (
            self.method_decision.approval_required or self.parameter_decision_set.requires_approval
        )
        expected_block_reasons = []
        if self.modeling_decision.unresolved_choices:
            expected_block_reasons.append("unresolved_modeling_choice")
        if self.parameter_decision_set.missing_parameter_sources:
            expected_block_reasons.append("missing_parameter_source")
        if approval_required:
            expected_block_reasons.append("scientific_decision_approval_required")
        if self.block_reasons != expected_block_reasons:
            raise ValueError("aggregate block_reasons must match explicit decisions")
        expected_execution_block = (
            self.modeling_decision.blocks_real_execution
            or self.parameter_decision_set.blocks_real_execution
            or approval_required
        )
        expected_input_block = (
            self.modeling_decision.blocks_final_input_compilation
            or self.parameter_decision_set.blocks_final_input_compilation
            or approval_required
        )
        if self.blocks_real_execution != expected_execution_block:
            raise ValueError("aggregate execution blocker must match explicit decisions")
        if self.blocks_final_input_compilation != expected_input_block:
            raise ValueError("aggregate input blocker must match explicit decisions")
        return self


class ResearchDecisionPackageModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    research_decision_package_id: str
    research_question_ref: str
    context_package_ref: str
    candidate_workflow_set_ref: str
    score_matrix_ref: str
    selected_workflow_ref: str
    selected_workflow_type: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    approval_request_refs: list[str] = Field(default_factory=list)
    fallback_plan_ref: str | None = None
    evidence_binding_ref: str | None = None
    evidence_binding_sha256: str | None = None
    source_route_refs: list[str] = Field(default_factory=list)
    captured_source_refs: list[str] = Field(default_factory=list)
    decision_source_refs: list[str] = Field(default_factory=list)
    evidence_package_refs: list[str] = Field(default_factory=list)
    evidence_record_refs: list[str] = Field(default_factory=list)
    claim_qualification_ref: str | None = None
    recovery_refs: list[str] = Field(default_factory=list)
    provenance_refs: list[str] = Field(default_factory=list)
    qualification_ceiling: str = "engineering_validation_only"
    decision_approved_for_taskgraph: bool = False
    execution_approved: bool = False
    final_input_compilation_approved: bool = False
    allowed_outputs: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_research_decision_package(self) -> ResearchDecisionPackageModel:
        _require_non_empty(self.research_decision_package_id, "research_decision_package_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty(self.context_package_ref, "context_package_ref")
        _require_non_empty(self.candidate_workflow_set_ref, "candidate_workflow_set_ref")
        _require_non_empty(self.score_matrix_ref, "score_matrix_ref")
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_non_empty_list(self.parameter_decision_set_refs, "parameter_decision_set_refs")
        binding_fields_present = any(
            (
                self.evidence_binding_ref,
                self.evidence_binding_sha256,
                self.source_route_refs,
                self.captured_source_refs,
                self.decision_source_refs,
                self.evidence_package_refs,
                self.evidence_record_refs,
                self.claim_qualification_ref,
                self.recovery_refs,
                self.provenance_refs,
            )
        )
        if binding_fields_present:
            _require_non_empty(self.evidence_binding_ref, "evidence_binding_ref")
            _require_sha256(
                self.evidence_binding_sha256,
                "evidence_binding_sha256",
            )
            _require_non_empty_list(self.source_route_refs, "source_route_refs")
            _require_non_empty_list(self.captured_source_refs, "captured_source_refs")
            _require_non_empty_list(self.decision_source_refs, "decision_source_refs")
            _require_non_empty_list(self.evidence_package_refs, "evidence_package_refs")
            _require_non_empty_list(self.evidence_record_refs, "evidence_record_refs")
            _require_non_empty(self.claim_qualification_ref, "claim_qualification_ref")
            _require_unique_refs(self.source_route_refs, "source_route_refs")
            _require_unique_refs(self.captured_source_refs, "captured_source_refs")
            _require_unique_refs(self.decision_source_refs, "decision_source_refs")
            _require_unique_refs(self.evidence_package_refs, "evidence_package_refs")
            _require_unique_refs(self.evidence_record_refs, "evidence_record_refs")
            _require_unique_refs(self.recovery_refs, "recovery_refs")
            _require_unique_refs(self.provenance_refs, "provenance_refs")
            if (
                self.fallback_plan_ref is not None
                and self.fallback_plan_ref not in self.recovery_refs
            ):
                raise ValueError("fallback_plan_ref must be included in recovery_refs")
            if self.evidence_binding_sha256 != _evidence_bound_package_sha256(self):
                raise ValueError("evidence_binding_sha256 does not match ResearchDecisionPackage")
        uncaptured_source_refs = sorted(
            set(self.decision_source_refs) - set(self.captured_source_refs)
        )
        if uncaptured_source_refs:
            raise ValueError("uncaptured source refs: " + ", ".join(uncaptured_source_refs))
        _require_non_empty(self.qualification_ceiling, "qualification_ceiling")
        if self.execution_approved:
            raise ValueError("ResearchDecisionPackage cannot approve execution")
        if self.final_input_compilation_approved:
            raise ValueError("ResearchDecisionPackage cannot approve final input compilation")
        if "TaskGraphModel" in self.allowed_outputs:
            raise ValueError("ResearchDecisionPackage cannot claim TaskGraph success")
        if "WorkflowGraph" in self.allowed_outputs:
            raise ValueError("ResearchDecisionPackage cannot emit metadata-losing WorkflowGraph")
        if "ResearchDecisionTaskGraphModel" in self.allowed_outputs and not binding_fields_present:
            raise ValueError("ResearchDecisionTaskGraphModel requires an evidence-bound package")
        return self


class CampaignSpecModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    campaign_id: str
    research_decision_package_ref: str
    selected_workflow_ref: str
    selected_workflow_type: str
    task_graph_ref: str
    domain_nodes: list[dict[str, object]]
    qualification_ceiling: str
    execution_approved: bool = False
    final_input_compilation_approved: bool = False
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_campaign_spec(self) -> CampaignSpecModel:
        _require_non_empty(self.campaign_id, "campaign_id")
        _require_non_empty(self.research_decision_package_ref, "research_decision_package_ref")
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        _require_non_empty(self.task_graph_ref, "task_graph_ref")
        if not self.domain_nodes:
            raise ValueError("domain_nodes must be non-empty")
        _require_non_empty(self.qualification_ceiling, "qualification_ceiling")
        if self.execution_approved:
            raise ValueError("CampaignSpec cannot approve execution")
        if self.final_input_compilation_approved:
            raise ValueError("CampaignSpec cannot approve final input compilation")
        return self


class ResearchQuestionModel(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    research_question_id: str
    mission_ref: str
    user_goal_text: str
    source_refs: list[str]
    operator_ref: str
    method_refs: list[str]
    evidence_refs: list[str]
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
        _require_unique_refs(self.source_refs, "source_refs")
        _require_non_empty(self.operator_ref, "operator_ref")
        _require_unique_refs(self.method_refs, "method_refs")
        _require_unique_refs(self.evidence_refs, "evidence_refs")
        _require_non_empty(self.normalized_question, "normalized_question")
        if not self.target_system:
            raise ValueError("target_system must be a non-empty mapping")
        if not self.target_properties and not self.ambiguity_flags:
            raise ValueError("target_properties must be non-empty")
        return self


class ResearchDecisionContractAuditFinding(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    object_name: str
    implemented_fields: list[str] = Field(default_factory=list)
    semantic_field_bridges: dict[str, str] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)


class ResearchDecisionContractAuditStatus(BaseModel):
    __module__ = "chem_compute_campaign.research_decision"
    model_config = ConfigDict(frozen=True)

    source_anchors: list[str]
    findings: list[ResearchDecisionContractAuditFinding]
    implemented_decision_fields: list[str]
    semantic_field_bridges: dict[str, str]
    missing_decision_fields: list[str]
    missing_decision_fields_by_object: dict[str, list[str]]
    provenance_link_gaps: list[str]
    downstream_taskgraph_input_gaps: list[str]
    no_execution_boundary: bool = True
    qualification_ceiling: str = "audit_only"
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_audit_status(self) -> ResearchDecisionContractAuditStatus:
        _require_non_empty_list(self.source_anchors, "source_anchors")
        _require_non_empty_list(self.findings, "findings")
        _require_non_empty_list(self.implemented_decision_fields, "implemented_decision_fields")
        return self
