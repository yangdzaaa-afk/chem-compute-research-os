from __future__ import annotations

import hashlib
import json
from typing import Any

from chem_compute_core.contracts import ClaimEligibility, DomainRef, EvidenceLevel, EvidenceRecord
from pydantic import BaseModel, Field, field_validator, model_validator

from chem_compute_ml.input_objects import MlInputObjectPreview
from chem_compute_ml.task_families import (
    FORBIDDEN_OUTPUTS,
    FORBIDDEN_SIDE_EFFECTS,
    MlForbiddenSideEffectError,
    MlQualificationBoundaryError,
    require_non_empty,
    require_non_empty_list,
)

METRIC_DIRECTIONS = {"lower_is_better", "higher_is_better"}
STOP_CONDITION_KINDS = {"walltime_limit", "max_epochs", "metric_threshold"}
STOP_CONDITION_OPERATORS = {"<=", ">="}


class MlTrainingResourceProfile(BaseModel):
    profile_id: str
    runner_kind: str
    cpu_cores: int = Field(gt=0)
    memory_gb: float = Field(gt=0)
    max_walltime_minutes: int = Field(gt=0)
    max_train_rows: int = Field(gt=0)
    max_validation_rows: int = Field(gt=0)
    random_seed: int = Field(ge=0)
    remote_execution_permitted: bool = False
    side_effect_level: str = "P0"

    @model_validator(mode="after")
    def validate_profile(self) -> MlTrainingResourceProfile:
        require_non_empty(self.profile_id, "profile_id")
        require_non_empty(self.runner_kind, "runner_kind")
        if self.runner_kind != "local_small_run":
            raise MlForbiddenSideEffectError(
                "ML training package only supports local_small_run resource profiles"
            )
        if self.remote_execution_permitted:
            raise MlForbiddenSideEffectError(
                "ML training package cannot permit remote execution"
            )
        if self.side_effect_level != "P0":
            raise MlForbiddenSideEffectError(
                "ML training resource profile must stay at P0"
            )
        return self


class MlTrainingStopCondition(BaseModel):
    condition_id: str
    kind: str
    metric_name: str | None = None
    operator: str | None = None
    threshold: float | None = None
    max_epochs: int | None = Field(default=None, gt=0)
    max_walltime_minutes: int | None = Field(default=None, gt=0)
    reason: str

    @model_validator(mode="after")
    def validate_condition(self) -> MlTrainingStopCondition:
        require_non_empty(self.condition_id, "condition_id")
        require_non_empty(self.kind, "kind")
        require_non_empty(self.reason, "reason")
        if self.kind not in STOP_CONDITION_KINDS:
            raise MlQualificationBoundaryError(
                f"unsupported ML stop condition kind: {self.kind}"
            )
        if self.kind == "walltime_limit" and self.max_walltime_minutes is None:
            raise MlQualificationBoundaryError(
                "walltime_limit stop conditions require max_walltime_minutes"
            )
        if self.kind == "max_epochs" and self.max_epochs is None:
            raise MlQualificationBoundaryError(
                "max_epochs stop conditions require max_epochs"
            )
        if self.kind == "metric_threshold":
            if not self.metric_name:
                raise MlQualificationBoundaryError(
                    "metric_threshold stop conditions require metric_name"
                )
            if self.operator not in STOP_CONDITION_OPERATORS:
                raise MlQualificationBoundaryError(
                    "metric_threshold stop conditions require <= or >="
                )
            if self.threshold is None:
                raise MlQualificationBoundaryError(
                    "metric_threshold stop conditions require threshold"
                )
        return self


class MlModelOutputContract(BaseModel):
    contract_id: str
    model_artifact_ref: str
    prediction_schema: dict[str, str] = Field(min_length=1)
    target_column: str
    feature_columns: tuple[str, ...] = Field(min_length=1)
    serialization_format: str
    registry_write_permitted: bool = False
    claim_release_permitted: bool = False

    @field_validator("feature_columns", mode="before")
    @classmethod
    def require_immutable_feature_columns(cls, value: object) -> object:
        if not isinstance(value, tuple):
            raise MlQualificationBoundaryError(
                "model output contract feature_columns must be an immutable tuple"
            )
        return value

    @model_validator(mode="after")
    def validate_contract(self) -> MlModelOutputContract:
        require_non_empty(self.contract_id, "contract_id")
        require_non_empty(self.model_artifact_ref, "model_artifact_ref")
        require_non_empty(self.target_column, "target_column")
        require_non_empty(self.serialization_format, "serialization_format")
        if self.registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "ML model output contract cannot permit registry writes"
            )
        if self.claim_release_permitted:
            raise MlForbiddenSideEffectError(
                "ML model output contract cannot permit claim release"
            )
        return self


