from __future__ import annotations

from chem_compute_core.contracts import DomainRef, EngineFamily, GateResult, GateStatus, Severity
from chem_compute_core.final_input_approval import (
    FinalInputApprovalDecision,
    final_input_candidate_sha256,
    validate_final_input_approval_for_candidate,
)
from pydantic import ValidationError

from chem_compute_md.protocol_compile import (
    MdProtocolPreviewPackage,
    decision_bound_manifest_for_protocol,
)
from chem_compute_md.system_prepare import MdSystemPreparationPreview


def validate_md_final_input_approval(
    system_preview: MdSystemPreparationPreview,
    protocol_preview: MdProtocolPreviewPackage,
    decision: FinalInputApprovalDecision | None,
) -> GateResult:
    try:
        checked_system = MdSystemPreparationPreview.model_validate(
            system_preview.model_dump(mode="python")
        )
        checked_protocol = MdProtocolPreviewPackage.model_validate(
            protocol_preview.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError):
        return _binding_gate(["invalid_md_input_candidate"])

    manifest = checked_protocol.decision_bound_input_manifest
    candidate_sha256 = (
        manifest.candidate_sha256
        if manifest is not None
        else final_input_candidate_sha256(
            checked_system,
            checked_protocol,
        )
    )
    gate = validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.MD,
        input_candidate_ref=DomainRef(
            ref_id=checked_protocol.protocol_preview_id,
            ref_type="md_protocol_preview",
        ),
        input_candidate_sha256=candidate_sha256,
    )
    if manifest is None:
        return _binding_gate(["md_compiled_input_manifest_required"], base_gate=gate)
    try:
        expected_manifest = decision_bound_manifest_for_protocol(
            checked_system,
            checked_protocol,
        )
    except (TypeError, ValueError):
        return _binding_gate(["md_compiled_input_manifest_unrecomputable"], base_gate=gate)
    if manifest != expected_manifest:
        return _binding_gate(["md_compiled_input_manifest_content_mismatch"], base_gate=gate)
    if gate.status != GateStatus.PASS or decision is None:
        return gate

    checked_decision = FinalInputApprovalDecision.model_validate(
        decision.model_dump(mode="python")
    )
    request = checked_decision.request
    blockers: list[str] = []
    if request.compiled_input_manifest is None:
        blockers.append("md_compiled_input_manifest_required")
    elif request.compiled_input_manifest != manifest:
        blockers.append("md_compiled_input_manifest_mismatch")
    if checked_protocol.system_preview_ref != checked_system.preview_id:
        blockers.append("md_system_protocol_preview_mismatch")
    _compare_ref_id(
        checked_system.canonical_object_ref,
        request.canonical_object_ref,
        "md_canonical_object_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_system.coordinate_set_ref,
        request.coordinate_set_ref,
        "md_coordinate_set_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_system.research_decision_package_ref,
        request.research_decision_package_ref,
        "md_system_research_decision_package_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_protocol.research_decision_package_ref,
        request.research_decision_package_ref,
        "md_protocol_research_decision_package_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_system.method_profile_ref,
        request.method_profile_ref,
        "md_method_profile_mismatch",
        blockers,
    )
    if checked_system.method_profile_engine_family != request.method_profile_engine_family:
        blockers.append("md_method_profile_engine_mismatch")
    if checked_system.method_profile_sha256 != request.method_profile_sha256:
        blockers.append("md_method_profile_digest_mismatch")
    return _binding_gate(blockers, base_gate=gate)


def _compare_ref_id(
    actual: str,
    expected: DomainRef | None,
    blocker: str,
    blockers: list[str],
) -> None:
    if expected is None or actual != expected.ref_id:
        blockers.append(blocker)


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
            "Shared final input approval does not match the MD input previews."
            if unique_blockers
            else "Shared final input approval matches the MD input previews."
        ),
        evidence_refs=list(base_gate.evidence_refs) if base_gate else [],
        blockers=unique_blockers,
        recommendations=[
            f"Resolve blocker: {blocker}" for blocker in unique_blockers
        ],
    )


__all__ = ["validate_md_final_input_approval"]
