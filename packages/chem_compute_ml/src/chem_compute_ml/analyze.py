from __future__ import annotations

from chem_compute_core.contracts import (
    AnalysisResult,
    GateResult,
    GateStatus,
    Severity,
)

from chem_compute_ml.active_learning import MlActiveLearningBridge
from chem_compute_ml.training_preview import MlTrainingEvaluationPreview


def analyze_ml_training_evaluation_package(
    preview: MlTrainingEvaluationPreview,
) -> AnalysisResult:
    metric_summary = {
        record.metric_name: {
            "observed_value": record.observed_value,
            "target_value": record.target_value,
            "direction": record.direction,
            "meets_target": record.meets_target,
        }
        for record in preview.metric_evidence
    }
    blockers = [
        "model_registry_review_required",
        "accepted_claim_release_blocked",
        "external_evaluation_required",
    ]
    if not preview.training_package_ready:
        blockers.append("training_package_required")
    if not preview.metric_evidence_ready:
        blockers.append("metric_evidence_required")

    gate = GateResult(
        gate_id=f"ml.training_package.{preview.request_id}.claim_boundary",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=(
            "ML training evaluation package has deterministic metric evidence "
            "but cannot support registry promotion or accepted scientific claims."
        ),
        evidence_refs=[preview.metric_evidence_record.evidence_id],
        blockers=blockers,
        recommendations=[
            "review metric evidence before model registry candidate creation",
            "run authorized evaluation before external resource allocation",
            "bind external evaluation artifacts before claim review",
        ],
    )
    return AnalysisResult(
        task_id=preview.request_id,
        analyzer_id="ml.analysis.training_package_boundary.v1",
        summary={
            "training_package_ready": preview.training_package_ready,
            "metric_evidence_ready": preview.metric_evidence_ready,
            "metric_evidence": metric_summary,
            "resource_profile": preview.resource_profile.model_dump(mode="json"),
            "stop_condition_count": len(preview.stop_conditions),
            "model_output_contract_ref": preview.model_output_contract.contract_id,
            "determinism_key": preview.determinism_key,
            "claim_eligibility_ceiling": "internal_review",
            "qualification_ceiling": preview.qualification_ceiling,
        },
        gate_results=[gate],
    )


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
