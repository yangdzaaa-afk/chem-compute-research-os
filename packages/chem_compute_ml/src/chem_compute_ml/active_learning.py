from __future__ import annotations

from typing import Any

from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    Severity,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_ml.task_families import (
    MlForbiddenSideEffectError,
    MlQualificationBoundaryError,
    require_non_empty,
)
from chem_compute_ml.training_preview import MlTrainingEvaluationPreview


class MlActiveLearningBridgeRequest(BaseModel):
    request_id: str
    training_preview: MlTrainingEvaluationPreview
    candidate_pool_ref: str
    benchmark_payload: dict[str, Any] = Field(min_length=1)
    acquisition_function: str
    top_k: int = Field(gt=0)
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MlActiveLearningBridgeRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.candidate_pool_ref, "candidate_pool_ref")
        require_non_empty(self.acquisition_function, "acquisition_function")
        if self.training_preview.training_run_permitted:
            raise MlForbiddenSideEffectError(
                "ML active learning bridge requires non-executable training preview"
            )
        if self.training_preview.model_registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "ML active learning bridge cannot follow registry-write preview"
            )
        return self


class MlActiveLearningBridge(BaseModel):
    bridge_id: str
    request_id: str
    training_preview_ref: str
    candidate_pool_ref: str
    benchmark_id: str
    acquisition_function: str
    ranked_candidate_refs: list[str]
    benchmark_metrics: dict[str, Any] = Field(default_factory=dict)
    external_evaluation_request_preview: dict[str, Any] = Field(default_factory=dict)
    bridge_quality_gate: GateResult
    evidence_record: EvidenceRecord
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    active_learning_rank_ready: bool = False
    registry_candidate: bool = False
    registry_promotion_permitted: bool = False
    external_evaluation_request_preview_ready: bool = False
    external_evaluation_requested: bool = False
    external_evaluation_collected: bool = False
    claim_eligibility_ceiling: ClaimEligibility = ClaimEligibility.INTERNAL_REVIEW
    rejected_scientific_claims: list[str] = Field(
        default_factory=lambda: [
            "accepted_model_claim",
            "production_model_registration",
            "published_scientific_conclusion",
        ]
    )
    qualification_ceiling: str = "model_prediction_only"
    side_effect_level: str = "P0"
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_bridge_boundary(self) -> MlActiveLearningBridge:
        require_non_empty(self.bridge_id, "bridge_id")
        require_non_empty(self.request_id, "request_id")
        if self.registry_promotion_permitted:
            raise MlForbiddenSideEffectError(
                "ML active learning bridge cannot permit registry promotion"
            )
        if self.external_evaluation_requested:
            raise MlForbiddenSideEffectError(
                "ML active learning bridge cannot request external evaluation"
            )
        if self.external_evaluation_collected:
            raise MlQualificationBoundaryError(
                "ML active learning bridge cannot collect external evaluation"
            )
        if self.claim_eligibility_ceiling != ClaimEligibility.INTERNAL_REVIEW:
            raise MlQualificationBoundaryError(
                "ML active learning bridge cannot exceed internal_review"
            )
        if self.qualification_ceiling != "model_prediction_only":
            raise MlQualificationBoundaryError(
                "ML active learning bridge must stay model_prediction_only"
            )
        if self.side_effect_level != "P0":
            raise MlForbiddenSideEffectError("ML active learning bridge must stay at P0")
        return self


def build_ml_active_learning_bridge(
    request: MlActiveLearningBridgeRequest,
) -> MlActiveLearningBridge:
    ranked = _ranked_candidates(request.benchmark_payload, request.top_k)
    gate = _bridge_quality_gate(request, ranked)
    evidence = _bridge_evidence_record(request, gate, ranked)
    blockers = [] if gate.status == GateStatus.PASS else list(gate.blockers)
    return MlActiveLearningBridge(
        bridge_id=f"{request.request_id}.bridge",
        request_id=request.request_id,
        training_preview_ref=request.training_preview.preview_id,
        candidate_pool_ref=request.candidate_pool_ref,
        benchmark_id=str(request.benchmark_payload.get("benchmark_id", "")),
        acquisition_function=request.acquisition_function,
        ranked_candidate_refs=ranked,
        benchmark_metrics=dict(request.benchmark_payload.get("metrics", {})),
        external_evaluation_request_preview={
            "proposal_kind": "external_evaluation_request",
            "subject_ref": request.candidate_pool_ref,
            "candidate_refs": ranked,
            "reason": "top-ranked candidates require external validation",
            "request_performed": False,
        },
        bridge_quality_gate=gate,
        evidence_record=evidence,
        blockers=blockers,
        warnings=list(request.benchmark_payload.get("limitations", [])),
        next_actions=[
            "bind_model_prediction_evidence_before_external_evaluation",
            "create_authorized_evaluation_request_before_resource_use",
            "keep_registry_promotion_blocked_until_review",
        ],
        active_learning_rank_ready=gate.status == GateStatus.PASS,
        registry_candidate=gate.status == GateStatus.PASS,
        external_evaluation_request_preview_ready=gate.status == GateStatus.PASS,
        source_refs=list(request.source_refs),
    )


def _ranked_candidates(payload: dict[str, Any], top_k: int) -> list[str]:
    candidates = list(payload.get("candidate_scores", []))
    ranked = sorted(
        candidates,
        key=lambda item: float(item.get("score", 0.0)),
        reverse=True,
    )
    return [str(item["candidate_ref"]) for item in ranked[:top_k] if item.get("candidate_ref")]


def _bridge_quality_gate(
    request: MlActiveLearningBridgeRequest,
    ranked_candidate_refs: list[str],
) -> GateResult:
    blockers: list[str] = []
    if not request.benchmark_payload.get("benchmark_id"):
        blockers.append("benchmark_id_required")
    if not request.benchmark_payload.get("metrics"):
        blockers.append("benchmark_metrics_required")
    if not ranked_candidate_refs:
        blockers.append("ranked_candidate_refs_required")
    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    return GateResult(
        gate_id=f"ml.active_learning_bridge.{request.request_id}",
        status=status,
        severity=Severity.INFO if status == GateStatus.PASS else Severity.HIGH,
        message=(
            "ML active learning fixture produced a ranked candidate preview."
            if status == GateStatus.PASS
            else "ML active learning fixture is missing ranking prerequisites."
        ),
        evidence_refs=[request.training_preview.benchmark_summary_ref],
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else ["return to benchmark preview before acquisition ranking"]
        ),
    )


def _bridge_evidence_record(
    request: MlActiveLearningBridgeRequest,
    gate: GateResult,
    ranked_candidate_refs: list[str],
) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=f"evidence.{request.request_id}.model-prediction",
        level=EvidenceLevel.MODEL_PREDICTION,
        claim_eligibility=ClaimEligibility.INTERNAL_REVIEW,
        artifact_refs=[
            DomainRef(
                ref_id=request.training_preview.benchmark_summary_ref,
                ref_type="artifact",
            )
        ],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        extraction_method="chem_compute_ml.build_ml_active_learning_bridge",
        confidence="fixture_model_prediction",
        summary="ML fixture ranking can support proposal review only.",
        limitations=[
            "model prediction is not an accepted scientific claim",
            "external evaluation has not been requested or collected",
            f"ranked candidates: {', '.join(ranked_candidate_refs)}",
        ],
    )
