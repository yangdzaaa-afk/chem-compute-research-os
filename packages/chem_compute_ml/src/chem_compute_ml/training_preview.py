from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from chem_compute_core.contracts import ClaimEligibility, DomainRef, EvidenceLevel, EvidenceRecord
from chem_compute_core.execution_mode import ExecutionMode
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from chem_compute_ml.dataset_ops import validate_frozen_dataset_snapshot
from chem_compute_ml.input_objects import MlInputObjectPreview
from chem_compute_ml.prediction_evaluation import (
    MlPredictionEvaluationReceipt,
    validate_ml_prediction_evaluation_receipt,
)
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

    @field_validator("memory_gb", mode="before")
    @classmethod
    def require_finite_memory(cls, value: object) -> object:
        return _finite_numeric(value)

    @model_validator(mode="after")
    def validate_profile(self) -> MlTrainingResourceProfile:
        require_non_empty(self.profile_id, "profile_id")
        require_non_empty(self.runner_kind, "runner_kind")
        if self.runner_kind != "local_small_run":
            raise MlForbiddenSideEffectError(
                "ML training package only supports local_small_run resource profiles"
            )
        if self.remote_execution_permitted:
            raise MlForbiddenSideEffectError("ML training package cannot permit remote execution")
        if self.side_effect_level != "P0":
            raise MlForbiddenSideEffectError("ML training resource profile must stay at P0")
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

    @field_validator("threshold", mode="before")
    @classmethod
    def require_finite_threshold(cls, value: object) -> object:
        return None if value is None else _finite_numeric(value)

    @model_validator(mode="after")
    def validate_condition(self) -> MlTrainingStopCondition:
        require_non_empty(self.condition_id, "condition_id")
        require_non_empty(self.kind, "kind")
        require_non_empty(self.reason, "reason")
        if self.kind not in STOP_CONDITION_KINDS:
            raise MlQualificationBoundaryError(f"unsupported ML stop condition kind: {self.kind}")
        if self.kind == "walltime_limit" and self.max_walltime_minutes is None:
            raise MlQualificationBoundaryError(
                "walltime_limit stop conditions require max_walltime_minutes"
            )
        if self.kind == "max_epochs" and self.max_epochs is None:
            raise MlQualificationBoundaryError("max_epochs stop conditions require max_epochs")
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
    def require_immutable_feature_columns(cls, value: object, info: ValidationInfo) -> object:
        if info.mode == "json" and isinstance(value, list):
            return tuple(value)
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
            raise MlForbiddenSideEffectError("ML model output contract cannot permit claim release")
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

    @field_validator("observed_value", "target_value", mode="before")
    @classmethod
    def require_finite_metric_values(cls, value: object) -> object:
        return None if value is None else _finite_numeric(value)

    @model_validator(mode="after")
    def validate_metric_evidence(self) -> MlMetricEvidence:
        require_non_empty(self.evidence_id, "evidence_id")
        require_non_empty(self.metric_name, "metric_name")
        require_non_empty(self.split_name, "split_name")
        require_non_empty(self.source_ref, "source_ref")
        if self.direction is not None and self.direction not in METRIC_DIRECTIONS:
            raise MlQualificationBoundaryError(f"unsupported metric direction: {self.direction}")
        if self.target_value is not None and self.direction is None:
            raise MlQualificationBoundaryError(
                "metric evidence with a target requires an explicit direction"
            )
        if self.deterministic is not True:
            raise MlQualificationBoundaryError("metric evidence must be deterministic")
        return self


