from __future__ import annotations

import copy
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.task_graph import (
    ResearchDecisionTaskGraphModel,
    compile_research_decision_task_graph,
)
from chem_compute_knowledge import (
    ResearchDecisionEvidenceBindingCreate,
    build_research_decision_evidence_binding,
)
from chem_compute_lit import SourceQualityGate, SourceRoutePackage

RESEARCH_INPUT_PROVENANCE_CONTRACT_VERSION: Final = (
    "chem_compute_campaign.research_input_provenance.v1"
)
SCIENTIFIC_DECISION_CONTRACT_VERSION: Final = "chem_compute_campaign.scientific_decision.v1"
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
_RESEARCH_DECISION_SOURCE_ANCHORS: Final = (
    "02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22",
    "02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13",
    "01_总系统/07_科研决策核心对象字段字典.md:3",
)
_RESEARCH_DECISION_DESIGN_FIELDS: Final[dict[str, tuple[str, ...]]] = {
    "ResearchQuestion": (
        "research_question_id",
        "mission_ref",
        "user_goal_text",
        "normalized_question",
        "target_system",
        "target_properties",
        "accuracy_expectation",
        "budget_constraints",
        "required_outputs",
        "ambiguity_flags",
        "source_refs",
        "operator_ref",
        "method_refs",
        "evidence_refs",
    ),
    "ResearchContextPackage": (
        "context_id",
        "research_question_ref",
        "source_records",
        "old_project_refs",
        "tool_capability_refs",
        "method_evidence",
        "parameter_evidence",
        "conflicting_evidence",
        "evidence_ceiling",
        "operator_ref",
        "method_refs",
        "evidence_refs",
    ),
    "CandidateWorkflow": (
        "workflow_id",
        "workflow_type",
        "target_property",
        "modeling_assumptions",
        "method_profile_candidates",
        "parameter_decision_candidates",
        "required_capabilities",
        "required_tools",
        "required_authorizations",
        "expected_artifacts",
        "expected_evidence_level",
        "score_breakdown",
        "rejection_or_selection_rationale",
        "research_question_ref",
        "research_context_ref",
        "source_refs",
        "operator_ref",
        "method_refs",
        "evidence_refs",
    ),
    "WorkflowScoreMatrix": (
        "score_matrix_id",
        "candidate_refs",
        "dimension_scores",
        "ranking",
        "selection_policy",
        "human_review_required",
        "rationale",
    ),
    "MethodDecision": (
        "method_decision_id",
        "selected_workflow_ref",
        "selected_method_profile",
        "rejected_method_profiles",
        "rationale_refs",
        "approval_required",
    ),
    "ModelingDecision": (
        "modeling_decision_id",
        "system_model_type",
        "structure_refs",
        "charge_spin",
        "surface_model",
        "defect_model",
        "md_system_model",
        "ml_data_model",
        "assumptions",
        "unresolved_choices",
    ),
    "ParameterDecisionSet": (
        "parameter_decision_set_id",
        "domain",
        "parameter_values",
        "parameter_sources",
        "confidence",
        "requires_preflight",
        "requires_approval",
        "forbidden_auto_upgrade",
    ),
    "ResearchDecisionPackage": (
        "research_decision_package_id",
        "research_question_ref",
        "context_package_ref",
        "candidate_workflow_set_ref",
        "score_matrix_ref",
        "selected_workflow_ref",
        "method_decision_ref",
        "modeling_decision_ref",
        "parameter_decision_set_refs",
        "fallback_plan_ref",
        "approval_request_refs",
        "qualification_ceiling",
    ),
}
_RESEARCH_DECISION_FIELD_BRIDGES: Final[dict[str, str]] = {
    "WorkflowScoreMatrix.score_matrix_id": "WorkflowScoreMatrix.workflow_score_matrix_id",
    "WorkflowScoreMatrix.candidate_refs": "WorkflowScoreRecord.workflow_ref",
    "WorkflowScoreMatrix.dimension_scores": "WorkflowScoreRecord.score_breakdown",
    "WorkflowScoreMatrix.human_review_required": ("WorkflowScoreRecord.human_review_required"),
    "WorkflowScoreMatrix.rationale": "WorkflowScoreRecord.rationale",
    "MethodDecision.selected_method_profile": "MethodDecision.method_profile_ref",
    "MethodDecision.rationale_refs": "MethodDecision.method_source_refs",
    "ModelingDecision.assumptions": "ModelingDecision.modeling_assumptions",
}
_RESEARCH_DECISION_PROVENANCE_LINK_GAPS: Final = ("SelectedWorkflowDecision.rationale_refs",)
_RESEARCH_DECISION_TASKGRAPH_INPUT_GAPS: Final = (
    "TaskGraph.domain_node_requires_method_modeling_parameter_decision_refs",
    "TaskGraph.preflight_gate_requires_approval_request_refs",
    "TaskGraph.artifact_evidence_plan_requires_expected_artifact_refs",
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
    model_config = ConfigDict(frozen=True)

    object_name: str
    implemented_fields: list[str] = Field(default_factory=list)
    semantic_field_bridges: dict[str, str] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)


class ResearchDecisionContractAuditStatus(BaseModel):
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


def audit_research_decision_contracts() -> ResearchDecisionContractAuditStatus:
    model_fields_by_object: dict[str, set[str]] = {
        "ResearchQuestion": set(ResearchQuestionModel.model_fields),
        "ResearchContextPackage": set(ResearchContextPackageModel.model_fields),
        "CandidateWorkflow": set(CandidateWorkflowModel.model_fields),
        "WorkflowScoreMatrix": set(WorkflowScoreMatrixModel.model_fields),
        "MethodDecision": set(MethodDecisionModel.model_fields),
        "ModelingDecision": set(ModelingDecisionModel.model_fields),
        "ParameterDecisionSet": set(ParameterDecisionSetModel.model_fields),
        "ResearchDecisionPackage": set(ResearchDecisionPackageModel.model_fields),
    }
    implemented_fields: list[str] = []
    semantic_bridges: dict[str, str] = {}
    missing_fields: list[str] = []
    missing_by_object: dict[str, list[str]] = {}
    findings: list[ResearchDecisionContractAuditFinding] = []

    for object_name, design_fields in _RESEARCH_DECISION_DESIGN_FIELDS.items():
        current_fields = model_fields_by_object[object_name]
        object_implemented: list[str] = []
        object_missing: list[str] = []
        object_bridges: dict[str, str] = {}
        for field_name in design_fields:
            field_ref = f"{object_name}.{field_name}"
            if field_name in current_fields:
                implemented_fields.append(field_ref)
                object_implemented.append(field_name)
                continue
            bridge_target = _RESEARCH_DECISION_FIELD_BRIDGES.get(field_ref)
            if bridge_target:
                semantic_bridges[field_ref] = bridge_target
                object_bridges[field_name] = bridge_target
                continue
            missing_fields.append(field_ref)
            object_missing.append(field_name)
        missing_by_object[object_name] = object_missing
        findings.append(
            ResearchDecisionContractAuditFinding(
                object_name=object_name,
                implemented_fields=object_implemented,
                semantic_field_bridges=object_bridges,
                missing_fields=object_missing,
            )
        )

    return ResearchDecisionContractAuditStatus(
        source_anchors=list(_RESEARCH_DECISION_SOURCE_ANCHORS),
        findings=findings,
        implemented_decision_fields=implemented_fields,
        semantic_field_bridges=semantic_bridges,
        missing_decision_fields=missing_fields,
        missing_decision_fields_by_object=missing_by_object,
        provenance_link_gaps=list(_RESEARCH_DECISION_PROVENANCE_LINK_GAPS),
        downstream_taskgraph_input_gaps=list(_RESEARCH_DECISION_TASKGRAPH_INPUT_GAPS),
    )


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
    question = ResearchQuestionModel.model_validate(question.model_dump(mode="python"))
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
    allowed_source_refs = {
        *question.source_refs,
        *source_quality_gate.accepted_source_refs,
        *source_quality_gate.background_only_source_refs,
    }
    unbacked_source_refs = sorted(set(source_records) - allowed_source_refs)
    if unbacked_source_refs:
        raise ValueError(
            "source_records must be backed by research question or source quality gate: "
            + ", ".join(unbacked_source_refs)
        )
    source_records = _unique_strs([*question.source_refs, *source_records])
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
        operator_ref=question.operator_ref,
        method_refs=list(question.method_refs),
        evidence_refs=_unique_strs([*question.evidence_refs, source_quality_gate.gate_id]),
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
    question = ResearchQuestionModel.model_validate(question.model_dump(mode="python"))
    context = request.get("research_context_package")
    if not isinstance(context, ResearchContextPackageModel):
        raise ValueError("research_context_package must be a ResearchContextPackageModel")
    context = ResearchContextPackageModel.model_validate(context.model_dump(mode="python"))
    _validate_question_context_provenance(question=question, context=context)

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

    route_specs = route_specs_for_question(question)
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
    question = request.get("research_question")
    if not isinstance(question, ResearchQuestionModel):
        raise ValueError("research_question must be a ResearchQuestionModel")
    question = ResearchQuestionModel.model_validate(question.model_dump(mode="python"))
    context = request.get("research_context_package")
    if not isinstance(context, ResearchContextPackageModel):
        raise ValueError("research_context_package must be a ResearchContextPackageModel")
    context = ResearchContextPackageModel.model_validate(context.model_dump(mode="python"))
    workflow_set = request.get("candidate_workflow_set")
    if not isinstance(workflow_set, CandidateWorkflowSetModel):
        raise ValueError("candidate_workflow_set must be a CandidateWorkflowSetModel")
    workflow_set = CandidateWorkflowSetModel.model_validate(workflow_set.model_dump(mode="python"))
    _validate_candidate_scoring_provenance(
        question=question,
        context=context,
        workflow_set=workflow_set,
    )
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
        ranking=_ranked_score_record_refs(score_records),
        forbidden_outputs=workflow_set.forbidden_outputs,
    )


