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
    energy_summary = parsed_result.data.get("energy_summary", {})
    force_summary = parsed_result.data.get("force_summary", {})
    blockers = ["authorized_real_compute_required"]
    if reference_state_ref is None:
        blockers.append("reference_state_required")
    if method_profile_ref is None:
        blockers.append("method_profile_required")
    if not convergence_summary.get("ionic_converged", False):
        blockers.append("ionic_convergence_not_proven")
    if energy_summary and energy_summary.get("selected_total_energy_ev") is None:
        blockers.append("total_energy_missing")
    if force_summary and force_summary.get("selected_max_force_ev_per_ang") is None:
        blockers.append("max_force_missing")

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
            "total_energy_ev": energy_summary.get("selected_total_energy_ev"),
            "max_force_ev_per_ang": force_summary.get("selected_max_force_ev_per_ang"),
            "convergence_summary": convergence_summary,
            "claim_eligibility_ceiling": "engineering_validation",
            "qualification_ceiling": "fixture_validated_only",
        },
        gate_results=[gate],
    )


def build_vasp_adsorption_energy_fixture_analysis(
    *,
    adsorbed_system_result: ParsedResult,
    slab_result: ParsedResult,
    adsorbate_reference_result: ParsedResult,
    reference_state_ref: str | None,
    method_profile_ref: str | None,
) -> AnalysisResult:
    energies = {
        "adsorbed_system": _selected_total_energy(adsorbed_system_result),
        "slab": _selected_total_energy(slab_result),
        "adsorbate_reference": _selected_total_energy(adsorbate_reference_result),
    }
    blockers = ["fixture_evidence_not_scientific", "authorized_real_compute_required"]
    if reference_state_ref is None:
        blockers.append("reference_state_required")
    if method_profile_ref is None:
        blockers.append("method_profile_required")
    if any(energy is None for energy in energies.values()):
        blockers.append("adsorption_energy_inputs_incomplete")
    adsorption_energy = None
    if not any(energy is None for energy in energies.values()):
        adsorption_energy = (
            energies["adsorbed_system"]
            - energies["slab"]
            - energies["adsorbate_reference"]
        )
    evidence_refs = list(
        dict.fromkeys(
            [
                *adsorbed_system_result.artifact_refs,
                *slab_result.artifact_refs,
                *adsorbate_reference_result.artifact_refs,
            ]
        )
    )
    gate = GateResult(
        gate_id=f"vasp.adsorption_energy.fixture.{adsorbed_system_result.task_id}",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Fixture-derived VASP adsorption energy remains blocked from scientific use.",
        evidence_refs=evidence_refs,
        blockers=blockers,
        recommendations=[
            "use authoritative structures, reference state, method profile, and real compute evidence",
            "route only qualified results to scientific claim review",
        ],
    )
    return AnalysisResult(
        task_id=adsorbed_system_result.task_id,
        analyzer_id="vasp.adsorption_energy.fixture_boundary.v1",
        summary={
            "adsorption_energy_ev": adsorption_energy,
            "energy_terms_ev": energies,
            "reference_state_ref": reference_state_ref,
            "method_profile_ref": method_profile_ref,
            "source_task_ids": [
                adsorbed_system_result.task_id,
                slab_result.task_id,
                adsorbate_reference_result.task_id,
            ],
            "claim_eligibility_ceiling": "engineering_validation",
            "qualification_ceiling": "fixture_validated_only",
        },
        gate_results=[gate],
    )


def _selected_total_energy(parsed_result: ParsedResult) -> float | None:
    energy_summary = parsed_result.data.get("energy_summary", {})
    selected_energy = energy_summary.get("selected_total_energy_ev")
    if selected_energy is not None:
        return float(selected_energy)
    energy_without_entropy = parsed_result.data.get("latest_energy_without_entropy_ev")
    return float(energy_without_entropy) if energy_without_entropy is not None else None