class MlTrainingPreparationRequest(BaseModel):
    """Revalidated input and explicit training limits, without observed metrics.

    This is preparation data only. Reconstruct from JSON before consuming a
    previously stored or copied request; it grants no execution permission.
    """

    model_config = ConfigDict(extra="forbid")

    request_id: str
    input_preview: MlInputObjectPreview
    model_family: str
    training_profile_ref: str
    metrics: list[str] = Field(min_length=1)
    metric_directions: dict[str, str] = Field(default_factory=dict)
    benchmark_metric_targets: dict[str, float] = Field(default_factory=dict)
    resource_profile: MlTrainingResourceProfile
    stop_conditions: tuple[MlTrainingStopCondition, ...] = Field(min_length=1)
    model_output_contract: MlModelOutputContract
    source_refs: list[str] = Field(default_factory=list)

    @field_validator("benchmark_metric_targets", mode="before")
    @classmethod
    def require_finite_metric_maps(cls, value: object) -> object:
        if isinstance(value, dict):
            return {name: _finite_numeric(item) for name, item in value.items()}
        return value

    @model_validator(mode="after")
    def validate_preparation(self) -> MlTrainingPreparationRequest:
        _validate_training_preparation(self)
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
    prediction_evaluation: MlPredictionEvaluationReceipt | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("metric_results", "benchmark_metric_targets", mode="before")
    @classmethod
    def require_finite_metric_maps(cls, value: object) -> object:
        if isinstance(value, dict):
            return {name: _finite_numeric(item) for name, item in value.items()}
        return value

    @model_validator(mode="after")
    def validate_request(self) -> MlTrainingEvaluationPreviewRequest:
        _validate_training_preparation(self)
        if set(self.metric_results) != set(self.metrics):
            raise MlQualificationBoundaryError(
                "ML training package requires one metric result for each requested metric"
            )
        if self.prediction_evaluation is not None:
            _validate_prediction_evaluation(
                self.prediction_evaluation,
                dataset_sha256=_stable_hash(
                    self.input_preview.dataset_snapshot.model_dump(mode="json")
                ),
                training_profile_ref=self.training_profile_ref,
                model_artifact_ref=self.model_output_contract.model_artifact_ref,
                metric_results=self.metric_results,
            )
        return self


def _validate_training_preparation(
    request: MlTrainingPreparationRequest | MlTrainingEvaluationPreviewRequest,
) -> None:
    _validate_training_dataset(request.input_preview)
    require_non_empty(request.request_id, "request_id")
    require_non_empty(request.model_family, "model_family")
    require_non_empty(request.training_profile_ref, "training_profile_ref")
    require_non_empty_list(request.metrics, "metrics")
    if len(set(request.metrics)) != len(request.metrics):
        raise MlQualificationBoundaryError("requested metrics must be unique")
    metric_names = set(request.metrics)
    unknown_target_names = set(request.benchmark_metric_targets) - metric_names
    if unknown_target_names:
        raise MlQualificationBoundaryError(
            "benchmark metric targets must reference requested metrics"
        )
    unknown_direction_names = set(request.metric_directions) - metric_names
    if unknown_direction_names:
        raise MlQualificationBoundaryError("metric directions must reference requested metrics")
    for metric_name in request.benchmark_metric_targets:
        if request.metric_directions.get(metric_name) not in METRIC_DIRECTIONS:
            raise MlQualificationBoundaryError(
                "metric targets require explicit lower_is_better or higher_is_better direction"
            )
    for direction in request.metric_directions.values():
        if direction not in METRIC_DIRECTIONS:
            raise MlQualificationBoundaryError(f"unsupported metric direction: {direction}")
    for condition in request.stop_conditions:
        if condition.metric_name and condition.metric_name not in metric_names:
            raise MlQualificationBoundaryError(
                "stop condition metric_name must reference a requested metric"
            )
        if (
            condition.kind == "walltime_limit"
            and condition.max_walltime_minutes is not None
            and condition.max_walltime_minutes > request.resource_profile.max_walltime_minutes
        ):
            raise MlQualificationBoundaryError("stop walltime exceeds the resource budget")
    counts = {
        item.split_name: item.row_count
        for item in request.input_preview.dataset_snapshot.split_refs
    }
    if counts.get("train", 0) <= 0 or counts.get("validation", 0) <= 0:
        raise MlQualificationBoundaryError(
            "training preview requires train and validation partitions"
        )
    if (
        counts["train"] > request.resource_profile.max_train_rows
        or counts["validation"] > request.resource_profile.max_validation_rows
    ):
        raise MlQualificationBoundaryError(
            "dataset rows exceed the declared training resource budget"
        )
    if request.model_output_contract.target_column != request.input_preview.target_spec.get(
        "column"
    ):
        raise MlQualificationBoundaryError(
            "model output contract target must match the input preview target"
        )
    if tuple(request.input_preview.feature_spec.get("columns", ())) != (
        request.model_output_contract.feature_columns
    ):
        raise MlQualificationBoundaryError(
            "model output contract features must match the input preview features"
        )
    if request.input_preview.side_effect_level != "P0":
        raise MlForbiddenSideEffectError("ML training preview requires a P0 input preview")
    if not request.input_preview.input_object_ready:
        raise MlQualificationBoundaryError("ML training preview requires ready local input objects")


