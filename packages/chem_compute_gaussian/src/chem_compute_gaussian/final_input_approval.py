from __future__ import annotations

from chem_compute_core.contracts import DomainRef, EngineFamily, GateResult, GateStatus, Severity
from chem_compute_core.final_input_approval import (
    FinalInputApprovalDecision,
    final_input_candidate_sha256,
    validate_final_input_approval_for_candidate,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from pydantic import ValidationError

from chem_compute_gaussian.input_preview import (
    GaussianGjfRenderingReceipt,
    GaussianInputPreviewPackage,
    _compiled_preview_bytes,
)


def validate_gaussian_final_input_approval(
    input_preview: GaussianInputPreviewPackage,
    decision: FinalInputApprovalDecision | None,
) -> GateResult:
    try:
        checked_preview = GaussianInputPreviewPackage.model_validate(
            input_preview.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError):
        return _binding_gate(["invalid_gaussian_input_candidate"])

    manifest = checked_preview.decision_bound_input_manifest
    if manifest is None:
        gate = validate_final_input_approval_for_candidate(
            decision=decision,
            engine_family=EngineFamily.GAUSSIAN,
            input_candidate_ref=DomainRef(
                ref_id=checked_preview.input_preview_id,
                ref_type="gaussian_input_preview",
            ),
            input_candidate_sha256=final_input_candidate_sha256(checked_preview),
        )
        return _binding_gate(["gaussian_compiled_input_manifest_required"], base_gate=gate)
    gate = validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.GAUSSIAN,
        input_candidate_ref=DomainRef(
            ref_id=checked_preview.input_preview_id,
            ref_type="gaussian_input_preview",
        ),
        input_candidate_sha256=manifest.candidate_sha256,
    )
    if gate.status != GateStatus.PASS or decision is None:
        return gate
    try:
        expected_manifest = issue_decision_bound_input_manifest(
            engine_family=EngineFamily.GAUSSIAN,
            candidate_ref=checked_preview.input_preview_id,
            decision_context=manifest.decision_context,
            files=(
                compiled_input_file_binding(
                    relative_path="gaussian-input-preview.json",
                    role="gaussian_compiled_input_preview",
                    content=_compiled_preview_bytes(checked_preview),
                ),
            ),
        )
    except (TypeError, ValueError):
        return _binding_gate(
            ["gaussian_compiled_input_manifest_unrecomputable"],
            base_gate=gate,
        )
    if manifest != expected_manifest:
        return _binding_gate(
            ["gaussian_compiled_input_manifest_content_mismatch"],
            base_gate=gate,
        )
    checked_decision = FinalInputApprovalDecision.model_validate(decision.model_dump(mode="python"))
    request = checked_decision.request
    blockers: list[str] = []
    _compare_ref_id(
        checked_preview.canonical_object_ref,
        request.canonical_object_ref,
        "gaussian_canonical_object_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.coordinate_set_ref,
        request.coordinate_set_ref,
        "gaussian_coordinate_set_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.research_decision_package_ref,
        request.research_decision_package_ref,
        "gaussian_research_decision_package_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.modeling_decision_ref,
        request.modeling_decision_ref,
        "gaussian_modeling_decision_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.method_decision_ref,
        request.method_decision_ref,
        "gaussian_method_decision_mismatch",
        blockers,
    )
    if checked_preview.parameter_decision_set_refs != [
        ref.ref_id for ref in request.parameter_decision_set_refs
    ]:
        blockers.append("gaussian_parameter_decision_set_mismatch")
    _compare_ref_id(
        checked_preview.method_profile_ref,
        request.method_profile_ref,
        "gaussian_method_profile_mismatch",
        blockers,
    )
    if checked_preview.method_profile_engine_family != request.method_profile_engine_family:
        blockers.append("gaussian_method_profile_engine_mismatch")
    if checked_preview.method_profile_sha256 != request.method_profile_sha256:
        blockers.append("gaussian_method_profile_digest_mismatch")
    return _binding_gate(blockers, base_gate=gate)


def validate_gaussian_rendered_final_input_approval(
    input_preview: GaussianInputPreviewPackage,
    rendered_input: GaussianGjfRenderingReceipt,
    decision: FinalInputApprovalDecision | None,
) -> GateResult:
    """Validate approval against the exact rendered `input.gjf` bytes."""

    try:
        checked_preview = GaussianInputPreviewPackage.model_validate(
            input_preview.model_dump(mode="python")
        )
        checked_rendered = GaussianGjfRenderingReceipt.model_validate(
            rendered_input.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError):
        return _binding_gate(["invalid_gaussian_rendered_input"])
    manifest = checked_rendered.decision_bound_input_manifest
    if manifest is None:
        return _binding_gate(["gaussian_rendered_input_manifest_required"])
    if checked_rendered.input_preview_ref != checked_preview.input_preview_id:
        return _binding_gate(["gaussian_rendered_input_candidate_mismatch"])
    gate = validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.GAUSSIAN,
        input_candidate_ref=DomainRef(
            ref_id=checked_preview.input_preview_id,
            ref_type="gaussian_input_preview",
        ),
        input_candidate_sha256=manifest.candidate_sha256,
    )
    if gate.status != GateStatus.PASS or decision is None:
        return gate
    if decision.request.compiled_input_manifest != manifest:
        return _binding_gate(["gaussian_final_input_manifest_mismatch"], base_gate=gate)
    if tuple(item.relative_path for item in manifest.files) != ("input.gjf",):
        return _binding_gate(["gaussian_final_input_manifest_incomplete"], base_gate=gate)
    request = decision.request
    blockers: list[str] = []
    _compare_ref_id(
        checked_preview.canonical_object_ref,
        request.canonical_object_ref,
        "gaussian_canonical_object_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.coordinate_set_ref,
        request.coordinate_set_ref,
        "gaussian_coordinate_set_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.research_decision_package_ref,
        request.research_decision_package_ref,
        "gaussian_research_decision_package_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.modeling_decision_ref,
        request.modeling_decision_ref,
        "gaussian_modeling_decision_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_preview.method_decision_ref,
        request.method_decision_ref,
        "gaussian_method_decision_mismatch",
        blockers,
    )
    if checked_preview.parameter_decision_set_refs != [
        ref.ref_id for ref in request.parameter_decision_set_refs
    ]:
        blockers.append("gaussian_parameter_decision_set_mismatch")
    _compare_ref_id(
        checked_preview.method_profile_ref,
        request.method_profile_ref,
        "gaussian_method_profile_mismatch",
        blockers,
    )
    if checked_preview.method_profile_engine_family != request.method_profile_engine_family:
        blockers.append("gaussian_method_profile_engine_mismatch")
    if checked_preview.method_profile_sha256 != request.method_profile_sha256:
        blockers.append("gaussian_method_profile_digest_mismatch")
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
            "Shared final input approval does not match the Gaussian input preview."
            if unique_blockers
            else "Shared final input approval matches the Gaussian input preview."
        ),
        evidence_refs=list(base_gate.evidence_refs) if base_gate else [],
        blockers=unique_blockers,
        recommendations=[f"Resolve blocker: {blocker}" for blocker in unique_blockers],
    )


__all__ = [
    "validate_gaussian_final_input_approval",
    "validate_gaussian_rendered_final_input_approval",
]
