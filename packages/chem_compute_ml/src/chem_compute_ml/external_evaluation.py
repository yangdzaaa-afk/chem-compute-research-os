"""ML external evaluation evidence ingestion.

This module provides contracts for ingesting external evaluation datasets, metrics,
failure cases, and rejection reasons into ML model evidence packages. It enforces
that model predictions cannot become accepted scientific claims by themselves and
requires independent validation for external release.

Key contracts:
- ExternalEvaluationDatasetRecord: External dataset with mandatory source_ref
- ExternalEvaluationMetricRecord: Metrics with uncertainty quantification
- ExternalEvaluationFailureCaseRecord: Recorded failure cases
- ExternalEvaluationRejectionRecord: Explicit claim rejections
- ExternalEvaluationPackage: Complete external evaluation evidence bundle

All external evaluation evidence remains at MODEL_PREDICTION level with
INTERNAL_REVIEW ceiling. External release requires independent experimental validation.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Literal, TypeGuard, cast

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalExecutionChain,
    CanonicalExecutionContext,
    ClaimEligibility,
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    ParsedResult,
    ParserReceipt,
    ProvenanceEvent,
    ProvenanceEventKind,
    QualificationResult,
    Quantity,
    QuantityKind,
    RunHandle,
    Severity,
    bind_parser_execution_chain,
    resolve_parser_execution_context,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_ml.task_families import (
    MlForbiddenSideEffectError,
    MlQualificationBoundaryError,
    require_non_empty,
)

_GENERALIZATION_GATE_ID = "ml.external_evaluation.generalization.v2"
_GENERALIZATION_PROFILE_REF = "method.ml.external-generalization.v2"
_CALIBRATION_GATE_ID = "ml.external_evaluation.calibration.v2"
_CALIBRATION_PROFILE_REF = "method.ml.external-calibration.v2"


class ExternalCalibrationEvidence(BaseModel):
    """Declared external summaries, not proof of a calibration fit or coverage.

    Classification ECE requires a source-bound binning/method protocol. Regression
    coverage uses supplied counts at one explicit nominal level and tolerance;
    it says nothing about interval width, conditional coverage or sampling error.
    """

    model_config = ConfigDict(extra="forbid", revalidate_instances="always")

    contract_version: Literal["chem_compute_ml.external_calibration.v1"] = (
        "chem_compute_ml.external_calibration.v1"
    )
    kind: Literal["classification_ece", "regression_interval_coverage"]
    dataset_id: str = Field(min_length=1)
    split_name: str = Field(min_length=1)
    sample_count: int = Field(strict=True, ge=1, le=2**53 - 1)
    method_profile_ref: str = Field(min_length=1)
    protocol_ref: str = Field(min_length=1)
    artifact_ref: str = Field(min_length=1)
    source_refs: tuple[str, ...] = Field(min_length=1)
    expected_calibration_error: float | None = None
    nominal_coverage: float | None = None
    covered_count: int | None = Field(default=None, strict=True, ge=0, le=2**53 - 1)
    max_absolute_coverage_error: float | None = None

    @field_validator(
        "expected_calibration_error",
        "nominal_coverage",
        "max_absolute_coverage_error",
        mode="before",
    )
    @classmethod
    def require_fraction(cls, value: object) -> object:
        if value is not None and (not _finite_scalar(value) or not 0 <= value <= 1):
            raise ValueError("calibration fractions must be finite numeric values in [0, 1]")
        return value

    @model_validator(mode="after")
    def require_applicable_summary(self) -> ExternalCalibrationEvidence:
        refs = (
            self.dataset_id,
            self.split_name,
            self.method_profile_ref,
            self.protocol_ref,
            self.artifact_ref,
            *self.source_refs,
        )
        if any(not value.strip() or value != value.strip() for value in refs):
            raise ValueError(
                "calibration references must be nonblank without surrounding whitespace"
            )
        if len(set(self.source_refs)) != len(self.source_refs):
            raise ValueError("calibration source_refs must be distinct")
        if self.kind == "classification_ece":
            if self.expected_calibration_error is None or any(
                value is not None
                for value in (
                    self.nominal_coverage,
                    self.covered_count,
                    self.max_absolute_coverage_error,
                )
            ):
                raise ValueError("classification_ece requires only its explicit ECE summary")
        elif (
            self.expected_calibration_error is not None
            or self.nominal_coverage is None
            or not 0 < self.nominal_coverage < 1
            or self.covered_count is None
            or self.covered_count > self.sample_count
            or self.max_absolute_coverage_error is None
        ):
            raise ValueError(
                "regression coverage requires nominal level, valid counts and tolerance"
            )
        return self


class ExternalEvaluationDatasetRecord(BaseModel):
    """External evaluation dataset record with mandatory provenance.

    Records external dataset used for model evaluation with content hash,
    distribution shift metrics, contamination checks, and source provenance.
    """

    dataset_id: str
    dataset_source_ref: str = Field(min_length=1)
    dataset_artifact_ref: str
    content_hash_algorithm: str = "sha256"
    content_hash: str
    row_count: int = Field(ge=1)
    feature_schema_hash: str
    split_name: str
    distribution_shift_metrics: dict[str, float] = Field(default_factory=dict)
    contamination_check_refs: tuple[str, ...] = Field(default_factory=tuple)
    source_quality_refs: tuple[str, ...] = Field(default_factory=tuple)
    provenance_refs: tuple[str, ...] = Field(min_length=1)
    registry_write_permitted: bool = False

    @field_validator("content_hash")
    @classmethod
    def validate_content_hash(cls, content_hash: str) -> str:
        if len(content_hash) != 64 or any(
            char not in "0123456789abcdefABCDEF" for char in content_hash
        ):
            raise ValueError("content_hash must be 64 hexadecimal characters for sha256")
        return content_hash.lower()

    @field_validator(
        "contamination_check_refs", "source_quality_refs", "provenance_refs", mode="before"
    )
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise TypeError("must be tuple")
        return value

    @model_validator(mode="after")
    def enforce_dataset_boundary(self) -> ExternalEvaluationDatasetRecord:
        require_non_empty(self.dataset_id, "dataset_id")
        require_non_empty(self.dataset_source_ref, "dataset_source_ref")
        require_non_empty(self.dataset_artifact_ref, "dataset_artifact_ref")
        require_non_empty(self.content_hash, "content_hash")
        require_non_empty(self.feature_schema_hash, "feature_schema_hash")
        require_non_empty(self.split_name, "split_name")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "External evaluation dataset record cannot permit registry writes"
            )
        return self


class ExternalEvaluationMetricRecord(BaseModel):
    """External evaluation metric record with uncertainty quantification.

    Records metrics from external evaluation with confidence intervals,
    statistical tests, and uncertainty quantification.
    """

    metric_id: str
    metric_name: str
    split_name: str
    observed_value: float
    confidence_interval: tuple[float, float] | None = None
    statistical_test_refs: tuple[str, ...] = Field(default_factory=tuple)
    baseline_comparison: dict[str, Any] | None = None
    uncertainty_quantification: dict[str, float] = Field(default_factory=dict)
    prediction_kind: Literal["classification_probability", "regression"] | None = None
    calibration_evidence: ExternalCalibrationEvidence | None = None
    evaluation_protocol_ref: str
    source_refs: tuple[str, ...] = Field(min_length=1)

    @field_validator("observed_value", mode="before")
    @classmethod
    def require_finite_observation(cls, value: object) -> object:
        if not _finite_scalar(value):
            raise ValueError("external observed_value requires a finite numeric value")
        return value

    @field_validator("statistical_test_refs", "source_refs", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise TypeError("must be tuple")
        return value

    @model_validator(mode="after")
    def enforce_metric_boundary(self) -> ExternalEvaluationMetricRecord:
        require_non_empty(self.metric_id, "metric_id")
        require_non_empty(self.metric_name, "metric_name")
        require_non_empty(self.split_name, "split_name")
        require_non_empty(self.evaluation_protocol_ref, "evaluation_protocol_ref")
        return self


class ExternalEvaluationFailureCaseRecord(BaseModel):
    """External evaluation failure case record.

    Records individual failure cases from external evaluation with
    predictions, ground truth, and failure analysis.
    """

    failure_case_id: str
    input_artifact_ref: str
    predicted_value: Any
    ground_truth_value: Any
    error_magnitude: float
    failure_category: str
    analysis_refs: tuple[str, ...] = Field(default_factory=tuple)
    source_refs: tuple[str, ...] = Field(min_length=1)

    @field_validator("analysis_refs", "source_refs", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise TypeError("must be tuple")
        return value

    @model_validator(mode="after")
    def enforce_failure_case_boundary(self) -> ExternalEvaluationFailureCaseRecord:
        require_non_empty(self.failure_case_id, "failure_case_id")
        require_non_empty(self.input_artifact_ref, "input_artifact_ref")
        require_non_empty(self.failure_category, "failure_category")
        return self


class ExternalEvaluationRejectionRecord(BaseModel):
    """External evaluation rejection record.

    Records explicit claim rejections with evidence-backed reasons.
    """

    rejection_id: str
    rejected_claim: str
    rejection_reason: str
    evidence_refs: tuple[str, ...] = Field(min_length=1)
    blocker_category: str
    source_refs: tuple[str, ...] = Field(min_length=1)

    @field_validator("evidence_refs", "source_refs", mode="before")
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise TypeError("must be tuple")
        return value

    @model_validator(mode="after")
    def enforce_rejection_boundary(self) -> ExternalEvaluationRejectionRecord:
        require_non_empty(self.rejection_id, "rejection_id")
        require_non_empty(self.rejected_claim, "rejected_claim")
        require_non_empty(self.rejection_reason, "rejection_reason")
        require_non_empty(self.blocker_category, "blocker_category")
        return self


class ExternalEvaluationPackage(BaseModel):
    """External evaluation evidence package.

    Complete evidence bundle for external model evaluation with datasets,
    metrics, failure cases, rejection records, and validation gates.

    Key boundaries:
    - Evidence level remains MODEL_PREDICTION
    - Claim eligibility ceiling capped at INTERNAL_REVIEW
    - Cannot support external release without independent validation
    - All datasets must have source_ref
    """

    evaluation_package_id: str
    model_registry_package_ref: str
    evaluation_datasets: tuple[ExternalEvaluationDatasetRecord, ...] = Field(min_length=1)
    evaluation_metrics: tuple[ExternalEvaluationMetricRecord, ...] = Field(min_length=1)
    failure_cases: tuple[ExternalEvaluationFailureCaseRecord, ...] = Field(default_factory=tuple)
    rejection_records: tuple[ExternalEvaluationRejectionRecord, ...] = Field(default_factory=tuple)

    dataset_provenance_gate: GateResult
    distribution_shift_gate: GateResult
    contamination_check_gate: GateResult
    generalization_gate: GateResult
    calibration_gate: GateResult

    evidence_level: EvidenceLevel = EvidenceLevel.MODEL_PREDICTION
    claim_eligibility_ceiling: ClaimEligibility = ClaimEligibility.INTERNAL_REVIEW
    external_evaluation_collected: bool = True
    external_evaluation_qualified: bool

    can_support_external_release: bool = False
    registry_promotion_permitted: bool = False

    limitations: tuple[str, ...]
    blockers: tuple[str, ...]
    next_actions: tuple[str, ...]

    @field_validator(
        "evaluation_datasets",
        "evaluation_metrics",
        "failure_cases",
        "rejection_records",
        "limitations",
        "blockers",
        "next_actions",
        mode="before",
    )
    @classmethod
    def require_immutable_tuples(cls, value: object) -> object:
        if not isinstance(value, tuple):
            if isinstance(value, list):
                return tuple(value)
            raise TypeError("must be tuple")
        return value

    @model_validator(mode="after")
    def enforce_qualification_boundary(self) -> ExternalEvaluationPackage:
        require_non_empty(self.evaluation_package_id, "evaluation_package_id")
        require_non_empty(self.model_registry_package_ref, "model_registry_package_ref")

        for dataset in self.evaluation_datasets:
            if not dataset.dataset_source_ref:
                raise ValueError("外部评估数据集必须有 source_ref")

        if self.evidence_level != EvidenceLevel.MODEL_PREDICTION:
            raise MlQualificationBoundaryError(
                "External evaluation evidence must remain MODEL_PREDICTION level"
            )

        if self.claim_eligibility_ceiling != ClaimEligibility.INTERNAL_REVIEW:
            raise MlQualificationBoundaryError(
                "External evaluation ceiling cannot exceed INTERNAL_REVIEW"
            )

        if not self.external_evaluation_collected:
            raise ValueError("external_evaluation_collected must be True")

        if self.can_support_external_release:
            raise MlForbiddenSideEffectError(
                "External evaluation cannot support external release without independent validation"
            )

        if self.registry_promotion_permitted:
            raise MlForbiddenSideEffectError("External evaluation cannot permit registry promotion")

        gate = self.generalization_gate
        threshold = gate.metrics.get("max_performance_drop")
        if (
            gate.gate_id != _GENERALIZATION_GATE_ID
            or threshold is None
            or threshold.kind != QuantityKind.DIMENSIONLESS
            or threshold.unit != "1"
        ):
            raise ValueError(
                "rebuild legacy generalization evidence with explicit direction and v2 profile"
            )
        current = build_generalization_gate(
            list(self.evaluation_metrics), max_performance_drop=cast(float, threshold.value)
        )
        if gate != current:
            raise ValueError("external generalization gate derived content drift")
        calibration = self.calibration_gate
        calibration_limit = calibration.metrics.get("max_calibration_error")
        if (
            calibration.gate_id != _CALIBRATION_GATE_ID
            or calibration_limit is None
            or calibration_limit.kind != QuantityKind.DIMENSIONLESS
            or calibration_limit.unit != "1"
        ):
            raise ValueError(
                "rebuild legacy calibration evidence with explicit applicability and v2 profile"
            )
        expected_calibration = build_calibration_gate(
            list(self.evaluation_metrics),
            max_calibration_error=cast(float, calibration_limit.value),
        )
        if calibration != expected_calibration:
            raise ValueError("external calibration gate derived content drift")
        datasets = {dataset.dataset_id: dataset for dataset in self.evaluation_datasets}
        if len(datasets) != len(self.evaluation_datasets):
            raise ValueError("external calibration dataset identities must be distinct")
        for metric in self.evaluation_metrics:
            supplied = metric.calibration_evidence
            if supplied is None:
                continue
            evidence = ExternalCalibrationEvidence.model_validate(supplied)
            matched = datasets.get(evidence.dataset_id)
            if (
                matched is None
                or evidence.split_name != metric.split_name
                or evidence.split_name != matched.split_name
                or evidence.sample_count != matched.row_count
            ):
                raise ValueError(
                    "external calibration dataset, split or full sample count mismatch"
                )
        gates = (
            self.dataset_provenance_gate,
            self.distribution_shift_gate,
            self.contamination_check_gate,
            gate,
            self.calibration_gate,
        )
        if self.external_evaluation_qualified != all(g.status == GateStatus.PASS for g in gates):
            raise ValueError("external evaluation qualification does not match gate statuses")
        if self.blockers != tuple(blocker for g in gates for blocker in g.blockers):
            raise ValueError("external evaluation blockers do not match gate evidence")
        return self


class MlExternalEvaluationParsedPackage(BaseModel):
    """Source-bound ML evaluation package for the canonical result chain."""

    parsed_result: ParsedResult
    parser_quality_gate: GateResult
    provenance_event: ProvenanceEvent
    evidence_record: EvidenceRecord
    parser_receipt: ParserReceipt
    qualification_result: QualificationResult
    canonical_execution_chain: CanonicalExecutionChain | None = None


def parse_external_evaluation_package(
    *,
    task_id: str,
    artifact: ArtifactReceipt,
    evaluation: ExternalEvaluationPackage,
    evaluation_artifact: ArtifactReceipt | None = None,
    canonical_execution_context: CanonicalExecutionContext | None = None,
    run_handle: RunHandle | None = None,
) -> MlExternalEvaluationParsedPackage:
    """Bind an external evaluation artifact to the shared parser/qualification chain.

    The evaluation package is already structured evidence; this adapter does not
    claim to run a model or independently validate scientific behavior.
    """
    # Check native count/fraction types before JSON serialization can normalize
    # a copied boolean integer to 0/1. The full JSON replay below stays in place.
    for metric in evaluation.evaluation_metrics:
        if metric.calibration_evidence is not None:
            ExternalCalibrationEvidence.model_validate(metric.calibration_evidence)
    evaluation = ExternalEvaluationPackage.model_validate_json(evaluation.model_dump_json())
    canonical_execution_context = resolve_parser_execution_context(
        task_id=task_id,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    dataset_artifact_ids = {item.dataset_artifact_ref for item in evaluation.evaluation_datasets}
    if artifact.artifact_id not in dataset_artifact_ids:
        raise ValueError("ML evaluation artifact must be referenced by an evaluation dataset")
    matching_datasets = [
        item
        for item in evaluation.evaluation_datasets
        if item.dataset_artifact_ref == artifact.artifact_id
    ]
    if len(matching_datasets) != 1 or (
        matching_datasets[0].content_hash_algorithm != "sha256"
        or matching_datasets[0].content_hash != artifact.sha256
    ):
        raise ValueError("ML evaluation dataset hash must match the source artifact")
    source_artifacts = [artifact]
    if evaluation_artifact is not None:
        source_artifacts.append(evaluation_artifact)
    artifact_ids = [item.artifact_id for item in source_artifacts]
    artifact_refs = [DomainRef(ref_id=item, ref_type="artifact") for item in artifact_ids]
    evaluation_sha256 = hashlib.sha256(
        json.dumps(
            evaluation.model_dump(mode="json"),
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()

    parsed_result = ParsedResult(
        task_id=task_id,
        parser_id="ml.external_evaluation.package_parser.v1",
        data={
            "evaluation_package_id": evaluation.evaluation_package_id,
            "evaluation_package_sha256": evaluation_sha256,
            "model_registry_package_ref": evaluation.model_registry_package_ref,
            "dataset_count": len(evaluation.evaluation_datasets),
            "metric_count": len(evaluation.evaluation_metrics),
            "external_evaluation_qualified": evaluation.external_evaluation_qualified,
            "blockers": list(evaluation.blockers),
            "evidence_level": evaluation.evidence_level.value,
            "claim_eligibility_ceiling": evaluation.claim_eligibility_ceiling.value,
        },
        artifact_refs=artifact_ids,
    )
    gate_status = GateStatus.PASS if not evaluation.blockers else GateStatus.BLOCKED
    gate = GateResult(
        gate_id=f"ml.external_evaluation.parser_quality.{task_id}",
        status=gate_status,
        severity=Severity.INFO if gate_status == GateStatus.PASS else Severity.HIGH,
        message=(
            "ML external evaluation package is source-bound and structurally complete."
            if gate_status == GateStatus.PASS
            else "ML external evaluation package carries unresolved validation blockers."
        ),
        evidence_refs=artifact_ids,
        blockers=list(evaluation.blockers),
        recommendations=list(evaluation.next_actions),
    )
    provenance = ProvenanceEvent(
        event_id=f"provenance.{task_id}.ml-external-evaluation.package-parse",
        kind=ProvenanceEventKind.RESULT_PARSED,
        task_ref=DomainRef(ref_id=task_id, ref_type="calculation_task"),
        artifact_refs=artifact_refs,
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        metadata={
            "parser_id": parsed_result.parser_id,
            "evaluation_package_id": evaluation.evaluation_package_id,
            "source_bound": True,
            "qualification_ceiling": evaluation.claim_eligibility_ceiling.value,
        },
    )
    evidence = EvidenceRecord(
        evidence_id=f"evidence.{task_id}.ml-external-evaluation.package-parse",
        level=evaluation.evidence_level,
        claim_eligibility=evaluation.claim_eligibility_ceiling,
        artifact_refs=artifact_refs,
        # Pydantic coerces declared role strings to ArtifactRole on validation.
        artifact_roles=cast(list[ArtifactRole], [item.role for item in source_artifacts]),
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")],
        extraction_method=parsed_result.parser_id,
        confidence="external_evaluation_package",
        summary="ML external evaluation package was bound to a source artifact.",
        limitations=[
            *evaluation.limitations,
            "package binding is not an independent model run",
            "scientific claims remain prohibited",
        ],
        metadata={"evaluation_package_id": evaluation.evaluation_package_id},
    )
    parser_receipt = ParserReceipt.from_parsed_result(
        engine=EngineFamily.ML,
        parsed_result=parsed_result,
        canonical_execution_context=canonical_execution_context,
        artifact_refs=artifact_refs,
        source_artifacts=source_artifacts,
        evidence_ref=evidence.ref(),
        gate_ref=DomainRef(ref_id=gate.gate_id, ref_type="gate_result"),
        provenance_ref=DomainRef(ref_id=provenance.event_id, ref_type="provenance_event"),
        evidence_level=evidence.level,
        claim_eligibility_ceiling=evidence.claim_eligibility,
        status=gate.status,
        limitations=evidence.limitations,
    )
    qualification = QualificationResult.issue(
        parser_receipt=parser_receipt,
        qualification_gate_refs=[
            DomainRef(ref_id=gate.gate_id, ref_type="gate_result"),
            *[
                DomainRef(ref_id=item.gate_id, ref_type="gate_result")
                for item in (
                    evaluation.dataset_provenance_gate,
                    evaluation.distribution_shift_gate,
                    evaluation.contamination_check_gate,
                    evaluation.generalization_gate,
                    evaluation.calibration_gate,
                )
            ],
        ],
        evidence_ref=evidence.ref(),
        evidence_level=evidence.level,
        claim_eligibility_ceiling=evidence.claim_eligibility,
        status=gate_status,
        limitations=[*evidence.limitations, "scientific qualification was not performed"],
    )
    canonical_execution_chain = bind_parser_execution_chain(
        task_id=task_id,
        parser_receipt=parser_receipt,
        qualification_result=qualification,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    return MlExternalEvaluationParsedPackage(
        parsed_result=parsed_result,
        parser_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
        parser_receipt=parser_receipt,
        qualification_result=qualification,
        canonical_execution_chain=canonical_execution_chain,
    )


def build_dataset_provenance_gate(
    evaluation_datasets: list[ExternalEvaluationDatasetRecord],
) -> GateResult:
    """Build dataset provenance validation gate.

    Validates that all external datasets have source_ref, content_hash,
    and provenance_refs.
    """
    blockers: list[str] = []

    for dataset in evaluation_datasets:
        if not dataset.dataset_source_ref:
            blockers.append(f"dataset_{dataset.dataset_id}_missing_source_ref")
        if not dataset.content_hash:
            blockers.append(f"dataset_{dataset.dataset_id}_missing_content_hash")
        if not dataset.provenance_refs:
            blockers.append(f"dataset_{dataset.dataset_id}_missing_provenance_refs")

    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    return GateResult(
        gate_id="ml.external_evaluation.dataset_provenance",
        status=status,
        severity=Severity.HIGH if status == GateStatus.BLOCKED else Severity.INFO,
        message=(
            "All external evaluation datasets have complete provenance."
            if status == GateStatus.PASS
            else "Some external evaluation datasets are missing provenance."
        ),
        evidence_refs=[dataset.dataset_artifact_ref for dataset in evaluation_datasets],
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else ["provide source_ref and provenance_refs for all external datasets"]
        ),
    )


def build_distribution_shift_gate(
    evaluation_datasets: list[ExternalEvaluationDatasetRecord],
    max_kl_divergence: float = 1.0,
) -> GateResult:
    """Build distribution shift validation gate.

    Checks distribution shift metrics against thresholds.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    for dataset in evaluation_datasets:
        kl_div = dataset.distribution_shift_metrics.get("kl_divergence")
        if kl_div is not None:
            if kl_div > max_kl_divergence:
                blockers.append(
                    f"dataset_{dataset.dataset_id}_distribution_shift_exceeds_threshold"
                )
            elif kl_div > max_kl_divergence * 0.7:
                warnings.append(
                    f"dataset_{dataset.dataset_id}_distribution_shift_approaching_threshold"
                )

    if blockers:
        status = GateStatus.BLOCKED
    elif warnings:
        status = GateStatus.WARN
    else:
        status = GateStatus.PASS

    return GateResult(
        gate_id="ml.external_evaluation.distribution_shift",
        status=status,
        severity=Severity.HIGH if status == GateStatus.BLOCKED else Severity.MEDIUM,
        message=(
            "Distribution shift within acceptable range."
            if status == GateStatus.PASS
            else "Distribution shift detected in external evaluation datasets."
        ),
        evidence_refs=[dataset.dataset_artifact_ref for dataset in evaluation_datasets],
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else ["review distribution shift metrics and retrain model on broader data"]
        ),
    )