class MlMetricEvidence(BaseModel):
    evidence_id: str
    metric_name: str
    split_name: str
    observed_value: float
    target_value: float | None = None
    direction: str | None = None
    meets_target: bool | None = None
    source_ref: str
    deterministic: bool = True

    @model_validator(mode="after")
    def validate_metric_evidence(self) -> MlMetricEvidence:
        require_non_empty(self.evidence_id, "evidence_id")
        require_non_empty(self.metric_name, "metric_name")
        require_non_empty(self.split_name, "split_name")
        require_non_empty(self.source_ref, "source_ref")
        if self.direction is not None and self.direction not in METRIC_DIRECTIONS:
            raise MlQualificationBoundaryError(
                f"unsupported metric direction: {self.direction}"
            )
        if self.target_value is not None and self.direction is None:
            raise MlQualificationBoundaryError(
                "metric evidence with a target requires an explicit direction"
            )
        if self.deterministic is not True:
            raise MlQualificationBoundaryError("metric evidence must be deterministic")
        return self


class MlTrainingEvaluationPreviewRequest(BaseModel):
    request_id: str
    input_preview: MlInputObjectPreview
    model_family: str
    training_profile_ref: str
    metrics: list[str] = Field(min_length=1)
    metric_results: dict[str, float] = Field(min_length=1)
    metric_directions: dict[str, str] = Field(default_factory=dict)
    benchmark_metric_targets: dict[str, float] = Field(default_factory=dict)
    resource_profile: MlTrainingResourceProfile
    stop_conditions: tuple[MlTrainingStopCondition, ...] = Field(min_length=1)
    model_output_contract: MlModelOutputContract
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MlTrainingEvaluationPreviewRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.model_family, "model_family")
        require_non_empty(self.training_profile_ref, "training_profile_ref")
        require_non_empty_list(self.metrics, "metrics")
        metric_names = set(self.metrics)
        result_names = set(self.metric_results)
        if result_names != metric_names:
            raise MlQualificationBoundaryError(
                "ML training package requires one metric result for each requested metric"
            )
        unknown_target_names = set(self.benchmark_metric_targets) - metric_names
        if unknown_target_names:
            raise MlQualificationBoundaryError(
                "benchmark metric targets must reference requested metrics"
            )
        unknown_direction_names = set(self.metric_directions) - metric_names
        if unknown_direction_names:
            raise MlQualificationBoundaryError(
                "metric directions must reference requested metrics"
            )
        for metric_name in self.benchmark_metric_targets:
            if self.metric_directions.get(metric_name) not in METRIC_DIRECTIONS:
                raise MlQualificationBoundaryError(
                    "metric targets require explicit lower_is_better or higher_is_better direction"
                )
        for direction in self.metric_directions.values():
            if direction not in METRIC_DIRECTIONS:
                raise MlQualificationBoundaryError(
                    f"unsupported metric direction: {direction}"
                )
        for condition in self.stop_conditions:
            if condition.metric_name and condition.metric_name not in metric_names:
                raise MlQualificationBoundaryError(
                    "stop condition metric_name must reference a requested metric"
                )
        if (
            self.model_output_contract.target_column
            != self.input_preview.target_spec.get("column")
        ):
            raise MlQualificationBoundaryError(
                "model output contract target must match the input preview target"
            )
        if tuple(self.input_preview.feature_spec.get("columns", ())) != (
            self.model_output_contract.feature_columns
        ):
            raise MlQualificationBoundaryError(
                "model output contract features must match the input preview features"
            )
        if self.input_preview.side_effect_level != "P0":
            raise MlForbiddenSideEffectError(
                "ML training preview requires a P0 input preview"
            )
        if not self.input_preview.input_object_ready:
            raise MlQualificationBoundaryError(
                "ML training preview requires ready local input objects"
            )
        return self


