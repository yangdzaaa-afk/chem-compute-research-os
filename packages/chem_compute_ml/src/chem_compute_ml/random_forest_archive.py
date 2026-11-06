"""Archive trusted in-memory training output through the core ArtifactStore.

One immutable JSON artifact contains opaque skops bytes, the original training
request and validation rows. Reading never deserializes a model or runs inference.
The archive preserves the planned model reference; it is not model registration,
an execution attestation or permission to load an object.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from numbers import Integral
from typing import Any, Literal

from chem_compute_core.contracts import GateStatus
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core import (
    ArtifactStore,
    ArtifactStoreIntegrityError,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    build_denied_object_store_write_receipt,
    evaluate_object_store_write_admission,
)
from chem_compute_ml.prediction_evaluation import _PredictionRow, _unique_json_object
from chem_compute_ml.random_forest_training import (
    MlRandomForestParameters,
    MlRandomForestTrainingRequest,
    MlRandomForestTrainingResult,
    _load_random_forest,
    _validated_training_input,
)
from chem_compute_ml.training_manifest import MlPreparedTrainingData

_MEDIA_TYPE = "application/vnd.chem-compute.ml-training-archive+json"
_ROLE = "ml_training_archive"


class _ArchiveModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MlRandomForestArchiveSpec(_ArchiveModel):
    training_request: MlRandomForestTrainingRequest
    expected_skops_version: str = Field(pattern=r"^0\.16\.[0-9]+$")
    producer_ref: str = Field(min_length=1)
    training_run_id: str = Field(min_length=1)
    validation_run_id: str = Field(min_length=1)
    evaluation_profile_ref: str = Field(min_length=1)
    max_model_bytes: int = Field(strict=True, gt=0, le=32_000_000)
    max_archive_bytes: int = Field(strict=True, gt=0, le=64_000_000)

    @model_validator(mode="after")
    def check_references(self) -> MlRandomForestArchiveSpec:
        for ref in (
            self.producer_ref,
            self.training_run_id,
            self.validation_run_id,
            self.evaluation_profile_ref,
        ):
            if ref != ref.strip():
                raise ValueError("archive references must be trimmed")
        return self


class MlRandomForestArchiveDocument(_ArchiveModel):
    contract_version: Literal["chem_compute_ml.random_forest_archive.v1"] = (
        "chem_compute_ml.random_forest_archive.v1"
    )
    spec: MlRandomForestArchiveSpec
    model_encoding: Literal["skops_base64"] = "skops_base64"
    model_base64: str = Field(min_length=1)
    model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    validation_rows: tuple[_PredictionRow, ...] = Field(min_length=1)
    model_execution_verified: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation_only"] = "engineering_validation_only"

    @model_validator(mode="before")
    @classmethod
    def check_execution_flag(cls, value: Any) -> Any:
        if isinstance(value, dict) and value.get("model_execution_verified", False) is not False:
            raise ValueError("archive cannot attest model execution")
        return value


@dataclass(frozen=True)
class MlRecoveredRandomForestArchive:
    document: MlRandomForestArchiveDocument
    model_bytes: bytes
    data: MlPreparedTrainingData


def _serialize_model(estimator: Any, spec: MlRandomForestArchiveSpec) -> bytes:
    if version("skops") != spec.expected_skops_version:
        raise ValueError("archive skops version mismatch")
    estimator_type = _load_random_forest(spec.training_request.expected_sklearn_version)
    if type(estimator) is not estimator_type:
        raise ValueError("archive requires the exact supported random forest type")
    from skops.io import dumps

    # No pickle, model card, file I/O, load or trust-list discovery is invoked.
    model_bytes: bytes = dumps(estimator, compression=0, compresslevel=None)
    return model_bytes


def _validated_document(document: MlRandomForestArchiveDocument) -> MlRecoveredRandomForestArchive:
    document = MlRandomForestArchiveDocument.model_validate(document.model_dump())
    spec = document.spec
    _, data, _ = _validated_training_input(spec.training_request)
    if (
        spec.training_request.manifest.request.training_preparation.model_output_contract.serialization_format
        != "skops"
    ):
        raise ValueError("archive requires explicit skops model output format")
    if len(document.model_base64) > 4 * ((spec.max_model_bytes + 2) // 3):
        raise ValueError("archive serialized model byte budget exceeded")
    try:
        raw = base64.b64decode(document.model_base64, validate=True)
    except ValueError as exc:
        raise ValueError("archive invalid base64 model bytes") from exc
    if not raw or len(raw) > spec.max_model_bytes:
        raise ValueError("archive serialized model byte budget exceeded")
    if (
        base64.b64encode(raw).decode("ascii") != document.model_base64
        or sha256(raw).hexdigest() != document.model_sha256
    ):
        raise ValueError("archive serialized model digest or encoding drift")
    if tuple(row.row_sha256 for row in document.validation_rows) != data.validation.row_sha256:
        raise ValueError("archive fixed validation row identity or order mismatch")
    return MlRecoveredRandomForestArchive(document=document, model_bytes=raw, data=data)


def compile_ml_random_forest_archive(
    result: MlRandomForestTrainingResult, spec: MlRandomForestArchiveSpec
) -> MlRandomForestArchiveDocument:
    """Serialize an already fitted in-memory result; no training or storage."""
    spec = MlRandomForestArchiveSpec.model_validate(spec.model_dump())
    training, data, parameters = _validated_training_input(spec.training_request)
    if (
        training.manifest.request.training_preparation.model_output_contract.serialization_format
        != "skops"
    ):
        raise ValueError("archive requires explicit skops model output format")
    if (
        result.manifest != training.manifest
        or result.data != data
        or result.sklearn_version != training.expected_sklearn_version
    ):
        raise ValueError("archive training result and original request mismatch")
    actual = MlRandomForestParameters.model_validate(result.estimator.get_params(deep=False))
    if actual.model_dump() != parameters.model_dump():
        raise ValueError("archive estimator parameter drift")
    for name, expected in (("n_features_in_", len(data.feature_columns)), ("n_outputs_", 1)):
        value = getattr(result.estimator, name, None)
        if isinstance(value, bool) or not isinstance(value, Integral) or value != expected:
            raise ValueError("archive fitted estimator shape mismatch")
    if len(getattr(result.estimator, "estimators_", ())) != parameters.n_estimators:
        raise ValueError("archive fitted estimator tree count mismatch")
    rows = tuple(_PredictionRow.model_validate(row) for row in result.validation_rows)
    if tuple(row.row_sha256 for row in rows) != data.validation.row_sha256:
        raise ValueError("archive fixed validation row identity or order mismatch")
    raw = _serialize_model(result.estimator, spec)
    if not isinstance(raw, bytes) or not raw or len(raw) > spec.max_model_bytes:
        raise ValueError("archive serialized model byte budget exceeded")
    document = MlRandomForestArchiveDocument(
        spec=spec,
        model_base64=base64.b64encode(raw).decode("ascii"),
        model_sha256=sha256(raw).hexdigest(),
        validation_rows=rows,
    )
    canonical_ml_random_forest_archive_bytes(document)
    return document


def canonical_ml_random_forest_archive_bytes(document: MlRandomForestArchiveDocument) -> bytes:
    document = _validated_document(document).document
    raw = json.dumps(
        document.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("ascii")
    if len(raw) > document.spec.max_archive_bytes:
        raise ValueError("archive total byte budget exceeded")
    return raw


def _decode(content: bytes, max_archive_bytes: int) -> MlRecoveredRandomForestArchive:
    if (
        type(max_archive_bytes) is not int
        or not 0 < max_archive_bytes <= 64_000_000
        or len(content) > max_archive_bytes
    ):
        raise ValueError("archive caller byte budget exceeded")
    payload = json.loads(content, object_pairs_hook=_unique_json_object)
    # Validate native numbers before any JSON serialization can turn NaN into null.
    document = MlRandomForestArchiveDocument.model_validate_json(
        json.dumps(payload, allow_nan=False)
    )
    recovered = _validated_document(document)
    if canonical_ml_random_forest_archive_bytes(document) != content:
        raise ValueError("archive canonical content mismatch")
    return recovered


def _key(digest: str) -> str:
    return f"ml/training-archives/{digest}.json"


def _artifact_binding(
    receipt: ObjectStoreWriteReceipt | ObjectStoreReadReceipt,
    *,
    digest: str,
    content: bytes,
    role: str,
    producer: str,
    run_id: str,
) -> None:
    artifact = receipt.artifact_receipt
    if (
        artifact is None
        or artifact.sha256 != digest
        or artifact.byte_size != len(content)
        or artifact.uri != receipt.object_uri
        or artifact.media_type != _MEDIA_TYPE
        or artifact.role != role
        or artifact.producer_ref != producer
        or artifact.producing_run_id != run_id
        or not artifact.artifact_id.strip()
    ):
        raise ArtifactStoreIntegrityError("archive artifact receipt binding mismatch")


def write_ml_random_forest_archive(
    request: ObjectStoreWriteRequest, *, artifact_store: ArtifactStore
) -> ObjectStoreWriteReceipt:
    """Validate one immutable payload, then delegate original authorized write.

    A write exception may follow a successful underlying write. Preserve the
    original request and core receipt; never blindly retry, overwrite or delete.
    """
    request = ObjectStoreWriteRequest.model_validate(request.model_dump())
    if artifact_store.profile_id != request.profile.profile_id:
        raise ArtifactStoreIntegrityError("archive store profile mismatch")
    admission = evaluate_object_store_write_admission(request, adapter_profile=request.profile)
    if not admission.allowed:
        return build_denied_object_store_write_receipt(request, admission)
    recovered = _decode(request.content, request.namespace_policy.max_object_bytes)
    spec = recovered.document.spec
    digest = sha256(request.content).hexdigest()
    if (
        request.object_key != _key(digest)
        or request.media_type != _MEDIA_TYPE
        or request.role != _ROLE
        or request.producer_ref != spec.producer_ref
        or request.producing_run_id != spec.training_run_id
    ):
        raise ValueError("archive write metadata binding mismatch")
    receipt = ObjectStoreWriteReceipt.model_validate(artifact_store.write(request).model_dump())
    if (
        receipt.profile_id != request.profile.profile_id
        or receipt.namespace_id != request.namespace_policy.namespace_id
        or receipt.object_key != request.object_key
        or receipt.content_sha256 != digest
        or receipt.byte_size != len(request.content)
        or receipt.producer_ref != spec.producer_ref
    ):
        raise ArtifactStoreIntegrityError("archive write receipt binding mismatch")
    if receipt.status == ObjectStoreWriteStatus.STORED:
        if (
            receipt.blockers
            or receipt.authorization_gate.status != GateStatus.PASS
            or not receipt.manifest_sha256
            or not receipt.object_uri
            or not receipt.manifest_uri
        ):
            raise ArtifactStoreIntegrityError("archive stored receipt incomplete")
        _artifact_binding(
            receipt,
            digest=digest,
            content=request.content,
            role=_ROLE,
            producer=spec.producer_ref,
            run_id=spec.training_run_id,
        )
    return receipt


def read_ml_random_forest_archive(
    request: ObjectStoreReadRequest, *, artifact_store: ArtifactStore, max_archive_bytes: int
) -> MlRecoveredRandomForestArchive:
    """Read original artifact bytes and sources; never load or execute a model.

    The port controls allocation during I/O; the explicit caller budget bounds
    returned bytes before JSON parsing. Model content is never decompressed.
    """
    request = ObjectStoreReadRequest.model_validate(request.model_dump())
    if artifact_store.profile_id != request.profile.profile_id or request.object_key != _key(
        request.expected_sha256
    ):
        raise ArtifactStoreIntegrityError("archive read profile or key mismatch")
    if type(max_archive_bytes) is not int or not 0 < max_archive_bytes <= 64_000_000:
        raise ValueError("archive caller byte budget exceeded")
    receipt = ObjectStoreReadReceipt.model_validate(artifact_store.read(request).model_dump())
    if (
        receipt.profile_id != request.profile.profile_id
        or receipt.namespace_id != request.namespace_policy.namespace_id
        or receipt.object_key != request.object_key
        or receipt.content_sha256 != request.expected_sha256
        or receipt.manifest_sha256 != request.expected_manifest_sha256
        or receipt.integrity_verified is not True
        or sha256(receipt.content).hexdigest() != request.expected_sha256
    ):
        raise ArtifactStoreIntegrityError("archive read receipt binding mismatch")
    recovered = _decode(receipt.content, max_archive_bytes)
    spec = recovered.document.spec
    if (
        receipt.media_type != _MEDIA_TYPE
        or receipt.role != _ROLE
        or receipt.producer_ref != spec.producer_ref
        or receipt.producing_run_id != spec.training_run_id
    ):
        raise ArtifactStoreIntegrityError("archive read metadata binding mismatch")
    _artifact_binding(
        receipt,
        digest=request.expected_sha256,
        content=receipt.content,
        role=_ROLE,
        producer=spec.producer_ref,
        run_id=spec.training_run_id,
    )
    return recovered