def build_contamination_check_gate(
    evaluation_datasets: list[ExternalEvaluationDatasetRecord],
) -> GateResult:
    """Build contamination check validation gate.

    Ensures no train-test leakage in external evaluation datasets.
    """
    blockers: list[str] = []

    for dataset in evaluation_datasets:
        if not dataset.contamination_check_refs:
            blockers.append(f"dataset_{dataset.dataset_id}_missing_contamination_check")

    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    return GateResult(
        gate_id="ml.external_evaluation.contamination_check",
        status=status,
        severity=Severity.CRITICAL if status == GateStatus.BLOCKED else Severity.INFO,
        message=(
            "No train-test contamination detected."
            if status == GateStatus.PASS
            else "Missing contamination checks for external datasets."
        ),
        evidence_refs=[
            ref for dataset in evaluation_datasets for ref in dataset.contamination_check_refs
        ],
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else ["perform train-test overlap checks before external evaluation"]
        ),
    )


def _finite_scalar(value: object) -> TypeGuard[int | float]:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def build_generalization_gate(
    evaluation_metrics: list[ExternalEvaluationMetricRecord],
    max_performance_drop: float = 0.15,
) -> GateResult:
    """Compare supplied observations with an explicitly directed baseline.

    Profile method.ml.external-generalization.v2 preserves the historical
    threshold and warning fraction; these are not calibrated for any system.
    A zero baseline cannot define relative degradation and requires a separate
    absolute-error policy. Missing evidence never implies acceptable transfer.
    """
    if not _finite_scalar(max_performance_drop) or max_performance_drop < 0:
        raise ValueError("max_performance_drop must be a finite nonnegative number")
    blockers: list[str] = []
    warnings: list[str] = []
    observations = {
        "max_performance_drop": Quantity(
            kind=QuantityKind.DIMENSIONLESS, value=max_performance_drop, unit="1"
        ),
        "warning_fraction": Quantity(kind=QuantityKind.DIMENSIONLESS, value=0.7, unit="1"),
    }
    if not evaluation_metrics:
        blockers.append("generalization_evaluation_metrics_missing")
    metric_ids = set()
    for metric in evaluation_metrics:
        prefix = f"metric_{metric.metric_name}"
        if metric.metric_id in metric_ids:
            blockers.append(f"{prefix}_duplicate_metric_identity")
            continue
        metric_ids.add(metric.metric_id)
        baseline = metric.baseline_comparison
        if not isinstance(baseline, dict) or "internal_validation_value" not in baseline:
            blockers.append(f"{prefix}_missing_baseline")
            continue
        direction = baseline.get("direction")
        if direction not in ("higher_is_better", "lower_is_better"):
            blockers.append(f"{prefix}_explicit_metric_direction_required")
            continue
        internal = baseline["internal_validation_value"]
        external = metric.observed_value
        if not _finite_scalar(internal) or not _finite_scalar(external):
            blockers.append(f"{prefix}_finite_numeric_comparison_required")
            continue
        if internal == 0:
            blockers.append(f"{prefix}_zero_baseline_relative_drop_undefined")
            continue
        internal, external = float(internal), float(external)
        degradation = (
            internal - external if direction == "higher_is_better" else external - internal
        )
        relative_drop = degradation / abs(internal)
        if not math.isfinite(relative_drop):
            blockers.append(f"{prefix}_nonfinite_relative_drop")
            continue
        observations[f"relative_drop.{metric.metric_id}"] = Quantity(
            kind=QuantityKind.DIMENSIONLESS, value=relative_drop, unit="1"
        )
        if relative_drop > max_performance_drop:
            blockers.append(f"{prefix}_generalization_gap_exceeds_threshold")
        elif relative_drop > max_performance_drop * 0.7:
            warnings.append(f"{prefix}_generalization_gap_approaching_threshold")

    status = GateStatus.BLOCKED if blockers else GateStatus.WARN if warnings else GateStatus.PASS
    return GateResult(
        gate_id=_GENERALIZATION_GATE_ID,
        status=status,
        severity=Severity.HIGH if status == GateStatus.BLOCKED else Severity.MEDIUM,
        message=(
            "Supplied comparisons satisfy the declared relative-degradation check."
            if status == GateStatus.PASS
            else "External generalization comparisons are incomplete, invalid or exceed the limit."
            if status == GateStatus.BLOCKED
            else "Supplied comparisons approach the declared relative-degradation limit."
        ),
        evidence_refs=list(
            dict.fromkeys(
                [
                    _GENERALIZATION_PROFILE_REF,
                    *[metric.evaluation_protocol_ref for metric in evaluation_metrics],
                    *[ref for metric in evaluation_metrics for ref in metric.source_refs],
                ]
            )
        ),
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else [
                "supply complete directed comparisons and review the flagged generalization limits"
            ]
        ),
        metrics=observations,
    )


