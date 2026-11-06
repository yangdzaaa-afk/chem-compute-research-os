"""Recompute holdout errors from supplied predictions, without executing a model.

This is a read-only local parser. Artifact hashes bind supplied bytes and declared
run references; they do not authenticate the producer or prove inference occurred.
Receipt validation explicitly rereads all sources, including on JSON recovery.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Literal, cast

from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_core.local_engine_files import local_reference_path, verify_artifact_file
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ml.dataset_ops import (
    DatasetSnapshot,
    _read_csv_rows,
    _stable_hash,
    validate_frozen_dataset_snapshot,
)
from chem_compute_ml.external_evaluation import ExternalCalibrationEvidence

_INTERVAL_POLICY_REF = "method.ml.holdout-interval-coverage.v1"


class _EvaluationModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MlPredictionIntervalSpec(_EvaluationModel):
    """Explicit regression interval policy; units and method are declarations."""

    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    nominal_coverage: float = Field(strict=True, gt=0, lt=1, allow_inf_nan=False)
    max_absolute_coverage_error: float = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    method_profile_ref: str = Field(min_length=1)
    uncertainty_profile_ref: str = Field(min_length=1)
    target_unit: str = Field(min_length=1)
    source_refs: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_references(self) -> MlPredictionIntervalSpec:
        refs = (
            self.method_profile_ref,
            self.uncertainty_profile_ref,
            self.target_unit,
            *self.source_refs,
        )
        if any(not ref.strip() or ref != ref.strip() for ref in refs):
            raise ValueError("interval references and unit must be nonempty and trimmed")
        if len(set(self.source_refs)) != len(self.source_refs):
            raise ValueError("interval source references must be distinct")
        return self


class MlPredictionIntervalCoverage(_EvaluationModel):
    """Recomputed engineering statistics, not uncertainty certification."""

    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    sample_count: int = Field(strict=True, gt=0)
    covered_count: int = Field(strict=True, ge=0)
    empirical_coverage: float = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    absolute_coverage_error: float = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    mean_interval_width: float = Field(strict=True, ge=0, allow_inf_nan=False)
    max_interval_width: float = Field(strict=True, ge=0, allow_inf_nan=False)
    target_unit: str
    within_declared_tolerance: bool = Field(strict=True)
    interval_origin: Literal["recomputed_supplied_intervals"] = "recomputed_supplied_intervals"
    uncertainty_calibrated: Literal[False] = False


class MlPredictionEvaluationRequest(_EvaluationModel):
    request_id: str = Field(min_length=1)
    dataset_snapshot: DatasetSnapshot
    prediction_artifact: ArtifactReceipt
    model_artifact: ArtifactReceipt
    training_run_id: str = Field(min_length=1)
    training_profile_ref: str = Field(min_length=1)
    evaluation_run_id: str = Field(min_length=1)
    evaluation_profile_ref: str = Field(min_length=1)
    split_name: Literal["validation", "test"]
    metric_names: tuple[Literal["mae", "rmse"], ...] = Field(min_length=1)
    max_prediction_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_model_bytes: int = Field(strict=True, gt=0, le=2_000_000_000)
    max_dataset_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_rows: int = Field(strict=True, gt=0, le=1_000_000)
    source_refs: tuple[str, ...] = Field(min_length=1)
    interval_spec: MlPredictionIntervalSpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def validate_bindings(self) -> MlPredictionEvaluationRequest:
        refs = (
            self.request_id,
            self.training_run_id,
            self.training_profile_ref,
            self.evaluation_run_id,
            self.evaluation_profile_ref,
            *self.source_refs,
        )
        if any(not ref.strip() or ref != ref.strip() for ref in refs):
            raise ValueError("evaluation references must be nonempty and trimmed")
        if len(set(self.metric_names)) != len(self.metric_names):
            raise ValueError("evaluation metric names must be unique")
        for artifact, role, run_id in (
            (self.prediction_artifact, "raw_output", self.evaluation_run_id),
            (self.model_artifact, "model", self.training_run_id),
        ):
            if (
                artifact.role != role
                or artifact.producing_run_id != run_id
                or not artifact.artifact_id.strip()
                or not isinstance(artifact.byte_size, int)
                or artifact.byte_size <= 0
                or len(artifact.sha256) != 64
                or any(c not in "0123456789abcdef" for c in artifact.sha256)
            ):
                raise ValueError("evaluation artifact role, run or digest binding mismatch")
        if self.prediction_artifact.artifact_id == self.model_artifact.artifact_id:
            raise ValueError("evaluation artifact identities must be distinct")
        if self.prediction_artifact.media_type != "application/json":
            raise ValueError("evaluation predictions require application/json")
        return self


class _PredictionRow(_EvaluationModel):
    row_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prediction: float = Field(strict=True, allow_inf_nan=False)


class _IntervalPredictionRow(_PredictionRow):
    lower_bound: float = Field(strict=True, allow_inf_nan=False)
    upper_bound: float = Field(strict=True, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_order(self) -> _IntervalPredictionRow:
        if self.lower_bound > self.upper_bound:
            raise ValueError("interval lower_bound must not exceed upper_bound")
        return self


class MlPredictionEvaluationReceipt(_EvaluationModel):
    """Portable replay input; construction alone does not verify external files."""

    contract_version: Literal[
        "chem_compute_ml.prediction_evaluation.v1", "chem_compute_ml.prediction_evaluation.v2"
    ] = "chem_compute_ml.prediction_evaluation.v1"
    request: MlPredictionEvaluationRequest
    row_sha256: tuple[str, ...]
    metric_results: dict[str, float]
    source_refs: tuple[str, ...]
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    metric_origin: Literal["recomputed_supplied_predictions"] = "recomputed_supplied_predictions"
    model_execution_verified: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation_only"] = "engineering_validation_only"
    side_effect_level: Literal["P0"] = "P0"
    interval_coverage: MlPredictionIntervalCoverage | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def validate_version(self) -> MlPredictionEvaluationReceipt:
        uses_intervals = self.contract_version == "chem_compute_ml.prediction_evaluation.v2"
        if uses_intervals != (self.request.interval_spec is not None) or uses_intervals != (
            self.interval_coverage is not None
        ):
            raise ValueError("prediction evaluation version and interval content mismatch")
        return self


def _bounded_read(path: Path, limit: int) -> bytes:
    if path.stat().st_size > limit:
        raise ValueError("evaluation file byte budget exceeded")
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("evaluation file byte budget exceeded")
    return raw


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("evaluation duplicate JSON key")
        result[key] = value
    return result


def evaluate_ml_prediction_artifact(
    request: MlPredictionEvaluationRequest,
) -> MlPredictionEvaluationReceipt:
    """Join the complete selected holdout by canonical full-row hash, then score.

    Row hashes use the frozen CSV string mapping, sorted JSON keys, compact
    separators and ensure_ascii=True, as in electrochemical label provenance.
    All metrics are single-target and unweighted. No serialized model is loaded.
    """
    _validate_native_interval_spec(request)
    request = MlPredictionEvaluationRequest.model_validate_json(request.model_dump_json())
    interval_spec = request.interval_spec
    snapshot = request.dataset_snapshot
    # Check budgets before the existing whole-snapshot verifier reads the CSV.
    paths = {item.source_path for item in snapshot.source_hashes}
    if len(paths) != 1 or snapshot.row_count > request.max_rows:
        raise ValueError("evaluation dataset source or row budget exceeded")
    dataset_path = local_reference_path(next(iter(paths)))
    if dataset_path.stat().st_size > request.max_dataset_bytes:
        raise ValueError("evaluation dataset byte budget exceeded")
    snapshot = validate_frozen_dataset_snapshot(snapshot)
    raw = _bounded_read(dataset_path, request.max_dataset_bytes)
    if hashlib.sha256(raw).hexdigest() != snapshot.content_hash:
        raise ValueError("evaluation dataset changed before parsing")
    rows, _ = _read_csv_rows(raw)
    if len(rows) > request.max_rows:
        raise ValueError("evaluation dataset row budget exceeded")
    truth = {}
    for row in rows:
        if row[snapshot.split_strategy.split_column].strip() != request.split_name:
            continue
        identity = _stable_hash(row)
        if identity in truth:
            raise ValueError("evaluation duplicate holdout row identity")
        try:
            value = float(row[snapshot.feature_recipe.target_column])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("evaluation finite numeric frozen target required") from exc
        if not math.isfinite(value):
            raise ValueError("evaluation finite numeric frozen target required")
        truth[identity] = value
    if not truth:
        raise ValueError("evaluation selected holdout is empty")

    for artifact, limit in (
        (request.model_artifact, request.max_model_bytes),
        (request.prediction_artifact, request.max_prediction_bytes),
    ):
        path = local_reference_path(artifact.uri)
        if artifact.byte_size > limit or path.stat().st_size > limit:
            raise ValueError("evaluation artifact byte budget exceeded")
        verify_artifact_file(artifact)
    raw = _bounded_read(
        local_reference_path(request.prediction_artifact.uri), request.max_prediction_bytes
    )
    if (
        len(raw) != request.prediction_artifact.byte_size
        or hashlib.sha256(raw).hexdigest() != request.prediction_artifact.sha256
    ):
        raise ValueError("evaluation predictions changed before parsing")
    payload = json.loads(raw, object_pairs_hook=_unique_json_object)
    if interval_spec is not None and isinstance(payload, dict) and "interval_spec" in payload:
        # Plain dictionary equality treats False as equal to 0.0. Validate the
        # supplied policy's native types before comparing its bound context.
        try:
            MlPredictionIntervalSpec.model_validate(payload["interval_spec"])
        except ValueError as exc:
            raise ValueError("evaluation prediction context binding mismatch") from exc
    expected: dict[str, Any] = {
        "contract_version": (
            "chem_compute_ml.row_predictions.v2"
            if interval_spec
            else "chem_compute_ml.row_predictions.v1"
        ),
        "dataset_ref": snapshot.dataset_id,
        "dataset_content_hash": snapshot.content_hash,
        "dataset_validation_sha256": _stable_hash(snapshot.model_dump(mode="json")),
        "feature_recipe_ref": snapshot.feature_recipe.recipe_id,
        "feature_recipe_sha256": _stable_hash(snapshot.feature_recipe.model_dump(mode="json")),
        "target_column": snapshot.feature_recipe.target_column,
        "model_artifact_ref": request.model_artifact.artifact_id,
        "model_sha256": request.model_artifact.sha256,
        "training_run_id": request.training_run_id,
        "training_profile_ref": request.training_profile_ref,
        "evaluation_run_id": request.evaluation_run_id,
        "evaluation_profile_ref": request.evaluation_profile_ref,
        "split_name": request.split_name,
    }
    if interval_spec is not None:
        expected["interval_spec"] = interval_spec.model_dump(mode="json")
    if (
        not isinstance(payload, dict)
        or set(payload) != {*expected, "predictions"}
        or any(payload[key] != value for key, value in expected.items())
    ):
        raise ValueError("evaluation prediction context binding mismatch")
    predictions = payload["predictions"]
    if (
        not isinstance(predictions, list)
        or len(predictions) > request.max_rows
        or len(predictions) != len(truth)
    ):
        raise ValueError("evaluation predictions must cover the complete holdout within budget")
    by_row: dict[str, _PredictionRow] = {}
    for item in predictions:
        prediction = (
            _IntervalPredictionRow.model_validate(item)
            if interval_spec is not None
            else _PredictionRow.model_validate(item)
        )
        if prediction.row_sha256 in by_row:
            raise ValueError("evaluation duplicate prediction row identity")
        by_row[prediction.row_sha256] = prediction
    if set(by_row) != set(truth):
        raise ValueError("evaluation predictions must match exact holdout row identities")
    identities = tuple(sorted(truth))
    errors = [abs(by_row[key].prediction - truth[key]) for key in identities]
    metrics = _regression_metrics(errors, request.metric_names)
    refs = tuple(
        dict.fromkeys(
            (
                *request.source_refs,
                *snapshot.source_refs,
                request.prediction_artifact.artifact_id,
                request.model_artifact.artifact_id,
                request.training_run_id,
                request.training_profile_ref,
                request.evaluation_run_id,
                request.evaluation_profile_ref,
                *(
                    (
                        _INTERVAL_POLICY_REF,
                        interval_spec.method_profile_ref,
                        interval_spec.uncertainty_profile_ref,
                        *interval_spec.source_refs,
                    )
                    if interval_spec
                    else ()
                ),
            )
        )
    )
    content = {
        "contract_version": (
            "chem_compute_ml.prediction_evaluation.v2"
            if interval_spec
            else "chem_compute_ml.prediction_evaluation.v1"
        ),
        "request": request.model_dump(mode="json"),
        "row_sha256": identities,
        "metric_results": metrics,
        "source_refs": refs,
        "metric_origin": "recomputed_supplied_predictions",
        "model_execution_verified": False,
        "qualification_ceiling": "engineering_validation_only",
        "side_effect_level": "P0",
    }
    if interval_spec is not None:
        # Interval specs validate every row as _IntervalPredictionRow above.
        bounds = {key: cast(_IntervalPredictionRow, by_row[key]) for key in identities}
        covered = sum(
            bounds[key].lower_bound <= truth[key] <= bounds[key].upper_bound for key in identities
        )
        widths = [bounds[key].upper_bound - bounds[key].lower_bound for key in identities]
        if any(not math.isfinite(width) for width in widths):
            raise ValueError("evaluation interval width numeric overflow")
        coverage = covered / len(identities)
        error = abs(coverage - interval_spec.nominal_coverage)
        content["interval_coverage"] = MlPredictionIntervalCoverage(
            sample_count=len(identities),
            covered_count=covered,
            empirical_coverage=coverage,
            absolute_coverage_error=error,
            mean_interval_width=math.fsum(width / len(widths) for width in widths),
            max_interval_width=max(widths),
            target_unit=interval_spec.target_unit,
            within_declared_tolerance=error <= interval_spec.max_absolute_coverage_error,
        ).model_dump(mode="json")
    return MlPredictionEvaluationReceipt.model_validate_json(
        json.dumps({**content, "receipt_sha256": _stable_hash(content)}, allow_nan=False)
    )


def _regression_metrics(errors: Sequence[float], metric_names: Iterable[str]) -> dict[str, float]:
    """Shared unweighted single-target error arithmetic for verified holdout rows."""
    if any(not math.isfinite(error) for error in errors):
        raise ValueError("evaluation nonfinite residual or numeric overflow")
    metrics: dict[str, float] = {}
    for metric in metric_names:
        if metric == "mae":
            value = math.fsum(error / len(errors) for error in errors)
        else:
            scale = max(errors)
            value = (
                scale * math.sqrt(math.fsum((e / scale) ** 2 for e in errors) / len(errors))
                if scale
                else 0.0
            )
        if not math.isfinite(value):
            raise ValueError("evaluation metric numeric overflow")
        metrics[metric] = value
    return metrics


def validate_ml_prediction_evaluation_receipt(
    receipt: MlPredictionEvaluationReceipt,
) -> MlPredictionEvaluationReceipt:
    """Reread dataset/model/predictions and compare the entire derived receipt."""
    _validate_native_interval_spec(receipt.request)
    if receipt.interval_coverage is not None:
        MlPredictionIntervalCoverage.model_validate(receipt.interval_coverage)
    receipt = MlPredictionEvaluationReceipt.model_validate_json(receipt.model_dump_json())
    current = evaluate_ml_prediction_artifact(receipt.request)
    if current != receipt:
        raise ValueError("prediction evaluation receipt derived content drift")
    return current


def _validate_native_interval_spec(request: MlPredictionEvaluationRequest) -> None:
    if request.interval_spec is not None:
        MlPredictionIntervalSpec.model_validate(request.interval_spec)


def build_ml_interval_calibration_evidence(
    receipt: MlPredictionEvaluationReceipt,
) -> ExternalCalibrationEvidence:
    """Reread row evidence before exporting the existing calibration contract.

    The dataset identity is the frozen source at the selected complete split.
    An external dataset record must use that split's sample count. This binds
    computed counts; it does not certify how intervals were generated.
    """
    receipt = validate_ml_prediction_evaluation_receipt(receipt)
    summary = receipt.interval_coverage
    spec = receipt.request.interval_spec
    if summary is None or spec is None:
        raise ValueError("interval calibration evidence requires an interval coverage receipt")
    return ExternalCalibrationEvidence(
        kind="regression_interval_coverage",
        dataset_id=receipt.request.dataset_snapshot.dataset_id,
        split_name=receipt.request.split_name,
        sample_count=summary.sample_count,
        covered_count=summary.covered_count,
        nominal_coverage=spec.nominal_coverage,
        max_absolute_coverage_error=spec.max_absolute_coverage_error,
        method_profile_ref=spec.method_profile_ref,
        protocol_ref=receipt.request.evaluation_profile_ref,
        artifact_ref=receipt.request.prediction_artifact.artifact_id,
        source_refs=tuple(dict.fromkeys((*receipt.source_refs, receipt.receipt_sha256))),
    )
