"""Explicit candidate inference for an already authorized worker.

This operation restores and executes a model. Inspection/import never calls it.
Tree population dispersion is an uncalibrated acquisition heuristic, not an
error bar, probability or scientific qualification. No writes or runner calls.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Sequence
from hashlib import sha256
from numbers import Real
from statistics import fmean, pstdev
from typing import Literal

from chem_compute_core.contracts import ArtifactReceipt
from pydantic import Field, model_validator

from chem_compute_core import ArtifactStore
from chem_compute_ml.candidate_predictions import (
    MlCandidateLabelIdentitySpec,
    MlCandidatePredictionReceipt,
    MlCandidatePredictionRequest,
    MlKnownLabelExclusionSpec,
    _artifact_bytes,
    _candidate_pool,
    _candidate_prediction_context,
    _CandidatePredictionRow,
    import_ml_candidate_predictions,
)
from chem_compute_ml.dataset_ops import _stable_hash
from chem_compute_ml.prediction_evaluation import MlPredictionEvaluationReceipt
from chem_compute_ml.random_forest_archive import MlRecoveredRandomForestArchive
from chem_compute_ml.random_forest_handoff import _validated_handoff_context
from chem_compute_ml.random_forest_restore import (
    MlRandomForestRestorationReceipt,
    MlRandomForestRestorationRequest,
    _restoration_receipt,
    _RestorationModel,
    _restore_verified_context,
)
from chem_compute_ml.random_forest_validation import _canonical
from chem_compute_ml.training_manifest import load_ml_training_manifest


class MlRandomForestCandidateInferenceRequest(_RestorationModel):
    contract_version: Literal["chem_compute_ml.random_forest_candidate_inference.v1"]
    request_id: str = Field(min_length=1)
    restoration_request: MlRandomForestRestorationRequest
    candidate_pool_ref: str = Field(min_length=1)
    benchmark_id: str = Field(min_length=1)
    pool_artifact: ArtifactReceipt
    inference_run_id: str = Field(min_length=1)
    inference_profile_ref: Literal["method.ml.random-forest-candidate-inference.v1"]
    uncertainty_profile_ref: Literal["method.ml.random-forest-tree-dispersion.v1"]
    selection_profile_ref: Literal["method.ml.random-forest-uncertainty-sampling.v1"]
    acquisition_function: Literal["uncertainty_sampling"]
    target_unit: str = Field(min_length=1)
    score_unit: str = Field(min_length=1)
    identity_columns: tuple[str, ...] = Field(min_length=1)
    label_identity_spec: MlCandidateLabelIdentitySpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    known_label_exclusion: MlKnownLabelExclusionSpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    max_pool_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_prediction_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_candidates: int = Field(strict=True, gt=0, le=100_000)
    max_feature_values: int = Field(strict=True, gt=0, le=1_000_000)
    max_tree_prediction_values: int = Field(strict=True, gt=0, le=1_000_000)
    source_refs: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_context(self) -> MlRandomForestCandidateInferenceRequest:
        refs = (
            self.request_id,
            self.candidate_pool_ref,
            self.benchmark_id,
            self.inference_run_id,
            self.target_unit,
            self.score_unit,
            *self.identity_columns,
            *self.source_refs,
        )
        if any(not ref.strip() or ref != ref.strip() for ref in refs):
            raise ValueError("candidate inference references must be nonempty and trimmed")
        evaluation = self.restoration_request.handoff_receipt.request.validation_receipt.evaluation
        snapshot = evaluation.request.dataset_snapshot
        recipe = snapshot.feature_recipe
        if (
            len(set(self.identity_columns)) != len(self.identity_columns)
            or set(self.identity_columns)
            & {"candidate_ref", recipe.target_column, *recipe.feature_columns}
            or "candidate_ref" in recipe.feature_columns
            or self.score_unit != self.target_unit
        ):
            raise ValueError("candidate inference identity roles or dispersion score unit mismatch")
        if self.label_identity_spec is not None and not {
            self.label_identity_spec.reaction_column,
            *self.label_identity_spec.structure_columns,
        }.issubset(self.identity_columns):
            raise ValueError("candidate label roles must belong to declared identity columns")
        artifact = self.pool_artifact
        if (
            artifact.role != "input"
            or not artifact.artifact_id.strip()
            or artifact.byte_size <= 0
            or len(artifact.sha256) != 64
            or any(c not in "0123456789abcdef" for c in artifact.sha256)
            or artifact.artifact_id
            in {
                evaluation.request.model_artifact.artifact_id,
                evaluation.request.prediction_artifact.artifact_id,
            }
        ):
            raise ValueError("candidate inference pool artifact binding mismatch")
        return self


class MlRandomForestCandidateInferenceReceipt(_RestorationModel):
    contract_version: Literal["chem_compute_ml.random_forest_candidate_inference_receipt.v1"] = (
        "chem_compute_ml.random_forest_candidate_inference_receipt.v1"
    )
    request: MlRandomForestCandidateInferenceRequest
    restoration_receipt: MlRandomForestRestorationReceipt
    predictions: tuple[_CandidatePredictionRow, ...] = Field(min_length=1)
    prediction_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_execution_verified: Literal[False] = False
    uncertainty_calibrated: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation_only"] = "engineering_validation_only"

    @property
    def prediction_bytes(self) -> bytes:
        """Original importer format. Explicitly validate receipt before reuse."""
        return _prediction_bytes(self.request, self.predictions)


def _normalize(
    request: MlRandomForestCandidateInferenceRequest,
) -> MlRandomForestCandidateInferenceRequest:
    original = _canonical(request.model_dump(mode="json"))
    current = MlRandomForestCandidateInferenceRequest.model_validate(request.model_dump())
    if _canonical(current.model_dump(mode="json")) != original:
        raise ValueError("candidate inference request normalization drift")
    return current


def _evaluation(request: MlRandomForestCandidateInferenceRequest) -> MlPredictionEvaluationReceipt:
    return request.restoration_request.handoff_receipt.request.validation_receipt.evaluation


def _prepare_pool(
    request: MlRandomForestCandidateInferenceRequest, recovered: MlRecoveredRandomForestArchive
) -> tuple[dict[str, dict[str, str]], tuple[tuple[float, ...], ...]]:
    snapshot = _evaluation(request).request.dataset_snapshot
    recipe = snapshot.feature_recipe
    pool = _candidate_pool(request, snapshot)
    manifest = recovered.document.spec.training_request.manifest.request
    declared_unit = manifest.training_preparation.input_preview.target_spec.get("unit")
    if declared_unit is not None and declared_unit != request.target_unit:
        raise ValueError("candidate inference target unit disagrees with original target_spec")
    count = manifest.parameters["n_estimators"]
    if (
        not pool
        or len(pool) * len(recipe.feature_columns) > request.max_feature_values
        or len(pool) * count > request.max_tree_prediction_values
    ):
        raise ValueError("candidate inference feature/tree output budget exceeded or empty pool")
    features: list[tuple[float, ...]] = []
    for row in pool.values():
        if request.label_identity_spec is not None:
            request.label_identity_spec.structures_for(row)
        if any(row[col] != row[col].strip() for col in request.identity_columns):
            raise ValueError("candidate inference identity values must be trimmed")
        values: list[float] = []
        for column in recipe.feature_columns:
            value = float(row[column])
            if not math.isfinite(value) or abs(value) > 3.4028234663852886e38:
                raise ValueError("candidate inference features must be finite float32 values")
            values.append(value)
        features.append(tuple(values))
    return pool, tuple(features)


def _prediction_bytes(
    request: MlRandomForestCandidateInferenceRequest,
    predictions: Sequence[_CandidatePredictionRow],
) -> bytes:
    return _canonical(
        {
            **_candidate_prediction_context(request, _evaluation(request)),
            "predictions": [row.model_dump(mode="json") for row in predictions],
        }
    )


def _receipt(
    request: MlRandomForestCandidateInferenceRequest,
    restoration: MlRandomForestRestorationReceipt,
    predictions: tuple[_CandidatePredictionRow, ...],
) -> MlRandomForestCandidateInferenceReceipt:
    content = _prediction_bytes(request, predictions)
    if len(content) > request.max_prediction_bytes:
        raise ValueError("candidate inference prediction byte budget exceeded")
    payload = {
        "contract_version": "chem_compute_ml.random_forest_candidate_inference_receipt.v1",
        "request": request.model_dump(mode="json"),
        "restoration_receipt": restoration.model_dump(mode="json"),
        "predictions": [row.model_dump(mode="json") for row in predictions],
        "prediction_sha256": sha256(content).hexdigest(),
        "model_execution_verified": False,
        "uncertainty_calibrated": False,
        "qualification_ceiling": "engineering_validation_only",
    }
    return MlRandomForestCandidateInferenceReceipt.model_validate(
        {
            **payload,
            "request": request,
            "restoration_receipt": restoration,
            "predictions": predictions,
            "receipt_sha256": sha256(_canonical(payload)).hexdigest(),
        }
    )


def infer_ml_random_forest_candidates(
    request: MlRandomForestCandidateInferenceRequest,
    *,
    artifact_store: ArtifactStore,
) -> MlRandomForestCandidateInferenceReceipt:
    """Explicitly restore a fresh model and predict; caller enforces authorization.

    Sequential tree calls use their ordinary float32 input conversion. Statistics
    use fmean/pstdev (ddof=0); summation rounding may differ from forest.predict.
    Accepted element/byte budgets are not hard process memory or CPU limits.
    """
    request = _normalize(request)
    handoff, recovered = _validated_handoff_context(
        request.restoration_request.handoff_receipt,
        artifact_store=artifact_store,
    )
    pool, features = _prepare_pool(request, recovered)
    restored = _restore_verified_context(request.restoration_request, handoff, recovered)
    vectors: list[list[float]] = [[] for _ in pool]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for tree in restored.estimator.estimators_:
            output = list(tree.predict(features))
            if len(output) != len(pool):
                raise ValueError("candidate inference tree output shape mismatch")
            for values, value in zip(vectors, output, strict=True):
                if (
                    isinstance(value, bool)
                    or not isinstance(value, Real)
                    or not math.isfinite(value)
                ):
                    raise ValueError(
                        "candidate inference requires finite real scalar tree predictions"
                    )
                values.append(float(value))
    predictions: list[_CandidatePredictionRow] = []
    for (candidate, row), values in zip(pool.items(), vectors, strict=True):
        mean, dispersion = fmean(values), pstdev(values)
        predictions.append(
            _CandidatePredictionRow(
                candidate_ref=candidate,
                candidate_row_sha256=_stable_hash(row),
                prediction=mean,
                uncertainty=dispersion,
                score=dispersion,
            )
        )
    # Detect a source changed during inference before returning a usable output.
    if _candidate_pool(request, _evaluation(request).request.dataset_snapshot) != pool:
        raise ValueError("candidate inference pool changed during execution")
    load_ml_training_manifest(recovered.document.spec.training_request.manifest)
    return _receipt(request, restored.receipt, tuple(predictions))


def validate_ml_random_forest_candidate_inference_receipt(
    receipt: MlRandomForestCandidateInferenceReceipt,
    *,
    artifact_store: ArtifactStore,
) -> MlRandomForestCandidateInferenceReceipt:
    """Recheck sources and saved derivation without loading or executing a model.

    Integrity/replay checks cannot authenticate the executor or prove tree outputs.
    """
    original = _canonical(receipt.model_dump(mode="json"))
    receipt = MlRandomForestCandidateInferenceReceipt.model_validate(receipt.model_dump())
    request = _normalize(receipt.request)
    handoff, recovered = _validated_handoff_context(
        request.restoration_request.handoff_receipt,
        artifact_store=artifact_store,
    )
    restoration = _restoration_receipt(request.restoration_request, handoff, recovered)
    pool, _ = _prepare_pool(request, recovered)
    if len(receipt.predictions) != len(pool):
        raise ValueError("candidate inference receipt must cover complete pool")
    for (candidate, row), predicted in zip(pool.items(), receipt.predictions, strict=True):
        if (
            predicted.candidate_ref != candidate
            or predicted.candidate_row_sha256 != _stable_hash(row)
            or predicted.score != predicted.uncertainty
        ):
            raise ValueError("candidate inference row/score binding mismatch")
    current = _receipt(request, restoration, receipt.predictions)
    if _canonical(current.model_dump(mode="json")) != original:
        raise ValueError("candidate inference receipt drift")
    return current


def import_ml_random_forest_candidate_inference(
    receipt: MlRandomForestCandidateInferenceReceipt,
    prediction_artifact: ArtifactReceipt,
    *,
    artifact_store: ArtifactStore,
) -> MlCandidatePredictionReceipt:
    """Verify caller-saved exact bytes, then use the original importer/ranker path."""
    receipt = validate_ml_random_forest_candidate_inference_receipt(
        receipt, artifact_store=artifact_store
    )
    request = receipt.request
    prediction_artifact = ArtifactReceipt.model_validate(prediction_artifact.model_dump())
    if (
        _artifact_bytes(prediction_artifact, request.max_prediction_bytes)
        != receipt.prediction_bytes
    ):
        raise ValueError("candidate inference saved prediction bytes mismatch")
    context = request.model_dump(
        exclude={
            "contract_version",
            "restoration_request",
            "max_feature_values",
            "max_tree_prediction_values",
        }
    )
    context["source_refs"] = (
        *request.source_refs,
        receipt.receipt_sha256,
        receipt.restoration_receipt.receipt_sha256,
    )
    return import_ml_candidate_predictions(
        MlCandidatePredictionRequest(
            **context,
            evaluation_receipt=_evaluation(request),
            prediction_artifact=prediction_artifact,
        )
    )
