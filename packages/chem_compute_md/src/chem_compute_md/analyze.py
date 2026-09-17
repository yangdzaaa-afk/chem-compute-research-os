from __future__ import annotations

from chem_compute_core.contracts import (
    AnalysisResult,
    GateResult,
    GateStatus,
    ParsedResult,
    Severity,
)


def analyze_md_diffusion_metrics(
    parsed_result: ParsedResult,
    *,
    reference_state_ref: str | None = None,
    method_profile_ref: str | None = None,
) -> AnalysisResult:
    data = parsed_result.data
    blockers = ["authorized_real_compute_required"]
    if reference_state_ref is None:
        blockers.append("reference_state_required")
    if method_profile_ref is None:
        blockers.append("method_profile_required")
    if int(data.get("frame_count") or 0) < 1000 or int(data.get("replicate_count") or 0) < 3:
        blockers.append("statistical_sampling_required")
    if not data.get("pbc_unwrapped"):
        blockers.append("pbc_unwrapping_not_proven")
    if not data.get("time_window_ps"):
        blockers.append("analysis_window_required")
    if not data.get("unit_bindings"):
        blockers.append("unit_validation_required")

    gate = GateResult(
        gate_id="md.analysis.diffusion_scientific_readiness",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=(
            "MD diffusion fixture metrics are engineering evidence only and cannot "
            "support scientific readiness."
        ),
        evidence_refs=list(parsed_result.artifact_refs),
        blockers=blockers,
        recommendations=[
            "use authorized real compute trajectory evidence before claim review",
            "bind a reference state and method profile before reporting diffusion",
            "review sampling window, PBC handling, and replicate statistics",
        ],
    )
    return AnalysisResult(
        task_id=parsed_result.task_id,
        analyzer_id="md.analysis.diffusion_fixture_boundary.v1",
        summary={
            "parser_id": parsed_result.parser_id,
            "trajectory_id": data.get("trajectory_id"),
            "analysis_target": data.get("analysis_target"),
            "frame_count": data.get("frame_count"),
            "replicate_count": data.get("replicate_count"),
            "time_window_ps": data.get("time_window_ps"),
            "diffusion_coefficient_candidate_cm2_s": data.get(
                "diffusion_coefficient_candidate_cm2_s"
            ),
            "unit_bindings": data.get("unit_bindings", {}),
            "metric_evidence_refs": data.get("metric_evidence_refs", {}),
            "claim_eligibility_ceiling": "engineering_validation",
            "qualification_ceiling": "fixture_validated_only",
        },
        gate_results=[gate],
    )
