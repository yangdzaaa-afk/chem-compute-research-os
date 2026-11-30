from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from chem_compute_campaign.research_decision_constraints import (
    _FORBIDDEN_RESEARCH_QUESTION_OUTPUTS as _FORBIDDEN_RESEARCH_QUESTION_OUTPUTS,
)
from chem_compute_campaign.research_decision_constraints import (
    _SCORE_DIMENSIONS as _SCORE_DIMENSIONS,
)
from chem_compute_campaign.research_decision_models import (
    RESEARCH_INPUT_PROVENANCE_CONTRACT_VERSION as RESEARCH_INPUT_PROVENANCE_CONTRACT_VERSION,
)
from chem_compute_campaign.research_decision_models import (
    SCIENTIFIC_DECISION_CONTRACT_VERSION as SCIENTIFIC_DECISION_CONTRACT_VERSION,
)
from chem_compute_campaign.research_decision_models import (
    CampaignSpecModel as CampaignSpecModel,
)
from chem_compute_campaign.research_decision_models import (
    CandidateWorkflowModel as CandidateWorkflowModel,
)
from chem_compute_campaign.research_decision_models import (
    CandidateWorkflowSetModel as CandidateWorkflowSetModel,
)
from chem_compute_campaign.research_decision_models import (
    MethodDecisionModel as MethodDecisionModel,
)
from chem_compute_campaign.research_decision_models import (
    MethodModelingParameterDecisionModel as MethodModelingParameterDecisionModel,
)
from chem_compute_campaign.research_decision_models import (
    ModelingDecisionModel as ModelingDecisionModel,
)
from chem_compute_campaign.research_decision_models import (
    ParameterDecisionSetModel as ParameterDecisionSetModel,
)
from chem_compute_campaign.research_decision_models import (
    RejectedWorkflowRecordModel as RejectedWorkflowRecordModel,
)
from chem_compute_campaign.research_decision_models import (
    ResearchContextPackageModel as ResearchContextPackageModel,
)
from chem_compute_campaign.research_decision_models import (
    ResearchDecisionContractAuditFinding as ResearchDecisionContractAuditFinding,
)
from chem_compute_campaign.research_decision_models import (
    ResearchDecisionContractAuditStatus as ResearchDecisionContractAuditStatus,
)
from chem_compute_campaign.research_decision_models import (
    ResearchDecisionPackageModel as ResearchDecisionPackageModel,
)
from chem_compute_campaign.research_decision_models import (
    ResearchQuestionModel as ResearchQuestionModel,
)
from chem_compute_campaign.research_decision_models import (
    SelectedWorkflowDecisionModel as SelectedWorkflowDecisionModel,
)
from chem_compute_campaign.research_decision_models import (
    SourceNeedSet as SourceNeedSet,
)
from chem_compute_campaign.research_decision_models import (
    WorkflowScoreMatrixModel as WorkflowScoreMatrixModel,
)
from chem_compute_campaign.research_decision_models import (
    WorkflowScoreRecordModel as WorkflowScoreRecordModel,
)
from chem_compute_campaign.research_decision_values import (
    _canonical_sha256 as _canonical_sha256,
)
from chem_compute_campaign.research_decision_values import (
    _coerce_required_str as _coerce_required_str,
)
from chem_compute_campaign.research_decision_values import (
    _coerce_required_str_list as _coerce_required_str_list,
)
from chem_compute_campaign.research_decision_values import (
    _evidence_bound_package_sha256 as _evidence_bound_package_sha256,
)
from chem_compute_campaign.research_decision_values import (
    _evidence_records as _evidence_records,
)
from chem_compute_campaign.research_decision_values import (
    _has_parameter_authority as _has_parameter_authority,
)
from chem_compute_campaign.research_decision_values import (
    _mapping_str as _mapping_str,
)
from chem_compute_campaign.research_decision_values import (
    _optional_dict_list as _optional_dict_list,
)
from chem_compute_campaign.research_decision_values import (
    _optional_mapping as _optional_mapping,
)
from chem_compute_campaign.research_decision_values import (
    _optional_mapping_str as _optional_mapping_str,
)
from chem_compute_campaign.research_decision_values import (
    _optional_str_list as _optional_str_list,
)
from chem_compute_campaign.research_decision_values import (
    _require_non_empty as _require_non_empty,
)
from chem_compute_campaign.research_decision_values import (
    _require_non_empty_list as _require_non_empty_list,
)
from chem_compute_campaign.research_decision_values import (
    _require_sha256 as _require_sha256,
)
from chem_compute_campaign.research_decision_values import (
    _require_unique_refs as _require_unique_refs,
)
from chem_compute_campaign.research_decision_values import (
    _require_versioned_ref as _require_versioned_ref,
)
from chem_compute_campaign.research_decision_values import (
    _required_request_str as _required_request_str,
)
from chem_compute_campaign.research_decision_values import (
    _required_request_str_list as _required_request_str_list,
)
from chem_compute_campaign.research_decision_values import (
    _spec_str as _spec_str,
)
from chem_compute_campaign.research_decision_values import (
    _spec_str_list as _spec_str_list,
)
from chem_compute_campaign.research_decision_values import (
    _tool_availability_records as _tool_availability_records,
)
from chem_compute_campaign.research_decision_values import (
    _unique_strs as _unique_strs,
)
from chem_compute_campaign.research_goal_classification import (
    _ambiguity_flags as _ambiguity_flags,
)
from chem_compute_campaign.research_goal_classification import (
    _classify_goal as _classify_goal,
)
from chem_compute_campaign.research_goal_classification import (
    _goal_has_term as _goal_has_term,
)
from chem_compute_campaign.research_goal_classification import (
    _GoalClassification as _GoalClassification,
)
from chem_compute_campaign.research_goal_classification import (
    _md_energy_analysis_requested as _md_energy_analysis_requested,
)
from chem_compute_campaign.research_goal_classification import (
    _new_md_run_requested as _new_md_run_requested,
)
from chem_compute_campaign.research_goal_classification import (
    _new_quantum_run_requested as _new_quantum_run_requested,
)
from chem_compute_campaign.research_goal_classification import (
    _quantum_output_request as _quantum_output_request,
)
from chem_compute_campaign.research_workflow_routes import (
    _candidate_from_route_spec as _candidate_from_route_spec,
)
from chem_compute_campaign.research_workflow_routes import (
    _route_spec as _route_spec,
)
from chem_compute_campaign.research_workflow_routes import (
    _route_specs_for_question as _route_specs_for_question,
)
from chem_compute_campaign.research_workflow_routes import (
    route_specs_for_question as route_specs_for_question,
)
from chem_compute_campaign.research_workflow_scoring import (
    _available_capability_score as _available_capability_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _candidate_score_evidence_refs as _candidate_score_evidence_refs,
)
from chem_compute_campaign.research_workflow_scoring import (
    _compute_cost_label as _compute_cost_label,
)
from chem_compute_campaign.research_workflow_scoring import (
    _compute_cost_score as _compute_cost_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _evidence_strength_score as _evidence_strength_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _execution_risk_score as _execution_risk_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _method_family_for_profile_ref as _method_family_for_profile_ref,
)
from chem_compute_campaign.research_workflow_scoring import (
    _parameter_domain_for_profile_ref as _parameter_domain_for_profile_ref,
)
from chem_compute_campaign.research_workflow_scoring import (
    _ranked_score_record_refs as _ranked_score_record_refs,
)
from chem_compute_campaign.research_workflow_scoring import (
    _recovery_ease_score as _recovery_ease_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _review_reasons as _review_reasons,
)
from chem_compute_campaign.research_workflow_scoring import (
    _scientific_fit_score as _scientific_fit_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _score_candidate_workflow as _score_candidate_workflow,
)
from chem_compute_campaign.research_workflow_scoring import (
    _selected_candidate_for_decision as _selected_candidate_for_decision,
)
from chem_compute_campaign.research_workflow_scoring import (
    _setup_risk_score as _setup_risk_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _source_refs_from_records as _source_refs_from_records,
)
from chem_compute_campaign.research_workflow_scoring import (
    _source_support_score as _source_support_score,
)
from chem_compute_campaign.research_workflow_scoring import (
    _user_constraint_fit_score as _user_constraint_fit_score,
)
from chem_compute_campaign.task_graph import (
    ResearchDecisionTaskGraphModel,
    compile_research_decision_task_graph,
)
from chem_compute_knowledge import (
    ResearchDecisionEvidenceBindingCreate,
    build_research_decision_evidence_binding,
)
from chem_compute_lit import SourceQualityGate, SourceRoutePackage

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
