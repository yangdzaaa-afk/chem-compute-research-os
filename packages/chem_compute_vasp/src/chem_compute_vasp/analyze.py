from __future__ import annotations

from chem_compute_core.contracts import (
    AnalysisResult,
    GateResult,
    GateStatus,
    ParsedResult,
    Severity,
)


def analyze_vasp_parsed_result(
    parsed_result: ParsedResult,
    *,
    reference_state_ref: str | None = None,
    method_profile_ref: str | None = None,
) -> AnalysisResult:
    convergence_summary = parsed_result.data.get("convergence_summary", {})
    blockers = ["authorized_real_compute_required"]
    if reference_state_ref is None:
        blockers.append("reference_state_required")
    if method_profile_ref is None:
        blockers.append("method_profile_required")
    if not convergence_summary.get("ionic_converged", False):
        blockers.append("ionic_convergence_not_proven")

    gate = GateResult(
        gate_id="vasp.analysis.scientific_readiness",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=(
            "VASP parsed fixture data is engineering evidence only and cannot support "
            "scientific readiness."
        ),
        evidence_refs=list(parsed_result.artifact_refs),
        blockers=blockers,
        recommendations=[
            "bind explicit reference state before scientific reporting",
            "use authorized real compute evidence before claim review",
            "review method profile and convergence gates before publication claims",
        ],
    )
    return AnalysisResult(
        task_id=parsed_result.task_id,
        analyzer_id="vasp.analysis.fixture_boundary.v1",
        summary={
            "parser_id": parsed_result.parser_id,
            "latest_free_energy_ev": parsed_result.data.get("latest_free_energy_ev"),
            "latest_delta_energy_ev": parsed_result.data.get("latest_delta_energy_ev"),
            "convergence_summary": convergence_summary,
            "claim_eligibility_ceiling": "engineering_validation",
            "qualification_ceiling": "fixture_validated_only",
        },
        gate_results=[gate],
    )