def select_candidate_workflow(request: Mapping[str, Any]) -> SelectedWorkflowDecisionModel:
    score_matrix = request.get("workflow_score_matrix")
    if not isinstance(score_matrix, WorkflowScoreMatrixModel):
        raise ValueError("workflow_score_matrix must be a WorkflowScoreMatrixModel")
    records_by_ref = {record.workflow_ref: record for record in score_matrix.score_records}
    selected = records_by_ref[score_matrix.ranking[0]]
    rejected_workflows = [
        RejectedWorkflowRecordModel(
            workflow_ref=record.workflow_ref,
            workflow_type=record.workflow_type,
            total_score=record.total_score,
            rationale=(
                f"{record.rationale}; rejected because {selected.workflow_ref} ranked "
                f"ahead with score {selected.total_score} versus {record.total_score}"
            ),
            evidence_refs=record.evidence_refs,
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
        selected_evidence_refs=selected.evidence_refs,
        rejected_workflows=rejected_workflows,
        human_review_required=human_review_required,
        decision_notes=decision_notes,
        forbidden_outputs=score_matrix.forbidden_outputs,
    )


def select_method_and_parameters(
    request: Mapping[str, Any],
) -> MethodModelingParameterDecisionModel:
    context = request.get("research_context_package")
    if not isinstance(context, ResearchContextPackageModel):
        raise ValueError("research_context_package must be a ResearchContextPackageModel")
    context = ResearchContextPackageModel.model_validate(context.model_dump(mode="python"))
    workflow_set = request.get("candidate_workflow_set")
    if not isinstance(workflow_set, CandidateWorkflowSetModel):
        raise ValueError("candidate_workflow_set must be a CandidateWorkflowSetModel")
    workflow_set = CandidateWorkflowSetModel.model_validate(workflow_set.model_dump(mode="python"))
    selected_workflow = request.get("selected_workflow_decision")
    if not isinstance(selected_workflow, SelectedWorkflowDecisionModel):
        raise ValueError("selected_workflow_decision must be a SelectedWorkflowDecisionModel")
    selected_workflow = SelectedWorkflowDecisionModel.model_validate(
        selected_workflow.model_dump(mode="python")
    )
    method_decision = request.get("method_decision")
    if not isinstance(method_decision, MethodDecisionModel):
        raise ValueError("method_decision must be a MethodDecisionModel")
    method_decision = MethodDecisionModel.model_validate(method_decision.model_dump(mode="python"))
    modeling_decision = request.get("modeling_decision")
    if not isinstance(modeling_decision, ModelingDecisionModel):
        raise ValueError("modeling_decision must be a ModelingDecisionModel")
    modeling_decision = ModelingDecisionModel.model_validate(
        modeling_decision.model_dump(mode="python")
    )
    parameter_decision_set = request.get("parameter_decision_set")
    if not isinstance(parameter_decision_set, ParameterDecisionSetModel):
        raise ValueError("parameter_decision_set must be a ParameterDecisionSetModel")
    parameter_decision_set = ParameterDecisionSetModel.model_validate(
        parameter_decision_set.model_dump(mode="python")
    )
    if workflow_set.research_context_ref != context.context_id:
        raise ValueError("candidate_workflow_set must match research_context_package")

    selected_candidate = _selected_candidate_for_decision(workflow_set, selected_workflow)
    if method_decision.selected_workflow_ref != selected_candidate.workflow_id:
        raise ValueError("method_decision must match selected candidate")
    if modeling_decision.selected_workflow_ref != selected_candidate.workflow_id:
        raise ValueError("modeling_decision must match selected candidate")
    if parameter_decision_set.selected_workflow_ref != selected_candidate.workflow_id:
        raise ValueError("parameter_decision_set must match selected candidate")
    if method_decision.method_profile_ref not in selected_candidate.method_profile_candidates:
        raise ValueError("method_decision must select a candidate method profile")
    expected_rejected_profiles = [
        profile_ref
        for profile_ref in selected_candidate.method_profile_candidates
        if profile_ref != method_decision.method_profile_ref
    ]
    if method_decision.rejected_method_profiles != expected_rejected_profiles:
        raise ValueError("method_decision must account for every rejected method profile")
    expected_method_family = _method_family_for_profile_ref(method_decision.method_profile_ref)
    if method_decision.method_family != expected_method_family:
        raise ValueError("method_family must match selected method profile")
    method_evidence_refs = set(_source_refs_from_records(context.method_evidence))
    if not set(method_decision.method_source_refs).issubset(method_evidence_refs):
        raise ValueError("method_source_refs must come from research context method evidence")
    required_modeling_basis = {
        method_decision.method_profile_ref,
        *method_decision.method_source_refs,
    }
    if not required_modeling_basis.issubset(modeling_decision.modeling_basis_refs):
        raise ValueError("modeling_basis_refs must bind method decision rationale")
    if not set(selected_candidate.modeling_assumptions).issubset(
        modeling_decision.modeling_assumptions
    ):
        raise ValueError("modeling_decision must retain selected candidate assumptions")
    if set(parameter_decision_set.parameter_values) != set(
        selected_candidate.parameter_decision_candidates
    ):
        raise ValueError("parameter_values must match selected candidate decisions")
    expected_domain = _parameter_domain_for_profile_ref(method_decision.method_profile_ref)
    if parameter_decision_set.domain != expected_domain:
        raise ValueError("parameter decision domain must match selected method profile")
    parameter_evidence_refs = set(_source_refs_from_records(context.parameter_evidence))
    for parameter_ref, source_record in parameter_decision_set.parameter_sources.items():
        source_ref = source_record.get("source_ref")
        if source_ref is not None and source_ref not in parameter_evidence_refs:
            raise ValueError(
                f"parameter source for {parameter_ref} must come from research context"
            )
    required_forbidden_outputs = set(selected_workflow.forbidden_outputs)
    for field_name, decision_forbidden_outputs in (
        ("method_decision", method_decision.forbidden_outputs),
        ("modeling_decision", modeling_decision.forbidden_outputs),
        ("parameter_decision_set", parameter_decision_set.forbidden_outputs),
    ):
        if not required_forbidden_outputs.issubset(decision_forbidden_outputs):
            raise ValueError(f"{field_name} cannot weaken selected workflow boundaries")

    block_reasons = []
    if modeling_decision.unresolved_choices:
        block_reasons.append("unresolved_modeling_choice")
    if parameter_decision_set.missing_parameter_sources:
        block_reasons.append("missing_parameter_source")
    approval_required = (
        method_decision.approval_required or parameter_decision_set.requires_approval
    )
    if approval_required:
        block_reasons.append("scientific_decision_approval_required")
    blocks_real_execution = (
        modeling_decision.blocks_real_execution
        or parameter_decision_set.blocks_real_execution
        or approval_required
    )
    blocks_final_input_compilation = (
        modeling_decision.blocks_final_input_compilation
        or parameter_decision_set.blocks_final_input_compilation
        or approval_required
    )
    return MethodModelingParameterDecisionModel(
        decision_id=f"method-modeling-parameters.{selected_candidate.workflow_id}",
        selected_workflow_ref=selected_candidate.workflow_id,
        selected_workflow_type=selected_candidate.workflow_type,
        method_decision=method_decision,
        modeling_decision=modeling_decision,
        parameter_decision_set=parameter_decision_set,
        block_reasons=block_reasons,
        blocks_real_execution=blocks_real_execution,
        blocks_final_input_compilation=blocks_final_input_compilation,
        forbidden_outputs=selected_workflow.forbidden_outputs,
    )


def compile_research_decision_package(
    request: Mapping[str, Any],
) -> ResearchDecisionPackageModel:
    question = request.get("research_question")
    if not isinstance(question, ResearchQuestionModel):
        raise ValueError("research_question must be a ResearchQuestionModel")
    context = request.get("research_context_package")
    if not isinstance(context, ResearchContextPackageModel):
        raise ValueError("research_context_package must be a ResearchContextPackageModel")
    workflow_set = request.get("candidate_workflow_set")
    if not isinstance(workflow_set, CandidateWorkflowSetModel):
        raise ValueError("candidate_workflow_set must be a CandidateWorkflowSetModel")
    score_matrix = request.get("workflow_score_matrix")
    if not isinstance(score_matrix, WorkflowScoreMatrixModel):
        raise ValueError("workflow_score_matrix must be a WorkflowScoreMatrixModel")
    selected_workflow = request.get("selected_workflow_decision")
    if not isinstance(selected_workflow, SelectedWorkflowDecisionModel):
        raise ValueError("selected_workflow_decision must be a SelectedWorkflowDecisionModel")
    method_parameter_decision = request.get("method_modeling_parameter_decision")
    if not isinstance(method_parameter_decision, MethodModelingParameterDecisionModel):
        raise ValueError(
            "method_modeling_parameter_decision must be a MethodModelingParameterDecisionModel"
        )
    method_parameter_decision = MethodModelingParameterDecisionModel.model_validate(
        method_parameter_decision.model_dump(mode="python")
    )
    _validate_research_decision_chain(
        question=question,
        context=context,
        workflow_set=workflow_set,
        score_matrix=score_matrix,
        selected_workflow=selected_workflow,
        method_parameter_decision=method_parameter_decision,
    )
    block_reasons = list(method_parameter_decision.block_reasons)
    approval_request_refs = (
        [f"approval.request.{selected_workflow.selected_workflow_ref}"]
        if block_reasons or selected_workflow.human_review_required
        else [f"approval.preflight.{selected_workflow.selected_workflow_ref}"]
    )
    return ResearchDecisionPackageModel(
        research_decision_package_id=f"research-decision.{question.research_question_id}",
        research_question_ref=question.research_question_id,
        context_package_ref=context.context_id,
        candidate_workflow_set_ref=workflow_set.candidate_workflow_set_id,
        score_matrix_ref=score_matrix.workflow_score_matrix_id,
        selected_workflow_ref=selected_workflow.selected_workflow_ref,
        selected_workflow_type=selected_workflow.selected_workflow_type,
        method_decision_ref=method_parameter_decision.method_decision.method_decision_id,
        modeling_decision_ref=(method_parameter_decision.modeling_decision.modeling_decision_id),
        parameter_decision_set_refs=[
            method_parameter_decision.parameter_decision_set.parameter_decision_set_id
        ],
        approval_request_refs=approval_request_refs,
        qualification_ceiling="engineering_validation_only",
        decision_approved_for_taskgraph=not bool(block_reasons),
        allowed_outputs=["CampaignSpecModel"],
        forbidden_outputs=method_parameter_decision.forbidden_outputs,
    )


def bind_research_decision_evidence(
    request: Mapping[str, Any],
) -> ResearchDecisionPackageModel:
    package = _research_decision_package_from_request(request)
    context = request.get("research_context_package")
    if not isinstance(context, ResearchContextPackageModel):
        raise ValueError("research_context_package must be a ResearchContextPackageModel")
    method_parameter_decision = request.get("method_modeling_parameter_decision")
    if not isinstance(method_parameter_decision, MethodModelingParameterDecisionModel):
        raise ValueError(
            "method_modeling_parameter_decision must be a MethodModelingParameterDecisionModel"
        )
    source_route_packages = _source_route_packages_from_request(request)
    _validate_evidence_binding_chain(
        package=package,
        context=context,
        method_parameter_decision=method_parameter_decision,
    )
    evidence_package_refs = _required_request_str_list(request, "evidence_package_refs")
    evidence_record_refs = _required_request_str_list(request, "evidence_record_refs")
    claim_qualification_ref = _required_request_str(request, "claim_qualification_ref")
    recovery_refs = _required_request_str_list(request, "recovery_refs")
    provenance_refs = _required_request_str_list(request, "provenance_refs")
    captured_source_refs = _captured_source_refs_from_routes(source_route_packages)
    decision_source_refs = _decision_source_refs_for_binding(
        context=context,
        method_parameter_decision=method_parameter_decision,
    )
    binding = build_research_decision_evidence_binding(
        ResearchDecisionEvidenceBindingCreate(
            binding_id=f"evidence-binding.{package.research_decision_package_id}",
            research_decision_package_ref=package.research_decision_package_id,
            source_route_refs=[
                route_package.source_route_package_id for route_package in source_route_packages
            ],
            captured_source_refs=captured_source_refs,
            decision_source_refs=decision_source_refs,
            evidence_package_refs=evidence_package_refs,
            evidence_record_refs=evidence_record_refs,
            claim_qualification_ref=claim_qualification_ref,
        )
    )
    payload = package.model_dump()
    payload.update(
        {
            "evidence_binding_ref": binding.binding_id,
            "source_route_refs": binding.source_route_refs,
            "captured_source_refs": binding.captured_source_refs,
            "decision_source_refs": binding.decision_source_refs,
            "evidence_package_refs": binding.evidence_package_refs,
            "evidence_record_refs": binding.evidence_record_refs,
            "claim_qualification_ref": binding.claim_qualification_ref,
            "recovery_refs": recovery_refs,
            "provenance_refs": provenance_refs,
            "allowed_outputs": [
                "CampaignSpecModel",
                "ResearchDecisionTaskGraphModel",
            ],
        }
    )
    payload["evidence_binding_sha256"] = _canonical_sha256(
        {key: value for key, value in payload.items() if key != "evidence_binding_sha256"}
    )
    return ResearchDecisionPackageModel(**payload)


def compile_campaign_spec_from_research_decision(
    request: Mapping[str, Any],
) -> CampaignSpecModel:
    package = _research_decision_package_from_request(request)
    if not package.decision_approved_for_taskgraph:
        raise ValueError("ResearchDecisionPackage is not approved for TaskGraph planning")
    task_graph_ref = f"task-graph.{package.research_decision_package_id}"
    domain_node = _domain_node_spec_from_package(package)
    return CampaignSpecModel(
        campaign_id=f"campaign.{package.research_decision_package_id}",
        research_decision_package_ref=package.research_decision_package_id,
        selected_workflow_ref=package.selected_workflow_ref,
        selected_workflow_type=package.selected_workflow_type,
        task_graph_ref=task_graph_ref,
        domain_nodes=[domain_node],
        qualification_ceiling=package.qualification_ceiling,
        forbidden_outputs=package.forbidden_outputs,
    )


def compile_task_graph_from_research_decision(
    request: Mapping[str, Any],
) -> ResearchDecisionTaskGraphModel:
    package = _research_decision_package_from_request(request)
    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    typed_task_graph = compile_research_decision_task_graph(
        package,
        campaign_spec=campaign_spec,
        decision_authority_bindings=request.get("decision_authority_bindings"),
    )
    return typed_task_graph


def build_research_question_from_mission(mission: Mapping[str, Any]) -> ResearchQuestionModel:
    mission_ref = _mapping_str(mission, "mission_id")
    user_goal_text = _mapping_str(mission, "user_goal_text")
    source_refs = _required_request_str_list(mission, "source_refs")
    operator_ref = _required_request_str(mission, "operator_ref")
    method_refs = _required_request_str_list(mission, "method_refs")
    evidence_refs = _required_request_str_list(mission, "evidence_refs")
    classification = _classify_goal(user_goal_text)
    ambiguity_flags = _ambiguity_flags(classification)
    blocks_taskgraph = bool(ambiguity_flags)
    return ResearchQuestionModel(
        research_question_id=f"rq.{mission_ref}",
        mission_ref=mission_ref,
        user_goal_text=user_goal_text,
        source_refs=source_refs,
        operator_ref=operator_ref,
        method_refs=method_refs,
        evidence_refs=evidence_refs,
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
    """Recognize planning topics, without inferring final models or parameters.

    Specific topics precede their generic parents. Latin terms are matched at word
    boundaries so e.g. "dosage" and "circuit" cannot select DOS and IRC routes.
    Multiple independent topics remain visible to the planning entry point.
    """
    goal = user_goal_text.casefold()
    rules = (
        (
            "md_trajectory_analysis",
            "molecular_dynamics_trajectory",
            (
                "trajectory analysis",
                "rdf",
                "msd",
                "radial distribution",
                "mean square displacement",
                "mean squared displacement",
                "轨迹分析",
                "径向分布",
                "均方位移",
            ),
            ("trajectory_statistics", "radial_distribution", "coordination_number"),
        ),
        (
            "charged_defect",
            "charged_defect",
            (
                "charged defect",
                "charged defects",
                "charged vacancy",
                "带电缺陷",
                "带电空位",
                "缺陷电荷态",
            ),
            ("charged_defect_formation_energy", "charge_state_stability"),
        ),
        (
            "transition_state_irc",
            "molecular_or_reaction",
            ("transition state", "transition-state", "irc", "过渡态", "内禀反应坐标"),
            ("transition_state", "reaction_path", "imaginary_frequency"),
        ),
        (
            "electronic_structure",
            "periodic_solid",
            (
                "dos",
                "pdos",
                "density of states",
                "band structure",
                "electronic structure",
                "能带",
                "态密度",
                "电子结构",
            ),
            ("density_of_states", "projected_density_of_states", "band_structure"),
        ),
        (
            "phonon",
            "periodic_solid",
            ("phonon", "phonons", "声子"),
            ("phonon_frequencies", "phonon_dispersion", "imaginary_modes"),
        ),
        (
            "elastic",
            "periodic_solid",
            (
                "elastic",
                "elasticity",
                "bulk modulus",
                "shear modulus",
                "弹性",
                "杨氏模量",
                "体积模量",
                "剪切模量",
            ),
            ("elastic_tensor", "bulk_modulus", "shear_modulus"),
        ),
        (
            "aimd",
            "finite_temperature_system",
            (
                "aimd",
                "ab initio molecular dynamics",
                "first-principles molecular dynamics",
                "从头算分子动力学",
                "第一性原理分子动力学",
            ),
            ("finite_temperature_stability", "trajectory_observables"),
        ),
        (
            "spectroscopy",
            "molecular_or_periodic_system",
            ("raman", "infrared", "ir spectrum", "红外", "拉曼"),
            ("infrared_spectrum", "raman_activity", "mode_assignment"),
        ),
        (
            "surface_coverage",
            "surface",
            ("surface coverage", "adsorbate coverage", "coverage-dependent", "覆盖度", "表面覆盖"),
            ("coverage_dependent_energy", "site_occupancy"),
        ),
        (
            "solvent_interface",
            "solvated_or_interface",
            (
                "solvent",
                "solvation",
                "electrolyte interface",
                "solid-liquid interface",
                "溶剂",
                "固液界面",
                "电解液界面",
            ),
            ("solvation_effect", "interface_structure", "environment_dependent_energy"),
        ),
        (
            "surface_adsorption",
            "surface",
            ("adsorption", "adsorb", "adsorbate", "吸附"),
            ("adsorption_energy", "adsorption_sites"),
        ),
        (
            "diffusion",
            "solid_state",
            ("diffusion", "migration barrier", "neb", "扩散", "迁移势垒"),
            ("diffusion_barrier",),
        ),
        (
            "defect_stability",
            "defect",
            ("defect", "defects", "vacancy", "vacancies", "缺陷", "空位"),
            ("defect_formation_energy",),
        ),
        (
            "single_point_energy",
            "molecular_system",
            (
                "single-point energy",
                "single point energy",
                "single-point",
                "single point",
                "sp energy",
                "单点能",
                "单点计算",
                "单点能量",
            ),
            ("electronic_energy",),
        ),
        (
            "thermochemistry",
            "molecular_or_reaction",
            (
                "thermochemistry",
                "reaction energy",
                "formation energy",
                "free energy",
                "热化学",
                "反应能",
                "自由能",
            ),
            ("reaction_energy",),
        ),
        (
            "ml_screening",
            "dataset_or_candidate_set",
            (
                "ml",
                "machine learning",
                "screen",
                "screening",
                "surrogate",
                "机器学习",
                "筛选",
                "代理模型",
            ),
            ("candidate_ranking",),
        ),
        (
            "molecular_dynamics",
            "finite_temperature_system",
            ("molecular dynamics", "gromacs", "openmm", "lammps", "分子动力学"),
            ("finite_temperature_stability", "trajectory_observables"),
        ),
    )
    matches: list[tuple[str, str, tuple[str, ...]]] = [
        (kind, system_class, properties)
        for kind, system_class, terms, properties in rules
        if any(_goal_has_term(goal, term) for term in terms)
    ]
    if (
        _md_energy_analysis_requested(goal)
        and not _new_md_run_requested(goal)
        and not any(kind == "md_trajectory_analysis" for kind, _, _ in matches)
    ):
        matches.insert(
            0,
            (
                "md_trajectory_analysis",
                "molecular_dynamics_output",
                ("energy_time_series", "sampling_diagnostics"),
            ),
        )
    requested_md_analyses = [
        name
        for name, terms in (
            ("rdf", ("rdf", "radial distribution", "径向分布")),
            ("msd", ("msd", "mean square displacement", "mean squared displacement", "均方位移")),
        )
        if any(_goal_has_term(goal, term) for term in terms)
    ] + (["energy"] if _md_energy_analysis_requested(goal) else [])
    md_properties = {
        "rdf": ("radial_distribution",),
        "msd": ("mean_squared_displacement",),
        "energy": ("energy_time_series", "sampling_diagnostics"),
    }
    if requested_md_analyses:
        matches = [
            (
                kind,
                system_class,
                tuple(
                    prop
                    for observable in requested_md_analyses
                    for prop in md_properties[observable]
                ),
            )
            if kind == "md_trajectory_analysis"
            else (kind, system_class, properties)
            for kind, system_class, properties in matches
        ]
    output_engines, output_analyses = _quantum_output_request(goal)
    existing_quantum_output = bool(
        output_engines is not None and not _new_quantum_run_requested(goal)
    )
    if existing_quantum_output:
        matches.insert(
            0,
            ("quantum_output_analysis", "existing_quantum_output", ("calculation_output",)),
        )
    kinds = {item[0] for item in matches}
    # Keep the more specific route; do not infer an unrelated extra calculation.
    suppressed: set[str] = set()
    if (
        existing_quantum_output
        and "dos" in output_analyses
        and not any(
            _goal_has_term(goal, term)
            for term in ("band", "bands", "electronic structure", "能带", "电子结构")
        )
    ):
        suppressed.add("electronic_structure")
    if "charged_defect" in kinds:
        suppressed.update({"defect_stability", "thermochemistry"})
    if "defect_stability" in kinds:
        suppressed.add("thermochemistry")
    if "thermochemistry" in kinds or "quantum_output_analysis" in kinds:
        suppressed.add("single_point_energy")
    if "surface_coverage" in kinds:
        suppressed.add("surface_adsorption")
    if "aimd" in kinds:
        suppressed.add("molecular_dynamics")
    elif "md_trajectory_analysis" in kinds:
        if "molecular_dynamics" in kinds and _new_md_run_requested(goal):
            suppressed.add("md_trajectory_analysis")
        else:
            suppressed.add("molecular_dynamics")
    matches = [item for item in matches if item[0] not in suppressed]
    if not matches:
        return _GoalClassification(
            research_task_kind="ambiguous",
            normalized_question="ambiguous question: clarification required before route planning",
            target_system={"system_class": "unknown"},
            target_properties=[],
        )
    primary_kind, system_class, _ = matches[0]
    properties = list(dict.fromkeys(prop for _, _, props in matches for prop in props))
    return _GoalClassification(
        research_task_kind=primary_kind,
        normalized_question=f"{primary_kind} question: " + ", ".join(properties),
        target_system={
            "system_class": system_class,
            "requested_task_kinds": [kind for kind, _, _ in matches],
            "requested_md_analysis_kinds": requested_md_analyses,
            **(
                {
                    "requested_quantum_output_engines": output_engines,
                    "requested_quantum_output_analyses": output_analyses,
                }
                if existing_quantum_output
                else {}
            ),
        },
        target_properties=properties,
    )


def _quantum_output_request(goal: str) -> tuple[list[str] | None, list[str]]:
    """Recognize output inspection, without interpreting a path or choosing physics."""
    engines = [
        engine
        for engine, terms in (
            ("vasp", ("vasp", "outcar", "oszicar", "vasprun.xml", "doscar")),
            ("gaussian", ("gaussian",)),
        )
        if any(_goal_has_term(goal, term) for term in terms)
    ]
    context = bool(engines) or any(
        _goal_has_term(goal, term)
        for term in ("quantum chemistry", "quantum calculation", "量化计算", "量子化学")
    )
    analysis = any(
        _goal_has_term(goal, term)
        for term in (
            "analyze",
            "analyse",
            "analysis",
            "plot",
            "inspect",
            "check",
            "分析",
            "解析",
            "查看",
            "检查",
            "绘制",
            "展示",
            "看看",
            "看一下",
            "读取",
            "绘图",
        )
    )
    output = any(
        _goal_has_term(goal, term)
        for term in (
            "output",
            "outputs",
            "log",
            "logs",
            "results",
            "result",
            "outcar",
            "oszicar",
            "vasprun.xml",
            "doscar",
            "输出",
            "日志",
            "结果",
        )
    )
    observables = [
        name
        for name, terms in (
            ("dos", ("dos", "pdos", "density of states", "态密度")),
            ("convergence", ("convergence", "收敛")),
        )
        if any(_goal_has_term(goal, term) for term in terms)
    ]
    return (engines if context and analysis and (output or observables) else None), observables


def _new_quantum_run_requested(goal: str) -> bool:
    # A request to inspect output "without running again" remains postprocessing.
    positive = re.sub(
        r"\bwithout\s+(?:recalculating|running|submitting)\b[^,.;]*|"
        r"\b(?:do not|don't|no need to)\s+(?:recalculate|calculate|run|submit)\b[^,.;]*|"
        r"(?:不需要|不必|不要|无需|不再|不)\s*(?:重新|再次)?(?:计算|运行|提交)[^,\uff0c。;\uff1b]*",
        "",
        goal,
    )
    return bool(
        re.search(
            r"\b(?:calculate|recalculate|optimize|optimise|submit)\b|"
            r"\b(?:run|start|launch)\s+(?:(?:a|new)\s+)*(?:vasp|gaussian|calculation)\b|"
            r"(?:重新|再次|新建)\s*(?:进行)?\s*(?:计算|优化)|"
            r"(?:运行|提交|启动|执行)\s*(?:新的?|一次)?\s*(?:vasp|gaussian|计算)|"
            r"计算[^\uff0c。;\uff1b]*(?:并|然后)(?:分析|查看|绘制)",
            positive,
        )
    )


def _md_energy_analysis_requested(goal: str) -> bool:
    """Recognize output analysis without consuming an explicit new MD run."""
    edr = re.search(r"\.edr(?![a-z0-9_])", goal) is not None
    md_context = edr or any(
        _goal_has_term(goal, term) for term in ("gromacs", "molecular dynamics", "分子动力学")
    )
    energy = edr or any(
        _goal_has_term(goal, term) for term in ("energy", "potential", "能量", "势能")
    )
    analysis = any(
        _goal_has_term(goal, term)
        for term in ("analyze", "analyse", "analysis", "plot", "分析", "解析", "绘制")
    )
    return bool(md_context and energy and analysis)


def _new_md_run_requested(goal: str) -> bool:
    return (
        re.search(
            r"\bsimulate\b|\b(?:run|start|launch)\s+(?:(?:a|new|classical)\s+)*"
            r"(?:simulation|molecular dynamics|gromacs(?!\s+(?:energy|analysis)\b))\b|"
            r"(?:运行|启动|开展|进行|执行)\s*(?:新的?|一次|经典)?\s*"
            r"(?:分子动力学|模拟|gromacs(?!\s*(?:能量分析|势能分析|energy|analysis)))",
            goal,
        )
        is not None
    )


def _goal_has_term(goal: str, term: str) -> bool:
    if term.isascii():
        return re.search(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", goal) is not None
    return term in goal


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
    if research_task_kind == "quantum_output_analysis":
        # Untrusted JSON-shaped field; keep the original duck-typed access semantics.
        requested_engines: Any = (
            question.target_system.get("requested_quantum_output_engines") or []
        )
        engine = question.target_system.get("quantum_output_engine") or (
            requested_engines[0] if len(requested_engines) == 1 else None
        )
        if engine not in {"vasp", "gaussian"}:
            return []
        return [
            _route_spec(
                workflow_type=f"{engine}_existing_output_analysis",
                modeling_assumptions=[
                    "inspect explicitly located existing outputs; do not submit or restart a calculation",
                    "parsed energies, structures and convergence observations do not establish scientific qualification",
                ],
                method_profile_candidates=[f"method.{engine}.output_analysis.v1"],
                parameter_decision_candidates=[
                    "parameter.analysis.output_source",
                    "parameter.analysis.observable",
                ],
                required_capabilities=[f"capability.{engine}.output_parsing"],
                required_tools=[f"tool-audit:{engine}-output-parser"],
                required_authorizations=[],
                expected_artifacts=[
                    "source_bound_analysis",
                    "scientific_figures",
                    "analysis_report",
                ],
                expected_evidence_level="analysis_candidate",
            )
        ]
    if research_task_kind == "surface_adsorption":
        return [
            _route_spec(
                workflow_type="structure_preview_only",
                modeling_assumptions=[
                    "surface slab and adsorbate geometry need inspection before DFT",
                    "preview cannot establish adsorption energy",
                ],
                method_profile_candidates=["method.structure_preview.surface_adsorbate.v1"],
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
                method_profile_candidates=["method.vasp.surface_adsorption.relax_static.v1"],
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
                method_profile_candidates=["method.gaussian.cluster_sp_opt_freq.v1"],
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
                method_profile_candidates=["method.structure_preview.diffusion_path.v1"],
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
                method_profile_candidates=["method.vasp.neb.migration_barrier.v1"],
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
                method_profile_candidates=["method.md.diffusion_sampling.v1"],
                parameter_decision_candidates=[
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
    if research_task_kind == "single_point_energy":
        return [
            _route_spec(
                workflow_type="gaussian_single_point",
                modeling_assumptions=[
                    "a fixed molecular geometry is evaluated without optimization",
                    "functional, basis set, charge and spin need explicit decisions",
                ],
                method_profile_candidates=["method.gaussian.single_point.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.gaussian.charge_spin",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["gaussian_input_deck", "scf_energy"],
                expected_evidence_level="calculation_candidate",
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
                method_profile_candidates=["method.literature.review.thermochemistry.v1"],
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
                method_profile_candidates=["method.gaussian.opt_freq.thermochemistry.v1"],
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
                    "method.vasp.static_reference.v1",
                    "method.gaussian.reaction_profile.v1",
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
    if research_task_kind == "defect_stability":
        return [
            _route_spec(
                workflow_type="vasp_defect_formation_energy",
                modeling_assumptions=[
                    "defect formation energy requires an explicit chemical-potential reference set",
                    "supercell size, finite-size effects, and structural relaxation must be reviewed",
                ],
                method_profile_candidates=["method.vasp.defect_formation_energy.v1"],
                parameter_decision_candidates=[
                    "parameter.vasp.supercell",
                    "parameter.vasp.chemical_potentials",
                    "parameter.vasp.charge_state",
                    "parameter.vasp.finite_size_correction",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.output_parsing",
                    "capability.research.chemical_potential_binding",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["defect_supercell_set", "formation_energy_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="defect_reference_state_review",
                modeling_assumptions=[
                    "reference phases and chemical potentials must be checked before ranking defects",
                    "a review route cannot establish a formation energy by itself",
                ],
                method_profile_candidates=["method.literature.review.defect_references.v1"],
                parameter_decision_candidates=["parameter.defect.reference_phase_set"],
                required_capabilities=["capability.lit.source_route_and_quality"],
                required_tools=["tool-audit:crossref", "tool-audit:openalex"],
                required_authorizations=[],
                expected_artifacts=["defect_reference_state_report"],
                expected_evidence_level="background_or_method_reference",
            ),
        ]
    if research_task_kind == "electronic_structure":
        return [
            _route_spec(
                workflow_type="vasp_electronic_structure",
                modeling_assumptions=[
                    "electronic structure requires a converged geometry and a compatible k-point path",
                    "DOS, PDOS, and band results depend on the selected reference geometry and smearing policy",
                ],
                method_profile_candidates=["method.vasp.electronic_structure.dos_pdos_band.v1"],
                parameter_decision_candidates=[
                    "parameter.vasp.kpoint_mesh",
                    "parameter.vasp.band_path",
                    "parameter.vasp.dos_projection",
                    "parameter.vasp.smearing",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.electronic_structure_parsing",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["dos_dataset", "pdos_dataset", "band_structure_dataset"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="electronic_structure_preview",
                modeling_assumptions=[
                    "preview checks geometry, reciprocal cell, and requested output channels before calculation"
                ],
                method_profile_candidates=["method.structure_preview.electronic_structure.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.band_path",
                    "parameter.preview.projection_channels",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["electronic_structure_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "phonon":
        return [
            _route_spec(
                workflow_type="vasp_phonon",
                modeling_assumptions=[
                    "phonon stability requires a converged reference structure and force-constant calculation"
                ],
                method_profile_candidates=["method.vasp.phonon.dispersion.v1"],
                parameter_decision_candidates=[
                    "parameter.phonon.supercell",
                    "parameter.phonon.q_mesh",
                    "parameter.vasp.force_convergence",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.phonon.force_constant_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:phonopy"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["force_constants", "phonon_dispersion", "phonon_dos"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="phonon_preview",
                modeling_assumptions=[
                    "preview checks cell symmetry, supercell feasibility, and expected mode outputs"
                ],
                method_profile_candidates=["method.structure_preview.phonon.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.phonon_supercell",
                    "parameter.preview.q_path",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:phonopy", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["phonon_preview_report"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "elastic":
        return [
            _route_spec(
                workflow_type="vasp_elastic",
                modeling_assumptions=[
                    "elastic constants require symmetry-aware strain states and stress convergence"
                ],
                method_profile_candidates=["method.vasp.elastic_tensor.v1"],
                parameter_decision_candidates=[
                    "parameter.elastic.strain_amplitude",
                    "parameter.vasp.stress_convergence",
                    "parameter.elastic.symmetry",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.elastic.stress_strain_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:phonopy"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "elastic_tensor",
                    "derived_moduli",
                    "mechanical_stability_report",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="elastic_preview",
                modeling_assumptions=[
                    "preview enumerates strain states and checks the crystal symmetry before stress calculations"
                ],
                method_profile_candidates=["method.structure_preview.elastic.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.strain_states",
                    "parameter.preview.symmetry",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["elastic_preview_report"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "molecular_dynamics":
        return [
            _route_spec(
                workflow_type="md_molecular_dynamics",
                modeling_assumptions=[
                    "classical dynamics requires a validated force field, topology, ensemble, and sampling protocol"
                ],
                method_profile_candidates=["method.md.molecular_dynamics.v1"],
                parameter_decision_candidates=[
                    "parameter.md.backend",
                    "parameter.md.force_field",
                    "parameter.md.ensemble",
                    "parameter.md.sampling_length",
                ],
                required_capabilities=[
                    "capability.md.protocol_compile",
                    "capability.md.trajectory_analysis",
                ],
                required_tools=["tool-audit:gromacs", "tool-audit:mdanalysis"],
                required_authorizations=["authorization.md_compute"],
                expected_artifacts=["trajectory", "sampling_diagnostics", "observable_table"],
                expected_evidence_level="sampling_candidate",
            ),
            _route_spec(
                workflow_type="md_protocol_preview",
                modeling_assumptions=[
                    "preview compares declared backend, topology, and sampling scope without choosing a force field"
                ],
                method_profile_candidates=["method.structure_preview.md_protocol.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.topology",
                    "parameter.preview.sampling_budget",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase"],
                required_authorizations=[],
                expected_artifacts=["md_protocol_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "aimd":
        return [
            _route_spec(
                workflow_type="vasp_aimd",
                modeling_assumptions=[
                    "finite-temperature behavior depends on ensemble, timestep, equilibration, and sampling length"
                ],
                method_profile_candidates=["method.vasp.aimd.finite_temperature.v1"],
                parameter_decision_candidates=[
                    "parameter.aimd.temperature",
                    "parameter.aimd.ensemble",
                    "parameter.aimd.timestep",
                    "parameter.aimd.sampling_length",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.md.trajectory_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:mdanalysis"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "trajectory",
                    "finite_temperature_observable_table",
                    "sampling_diagnostics",
                ],
                expected_evidence_level="sampling_candidate",
            ),
            _route_spec(
                workflow_type="aimd_preview",
                modeling_assumptions=[
                    "preview checks atom count, cell, target temperature, and feasible sampling budget"
                ],
                method_profile_candidates=["method.structure_preview.aimd.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.temperature",
                    "parameter.preview.sampling_budget",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:mdanalysis"],
                required_authorizations=[],
                expected_artifacts=["aimd_protocol_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "spectroscopy":
        return [
            _route_spec(
                workflow_type="gaussian_ir_raman",
                modeling_assumptions=[
                    "IR/Raman assignments require a stationary point and a frequency calculation with a declared method"
                ],
                method_profile_candidates=["method.gaussian.ir_raman.assignment.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.spectroscopy.scaling",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.vibrational_analysis",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["vibrational_modes", "ir_spectrum", "raman_activity_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="spectroscopy_preview",
                modeling_assumptions=[
                    "preview maps requested spectral channels to available geometry and mode data"
                ],
                method_profile_candidates=["method.structure_preview.spectroscopy.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.spectral_window",
                    "parameter.preview.mode_selection",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:cclib"],
                required_authorizations=[],
                expected_artifacts=["spectroscopy_preview_report"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "transition_state_irc":
        return [
            _route_spec(
                workflow_type="gaussian_ts_irc",
                modeling_assumptions=[
                    "transition-state evidence requires one imaginary mode and IRC connectivity checks"
                ],
                method_profile_candidates=["method.gaussian.ts_irc.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.ts_optimizer",
                    "parameter.gaussian.irc_steps",
                    "parameter.gaussian.charge_spin",
                ],
                required_capabilities=[
                    "capability.gaussian.ts_optimization",
                    "capability.gaussian.irc_analysis",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["transition_state_geometry", "irc_paths", "reaction_profile"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="reaction_path_preview",
                modeling_assumptions=[
                    "preview checks endpoints and proposed reaction coordinate before TS work"
                ],
                method_profile_candidates=["method.structure_preview.reaction_path.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.endpoint_pair",
                    "parameter.preview.coordinate",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["reaction_path_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "surface_coverage":
        return [
            _route_spec(
                workflow_type="vasp_surface_coverage",
                modeling_assumptions=[
                    "coverage comparisons require explicit cell size, adsorbate count, and lateral interaction treatment"
                ],
                method_profile_candidates=["method.vasp.surface_coverage.series.v1"],
                parameter_decision_candidates=[
                    "parameter.surface.coverage_grid",
                    "parameter.surface.cell_size",
                    "parameter.surface.lateral_interaction",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.output_parsing",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "coverage_series",
                    "coverage_energy_table",
                    "site_occupancy_summary",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="coverage_structure_preview",
                modeling_assumptions=[
                    "preview enumerates coverage cells and candidate adsorbate arrangements"
                ],
                method_profile_candidates=["method.structure_preview.surface_coverage.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.coverage_grid",
                    "parameter.preview.adsorbate_arrangements",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["coverage_candidate_table"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "solvent_interface":
        return [
            _route_spec(
                workflow_type="vasp_solvation_interface",
                modeling_assumptions=[
                    "environment effects require an explicit solvent/interface model and reference convention"
                ],
                method_profile_candidates=["method.vasp.solvation_interface.v1"],
                parameter_decision_candidates=[
                    "parameter.interface.environment_model",
                    "parameter.interface.cell_and_vacuum",
                    "parameter.interface.reference_state",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.interface_modeling",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["interface_model", "environment_comparison_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="explicit_solvent_interface_md",
                modeling_assumptions=[
                    "explicit solvent sampling requires validated topology, force field, and finite sampling diagnostics"
                ],
                method_profile_candidates=["method.md.explicit_interface_sampling.v1"],
                parameter_decision_candidates=[
                    "parameter.md.solvent_model",
                    "parameter.md.force_field",
                    "parameter.md.sampling_length",
                ],
                required_capabilities=[
                    "capability.md.protocol_compile",
                    "capability.md.trajectory_analysis",
                ],
                required_tools=["tool-audit:gromacs", "tool-audit:mdanalysis"],
                required_authorizations=["authorization.md_compute"],
                expected_artifacts=["interface_trajectory", "solvation_structure_report"],
                expected_evidence_level="sampling_candidate",
            ),
        ]
    if research_task_kind == "charged_defect":
        return [
            _route_spec(
                workflow_type="vasp_charged_defect",
                modeling_assumptions=[
                    "charged defect energetics require charge-state, chemical-potential, and electrostatic correction decisions"
                ],
                method_profile_candidates=["method.vasp.charged_defect.formation_energy.v1"],
                parameter_decision_candidates=[
                    "parameter.defect.charge_states",
                    "parameter.defect.chemical_potentials",
                    "parameter.defect.finite_size_correction",
                    "parameter.defect.fermi_level",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.defect.charge_correction_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "charge_state_series",
                    "charged_defect_formation_energy_table",
                    "correction_report",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="charged_defect_reference_review",
                modeling_assumptions=[
                    "reference and correction literature must be checked before any charged-defect ranking"
                ],
                method_profile_candidates=["method.literature.review.charged_defect.v1"],
                parameter_decision_candidates=["parameter.defect.correction_reference"],
                required_capabilities=["capability.lit.source_route_and_quality"],
                required_tools=["tool-audit:crossref", "tool-audit:openalex"],
                required_authorizations=[],
                expected_artifacts=["charged_defect_reference_report"],
                expected_evidence_level="background_or_method_reference",
            ),
        ]
    if research_task_kind == "md_trajectory_analysis":
        if question.target_system.get("md_analysis_kind") == "msd":
            return [
                _route_spec(
                    workflow_type="gromacs_msd_analysis",
                    modeling_assumptions=[
                        "existing XTC/TRR and TPR; explicit static atom group and absolute trajectory window",
                        "3D atom MSD with periodic/make-whole treatment; explicit restart/max-lag and lag-time fit interval",
                        "a curve or least-squares fit does not establish diffusive regime or statistical acceptance",
                    ],
                    method_profile_candidates=["method.md.gromacs.msd.atom-3d.v1"],
                    parameter_decision_candidates=[
                        "parameter.md.atom_groups",
                        "parameter.md.frame_window",
                        "parameter.md.msd_lag_and_fit",
                    ],
                    required_capabilities=["capability.md.gromacs_analysis"],
                    required_tools=["tool-audit:gromacs"],
                    required_authorizations=[],
                    expected_artifacts=["msd_curve", "msd_analysis_parameters"],
                    expected_evidence_level="analysis_candidate",
                )
            ]
        if question.target_system.get("md_analysis_kind") == "energy":
            return [
                _route_spec(
                    workflow_type="gromacs_energy_analysis",
                    modeling_assumptions=[
                        "existing EDR and explicit energy terms; TPR is optional for energy extraction",
                        "XVG frame statistics differ from full-precision EDR step averages; diagnostics do not qualify sampling",
                    ],
                    method_profile_candidates=["method.md.gromacs.energy.v1"],
                    parameter_decision_candidates=["parameter.md.energy_terms"],
                    required_capabilities=["capability.md.gromacs_analysis"],
                    required_tools=["tool-audit:gromacs"],
                    required_authorizations=[],
                    expected_artifacts=["energy_curve", "sampling_diagnostics"],
                    expected_evidence_level="analysis_candidate",
                )
            ]
        return [
            _route_spec(
                workflow_type="gromacs_rdf_analysis",
                modeling_assumptions=[
                    "existing TPR and trajectory; explicit static atom groups, ps window, nm bins and radius, topology exclusions",
                    "three-dimensional periodic bulk density normalization; no uncertainty or scientific acceptance implied",
                ],
                method_profile_candidates=["method.md.gromacs.rdf.atom-pair.v1"],
                parameter_decision_candidates=[
                    "parameter.md.atom_groups",
                    "parameter.md.frame_window",
                    "parameter.md.rdf_bins",
                    "parameter.md.rdf_radius",
                    "parameter.md.topology_exclusions",
                ],
                required_capabilities=["capability.md.gromacs_analysis"],
                required_tools=["tool-audit:gromacs"],
                required_authorizations=[],
                expected_artifacts=["rdf_curve", "rdf_analysis_parameters"],
                expected_evidence_level="analysis_candidate",
            ),
            _route_spec(
                workflow_type="md_trajectory_analysis",
                modeling_assumptions=[
                    "trajectory observables require a declared frame range, stride, periodic-boundary treatment, and uncertainty method"
                ],
                method_profile_candidates=["method.md.trajectory_analysis.rdf_coordination.v1"],
                parameter_decision_candidates=[
                    "parameter.md.frame_window",
                    "parameter.md.trajectory_stride",
                    "parameter.md.pbc_handling",
                    "parameter.md.block_averaging",
                ],
                required_capabilities=[
                    "capability.md.trajectory_analysis",
                    "capability.analysis.uncertainty",
                ],
                required_tools=["tool-audit:mdanalysis", "tool-audit:freud"],
                required_authorizations=[],
                expected_artifacts=[
                    "rdf_curve",
                    "coordination_number_curve",
                    "trajectory_quality_report",
                ],
                expected_evidence_level="analysis_candidate",
            ),
            _route_spec(
                workflow_type="md_trajectory_preview",
                modeling_assumptions=[
                    "preview checks trajectory format, atom selections, and available time range before analysis"
                ],
                method_profile_candidates=["method.structure_preview.trajectory_analysis.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.atom_selection",
                    "parameter.preview.time_window",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:mdanalysis"],
                required_authorizations=[],
                expected_artifacts=["trajectory_analysis_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "ml_screening":
        return [
            _route_spec(
                workflow_type="literature_only_review",
                modeling_assumptions=[
                    "published datasets and validation reports constrain ML screening scope",
                    "literature review cannot rank candidates as an accepted claim",
                ],
                method_profile_candidates=["method.literature.review.ml_screening.v1"],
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
                expected_artifacts=["source_summary_table", "dataset_gap_report"],
                expected_evidence_level="background_or_method_reference",
            ),
            _route_spec(
                workflow_type="ml_screening",
                modeling_assumptions=[
                    "ML surrogate can prioritize candidates only",
                    "predictions require downstream VASP/Gaussian/MD validation",
                ],
                method_profile_candidates=["method.ml.surrogate_screening.validation_queue.v1"],
                parameter_decision_candidates=[
                    "parameter.ml.dataset",
                    "parameter.ml.features",
                    "parameter.ml.split",
                    "parameter.ml.model",
                    "parameter.ml.metric",
                    "parameter.ml.uncertainty",
                    "parameter.ml.active_learning",
                ],
                required_capabilities=[
                    "capability.ml.dataset_binding",
                    "capability.ml.surrogate_training",
                    "capability.research.validation_routing",
                ],
                required_tools=[
                    "tool-audit:scikit-learn",
                    "tool-audit:mlflow",
                    "tool-audit:optuna",
                ],
                required_authorizations=[],
                expected_artifacts=[
                    "ml_candidate_ranking",
                    "downstream_validation_queue",
                ],
                expected_evidence_level="proposal_only",
            ),
        ]
    return [
        _route_spec(
            workflow_type="literature_only_review",
            modeling_assumptions=[
                "unsupported fixture kind requires additional research before route expansion"
            ],
            method_profile_candidates=["method.literature.review.unsupported_kind.v1"],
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
            method_profile_candidates=["method.structure_preview.generic.v1"],
            parameter_decision_candidates=["parameter.preview.system_resolution"],
            required_capabilities=["capability.structure.preview"],
            required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
            required_authorizations=[],
            expected_artifacts=["structure_preview_report"],
            expected_evidence_level="engineering_preview",
        ),
    ]


def route_specs_for_question(question: ResearchQuestionModel) -> list[dict[str, object]]:
    """Return immutable-by-convention route previews for an already classified question.

    The research-decision module remains the single route catalogue.  Callers receive
    deep copies so a planning surface cannot mutate the catalogue used by controlled
    decision workflows.
    """

    if not isinstance(question, ResearchQuestionModel):
        raise TypeError("question must be a ResearchQuestionModel")
    question = ResearchQuestionModel.model_validate(question.model_dump(mode="python"))
    if question.target_system.get("research_task_kind") == "ambiguous":
        return []
    return [copy.deepcopy(route_spec) for route_spec in _route_specs_for_question(question)]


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
        research_question_ref=question.research_question_id,
        research_context_ref=context.context_id,
        source_refs=list(context.source_records),
        operator_ref=context.operator_ref,
        method_refs=list(context.method_refs),
        evidence_refs=list(context.evidence_refs),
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
    review_rationale = ", ".join(review_reasons) if review_reasons else "none"
    return WorkflowScoreRecordModel(
        workflow_ref=candidate.workflow_id,
        workflow_type=candidate.workflow_type,
        score_breakdown=score_breakdown,
        total_score=sum(score_breakdown.values()),
        compute_cost_label=_compute_cost_label(candidate.workflow_type),
        evidence_refs=_candidate_score_evidence_refs(candidate),
        human_review_required=bool(review_reasons),
        review_reasons=review_reasons,
        rationale=(
            f"{candidate.workflow_type} transparent fixture score over scientific fit, "
            "evidence, cost, risk, capability, source support, and user constraints; "
            f"route review reasons: {review_rationale}"
        ),
    )


def _ranked_score_record_refs(score_records: list[WorkflowScoreRecordModel]) -> list[str]:
    return [
        record.workflow_ref
        for record in sorted(
            score_records,
            key=lambda record: (
                -record.total_score,
                record.human_review_required,
                record.workflow_ref,
            ),
        )
    ]


def _candidate_score_evidence_refs(candidate: CandidateWorkflowModel) -> list[str]:
    return list(candidate.evidence_refs)


def _scientific_fit_score(workflow_type: str) -> int:
    if workflow_type in {
        "vasp_surface_adsorption",
        "vasp_neb",
        "gaussian_sp_opt_freq",
        "gaussian_single_point",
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


def _selected_candidate_for_decision(
    workflow_set: CandidateWorkflowSetModel,
    selected_workflow: SelectedWorkflowDecisionModel,
) -> CandidateWorkflowModel:
    for candidate in workflow_set.candidates:
        if candidate.workflow_id == selected_workflow.selected_workflow_ref:
            if candidate.workflow_type != selected_workflow.selected_workflow_type:
                raise ValueError("selected workflow type must match candidate")
            return candidate
    raise ValueError("selected_workflow_decision must reference a candidate workflow")


def _method_family_for_profile_ref(method_profile_ref: str) -> str:
    profile_prefixes = (
        ("method.vasp.", "vasp"),
        ("method.gaussian.", "gaussian"),
        ("method.md.", "md"),
        ("method.ml.", "ml"),
        ("method.structure_preview.", "structure_preview"),
        ("method.literature.", "literature"),
    )
    for prefix, family in profile_prefixes:
        if method_profile_ref.startswith(prefix):
            return family
    raise ValueError("selected method profile has an unsupported family")


def _parameter_domain_for_profile_ref(method_profile_ref: str) -> str:
    method_family = _method_family_for_profile_ref(method_profile_ref)
    return {
        "structure_preview": "structure",
        "literature": "lit",
    }.get(method_family, method_family)


def _source_refs_from_records(records: list[dict[str, object]]) -> list[str]:
    source_refs = []
    for record in records:
        source_ref = record.get("source_ref")
        if isinstance(source_ref, str) and source_ref.strip():
            source_refs.append(source_ref)
    return source_refs


def _has_parameter_authority(source_record: Mapping[str, object]) -> bool:
    return any(
        isinstance(source_record.get(key), str) and str(source_record[key]).strip()
        for key in (
            "source_ref",
            "rule_ref",
            "default_profile_ref",
            "human_decision_ref",
        )
    )


def _validate_question_context_provenance(
    *,
    question: ResearchQuestionModel,
    context: ResearchContextPackageModel,
) -> None:
    if context.research_question_ref != question.research_question_id:
        raise ValueError("research_context_package must match research_question")
    if context.operator_ref != question.operator_ref:
        raise ValueError("research context operator_ref must match research question")
    if not set(question.source_refs).issubset(context.source_records):
        raise ValueError("research context source_records must include research question refs")
    if not set(question.method_refs).issubset(context.method_refs):
        raise ValueError("research context method_refs must include research question refs")
    if not set(question.evidence_refs).issubset(context.evidence_refs):
        raise ValueError("research context evidence_refs must include research question refs")


def _validate_candidate_scoring_provenance(
    *,
    question: ResearchQuestionModel,
    context: ResearchContextPackageModel,
    workflow_set: CandidateWorkflowSetModel,
) -> None:
    _validate_question_context_provenance(question=question, context=context)
    if workflow_set.research_question_ref != question.research_question_id:
        raise ValueError("candidate_workflow_set must match research_question")
    if workflow_set.research_context_ref != context.context_id:
        raise ValueError("candidate_workflow_set must match research_context_package")
    for candidate in workflow_set.candidates:
        if candidate.research_question_ref != question.research_question_id:
            raise ValueError("candidate research_question_ref must match research question")
        if candidate.research_context_ref != context.context_id:
            raise ValueError("candidate research_context_ref must match research context")
        if candidate.source_refs != context.source_records:
            raise ValueError("candidate source_refs must match research context")
        if candidate.operator_ref != context.operator_ref:
            raise ValueError("candidate operator_ref must match research context")
        if candidate.method_refs != context.method_refs:
            raise ValueError("candidate method_refs must match research context")
        if candidate.evidence_refs != context.evidence_refs:
            raise ValueError("candidate evidence_refs must match research context")


def _validate_research_decision_chain(
    *,
    question: ResearchQuestionModel,
    context: ResearchContextPackageModel,
    workflow_set: CandidateWorkflowSetModel,
    score_matrix: WorkflowScoreMatrixModel,
    selected_workflow: SelectedWorkflowDecisionModel,
    method_parameter_decision: MethodModelingParameterDecisionModel,
) -> None:
    _validate_candidate_scoring_provenance(
        question=question,
        context=context,
        workflow_set=workflow_set,
    )
    if score_matrix.candidate_workflow_set_ref != workflow_set.candidate_workflow_set_id:
        raise ValueError("workflow_score_matrix must match candidate_workflow_set")
    if selected_workflow.selected_workflow_ref not in {
        candidate.workflow_id for candidate in workflow_set.candidates
    }:
        raise ValueError("selected_workflow_decision must reference candidate_workflow_set")
    if method_parameter_decision.selected_workflow_ref != selected_workflow.selected_workflow_ref:
        raise ValueError("method_modeling_parameter_decision must match selected_workflow_decision")
    if method_parameter_decision.blocks_real_execution:
        raise ValueError("parameter blockers prevent ResearchDecisionPackage compilation")


def _research_decision_package_from_request(
    request: Mapping[str, Any],
) -> ResearchDecisionPackageModel:
    package = request.get("research_decision_package")
    if not isinstance(package, ResearchDecisionPackageModel):
        raise ValueError("research_decision_package must be a ResearchDecisionPackageModel")
    return ResearchDecisionPackageModel.model_validate(package.model_dump(mode="python"))


def _source_route_packages_from_request(
    request: Mapping[str, Any],
) -> list[SourceRoutePackage]:
    source_route_packages = request.get("source_route_packages")
    if not isinstance(source_route_packages, list) or not source_route_packages:
        raise ValueError("source_route_packages must be a non-empty list")
    for source_route_package in source_route_packages:
        if not isinstance(source_route_package, SourceRoutePackage):
            raise ValueError("source_route_packages must contain SourceRoutePackage values")
    return list(source_route_packages)


def _validate_evidence_binding_chain(
    *,
    package: ResearchDecisionPackageModel,
    context: ResearchContextPackageModel,
    method_parameter_decision: MethodModelingParameterDecisionModel,
) -> None:
    if package.context_package_ref != context.context_id:
        raise ValueError("research_context_package must match ResearchDecisionPackage")
    if package.method_decision_ref != method_parameter_decision.method_decision.method_decision_id:
        raise ValueError("method_decision_ref must match ResearchDecisionPackage")
    if (
        package.modeling_decision_ref
        != method_parameter_decision.modeling_decision.modeling_decision_id
    ):
        raise ValueError("modeling_decision_ref must match ResearchDecisionPackage")
    if package.parameter_decision_set_refs != [
        method_parameter_decision.parameter_decision_set.parameter_decision_set_id
    ]:
        raise ValueError("parameter_decision_set_refs must match ResearchDecisionPackage")


def _captured_source_refs_from_routes(
    source_route_packages: list[SourceRoutePackage],
) -> list[str]:
    captured_source_refs: list[str] = []
    for source_route_package in source_route_packages:
        for source_candidate in source_route_package.source_candidates:
            source_ref = source_candidate.get("source_ref")
            if isinstance(source_ref, str) and source_ref.strip():
                captured_source_refs.append(source_ref)
    return _unique_strs(captured_source_refs)


def _decision_source_refs_for_binding(
    *,
    context: ResearchContextPackageModel,
    method_parameter_decision: MethodModelingParameterDecisionModel,
) -> list[str]:
    parameter_source_refs = [
        source_ref
        for source_record in method_parameter_decision.parameter_decision_set.parameter_sources.values()
        if isinstance(source_ref := source_record.get("source_ref"), str) and source_ref.strip()
    ]
    return _unique_strs(
        [
            *context.source_records,
            *method_parameter_decision.method_decision.method_source_refs,
            *parameter_source_refs,
        ]
    )


def _required_request_str(request: Mapping[str, Any], field_name: str) -> str:
    return _coerce_required_str(request.get(field_name), field_name)


def _required_request_str_list(
    request: Mapping[str, Any],
    field_name: str,
) -> list[str]:
    return _coerce_required_str_list(request.get(field_name), field_name)


def _coerce_required_str(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value


def _coerce_required_str_list(value: object, field_name: str) -> list[str]:
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError(f"{field_name} must be a list of non-empty strings")
    if not value:
        raise ValueError(f"{field_name} must be a non-empty list")
    return list(value)


def _unique_strs(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _domain_node_spec_from_package(package: ResearchDecisionPackageModel) -> dict[str, object]:
    node_id = f"domain-node.{package.selected_workflow_ref}"
    return {
        "node_id": node_id,
        "node_type": "domain_task_plan",
        "research_decision_package_ref": package.research_decision_package_id,
        "selected_workflow_ref": package.selected_workflow_ref,
        "selected_workflow_type": package.selected_workflow_type,
        "method_decision_ref": package.method_decision_ref,
        "modeling_decision_ref": package.modeling_decision_ref,
        "parameter_decision_set_refs": package.parameter_decision_set_refs,
        "approval_refs": package.approval_request_refs,
        "preflight_gate_refs": [
            f"schema_gate.{package.research_decision_package_id}",
            f"compute_authorization_gate.{package.research_decision_package_id}",
            f"resource_budget_gate.{package.research_decision_package_id}",
            f"artifact_destination_gate.{package.research_decision_package_id}",
        ],
        "expected_artifacts": [
            "input_bundle_manifest",
            "raw_output_artifact_refs",
            "parsed_result_refs",
        ],
        "expected_evidence_level": package.qualification_ceiling,
        "artifact_expectation_refs": [
            f"artifact.expectation.{package.research_decision_package_id}"
        ],
        "evidence_expectation_refs": [
            f"evidence.expectation.{package.research_decision_package_id}"
        ],
        "qualification_ceiling": package.qualification_ceiling,
        "final_domain_input_ready": False,
        "execution_approved": False,
    }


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


def _optional_mapping(payload: Mapping[str, Any], key: str) -> dict[str, object]:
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


def _evidence_bound_package_sha256(package: ResearchDecisionPackageModel) -> str:
    return _canonical_sha256(
        package.model_dump(
            mode="json",
            exclude={"evidence_binding_sha256"},
        )
    )


def _canonical_sha256(payload: Mapping[str, object]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return sha256(canonical).hexdigest()


def _require_sha256(value: object, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError(f"{field_name} must be a lowercase SHA-256 digest")


def _require_versioned_ref(value: str, field_name: str) -> None:
    _require_non_empty(value, field_name)
    version_parts = value.rsplit(".v", maxsplit=1)
    if len(version_parts) != 2 or not version_parts[0] or not version_parts[1].isdigit():
        raise ValueError(f"{field_name} must end with a numeric .vN version")


def _require_non_empty(value: object, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_non_empty_list(value: Sequence[object], field_name: str) -> None:
    if not value:
        raise ValueError(f"{field_name} must be non-empty")


def _require_unique_refs(value: list[str], field_name: str) -> None:
    _coerce_required_str_list(value, field_name)
    if len(value) != len(set(value)):
        raise ValueError(f"{field_name} must not contain duplicate refs")
