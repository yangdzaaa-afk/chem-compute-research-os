"""Export archived validation rows and reuse the original local error evaluator.

This read-only bridge never loads a model, trains, predicts, or writes artifacts.
Callers persist the extracted model bytes and exported predictions through the
original authorized ArtifactStore. Actual stored model identity is used in the
prediction format; the original planned model reference remains in the archive.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Literal, overload

from chem_compute_core.contracts import ArtifactReceipt
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core import (
    ArtifactStore,
    ArtifactStoreIntegrityError,
    ObjectStoreBackend,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
)
from chem_compute_ml.dataset_ops import _stable_hash
from chem_compute_ml.prediction_evaluation import (
    MlPredictionEvaluationReceipt,
    MlPredictionEvaluationRequest,
    evaluate_ml_prediction_artifact,
)
from chem_compute_ml.random_forest_archive import (
    MlRecoveredRandomForestArchive,
    read_ml_random_forest_archive,
)


class _ValidationModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MlRandomForestValidationRequest(_ValidationModel):
    contract_version: Literal["chem_compute_ml.random_forest_validation.v1"]
    request_id: str = Field(min_length=1)
    archive_request: ObjectStoreReadRequest
    model_request: ObjectStoreReadRequest
    prediction_request: ObjectStoreReadRequest
    metric_names: tuple[Literal["mae", "rmse"], ...] = Field(min_length=1)
    max_archive_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_model_bytes: int = Field(strict=True, gt=0, le=2_000_000_000)
    max_prediction_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_dataset_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_rows: int = Field(strict=True, gt=0, le=1_000_000)

    @model_validator(mode="after")
    def check_request(self) -> MlRandomForestValidationRequest:
        if self.request_id != self.request_id.strip():
            raise ValueError("validation request reference must be trimmed")
        if len(set(self.metric_names)) != len(self.metric_names):
            raise ValueError("validation metric names must be unique")
        return self


class MlRandomForestValidationReceipt(_ValidationModel):
    contract_version: Literal["chem_compute_ml.random_forest_validation_receipt.v1"] = (
        "chem_compute_ml.random_forest_validation_receipt.v1"
    )
    request: MlRandomForestValidationRequest
    evaluation: MlPredictionEvaluationReceipt
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class MlRandomForestValidationOutput:
    content: bytes
    model_artifact: ArtifactReceipt


def _canonical(payload: Any) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _same_store(requests: Sequence[ObjectStoreReadRequest], artifact_store: ArtifactStore) -> None:
    first = requests[0].profile
    if artifact_store.profile_id != first.profile_id or any(
        request.profile != first for request in requests
    ):
        raise ArtifactStoreIntegrityError("validation read profile binding mismatch")


@overload
def _read_output(
    request: ObjectStoreReadRequest,
    *,
    artifact_store: ArtifactStore,
    expected_content: bytes,
    media_type: str,
    role: str,
    producer: str,
    run_id: str | None,
    return_receipt: Literal[False] = ...,
) -> ArtifactReceipt: ...


@overload
def _read_output(
    request: ObjectStoreReadRequest,
    *,
    artifact_store: ArtifactStore,
    expected_content: bytes,
    media_type: str,
    role: str,
    producer: str,
    run_id: str | None,
    return_receipt: Literal[True],
) -> ObjectStoreReadReceipt: ...


def _read_output(
    request: ObjectStoreReadRequest,
    *,
    artifact_store: ArtifactStore,
    expected_content: bytes,
    media_type: str,
    role: str,
    producer: str,
    run_id: str | None,
    return_receipt: bool = False,
) -> ArtifactReceipt | ObjectStoreReadReceipt:
    """Validate a model/validation output at the domain's port-return boundary."""
    if request.expected_sha256 != sha256(expected_content).hexdigest():
        raise ArtifactStoreIntegrityError("validation expected output digest mismatch")
    original = artifact_store.read(request)
    if original.integrity_verified is not True or not isinstance(original.content, bytes):
        raise ArtifactStoreIntegrityError("validation unverified output receipt")
    receipt = ObjectStoreReadReceipt.model_validate(original.model_dump())
    artifact = receipt.artifact_receipt
    if (
        receipt.profile_id != request.profile.profile_id
        or receipt.namespace_id != request.namespace_policy.namespace_id
        or receipt.object_key != request.object_key
        or receipt.content_sha256 != request.expected_sha256
        or receipt.manifest_sha256 != request.expected_manifest_sha256
        or receipt.content != expected_content
        or receipt.media_type != media_type
        or receipt.role != role
        or receipt.producer_ref != producer
        or receipt.producing_run_id != run_id
        or artifact.sha256 != request.expected_sha256
        or artifact.byte_size != len(expected_content)
        or artifact.uri != receipt.object_uri
        or artifact.media_type != media_type
        or artifact.role != role
        or artifact.producer_ref != producer
        or artifact.producing_run_id != run_id
        or not artifact.artifact_id.strip()
    ):
        raise ArtifactStoreIntegrityError("validation output receipt binding mismatch")
    return receipt if return_receipt else artifact


