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


class ExternalEvaluationRequest(BaseModel):
    """Structured external evaluation request.

    Defines requirements for external evaluation including datasets,
    metrics, and evaluation protocol.
    """

    request_id: str
    model_registry_package_ref: str
    candidate_refs: tuple[str, ...] = Field(min_length=1)
    required_dataset_characteristics: dict[str, Any] = Field(default_factory=dict)
    required_metrics: tuple[str, ...] = Field(min_length=1)
    evaluation_protocol_ref: str
    request_performed: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> ExternalEvaluationRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.model_registry_package_ref, "model_registry_package_ref")
        require_non_empty(self.evaluation_protocol_ref, "evaluation_protocol_ref")
        if self.request_performed:
            raise MlForbiddenSideEffectError(
                "External evaluation request cannot be performed at preview stage"
            )
        return self


class MlActiveLearningSelectionCriterion(BaseModel):
    criterion_id: str
    acquisition_function: str
    score_field: str
    uncertainty_field: str
    direction: str
    evidence_refs: tuple[str, ...] = Field(min_length=1)
    rationale: str

    @model_validator(mode="after")
    def validate_criterion(self) -> MlActiveLearningSelectionCriterion:
        require_non_empty(self.criterion_id, "criterion_id")
        require_non_empty(self.acquisition_function, "acquisition_function")
        require_non_empty(self.score_field, "score_field")
        require_non_empty(self.uncertainty_field, "uncertainty_field")
        require_non_empty(self.direction, "direction")
        require_non_empty(self.rationale, "rationale")
        if self.direction != "descending":
            raise MlQualificationBoundaryError(
                "ML active learning criteria currently require descending direction"
            )
        return self


class MlModelRegistryCandidate(BaseModel):
    candidate_id: str
    model_card_ref: str
    model_family: str
    training_preview_ref: str
    training_evidence_ref: str
    metric_evidence_refs: list[str]
    model_output_contract_ref: str
    registry_status: str = "registry_review_pending"
    registry_write_performed: bool = False
    promotion_permitted: bool = False
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_registry_boundary(self) -> MlModelRegistryCandidate:
        require_non_empty(self.candidate_id, "candidate_id")
        require_non_empty(self.model_card_ref, "model_card_ref")
        require_non_empty(self.model_family, "model_family")
        require_non_empty(self.training_preview_ref, "training_preview_ref")
        require_non_empty(self.training_evidence_ref, "training_evidence_ref")
        require_non_empty(self.model_output_contract_ref, "model_output_contract_ref")
        if self.registry_status != "registry_review_pending":
            raise MlQualificationBoundaryError(
                "ML model registry candidates must stay registry_review_pending"
            )
        if self.registry_write_performed:
            raise MlForbiddenSideEffectError(
                "ML model registry candidates cannot perform registry writes"
            )
        if self.promotion_permitted:
            raise MlForbiddenSideEffectError(
                "ML model registry candidates cannot permit model promotion"
            )
        return self


class MlCampaignTaskProposal(BaseModel):
    proposal_id: str
    proposal_kind: str = "campaign_task_candidate"
    campaign_task_ref: str
    candidate_ref: str
    rank: int = Field(gt=0)
    selection_score: float
    uncertainty: float
    selection_criterion_ref: str
    selection_rationale: str
    evidence_refs: list[str] = Field(min_length=1)
    required_next_actions: list[str] = Field(default_factory=list)
    side_effect_performed: bool = False

    @model_validator(mode="after")
    def enforce_proposal_boundary(self) -> MlCampaignTaskProposal:
        require_non_empty(self.proposal_id, "proposal_id")
        require_non_empty(self.proposal_kind, "proposal_kind")
        require_non_empty(self.campaign_task_ref, "campaign_task_ref")
        require_non_empty(self.candidate_ref, "candidate_ref")
        require_non_empty(self.selection_criterion_ref, "selection_criterion_ref")
        require_non_empty(self.selection_rationale, "selection_rationale")
        if self.proposal_kind != "campaign_task_candidate":
            raise MlQualificationBoundaryError(
                "ML active learning can only emit campaign_task_candidate proposals"
            )
        if self.side_effect_performed:
            raise MlForbiddenSideEffectError(
                "ML campaign task proposals cannot perform side effects"
            )
        return self


