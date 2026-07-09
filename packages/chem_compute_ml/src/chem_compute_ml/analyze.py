from __future__ import annotations

from chem_compute_core.contracts import (
    AnalysisResult,
    GateResult,
    GateStatus,
    Severity,
)

from chem_compute_ml.active_learning import MlActiveLearningBridge


def analyze_ml_benchmark_preview(
    bridge: MlActiveLearningBridge,
) -> AnalysisResult:
    blockers = [
        "external_evaluation_required",
        "artifact_evidence_binding_required",
        "accepted_claim_release_blocked",
    ]
    if not bridge.ranked_candidate_refs:
        blockers.append("ranked_candidate_refs_required")
    if not bridge.benchmark_metrics:
        blockers.append("benchmark_metrics_required")

    gate = GateResult(
        gate_id="ml.analysis.model_prediction_readiness",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=(
            "ML benchmark and active-learning previews are proposal evidence only "
            "and cannot support accepted scientific claims."
        ),
        evidence_refs=[bridge.evidence_record.evidence_id],
        blockers=blockers,
        recommendations=[
            "request authorized external evaluation before resource allocation",
            "bind collected evaluation artifacts before claim review",
            "keep model registry promotion blocked until review gates pass",
        ],
    )
    return AnalysisResult(
        task_id=bridge.request_id,
        analyzer_id="ml.analysis.proposal_boundary.v1",
        summary={
            "benchmark_id": bridge.benchmark_id,
            "best_candidate_ref": (
                bridge.ranked_candidate_refs[0]
                if bridge.ranked_candidate_refs
                else None
            ),
            "ranked_candidate_count": len(bridge.ranked_candidate_refs),
            "benchmark_metrics": dict(bridge.benchmark_metrics),
            "claim_eligibility_ceiling": "internal_review",
            "qualification_ceiling": "model_prediction_only",
        },
        gate_results=[gate],
    )