class MlTrainingEvaluationPreview(BaseModel):
    preview_id: str
    request_id: str
    input_preview_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    dataset_ref: str
    model_family: str
    training_profile_ref: str
    metrics: list[str]
    metric_results: dict[str, float] = Field(default_factory=dict)
    metric_directions: dict[str, str] = Field(default_factory=dict)
    benchmark_metric_targets: dict[str, float] = Field(default_factory=dict)
    resource_profile: MlTrainingResourceProfile
    stop_conditions: tuple[MlTrainingStopCondition, ...]
    model_output_contract: MlModelOutputContract
    metric_evidence: tuple[MlMetricEvidence, ...] = Field(default_factory=tuple)
    metric_evidence_record: EvidenceRecord
    determinism_key: str
    feature_artifact_ref: str
    split_artifact_ref: str
    benchmark_summary_ref: str
    expected_artifact_roles: list[str]
    command_preview: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    feature_built: bool = False
    split_locked: bool = False
    training_profile_ready: bool = False
    training_package_ready: bool = False
    metric_evidence_ready: bool = False
    benchmark_completed: bool = False
    training_run_permitted: bool = False
    benchmark_execution_permitted: bool = False
    model_registry_write_permitted: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    source_refs: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_training_boundary(self) -> MlTrainingEvaluationPreview:
        require_non_empty(self.preview_id, "preview_id")
        require_non_empty(self.request_id, "request_id")
        if not self.training_package_ready:
            raise MlQualificationBoundaryError(
                "ML training evaluation package must be marked ready"
            )
        if not self.metric_evidence_ready:
            raise MlQualificationBoundaryError(
                "ML training evaluation package requires metric evidence"
            )
        if not self.metric_evidence:
            raise MlQualificationBoundaryError(
                "ML training evaluation package requires metric evidence records"
            )
        if self.metric_evidence_record.level != EvidenceLevel.MODEL_PREDICTION:
            raise MlQualificationBoundaryError(
                "ML training metric evidence must remain model_prediction evidence"
            )
        if self.metric_evidence_record.claim_eligibility != ClaimEligibility.INTERNAL_REVIEW:
            raise MlQualificationBoundaryError(
                "ML training metric evidence cannot exceed internal_review"
            )
        if self.benchmark_completed:
            raise MlQualificationBoundaryError(
                "ML training preview cannot mark benchmark completed"
            )
        if self.training_run_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit training runs"
            )
        if self.benchmark_execution_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit benchmark execution"
            )
        if self.model_registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit model registry writes"
            )
        if self.rejected_remote_execution is not True:
            raise MlForbiddenSideEffectError(
                "ML training preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise MlQualificationBoundaryError(
                "ML training preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MlForbiddenSideEffectError("ML training preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MlQualificationBoundaryError(
                "ML training preview evidence must remain dry_run"
            )
        if set(self.forbidden_outputs) != FORBIDDEN_OUTPUTS:
            raise MlForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != FORBIDDEN_SIDE_EFFECTS:
            raise MlForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


def compile_ml_training_evaluation_preview(
    request: MlTrainingEvaluationPreviewRequest,
) -> MlTrainingEvaluationPreview:
    metric_evidence = _build_metric_evidence(request)
    feature_artifact_ref = f"{request.request_id}.feature-preview"
    split_artifact_ref = f"{request.request_id}.split-manifest"
    benchmark_summary_ref = f"{request.request_id}.benchmark-summary.preview"
    determinism_key = _stable_hash(
        {
            "dataset_ref": request.input_preview.dataset_ref,
            "feature_spec": request.input_preview.model_dump(mode="json")[
                "feature_spec"
            ],
            "split_spec": request.input_preview.model_dump(mode="json")["split_spec"],
            "target_spec": request.input_preview.model_dump(mode="json")["target_spec"],
            "metrics": request.metrics,
            "metric_results": request.metric_results,
            "metric_directions": request.metric_directions,
            "benchmark_metric_targets": request.benchmark_metric_targets,
            "resource_profile": request.resource_profile.model_dump(mode="json"),
            "stop_conditions": [
                item.model_dump(mode="json") for item in request.stop_conditions
            ],
            "model_output_contract": request.model_output_contract.model_dump(mode="json"),
        }
    )
    metric_evidence_record = EvidenceRecord(
        evidence_id=f"evidence.{request.request_id}.training-metrics",
        level=EvidenceLevel.MODEL_PREDICTION,
        claim_eligibility=ClaimEligibility.INTERNAL_REVIEW,
        artifact_refs=[
            DomainRef(ref_id=feature_artifact_ref, ref_type="artifact"),
            DomainRef(ref_id=split_artifact_ref, ref_type="artifact"),
            DomainRef(ref_id=benchmark_summary_ref, ref_type="artifact"),
        ],
        extraction_method="chem_compute_ml.compile_ml_training_evaluation_preview",
        confidence="deterministic_fixture_metric_package",
        summary="ML training evaluation package contains deterministic small-run metric evidence.",
        limitations=[
            "metric evidence is fixture/package evidence, not accepted science",
            "training execution and benchmark execution remain blocked",
            "model registry writes and claim release remain blocked",
        ],
        metadata={
            "determinism_key": determinism_key,
            "metric_names": list(request.metrics),
        },
    )
    return MlTrainingEvaluationPreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        input_preview_ref=request.input_preview.preview_id,
        research_decision_package_ref=(
            request.input_preview.research_decision_package_ref
        ),
        task_graph_ref=request.input_preview.task_graph_ref,
        dataset_ref=request.input_preview.dataset_ref,
        model_family=request.model_family,
        training_profile_ref=request.training_profile_ref,
        metrics=list(request.metrics),
        metric_results=dict(request.metric_results),
        metric_directions=dict(request.metric_directions),
        benchmark_metric_targets=dict(request.benchmark_metric_targets),
        resource_profile=request.resource_profile,
        stop_conditions=tuple(request.stop_conditions),
        model_output_contract=request.model_output_contract,
        metric_evidence=tuple(metric_evidence),
        metric_evidence_record=metric_evidence_record,
        determinism_key=determinism_key,
        feature_artifact_ref=feature_artifact_ref,
        split_artifact_ref=split_artifact_ref,
        benchmark_summary_ref=benchmark_summary_ref,
        expected_artifact_roles=[
            "dataset_snapshot",
            "feature_preview",
            "split_manifest",
            "training_profile",
            "model_output_contract",
            "metric_evidence",
            "benchmark_summary",
        ],
        command_preview=[
            f"blocked: ML training preview for {request.request_id}",
            "blocked: no training run without execution authorization",
            "blocked: no registry write without benchmark and review gates",
        ],
        next_actions=[
            "review_feature_and_split_plan",
            "record_execution_authorization_before_training",
            "bind benchmark evidence before registry review",
        ],
        feature_built=True,
        split_locked=True,
        training_profile_ready=True,
        training_package_ready=True,
        metric_evidence_ready=True,
        source_refs=list(request.source_refs),
    )


def _build_metric_evidence(
    request: MlTrainingEvaluationPreviewRequest,
) -> list[MlMetricEvidence]:
    records: list[MlMetricEvidence] = []
    for metric_name in request.metrics:
        target_value = request.benchmark_metric_targets.get(metric_name)
        direction = request.metric_directions.get(metric_name)
        records.append(
            MlMetricEvidence(
                evidence_id=f"metric-evidence.{request.request_id}.{metric_name}",
                metric_name=metric_name,
                split_name="validation",
                observed_value=request.metric_results[metric_name],
                target_value=target_value,
                direction=direction,
                meets_target=_meets_target(
                    observed_value=request.metric_results[metric_name],
                    target_value=target_value,
                    direction=direction,
                ),
                source_ref=request.input_preview.dataset_ref,
            )
        )
    return records


def _meets_target(
    *,
    observed_value: float,
    target_value: float | None,
    direction: str | None,
) -> bool | None:
    if target_value is None:
        return None
    if direction == "lower_is_better":
        return observed_value <= target_value
    if direction == "higher_is_better":
        return observed_value >= target_value
    raise MlQualificationBoundaryError(
        "metric targets require explicit lower_is_better or higher_is_better direction"
    )


def _stable_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