class MlTrainingEvaluationPreview(BaseModel):
    preview_id: str
    request_id: str
    input_preview_ref: str
    execution_mode: ExecutionMode = ExecutionMode.CONTROLLED
    research_decision_package_ref: str | None = None
    task_graph_ref: str | None = None
    dataset_ref: str
    dataset_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_validation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    feature_recipe_ref: str
    split_strategy_ref: str
    group_columns: tuple[str, ...] = ()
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
    prediction_evaluation: MlPredictionEvaluationReceipt | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_training_boundary(self) -> MlTrainingEvaluationPreview:
        if self.execution_mode is ExecutionMode.CONTROLLED:
            require_non_empty(
                self.research_decision_package_ref, "controlled research_decision_package_ref"
            )
            require_non_empty(self.task_graph_ref, "controlled task_graph_ref")
        elif self.research_decision_package_ref is not None or self.task_graph_ref is not None:
            raise MlQualificationBoundaryError(
                "daily training preview cannot carry controlled decision bindings"
            )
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
            raise MlForbiddenSideEffectError("ML training preview cannot permit training runs")
        if self.benchmark_execution_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit benchmark execution"
            )
        if self.model_registry_write_permitted:
            raise MlForbiddenSideEffectError(
                "ML training preview cannot permit model registry writes"
            )
        if self.rejected_remote_execution is not True:
            raise MlForbiddenSideEffectError("ML training preview must reject remote execution")
        if self.qualification_ceiling != "fixture_validated_only":
            raise MlQualificationBoundaryError(
                "ML training preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MlForbiddenSideEffectError("ML training preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise MlQualificationBoundaryError("ML training preview evidence must remain dry_run")
        if set(self.forbidden_outputs) != FORBIDDEN_OUTPUTS:
            raise MlForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != FORBIDDEN_SIDE_EFFECTS:
            raise MlForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if self.prediction_evaluation is not None:
            _validate_prediction_evaluation(
                self.prediction_evaluation,
                dataset_sha256=self.dataset_validation_sha256,
                training_profile_ref=self.training_profile_ref,
                model_artifact_ref=self.model_output_contract.model_artifact_ref,
                metric_results=self.metric_results,
            )
            snapshot = self.prediction_evaluation.request.dataset_snapshot
            if (
                self.dataset_ref != snapshot.dataset_id
                or self.dataset_content_hash != snapshot.content_hash
                or self.feature_recipe_ref != snapshot.feature_recipe.recipe_id
                or self.split_strategy_ref != snapshot.split_strategy.strategy_id
                or self.group_columns != snapshot.group_columns
                or self.model_output_contract.target_column != snapshot.feature_recipe.target_column
                or self.model_output_contract.feature_columns
                != snapshot.feature_recipe.feature_columns
                or set(self.metrics) != set(self.prediction_evaluation.metric_results)
                or len(self.metric_evidence) != len(self.metrics)
                or {item.metric_name for item in self.metric_evidence} != set(self.metrics)
                or any(
                    item.split_name != "validation"
                    or item.observed_value != self.metric_results.get(item.metric_name)
                    or item.source_ref != self.prediction_evaluation.receipt_sha256
                    for item in self.metric_evidence
                )
            ):
                raise ValueError("prediction evaluation preview derived context or evidence drift")
        return self


def compile_ml_training_evaluation_preview(
    request: MlTrainingEvaluationPreviewRequest,
) -> MlTrainingEvaluationPreview:
    request = MlTrainingEvaluationPreviewRequest.model_validate(request.model_dump())
    metric_evidence = _build_metric_evidence(request)
    feature_artifact_ref = f"{request.request_id}.feature-preview"
    split_artifact_ref = f"{request.request_id}.split-manifest"
    benchmark_summary_ref = f"{request.request_id}.benchmark-summary.preview"
    determinism_key = _stable_hash(
        {
            "dataset_ref": request.input_preview.dataset_ref,
            "execution_mode": request.input_preview.execution_mode.value,
            "method_profile_ref": request.input_preview.method_profile_ref,
            "method_profile_sha256": request.input_preview.method_profile_sha256,
            "model_family": request.model_family,
            "training_profile_ref": request.training_profile_ref,
            "dataset_snapshot": request.input_preview.dataset_snapshot.model_dump(mode="json"),
            "feature_spec": request.input_preview.model_dump(mode="json")["feature_spec"],
            "split_spec": request.input_preview.model_dump(mode="json")["split_spec"],
            "target_spec": request.input_preview.model_dump(mode="json")["target_spec"],
            "metrics": request.metrics,
            "metric_results": request.metric_results,
            "metric_directions": request.metric_directions,
            "benchmark_metric_targets": request.benchmark_metric_targets,
            "resource_profile": request.resource_profile.model_dump(mode="json"),
            "stop_conditions": [item.model_dump(mode="json") for item in request.stop_conditions],
            "model_output_contract": request.model_output_contract.model_dump(mode="json"),
            **(
                {"prediction_evaluation": request.prediction_evaluation.model_dump(mode="json")}
                if request.prediction_evaluation is not None
                else {}
            ),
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
            *(
                [
                    DomainRef(
                        ref_id=request.prediction_evaluation.request.prediction_artifact.artifact_id,
                        ref_type="artifact",
                    ),
                    DomainRef(
                        ref_id=request.prediction_evaluation.request.model_artifact.artifact_id,
                        ref_type="artifact",
                    ),
                ]
                if request.prediction_evaluation
                else []
            ),
        ],
        extraction_method="chem_compute_ml.compile_ml_training_evaluation_preview",
        confidence=(
            "recomputed_supplied_prediction_errors"
            if request.prediction_evaluation
            else "deterministic_fixture_metric_package"
        ),
        summary=(
            "Errors recomputed from supplied holdout predictions; model execution unverified."
            if request.prediction_evaluation
            else "ML training evaluation package contains deterministic small-run metric evidence."
        ),
        limitations=[
            "metric evidence is fixture/package evidence, not accepted science",
            "training execution and benchmark execution remain blocked",
            "model registry writes and claim release remain blocked",
            *(
                [
                    "supplied model/prediction byte consistency does not authenticate training or inference"
                ]
                if request.prediction_evaluation
                else []
            ),
        ],
        metadata={
            "determinism_key": determinism_key,
            "metric_names": list(request.metrics),
            **(
                {
                    "prediction_evaluation_sha256": request.prediction_evaluation.receipt_sha256,
                    "metric_origin": "recomputed_supplied_predictions",
                    "model_execution_verified": False,
                }
                if request.prediction_evaluation is not None
                else {}
            ),
        },
    )
    return MlTrainingEvaluationPreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        input_preview_ref=request.input_preview.preview_id,
        execution_mode=request.input_preview.execution_mode,
        research_decision_package_ref=(request.input_preview.research_decision_package_ref),
        task_graph_ref=request.input_preview.task_graph_ref,
        dataset_ref=request.input_preview.dataset_ref,
        dataset_content_hash=request.input_preview.dataset_snapshot.content_hash,
        dataset_validation_sha256=_stable_hash(
            request.input_preview.dataset_snapshot.model_dump(mode="json")
        ),
        feature_recipe_ref=request.input_preview.dataset_snapshot.feature_recipe.recipe_id,
        split_strategy_ref=request.input_preview.dataset_snapshot.split_strategy.strategy_id,
        group_columns=request.input_preview.dataset_snapshot.group_columns,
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
        source_refs=list(
            dict.fromkeys(
                [
                    *request.source_refs,
                    *(
                        request.prediction_evaluation.source_refs
                        if request.prediction_evaluation
                        else ()
                    ),
                ]
            )
        ),
        prediction_evaluation=request.prediction_evaluation,
    )


