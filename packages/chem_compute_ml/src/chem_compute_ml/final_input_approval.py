from __future__ import annotations

from chem_compute_core.contracts import DomainRef, EngineFamily, GateResult, GateStatus, Severity
from chem_compute_core.final_input_approval import (
    FinalInputApprovalDecision,
    final_input_candidate_sha256,
    validate_final_input_approval_for_candidate,
)
from pydantic import ValidationError

from chem_compute_ml.input_objects import (
    MlInputObjectPreview,
    decision_bound_manifest_for_preview,
)


def validate_ml_final_input_approval(
    input_preview: MlInputObjectPreview,
    decision: FinalInputApprovalDecision | None,
) -> GateResult:
    try:
        checked_preview = MlInputObjectPreview.model_validate(
            input_preview.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError):
        return _binding_gate(["invalid_ml_input_candidate"])

    manifest = checked_preview.decision_bound_input_manifest
    candidate_sha256 = (
        manifest.candidate_sha256
        if manifest is not None
        else final_input_candidate_sha256(checked_preview)
    )
    gate = validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.ML,
        input_candidate_ref=DomainRef(
            ref_id=checked_preview.preview_id,
            ref_type="ml_input_object_preview",
        ),
        input_candidate_sha256=candidate_sha256,
    )
    if manifest is None:
        return _binding_gate(["ml_compiled_input_manifest_required"], base_gate=gate)
    try:
        expected_manifest = decision_bound_manifest_for_preview(checked_preview)
    except (TypeError, ValueError):
        return _binding_gate(["ml_compiled_input_manifest_unrecomputable"], base_gate=gate)
    if manifest != expected_manifest:
        return _binding_gate(["ml_compiled_input_manifest_content_mismatch"], base_gate=gate)
    if gate.status != GateStatus.PASS or decision is None:
        return gate

    checked_decision = FinalInputApprovalDecision.model_validate(
        decision.model_dump(mode="python")
    )
    request = checked_decision.request
    blockers: list[str] = []
    if request.compiled_input_manifest is None:
        blockers.append("ml_compiled_input_manifest_required")
    elif request.compiled_input_manifest != manifest:
        blockers.append("ml_compiled_input_manifest_mismatch")
    if request.canonical_object_ref != checked_preview.canonical_object_ref:
        blockers.append("ml_canonical_object_mismatch")
    if request.coordinate_set_ref != checked_preview.coordinate_set_ref:
        blockers.append("ml_coordinate_set_mismatch")
    if (
        request.research_decision_package_ref is None
        or checked_preview.research_decision_package_ref
        != request.research_decision_package_ref.ref_id
    ):
        blockers.append("ml_research_decision_package_mismatch")
    if (
        request.method_decision_ref is None
        or checked_preview.method_decision_ref != request.method_decision_ref.ref_id
    ):
        blockers.append("ml_method_decision_mismatch")
    if (
        request.method_profile_ref is None
        or checked_preview.method_profile_ref != request.method_profile_ref.ref_id
    ):
        blockers.append("ml_method_profile_mismatch")
    if checked_preview.method_profile_engine_family != request.method_profile_engine_family:
        blockers.append("ml_method_profile_engine_mismatch")
    if checked_preview.method_profile_sha256 != request.method_profile_sha256:
        blockers.append("ml_method_profile_digest_mismatch")
    return _binding_gate(blockers, base_gate=gate)


def _binding_gate(
    blockers: list[str],
    *,
    base_gate: GateResult | None = None,
) -> GateResult:
    unique_blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="core.final_input_approval.consume.v1",
        status=GateStatus.FAIL if unique_blockers else GateStatus.PASS,
        severity=Severity.HIGH if unique_blockers else Severity.INFO,
        message=(
            "Shared final input approval does not match the ML input preview."
            if unique_blockers
            else "Shared final input approval matches the ML input preview."
        ),
        evidence_refs=list(base_gate.evidence_refs) if base_gate else [],
        blockers=unique_blockers,
        recommendations=[
            f"Resolve blocker: {blocker}" for blocker in unique_blockers
        ],
    )


__all__ = ["validate_ml_final_input_approval"]
