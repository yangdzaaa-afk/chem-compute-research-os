"""Pure scoring and ranking of already generated workflow candidates."""

from __future__ import annotations

from collections.abc import Mapping

from chem_compute_campaign.research_decision_models import (
    CandidateWorkflowModel,
    CandidateWorkflowSetModel,
    SelectedWorkflowDecisionModel,
    WorkflowScoreRecordModel,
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