def _validate_prediction_evaluation(
    receipt: MlPredictionEvaluationReceipt,
    *,
    dataset_sha256: str,
    training_profile_ref: str,
    model_artifact_ref: str,
    metric_results: dict[str, float],
) -> None:
    receipt = validate_ml_prediction_evaluation_receipt(receipt)
    request = receipt.request
    if (
        request.split_name != "validation"
        or _stable_hash(request.dataset_snapshot.model_dump(mode="json")) != dataset_sha256
        or request.training_profile_ref != training_profile_ref
        or request.model_artifact.artifact_id != model_artifact_ref
        or receipt.metric_results != metric_results
    ):
        raise ValueError(
            "prediction evaluation does not match validation preview context or metrics"
        )


def _validate_training_dataset(preview: MlInputObjectPreview) -> None:
    preview = MlInputObjectPreview.model_validate(preview.model_dump())
    snapshot = validate_frozen_dataset_snapshot(preview.dataset_snapshot)
    if preview.dataset_ref != snapshot.dataset_id:
        raise ValueError("training dataset snapshot identity mismatch")
    if preview.split_spec != snapshot.split_spec:
        raise ValueError("training split_spec must consume dataset snapshot groups and splits")
    if (
        preview.target_spec.get("column") != snapshot.feature_recipe.target_column
        or tuple(preview.feature_spec.get("columns", ())) != snapshot.feature_recipe.feature_columns
    ):
        raise ValueError("training features/target differ from dataset snapshot")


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
                source_ref=(
                    request.prediction_evaluation.receipt_sha256
                    if request.prediction_evaluation
                    else request.input_preview.dataset_ref
                ),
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
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def _finite_numeric(value: object) -> int | float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MlQualificationBoundaryError("metric/resource values require finite numeric inputs")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise MlQualificationBoundaryError("metric/resource values require finite numeric inputs")
    return value
