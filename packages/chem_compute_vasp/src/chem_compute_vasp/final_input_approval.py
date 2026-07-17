from __future__ import annotations

from chem_compute_core.contracts import DomainRef, EngineFamily, GateResult, GateStatus, Severity
from chem_compute_core.final_input_approval import (
    FinalInputApprovalDecision,
    final_input_candidate_sha256,
    validate_final_input_approval_for_candidate,
)
from pydantic import ValidationError

from chem_compute_vasp.input_compile import VaspInputRenderingReceipt


def validate_vasp_final_input_approval(
    rendered_input: VaspInputRenderingReceipt,
    decision: FinalInputApprovalDecision | None,
) -> GateResult:
    try:
        checked_input = VaspInputRenderingReceipt.model_validate(
            rendered_input.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError):
        return _binding_gate(["invalid_vasp_rendered_input_candidate"])

    gate = validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.VASP,
        input_candidate_ref=DomainRef(
            ref_id=checked_input.render_id,
            ref_type="vasp_rendered_input",
        ),
        input_candidate_sha256=final_input_candidate_sha256(checked_input),
    )
    if gate.status != GateStatus.PASS or decision is None:
        return gate

    checked_decision = FinalInputApprovalDecision.model_validate(
        decision.model_dump(mode="python")
    )
    request = checked_decision.request
    blockers: list[str] = []
    _compare_ref_id(
        checked_input.canonical_object_ref,
        request.canonical_object_ref,
        "vasp_canonical_object_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_input.coordinate_set_ref,
        request.coordinate_set_ref,
        "vasp_coordinate_set_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_input.research_decision_package_ref,
        request.research_decision_package_ref,
        "vasp_research_decision_package_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_input.method_decision_ref,
        request.method_decision_ref,
        "vasp_method_decision_mismatch",
        blockers,
    )
    _compare_ref_id(
        checked_input.modeling_decision_ref,
        request.modeling_decision_ref,
        "vasp_modeling_decision_mismatch",
        blockers,
    )
    if checked_input.parameter_decision_set_refs != [
        ref.ref_id for ref in request.parameter_decision_set_refs
    ]:
        blockers.append("vasp_parameter_decision_set_mismatch")
    _compare_ref_id(
        checked_input.method_profile_ref,
        request.method_profile_ref,
        "vasp_method_profile_mismatch",
        blockers,
    )
    if checked_input.method_profile_engine_family != request.method_profile_engine_family:
        blockers.append("vasp_method_profile_engine_mismatch")
    if checked_input.method_profile_sha256 != request.method_profile_sha256:
        blockers.append("vasp_method_profile_digest_mismatch")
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
            "Shared final input approval does not match the VASP rendered input."
            if unique_blockers
            else "Shared final input approval matches the VASP rendered input."
        ),
        evidence_refs=list(base_gate.evidence_refs) if base_gate else [],
        blockers=unique_blockers,
        recommendations=[
            f"Resolve blocker: {blocker}" for blocker in unique_blockers
        ],
    )


__all__ = ["validate_vasp_final_input_approval"]