class MlActiveLearningBridgeRequest(BaseModel):
    request_id: str
    training_preview: MlTrainingEvaluationPreview
    candidate_pool_ref: str
    benchmark_payload: dict[str, Any] = Field(min_length=1)
    acquisition_function: str
    selection_criteria: tuple[MlActiveLearningSelectionCriterion, ...] = Field(
        min_length=1
    )
    top_k: int = Field(gt=0)
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MlActiveLearningBridgeRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.candidate_pool_ref, "candidate_pool_ref")
        require_non_empty(self.acquisition_function, "acquisition_function")
        for criterion in self.selection_criteria:
            if criterion.acquisition_function != self.acquisition_function:
                raise MlQualificationBoundaryError(
                    "selection criteria must match the requested acquisition function"
                )
        if self.training_preview.training_run_permitted:
            raise MlForbiddenSideEffectError(
                "ML active learning bridge requires non-executable training preview"
            )
        if self.training_preview.model_registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "ML active learning bridge cannot follow registry-write preview"
            )
        if not self.training_preview.metric_evidence_ready:
            raise MlQualificationBoundaryError(
                "ML active learning bridge requires training metric evidence"
            )
        return self


class MlActiveLearningBridge(BaseModel):
    bridge_id: str
    request_id: str
    training_preview_ref: str
    candidate_pool_ref: str
    benchmark_id: str
    acquisition_function: str
    model_registry_candidate: MlModelRegistryCandidate
    selection_criteria: tuple[MlActiveLearningSelectionCriterion, ...]
    campaign_task_proposals: tuple[MlCampaignTaskProposal, ...] = Field(
        default_factory=tuple
    )
    ranked_candidate_refs: list[str]
    benchmark_metrics: dict[str, Any] = Field(default_factory=dict)
    external_evaluation_request_preview: dict[str, Any] = Field(default_factory=dict)
    external_evaluation_request: ExternalEvaluationRequest | None = None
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
        if self.bridge_quality_gate.status != GateStatus.PASS and self.campaign_task_proposals:
            raise MlQualificationBoundaryError(
                "blocked ML active learning bridges cannot emit campaign task proposals"
            )
        for proposal in self.campaign_task_proposals:
            if proposal.side_effect_performed:
                raise MlForbiddenSideEffectError(
                    "ML active learning bridge cannot perform campaign task side effects"
                )
        return self


def build_ml_active_learning_bridge(
    request: MlActiveLearningBridgeRequest,
) -> MlActiveLearningBridge:
    ranked_records = _ranked_candidate_records(request.benchmark_payload, request.top_k)
    ranked = [
        str(item["candidate_ref"])
        for item in ranked_records
        if item.get("candidate_ref")
    ]
    gate = _bridge_quality_gate(request, ranked, ranked_records)
    evidence = _bridge_evidence_record(request, gate, ranked)
    model_registry_candidate = _model_registry_candidate(request)
    campaign_task_proposals = (
        tuple(_campaign_task_proposals(request, ranked_records, evidence))
        if gate.status == GateStatus.PASS
        else tuple()
    )
    blockers = [] if gate.status == GateStatus.PASS else list(gate.blockers)
    
    # Build structured external evaluation request if gate passes
    external_evaluation_request = None
    if gate.status == GateStatus.PASS:
        external_evaluation_request = ExternalEvaluationRequest(
            request_id=f"{request.request_id}.ext_eval_request",
            model_registry_package_ref=model_registry_candidate.candidate_id,
            candidate_refs=tuple(ranked),
            required_dataset_characteristics={
                "min_samples": 100,
                "distribution_shift_check_required": True,
                "contamination_check_required": True,
            },
            required_metrics=("accuracy", "calibration_error", "generalization_gap"),
            evaluation_protocol_ref="protocol.external_evaluation.v1",
            request_performed=False,
        )
    
    return MlActiveLearningBridge(
        bridge_id=f"{request.request_id}.bridge",
        request_id=request.request_id,
        training_preview_ref=request.training_preview.preview_id,
        candidate_pool_ref=request.candidate_pool_ref,
        benchmark_id=str(request.benchmark_payload.get("benchmark_id", "")),
        acquisition_function=request.acquisition_function,
        model_registry_candidate=model_registry_candidate,
        selection_criteria=tuple(request.selection_criteria),
        campaign_task_proposals=campaign_task_proposals,
        ranked_candidate_refs=ranked,
        benchmark_metrics=dict(request.benchmark_payload.get("metrics", {})),
        external_evaluation_request_preview={
            "proposal_kind": "external_evaluation_request",
            "subject_ref": request.candidate_pool_ref,
            "candidate_refs": ranked,
            "reason": "top-ranked candidates require external validation",
            "request_performed": False,
        },
        external_evaluation_request=external_evaluation_request,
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
    return [
        str(item["candidate_ref"])
        for item in _ranked_candidate_records(payload, top_k)
        if item.get("candidate_ref")
    ]


def _ranked_candidate_records(payload: dict[str, Any], top_k: int) -> list[dict[str, Any]]:
    candidates = list(payload.get("candidate_scores", []))
    ranked = sorted(
        candidates,
        key=lambda item: float(item.get("score", 0.0)),
        reverse=True,
    )
    return [dict(item) for item in ranked[:top_k] if item.get("candidate_ref")]


def _bridge_quality_gate(
    request: MlActiveLearningBridgeRequest,
    ranked_candidate_refs: list[str],
    ranked_candidate_records: list[dict[str, Any]],
) -> GateResult:
    blockers: list[str] = []
    if not request.benchmark_payload.get("benchmark_id"):
        blockers.append("benchmark_id_required")
    if not request.benchmark_payload.get("metrics"):
        blockers.append("benchmark_metrics_required")
    if not ranked_candidate_refs:
        blockers.append("ranked_candidate_refs_required")
    if not request.selection_criteria:
        blockers.append("selection_criteria_required")
    for criterion in request.selection_criteria:
        if any(
            criterion.uncertainty_field not in item
            for item in ranked_candidate_records
        ):
            blockers.append("candidate_uncertainty_required")
            break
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
            "model registry candidate has not been written or promoted",
            f"ranked candidates: {', '.join(ranked_candidate_refs)}",
        ],
    )