def build_calibration_gate(
    evaluation_metrics: list[ExternalEvaluationMetricRecord],
    max_calibration_error: float = 0.1,
) -> GateResult:
    """Check explicitly applicable, source-bound calibration summaries.

    The historical ECE limit applies only to declared classification probabilities.
    Regression coverage always requires its own declared nominal level and limit.
    No model, calibrator, sample independence or interval file is verified here.
    """
    if not _finite_scalar(max_calibration_error) or not 0 <= max_calibration_error <= 1:
        raise ValueError("max_calibration_error must be a finite numeric value in [0, 1]")
    blockers: list[str] = []
    observations = {
        "max_calibration_error": Quantity(
            kind=QuantityKind.DIMENSIONLESS, value=max_calibration_error, unit="1"
        )
    }
    evidence_refs = [_CALIBRATION_PROFILE_REF]
    metric_ids: set[str] = set()
    if not evaluation_metrics:
        blockers.append("calibration_evaluation_metrics_missing")
    for metric in evaluation_metrics:
        prefix = f"metric_{metric.metric_name}"
        evidence_refs.extend([metric.evaluation_protocol_ref, *metric.source_refs])
        if metric.metric_id in metric_ids:
            blockers.append(f"{prefix}_duplicate_metric_identity")
            continue
        metric_ids.add(metric.metric_id)
        supplied = metric.calibration_evidence
        if supplied is None:
            blockers.append(f"{prefix}_explicit_calibration_evidence_required")
            continue
        try:
            evidence = ExternalCalibrationEvidence.model_validate(supplied)
        except (AttributeError, ValueError):
            blockers.append(f"{prefix}_invalid_calibration_evidence")
            continue
        evidence_refs.extend(
            [
                evidence.dataset_id,
                evidence.method_profile_ref,
                evidence.protocol_ref,
                evidence.artifact_ref,
                *evidence.source_refs,
            ]
        )
        expected_kind = (
            "classification_probability" if evidence.kind == "classification_ece" else "regression"
        )
        if metric.prediction_kind != expected_kind or evidence.split_name != metric.split_name:
            blockers.append(f"{prefix}_calibration_applicability_or_split_mismatch")
            continue
        legacy_ece = metric.uncertainty_quantification.get("expected_calibration_error")
        if "expected_calibration_error" in metric.uncertainty_quantification and (
            not _finite_scalar(legacy_ece)
            or evidence.kind != "classification_ece"
            or legacy_ece != evidence.expected_calibration_error
        ):
            blockers.append(f"{prefix}_conflicting_legacy_calibration_summary")
            continue
        error: float
        limit: float
        if evidence.kind == "classification_ece":
            # The evidence validator requires these fields for each kind.
            if evidence.expected_calibration_error is None:
                raise ValueError("classification calibration requires expected_calibration_error")
            error = evidence.expected_calibration_error
            limit = max_calibration_error
        else:
            nominal = evidence.nominal_coverage
            covered_count = evidence.covered_count
            max_coverage_error = evidence.max_absolute_coverage_error
            if nominal is None or covered_count is None or max_coverage_error is None:
                raise ValueError("regression calibration requires complete coverage evidence")
            coverage = covered_count / evidence.sample_count
            error = abs(coverage - nominal)
            limit = max_coverage_error
            observations[f"empirical_coverage.{metric.metric_id}"] = Quantity(
                kind=QuantityKind.DIMENSIONLESS, value=coverage, unit="1"
            )
            observations[f"nominal_coverage.{metric.metric_id}"] = Quantity(
                kind=QuantityKind.DIMENSIONLESS, value=nominal, unit="1"
            )
        for name, value in (
            ("calibration_error", error),
            ("calibration_limit", limit),
            ("sample_count", evidence.sample_count),
        ):
            observations[f"{name}.{metric.metric_id}"] = Quantity(
                kind=QuantityKind.DIMENSIONLESS, value=value, unit="1"
            )
        if error > limit:
            blockers.append(f"{prefix}_calibration_error_exceeds_threshold")

    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    return GateResult(
        gate_id=_CALIBRATION_GATE_ID,
        status=status,
        severity=Severity.HIGH if status == GateStatus.BLOCKED else Severity.INFO,
        message=(
            "Supplied calibration summaries satisfy their declared comparison limits."
            if status == GateStatus.PASS
            else "Calibration evidence is missing, invalid, inapplicable or exceeds a declared limit."
        ),
        evidence_refs=list(dict.fromkeys(evidence_refs)),
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else ["supply independent held-out evidence with the applicable calibration protocol"]
        ),
        metrics=observations,
    )