def _prepare(
    archive_request: ObjectStoreReadRequest,
    model_request: ObjectStoreReadRequest,
    *,
    artifact_store: ArtifactStore,
    max_archive_bytes: int,
    max_model_bytes: int,
    max_prediction_bytes: int,
) -> tuple[MlRecoveredRandomForestArchive, MlRandomForestValidationOutput]:
    for value, maximum in ((max_model_bytes, 2_000_000_000), (max_prediction_bytes, 64_000_000)):
        if type(value) is not int or not 0 < value <= maximum:
            raise ValueError("validation output byte budget invalid")
    archive_request = ObjectStoreReadRequest.model_validate(archive_request.model_dump())
    model_request = ObjectStoreReadRequest.model_validate(model_request.model_dump())
    _same_store((archive_request, model_request), artifact_store)
    recovered = read_ml_random_forest_archive(
        archive_request, artifact_store=artifact_store, max_archive_bytes=max_archive_bytes
    )
    spec = recovered.document.spec
    if len(recovered.model_bytes) > max_model_bytes:
        raise ValueError("validation model byte budget exceeded")
    model = _read_output(
        model_request,
        artifact_store=artifact_store,
        expected_content=recovered.model_bytes,
        media_type="application/x-skops",
        role="model",
        producer=spec.producer_ref,
        run_id=spec.training_run_id,
    )
    preparation = spec.training_request.manifest.request.training_preparation
    snapshot = preparation.input_preview.dataset_snapshot
    content = _canonical(
        {
            "contract_version": "chem_compute_ml.row_predictions.v1",
            "dataset_ref": snapshot.dataset_id,
            "dataset_content_hash": snapshot.content_hash,
            "dataset_validation_sha256": _stable_hash(snapshot.model_dump(mode="json")),
            "feature_recipe_ref": snapshot.feature_recipe.recipe_id,
            "feature_recipe_sha256": _stable_hash(snapshot.feature_recipe.model_dump(mode="json")),
            "target_column": snapshot.feature_recipe.target_column,
            "model_artifact_ref": model.artifact_id,
            "model_sha256": model.sha256,
            "training_run_id": spec.training_run_id,
            "training_profile_ref": preparation.training_profile_ref,
            "evaluation_run_id": spec.validation_run_id,
            "evaluation_profile_ref": spec.evaluation_profile_ref,
            "split_name": "validation",
            "predictions": [
                row.model_dump(mode="json") for row in recovered.document.validation_rows
            ],
        }
    )
    if len(content) > max_prediction_bytes:
        raise ValueError("validation prediction byte budget exceeded")
    return recovered, MlRandomForestValidationOutput(content=content, model_artifact=model)


def prepare_ml_random_forest_validation_predictions(
    archive_request: ObjectStoreReadRequest,
    model_request: ObjectStoreReadRequest,
    *,
    artifact_store: ArtifactStore,
    max_archive_bytes: int,
    max_model_bytes: int,
    max_prediction_bytes: int,
) -> MlRandomForestValidationOutput:
    """Export canonical original-format predictions; no writes or inference.

    The caller first stores the archive's opaque model bytes through the original
    authorized port, then supplies that object's original hash-bound read request.
    Port I/O allocation is not bounded here; archive sources use their original
    frozen data limits. Byte budgets bound accepted output, not process memory.
    """
    return _prepare(
        archive_request,
        model_request,
        artifact_store=artifact_store,
        max_archive_bytes=max_archive_bytes,
        max_model_bytes=max_model_bytes,
        max_prediction_bytes=max_prediction_bytes,
    )[1]


