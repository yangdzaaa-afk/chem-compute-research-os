from __future__ import annotations

from chem_compute_core.contracts import (
    AnalysisResult,
    GateResult,
    GateStatus,
    ParsedResult,
    Severity,
)


def analyze_gaussian_thermochemistry(
    parsed_result: ParsedResult,
    *,
    reference_state_ref: str | None = None,
    method_profile_ref: str | None = None,
    citation_ref: str | None = None,
) -> AnalysisResult:
    data = parsed_result.data
    blockers = ["authorized_real_compute_required"]
    if reference_state_ref is None:
        blockers.append("reference_state_required")
    if method_profile_ref is None:
        blockers.append("method_profile_required")
    if citation_ref is None:
        blockers.append("citation_gate_required")
    if not data.get("normal_termination"):
        blockers.append("normal_termination_required_for_thermochemistry")
    if not data.get("frequency_count"):
        blockers.append("frequency_data_required_for_thermochemistry")
    if not data.get("thermochemistry_available"):
        blockers.append("thermochemistry_data_required")
    if data.get("failure_class") not in {None, "none"}:
        blockers.append(f"gaussian_failure_marker:{data['failure_class']}")

    gate = GateResult(
        gate_id="gaussian.analysis.thermochemistry_readiness",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=(
            "Gaussian parsed fixture data is engineering evidence only and cannot "
            "support thermochemistry or reaction-profile claims."
        ),
        evidence_refs=list(parsed_result.artifact_refs),
        blockers=blockers,
        recommendations=[
            "bind explicit reference state before thermochemistry reporting",
            "use authorized real compute evidence before claim review",
            "run citation and release gates before accepted scientific claims",
        ],
    )
    return AnalysisResult(
        task_id=parsed_result.task_id,
        analyzer_id="gaussian.thermochemistry.fixture_boundary.v1",
        summary={
            "parser_id": parsed_result.parser_id,
            "normal_termination": bool(data.get("normal_termination")),
            "termination_status": data.get("termination_status"),
            "last_scf_energy_hartree": data.get("last_scf_energy_hartree"),
            "frequency_count": data.get("frequency_count"),
            "imaginary_frequency_count": data.get("imaginary_frequency_count"),
            "route_metadata": data.get("route_metadata"),
            "thermochemistry_available": bool(data.get("thermochemistry_available")),
            "thermochemistry": data.get("thermochemistry"),
            "claim_eligibility_ceiling": "engineering_validation",
            "qualification_ceiling": "fixture_validated_only",
        },
        gate_results=[gate],
    )
