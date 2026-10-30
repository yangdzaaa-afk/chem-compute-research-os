from __future__ import annotations

import math
from typing import Any, Literal

from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    Severity,
)
from chem_compute_core.durable_state import durable_state_payload_sha256
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ml.candidate_predictions import (
    MlCandidatePredictionBinding,
    MlCandidatePredictionReceipt,
    _candidate_binding,
    validate_ml_candidate_prediction_receipt,
)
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


class MlPredictionProvenance(BaseModel):
    """Prediction context only; referenced model may still be an output preview."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    contract_version: Literal["chem_compute_ml.prediction_provenance.v1"] = (
        "chem_compute_ml.prediction_provenance.v1"
    )
    dataset_ref: str = Field(min_length=1)
    dataset_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_validation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evaluation_receipt_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    feature_recipe_ref: str = Field(min_length=1)
    feature_recipe_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$", exclude_if=lambda value: value is None
    )
    split_strategy_ref: str = Field(min_length=1)
    group_columns: tuple[str, ...] = ()
    model_artifact_ref: str = Field(min_length=1)
    model_artifact_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$", exclude_if=lambda value: value is None
    )
    model_family: str = Field(min_length=1)
    model_output_contract_ref: str = Field(min_length=1)
    training_profile_ref: str = Field(min_length=1)
    training_preview_ref: str = Field(min_length=1)
    training_determinism_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    training_evidence_ref: str = Field(min_length=1)
    benchmark_id: str = Field(min_length=1)
    benchmark_payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_pool_ref: str = Field(min_length=1)
    source_refs: tuple[str, ...] = Field(min_length=1)
    candidate_prediction_binding_required: bool | None = Field(
        default=None, strict=True, exclude_if=lambda value: value is None
    )
    candidate_prediction_binding: MlCandidatePredictionBinding | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def validate_reference_lists(self) -> MlPredictionProvenance:
        for name in ("source_refs", "group_columns"):
            refs = getattr(self, name)
            for ref in refs:
                require_non_empty(ref, name)
            if len(set(refs)) != len(refs):
                raise ValueError(f"prediction provenance {name} must be unique")
        binding = self.candidate_prediction_binding
        if self.candidate_prediction_binding_required is True and binding is None:
            raise ValueError("prediction provenance requires its candidate prediction binding")
        if self.candidate_prediction_binding_required is False and binding is not None:
            raise ValueError("prediction provenance candidate binding requirement mismatch")
        if binding is not None and self.evaluation_receipt_sha256 != (
            binding.evaluation_receipt_sha256
        ):
            raise ValueError("prediction provenance evaluation receipt binding mismatch")
        if self.candidate_prediction_binding_required is True:
            if self.feature_recipe_sha256 is None or self.model_artifact_sha256 is None:
                raise ValueError("prediction provenance requires model and feature digests")
            if (
                binding is None
                or self.feature_recipe_ref != binding.feature_recipe_ref
                or self.feature_recipe_sha256 != binding.feature_recipe_sha256
                or self.model_artifact_ref != binding.model_artifact_ref
                or self.model_artifact_sha256 != binding.model_artifact_sha256
            ):
                raise ValueError("prediction provenance model or feature binding mismatch")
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
    prediction_provenance: MlPredictionProvenance | None = None
    prediction_provenance_sha256: str | None = None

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
        if self.prediction_provenance is not None:
            digest = durable_state_payload_sha256(
                self.prediction_provenance.model_dump(mode="json")
            )
            if self.prediction_provenance_sha256 != digest:
                raise ValueError("prediction provenance hash mismatch")
            binding = self.prediction_provenance.candidate_prediction_binding
            if binding is not None and (
                binding.candidate.candidate_ref != self.candidate_ref
                or binding.candidate.score != self.selection_score
                or binding.candidate.uncertainty != self.uncertainty
                or self.prediction_provenance.evaluation_receipt_sha256
                != binding.evaluation_receipt_sha256
            ):
                raise ValueError("candidate prediction proposal content mismatch")
        elif self.prediction_provenance_sha256 is not None:
            raise ValueError("prediction provenance content required")
        return self


class MlActiveLearningBridgeRequest(BaseModel):
    request_id: str
    training_preview: MlTrainingEvaluationPreview
    candidate_pool_ref: str
    benchmark_payload: dict[str, Any] = Field(min_length=1)
    acquisition_function: str
    selection_criteria: tuple[MlActiveLearningSelectionCriterion, ...] = Field(min_length=1)
    top_k: int = Field(gt=0)
    source_refs: list[str] = Field(default_factory=list)
    candidate_predictions: MlCandidatePredictionReceipt | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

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
        if self.candidate_predictions is not None:
            receipt = validate_ml_candidate_prediction_receipt(self.candidate_predictions)
            if (
                self.training_preview.prediction_evaluation != receipt.request.evaluation_receipt
                or self.candidate_pool_ref != receipt.request.candidate_pool_ref
                or self.benchmark_payload != receipt.benchmark_payload
                or self.acquisition_function != receipt.request.acquisition_function
                or len(self.selection_criteria) != 1
                or self.selection_criteria[0].score_field != "score"
                or self.selection_criteria[0].uncertainty_field != "uncertainty"
            ):
                raise ValueError(
                    "candidate prediction receipt differs from ranking context or scores"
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
    campaign_task_proposals: tuple[MlCampaignTaskProposal, ...] = Field(default_factory=tuple)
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
    # Reconstruct copied/nested models before deriving persistent proposals.
    request = MlActiveLearningBridgeRequest.model_validate_json(request.model_dump_json())
    if len(request.selection_criteria) != 1:
        raise ValueError("candidate ranking requires exactly one explicit selection criterion")
    criterion = request.selection_criteria[0]
    _validate_candidates(request.benchmark_payload, criterion)
    ranked_records = _ranked_candidate_records(
        request.benchmark_payload, request.top_k, criterion.score_field
    )
    ranked = [str(item["candidate_ref"]) for item in ranked_records if item.get("candidate_ref")]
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
        source_refs=list(
            dict.fromkeys(
                [
                    *request.source_refs,
                    *(
                        request.candidate_predictions.source_refs
                        if request.candidate_predictions
                        else ()
                    ),
                ]
            )
        ),
    )


def _ranked_candidates(payload: dict[str, Any], top_k: int) -> list[str]:
    return [
        str(item["candidate_ref"])
        for item in _ranked_candidate_records(payload, top_k)
        if item.get("candidate_ref")
    ]


def _ranked_candidate_records(
    payload: dict[str, Any], top_k: int, score_field: str = "score"
) -> list[dict[str, Any]]:
    candidates = list(payload.get("candidate_scores", []))
    ranked = sorted(
        candidates,
        key=lambda item: (-float(item[score_field]), str(item["candidate_ref"])),
    )
    return [dict(item) for item in ranked[:top_k] if item.get("candidate_ref")]


def _validate_candidates(
    payload: dict[str, Any], criterion: MlActiveLearningSelectionCriterion
) -> None:
    candidates = payload.get("candidate_scores", [])
    if not isinstance(candidates, list):
        raise ValueError("candidate_scores must be a list")
    seen: set[str] = set()
    for item in candidates:
        if not isinstance(item, dict):
            raise ValueError("candidate score must be an object")
        candidate = item.get("candidate_ref")
        if not isinstance(candidate, str) or not candidate.strip() or candidate in seen:
            raise ValueError("candidate_ref must be non-empty and unique")
        seen.add(candidate)
        for field in (criterion.score_field, criterion.uncertainty_field):
            # Missing uncertainty is an explainable blocked bridge, as before.
            if field == criterion.uncertainty_field and field not in item:
                continue
            value = item.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"candidate {field} must be finite numeric data")
            if field == criterion.uncertainty_field and value < 0:
                raise ValueError("candidate uncertainty must be non-negative")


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
        if any(criterion.uncertainty_field not in item for item in ranked_candidate_records):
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
            ),
            *(
                [
                    DomainRef(
                        ref_id=request.candidate_predictions.request.pool_artifact.artifact_id,
                        ref_type="artifact",
                    ),
                    DomainRef(
                        ref_id=request.candidate_predictions.request.prediction_artifact.artifact_id,
                        ref_type="artifact",
                    ),
                ]
                if request.candidate_predictions
                else []
            ),
        ],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        extraction_method="chem_compute_ml.build_ml_active_learning_bridge",
        confidence=(
            "imported_candidate_bytes_only"
            if request.candidate_predictions
            else "fixture_model_prediction"
        ),
        summary=(
            "Imported candidate files support proposal review only; inference unverified."
            if request.candidate_predictions
            else "ML fixture ranking can support proposal review only."
        ),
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
    training = request.training_preview
    provenance = MlPredictionProvenance(
        dataset_ref=training.dataset_ref,
        dataset_content_hash=training.dataset_content_hash,
        dataset_validation_sha256=training.dataset_validation_sha256,
        evaluation_receipt_sha256=(
            training.prediction_evaluation.receipt_sha256
            if training.prediction_evaluation is not None
            else None
        ),
        feature_recipe_ref=training.feature_recipe_ref,
        split_strategy_ref=training.split_strategy_ref,
        group_columns=training.group_columns,
        model_artifact_ref=training.model_output_contract.model_artifact_ref,
        model_family=training.model_family,
        model_output_contract_ref=training.model_output_contract.contract_id,
        training_profile_ref=training.training_profile_ref,
        training_preview_ref=training.preview_id,
        training_determinism_key=training.determinism_key,
        training_evidence_ref=training.metric_evidence_record.evidence_id,
        benchmark_id=str(request.benchmark_payload["benchmark_id"]),
        benchmark_payload_sha256=durable_state_payload_sha256(request.benchmark_payload),
        candidate_pool_ref=request.candidate_pool_ref,
        source_refs=tuple(sorted(set(request.source_refs + training.source_refs))),
    )
    proposals: list[MlCampaignTaskProposal] = []
    imported_records = (
        {item.candidate_ref: item for item in request.candidate_predictions.candidate_scores}
        if request.candidate_predictions
        else {}
    )
    for rank, item in enumerate(ranked_candidate_records, start=1):
        candidate_ref = str(item["candidate_ref"])
        uncertainty = float(item[criterion.uncertainty_field])
        selection_score = float(item[criterion.score_field])
        candidate_provenance = provenance
        if request.candidate_predictions is not None:
            evaluation_request = request.candidate_predictions.request.evaluation_receipt.request
            candidate_provenance = MlPredictionProvenance.model_validate(
                {
                    **provenance.model_dump(),
                    "feature_recipe_sha256": durable_state_payload_sha256(
                        evaluation_request.dataset_snapshot.feature_recipe.model_dump(mode="json")
                    ),
                    "model_artifact_sha256": evaluation_request.model_artifact.sha256,
                    "source_refs": tuple(
                        sorted(
                            set(
                                (
                                    *provenance.source_refs,
                                    *request.candidate_predictions.source_refs,
                                )
                            )
                        )
                    ),
                    "candidate_prediction_binding_required": True,
                    "candidate_prediction_binding": _candidate_binding(
                        request.candidate_predictions, imported_records[candidate_ref]
                    ),
                }
            )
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
                    *(
                        [
                            request.candidate_predictions.receipt_sha256,
                            request.candidate_predictions.request.pool_artifact.artifact_id,
                            request.candidate_predictions.request.prediction_artifact.artifact_id,
                        ]
                        if request.candidate_predictions
                        else []
                    ),
                ],
                required_next_actions=[
                    "create_campaign_task_after_review",
                    "bind_external_evaluation_authorization_before_resource_use",
                    "keep_model_registry_promotion_blocked",
                ],
                prediction_provenance=candidate_provenance,
                prediction_provenance_sha256=durable_state_payload_sha256(
                    candidate_provenance.model_dump(mode="json")
                ),
            )
        )
    return proposals
