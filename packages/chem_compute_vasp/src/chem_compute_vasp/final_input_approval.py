from __future__ import annotations

from chem_compute_core.contracts import DomainRef, EngineFamily, GateResult, GateStatus, Severity
from chem_compute_core.final_input_approval import (
    FinalInputApprovalDecision,
    FinalInputApprovalV2,
    final_input_candidate_sha256,
    validate_final_input_approval_for_candidate,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from chem_compute_core.submission_gate import SubmissionInputManifest
from pydantic import ValidationError

from chem_compute_vasp.input_compile import VaspInputRenderingReceipt

_REQUIRED_VASP_APPROVED_INPUTS = frozenset({"INCAR", "KPOINTS", "POSCAR", "POTCAR.manifest.json"})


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

    manifest = checked_input.decision_bound_input_manifest
    if manifest is None:
        gate = validate_final_input_approval_for_candidate(
            decision=decision,
            engine_family=EngineFamily.VASP,
            input_candidate_ref=DomainRef(
                ref_id=checked_input.render_id,
                ref_type="vasp_rendered_input",
            ),
            input_candidate_sha256=final_input_candidate_sha256(checked_input),
        )
        return _binding_gate(["vasp_compiled_input_manifest_required"], base_gate=gate)
    gate = validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.VASP,
        input_candidate_ref=DomainRef(
            ref_id=checked_input.render_id,
            ref_type="vasp_rendered_input",
        ),
        input_candidate_sha256=manifest.candidate_sha256,
    )
    if gate.status != GateStatus.PASS or decision is None:
        return gate
    try:
        potcar_binding = next(
            (item for item in manifest.files if item.relative_path == "POTCAR"),
            None,
        )
        if (
            potcar_binding is None
            or potcar_binding.role != "pseudopotential_input"
            or potcar_binding.content_sha256 != checked_input.potcar_content_sha256
            or potcar_binding.byte_length != checked_input.potcar_byte_length
        ):
            return _binding_gate(["vasp_compiled_potcar_binding_mismatch"], base_gate=gate)
        expected_manifest = issue_decision_bound_input_manifest(
            engine_family=EngineFamily.VASP,
            candidate_ref=checked_input.render_id,
            decision_context=manifest.decision_context,
            files=(
                *(
                    compiled_input_file_binding(
                        relative_path=item.relative_path,
                        role=item.role,
                        content=item.content.encode("utf-8"),
                    )
                    for item in checked_input.rendered_files
                ),
                potcar_binding,
            ),
            potcar_content_sha256=checked_input.potcar_content_sha256,
        )
    except (TypeError, ValueError):
        return _binding_gate(["vasp_compiled_input_manifest_unrecomputable"], base_gate=gate)
    if manifest != expected_manifest:
        return _binding_gate(
            ["vasp_compiled_input_manifest_content_mismatch"],
            base_gate=gate,
        )
    checked_decision = FinalInputApprovalDecision.model_validate(decision.model_dump(mode="python"))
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


def validate_vasp_submission_approval_v2(
    expected_manifest: SubmissionInputManifest,
    decision: FinalInputApprovalV2 | None,
) -> GateResult:
    try:
        manifest = SubmissionInputManifest.model_validate(
            expected_manifest.model_dump(mode="python")
        )
        if decision is None:
            raise AttributeError("final input approval decision missing")
        checked_decision = FinalInputApprovalV2.model_validate(decision.model_dump(mode="python"))
    except (AttributeError, TypeError, ValidationError, ValueError):
        return _binding_gate(
            ["invalid_vasp_final_input_approval_v2"],
            gate_id="core.final_input_approval.consume.v2",
        )

    blockers: list[str] = []
    if not checked_decision.approved:
        blockers.extend(["vasp_final_input_approval_v2_not_approved", *checked_decision.blockers])
    if checked_decision.request.base_approval.request.engine_family != EngineFamily.VASP:
        blockers.append("vasp_final_input_approval_v2_engine_mismatch")
    expected_files = {
        binding.logical_path: binding.sha256 for binding in checked_decision.expected_input_bindings
    }
    manifest_files = {binding.label: binding.sha256 for binding in manifest.files}
    if set(expected_files) != _REQUIRED_VASP_APPROVED_INPUTS:
        blockers.append("vasp_final_input_approval_v2_input_set_mismatch")
    manifest_candidate_files = {
        logical_path: manifest_files.get(logical_path)
        for logical_path in _REQUIRED_VASP_APPROVED_INPUTS
    }
    if manifest_candidate_files != expected_files:
        blockers.append("vasp_final_input_approval_v2_manifest_mismatch")
    if manifest_files.get("submit.sh") != manifest.script_sha256:
        blockers.append("vasp_final_input_approval_v2_script_mismatch")
    extra_paths = set(manifest_files) - _REQUIRED_VASP_APPROVED_INPUTS - {"submit.sh"}
    if extra_paths and (
        manifest.restart_sha256 is None
        or len(extra_paths) != 1
        or manifest_files[next(iter(extra_paths))] != manifest.restart_sha256
    ):
        blockers.append("vasp_final_input_approval_v2_unbound_extra_input")
    expected_poscar = expected_files.get("POSCAR")
    if expected_poscar is None:
        blockers.append("vasp_final_input_approval_v2_poscar_missing")
    elif manifest.structure_sha256 != expected_poscar:
        blockers.append("vasp_final_input_approval_v2_structure_mismatch")
    return _binding_gate(
        blockers,
        gate_id="core.final_input_approval.consume.v2",
    )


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
    gate_id: str = "core.final_input_approval.consume.v1",
) -> GateResult:
    unique_blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.FAIL if unique_blockers else GateStatus.PASS,
        severity=Severity.HIGH if unique_blockers else Severity.INFO,
        message=(
            "Shared final input approval does not match the VASP rendered input."
            if unique_blockers
            else "Shared final input approval matches the VASP rendered input."
        ),
        evidence_refs=list(base_gate.evidence_refs) if base_gate else [],
        blockers=unique_blockers,
        recommendations=[f"Resolve blocker: {blocker}" for blocker in unique_blockers],
    )


__all__ = [
    "validate_vasp_final_input_approval",
    "validate_vasp_submission_approval_v2",
]