def evaluate_ml_random_forest_validation(
    request: MlRandomForestValidationRequest,
    *,
    artifact_store: ArtifactStore,
) -> MlRandomForestValidationReceipt:
    """Read all original artifacts and recompute validation errors without execution."""
    return _evaluate_with_archive(request, artifact_store=artifact_store)[0]


def _evaluate_with_archive(
    request: MlRandomForestValidationRequest, *, artifact_store: ArtifactStore
) -> tuple[MlRandomForestValidationReceipt, MlRecoveredRandomForestArchive]:
    """Retain the verified archive context for downstream read-only consumers."""
    request = MlRandomForestValidationRequest.model_validate(request.model_dump())
    reads = (request.archive_request, request.model_request, request.prediction_request)
    _same_store(reads, artifact_store)
    if reads[0].profile.backend != ObjectStoreBackend.LOCAL_FILE:
        raise ValueError("validation requires the original local artifact evaluator")
    recovered, output = _prepare(
        request.archive_request,
        request.model_request,
        artifact_store=artifact_store,
        max_archive_bytes=request.max_archive_bytes,
        max_model_bytes=request.max_model_bytes,
        max_prediction_bytes=request.max_prediction_bytes,
    )
    spec = recovered.document.spec
    preparation = spec.training_request.manifest.request.training_preparation
    if request.metric_names != tuple(preparation.metrics):
        raise ValueError("validation metric names must match the original training preparation")
    prediction = _read_output(
        request.prediction_request,
        artifact_store=artifact_store,
        expected_content=output.content,
        media_type="application/json",
        role="raw_output",
        producer=spec.producer_ref,
        run_id=spec.validation_run_id,
    )
    if prediction.artifact_id == output.model_artifact.artifact_id:
        raise ArtifactStoreIntegrityError("validation output artifact identities must be distinct")
    evaluation = evaluate_ml_prediction_artifact(
        MlPredictionEvaluationRequest(
            request_id=request.request_id,
            dataset_snapshot=preparation.input_preview.dataset_snapshot,
            prediction_artifact=prediction,
            model_artifact=output.model_artifact,
            training_run_id=spec.training_run_id,
            training_profile_ref=preparation.training_profile_ref,
            evaluation_run_id=spec.validation_run_id,
            evaluation_profile_ref=spec.evaluation_profile_ref,
            split_name="validation",
            metric_names=request.metric_names,
            max_prediction_bytes=request.max_prediction_bytes,
            max_model_bytes=request.max_model_bytes,
            max_dataset_bytes=request.max_dataset_bytes,
            max_rows=request.max_rows,
            source_refs=tuple(
                dict.fromkeys(
                    (
                        *preparation.source_refs,
                        f"ml.training-archive.sha256.{request.archive_request.expected_sha256}",
                    )
                )
            ),
        )
    )
    payload = {
        "contract_version": "chem_compute_ml.random_forest_validation_receipt.v1",
        "request": request.model_dump(mode="json"),
        "evaluation": evaluation.model_dump(mode="json"),
    }
    receipt = MlRandomForestValidationReceipt(
        request=request,
        evaluation=evaluation,
        receipt_sha256=sha256(_canonical(payload)).hexdigest(),
    )
    return receipt, recovered


def validate_ml_random_forest_validation_receipt(
    receipt: MlRandomForestValidationReceipt,
    *,
    artifact_store: ArtifactStore,
) -> MlRandomForestValidationReceipt:
    """Replay all reads and the original evaluator; object construction is not validation."""
    return _validated_validation_context(receipt, artifact_store=artifact_store)[0]


def _validated_validation_context(
    receipt: MlRandomForestValidationReceipt, *, artifact_store: ArtifactStore
) -> tuple[MlRandomForestValidationReceipt, MlRecoveredRandomForestArchive]:
    # Compare native JSON values, preserving NaN/bool and copied-model drift
    # before typed reconstruction could normalize them into accepted numbers.
    original = _canonical(receipt.model_dump(mode="json"))
    receipt = MlRandomForestValidationReceipt.model_validate(receipt.model_dump())
    replayed, recovered = _evaluate_with_archive(receipt.request, artifact_store=artifact_store)
    if _canonical(replayed.model_dump(mode="json")) != original:
        raise ValueError("validation archived evaluation receipt drift")
    return replayed, recovered