def build_external_evaluation_package(
    model_registry_package_ref: str,
    evaluation_datasets: list[ExternalEvaluationDatasetRecord],
    evaluation_metrics: list[ExternalEvaluationMetricRecord],
    failure_cases: list[ExternalEvaluationFailureCaseRecord] | None = None,
    rejection_records: list[ExternalEvaluationRejectionRecord] | None = None,
) -> ExternalEvaluationPackage:
    """Build external evaluation evidence package.

    Constructs complete external evaluation package with all validation gates
    and derived qualification status.

    Args:
        model_registry_package_ref: Reference to associated model registry package
        evaluation_datasets: External evaluation datasets with provenance
        evaluation_metrics: Metrics from external evaluation
        failure_cases: Optional recorded failure cases
        rejection_records: Optional explicit claim rejections

    Returns:
        Complete ExternalEvaluationPackage with all gates and boundaries
    """
    if failure_cases is None:
        failure_cases = []
    if rejection_records is None:
        rejection_records = []

    # Build all validation gates
    dataset_provenance_gate = build_dataset_provenance_gate(evaluation_datasets)
    distribution_shift_gate = build_distribution_shift_gate(evaluation_datasets)
    contamination_check_gate = build_contamination_check_gate(evaluation_datasets)
    generalization_gate = build_generalization_gate(evaluation_metrics)
    calibration_gate = build_calibration_gate(evaluation_metrics)

    # Accumulate blockers from all gates
    all_gates = [
        dataset_provenance_gate,
        distribution_shift_gate,
        contamination_check_gate,
        generalization_gate,
        calibration_gate,
    ]
    blockers = [blocker for gate in all_gates for blocker in gate.blockers]

    # Derive external_evaluation_qualified status
    external_evaluation_qualified = all(gate.status == GateStatus.PASS for gate in all_gates)

    # Build limitations list
    limitations = [
        "外部评估不能将模型预测提升为被接受的科学声明",
        "MODEL_PREDICTION 证据级别限制 claim_eligibility 为 INTERNAL_REVIEW",
        "需要独立的实验验证才能支持 EXTERNAL_RELEASE",
    ]

    if not external_evaluation_qualified:
        limitations.append("外部评估验证门禁未通过，不能用于注册晋升")  # noqa: RUF001

    if rejection_records:
        limitations.append(
            f"{len(rejection_records)} explicit claims rejected by external evaluation"
        )

    # Build next_actions list
    next_actions = []
    if external_evaluation_qualified:
        next_actions.extend(
            [
                "bind_external_evaluation_to_model_registry_package",
                "create_model_qualification_review_task",
                "document_evaluation_protocol_and_results",
            ]
        )
    else:
        next_actions.extend(
            [
                "address_external_evaluation_blockers",
                "re_run_external_evaluation_after_fixes",
                "review_model_architecture_and_training_data",
            ]
        )

    evaluation_package_id = f"ext_eval.{model_registry_package_ref}.001"

    return ExternalEvaluationPackage(
        evaluation_package_id=evaluation_package_id,
        model_registry_package_ref=model_registry_package_ref,
        evaluation_datasets=tuple(evaluation_datasets),
        evaluation_metrics=tuple(evaluation_metrics),
        failure_cases=tuple(failure_cases),
        rejection_records=tuple(rejection_records),
        dataset_provenance_gate=dataset_provenance_gate,
        distribution_shift_gate=distribution_shift_gate,
        contamination_check_gate=contamination_check_gate,
        generalization_gate=generalization_gate,
        calibration_gate=calibration_gate,
        evidence_level=EvidenceLevel.MODEL_PREDICTION,
        claim_eligibility_ceiling=ClaimEligibility.INTERNAL_REVIEW,
        external_evaluation_collected=True,
        external_evaluation_qualified=external_evaluation_qualified,
        can_support_external_release=False,
        registry_promotion_permitted=False,
        limitations=tuple(limitations),
        blockers=tuple(blockers),
        next_actions=tuple(next_actions),
    )
