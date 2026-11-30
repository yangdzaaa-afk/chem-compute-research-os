"""Existing VASP qualification gates; parsing does not promote scientific status."""

from __future__ import annotations

from pathlib import Path

from chem_compute_vasp.analyze import (
    VaspRealAdsorptionAnalysisRequest,
    analyze_vasp_real_adsorption_outputs,
)
from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.parse import VaspRealOutputDirectoryRequest, parse_vasp_real_output_directory
from chem_mcp_shared import JsonDict, optional_string
from pydantic import ValidationError

from servers.vasp_incar_profiles import VASP_TASK_FAMILY_MATRIX


def vasp_acceptance_by_family(arguments: JsonDict) -> JsonDict:
    from servers.vasp_compute_audit import vasp_task_readiness_audit
    from servers.vasp_family_checks import vasp_family_result
    from servers.vasp_output_routes import build_postprocess_route, parse_family_output

    workdir = Path(str(arguments["workdir"])).resolve()
    family = normalize_task_family(str(arguments["task_family"]))
    profile = optional_string(arguments.get("profile"))
    result_qualification = build_vasp_result_qualification_gate(arguments)
    family_result = vasp_family_result(
        workdir,
        family,
        "acceptance",
        profile=profile,
        runbook=arguments.get("runbook"),
    )
    parser_result = parse_family_output(family, workdir)
    postprocess = build_postprocess_route(workdir, family)
    task_readiness_audit = vasp_task_readiness_audit(
        {
            "workdir": str(workdir),
            "task_family": family,
            "stage": "acceptance",
            "runbook": arguments.get("runbook"),
        }
    )
    blockers = list(family_result["blockers"])
    if family == "neb" and parser_result.get("status") != "ok":
        blockers.append("neb_parser_result_incomplete")
    matrix = VASP_TASK_FAMILY_MATRIX.get(family, {})
    remote_file_metadata = arguments.get("remote_file_metadata")
    for output in matrix.get("expected_outputs", []):
        if not vasp_output_present(workdir, output, remote_file_metadata):
            blockers.append(f"missing_expected_output_{output.lower().replace('.', '_')}")
    if task_readiness_audit["status"] in {"BLOCK", "FAIL"}:
        blockers.append("task_readiness_audit_blocked")
    if result_qualification["status"] != "PASS":
        blockers.extend(result_qualification.get("blockers") or [])
        blockers.append("result_qualification_refs_missing")
    status = "accepted" if not blockers else "rejected"
    return {
        "status": status,
        "workdir": str(workdir),
        "task_family": family,
        "family_check": family_result,
        "parser_result": parser_result,
        "postprocess_route": postprocess,
        "task_readiness_audit": task_readiness_audit,
        "result_qualification": result_qualification,
        "blockers": sorted(set(blockers)),
        "evidence_ceiling": "developer_tool_result_qualification_gate_only",
        "qualification_boundary": (
            "VASP acceptance remains parser/postprocess/readiness evidence only unless "
            "structure, input, method, reference-state, convergence, and evidence-packet "
            "refs are supplied by upstream systems"
        ),
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def vasp_real_adsorption_qualify(arguments: JsonDict) -> JsonDict:
    """Bridge the real-output parser and adsorption qualification into MCP."""

    try:
        clean_slab = parse_vasp_real_output_directory(
            VaspRealOutputDirectoryRequest.model_validate(arguments["clean_slab"])
        )
        isolated_adsorbate = parse_vasp_real_output_directory(
            VaspRealOutputDirectoryRequest.model_validate(arguments["isolated_adsorbate"])
        )
        slab_adsorbate = parse_vasp_real_output_directory(
            VaspRealOutputDirectoryRequest.model_validate(arguments["slab_adsorbate"])
        )
        request = VaspRealAdsorptionAnalysisRequest(
            task_id=str(arguments["task_id"]),
            clean_slab=clean_slab,
            isolated_adsorbate=isolated_adsorbate,
            slab_adsorbate=slab_adsorbate,
            reference_state_ref=optional_string(arguments.get("reference_state_ref")),
            method_profile_ref=optional_string(arguments.get("method_profile_ref")),
            structure_package_ref=optional_string(arguments.get("structure_package_ref")),
            vacuum_angstrom=(
                float(arguments["vacuum_angstrom"])
                if arguments.get("vacuum_angstrom") is not None
                else None
            ),
            vacuum_minimum_angstrom=(
                float(arguments["vacuum_minimum_angstrom"])
                if arguments.get("vacuum_minimum_angstrom") is not None
                else None
            ),
            coverage_known=bool(arguments.get("coverage_known", False)),
            kpoint_density_ok=bool(arguments.get("kpoint_density_ok", False)),
            force_threshold_ev_per_ang=float(arguments.get("force_threshold_ev_per_ang") or 0.05),
        )
        package = analyze_vasp_real_adsorption_outputs(request)
    except (KeyError, TypeError, ValueError, ValidationError) as error:
        return {
            "status": "BLOCK",
            "tool": "vasp_real_adsorption_qualify",
            "blockers": ["real_adsorption_request_invalid"],
            "error": str(error),
            "publication_ready": False,
            "can_promote_to_success": False,
            "can_promote_to_claim_evidence": False,
        }
    return {
        "status": package.qualification_gate.status.value.upper(),
        "tool": "vasp_real_adsorption_qualify",
        "report": package.report,
        "qualification_gate": package.qualification_gate.model_dump(mode="json"),
        "provenance_event": package.provenance_event.model_dump(mode="json"),
        "evidence_record": (
            package.evidence_record.model_dump(mode="json")
            if package.evidence_record is not None
            else None
        ),
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
    }


def build_vasp_result_qualification_gate(arguments: JsonDict) -> JsonDict:
    from servers.vasp_submit_input_gates import build_vasp_chain_consistency_gate

    required_ref_fields = [
        "structure_package_ref",
        "input_bundle_ref",
        "method_profile_ref",
        "reference_state_ref",
        "convergence_gate_ref",
        "evidence_packet_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_ref_fields}
    missing = [field for field, value in refs.items() if not value]
    convergence_gate_status = (
        optional_string(arguments.get("convergence_gate_status")) or ""
    ).upper()
    blockers = []
    if missing:
        blockers.append("result_qualification_refs_missing")
    if convergence_gate_status not in {"PASS", "OK"}:
        blockers.append("convergence_gate_not_passed")
    chain_consistency = build_vasp_chain_consistency_gate(
        structure_package_ref=refs["structure_package_ref"],
        input_bundle_ref=refs["input_bundle_ref"],
        method_profile_ref=refs["method_profile_ref"],
        structure_package_summary=arguments.get("structure_package_summary"),
        input_bundle_summary=arguments.get("input_bundle_summary"),
        mismatch_prefix="result_qualification",
    )
    if chain_consistency["status"] != "PASS":
        blockers.append("result_qualification_chain_mismatch")
        blockers.extend(chain_consistency["blockers"])
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "structure_package_ref": refs["structure_package_ref"],
        "input_bundle_ref": refs["input_bundle_ref"],
        "method_profile_ref": refs["method_profile_ref"],
        "reference_state_ref": refs["reference_state_ref"],
        "convergence_gate_ref": refs["convergence_gate_ref"],
        "convergence_gate_status": convergence_gate_status or None,
        "evidence_packet_ref": refs["evidence_packet_ref"],
        "chain_consistency": chain_consistency,
        "result_qualification_gate_ref": optional_string(
            arguments.get("result_qualification_gate_ref")
        ),
        "missing_refs": missing,
        "blockers": blockers,
        "evidence_ceiling": "developer_tool_result_qualification_gate_only",
        "qualification_boundary": (
            "Result qualification only verifies handoff refs and convergence gate status; "
            "it does not resolve refs, compute reference states, build evidence packets, "
            "approve final scientific success, or release claims"
        ),
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def vasp_output_present(workdir: Path, output: str, remote_file_metadata: object | None) -> bool:
    if (workdir / output).exists() or (workdir / f"{output}.tail").exists():
        return True
    if isinstance(remote_file_metadata, dict):
        metadata = remote_file_metadata.get(output)
        return bool(isinstance(metadata, dict) and metadata.get("exists"))
    return False