def _model_registry_candidate(
    request: MlActiveLearningBridgeRequest,
) -> MlModelRegistryCandidate:
    metric_evidence_refs = [
        record.evidence_id for record in request.training_preview.metric_evidence
    ]
    return MlModelRegistryCandidate(
        candidate_id=f"registry-candidate.{request.request_id}",
        model_card_ref=f"model-card.{request.request_id}",
        model_family=request.training_preview.model_family,
        training_preview_ref=request.training_preview.preview_id,
        training_evidence_ref=request.training_preview.metric_evidence_record.evidence_id,
        metric_evidence_refs=metric_evidence_refs,
        model_output_contract_ref=request.training_preview.model_output_contract.contract_id,
        limitations=[
            "registry candidate only; no registry write performed",
            "training and benchmark execution remain blocked",
            "external evaluation has not been collected",
        ],
    )


def _campaign_task_proposals(
    request: MlActiveLearningBridgeRequest,
    ranked_candidate_records: list[dict[str, Any]],
    evidence: EvidenceRecord,
) -> list[MlCampaignTaskProposal]:
    criterion = request.selection_criteria[0]
    proposals: list[MlCampaignTaskProposal] = []
    for rank, item in enumerate(ranked_candidate_records, start=1):
        candidate_ref = str(item["candidate_ref"])
        uncertainty = float(item[criterion.uncertainty_field])
        selection_score = float(item[criterion.score_field])
        proposals.append(
            MlCampaignTaskProposal(
                proposal_id=f"proposal.{request.request_id}.{rank}",
                campaign_task_ref=f"campaign-task.{request.request_id}.{rank}",
                candidate_ref=candidate_ref,
                rank=rank,
                selection_score=selection_score,
                uncertainty=uncertainty,
                selection_criterion_ref=criterion.criterion_id,
                selection_rationale=(
                    f"{criterion.criterion_id} selected {candidate_ref} "
                    f"with {criterion.score_field}={selection_score} and "
                    f"{criterion.uncertainty_field}={uncertainty}; "
                    f"evidence={evidence.evidence_id}"
                ),
                evidence_refs=[
                    evidence.evidence_id,
                    request.training_preview.metric_evidence_record.evidence_id,
                ],
                required_next_actions=[
                    "create_campaign_task_after_review",
                    "bind_external_evaluation_authorization_before_resource_use",
                    "keep_model_registry_promotion_blocked",
                ],
            )
        )
    return proposals
