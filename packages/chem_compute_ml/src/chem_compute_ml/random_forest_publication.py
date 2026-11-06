"""Publish an existing archive through the original store, then evaluate/handoff.

No model is loaded or executed. Writes are sequential, not transactional. A
caller must save completed original receipts to resume; uncertain writes need
reconciliation, never a blind retry. The worker's read-only port is unchanged.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from hashlib import sha256
from typing import Literal, cast

from chem_compute_core.contracts import GateStatus
from chem_compute_core.local_engine_files import local_reference_path
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core import (
    ArtifactStore,
    ArtifactStoreIntegrityError,
    ObjectStoreBackend,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    evaluate_object_store_write_admission,
)
from chem_compute_ml.random_forest_archive import (
    _MEDIA_TYPE,
    _ROLE,
    _decode,
    _key,
    write_ml_random_forest_archive,
)
from chem_compute_ml.random_forest_handoff import (
    MlRandomForestHandoffReceipt,
    MlRandomForestHandoffRequest,
    compile_ml_random_forest_handoff,
)
from chem_compute_ml.random_forest_validation import (
    MlRandomForestValidationRequest,
    _canonical,
    _read_output,
    evaluate_ml_random_forest_validation,
    prepare_ml_random_forest_validation_predictions,
)


class _PublicationModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MlRandomForestPublicationRequest(_PublicationModel):
    contract_version: Literal["chem_compute_ml.random_forest_publication.v1"]
    request_id: str = Field(min_length=1)
    # This explicitly scopes all three writes. Derived requests preserve every
    # permission/scope field; no namespace widening or new ticket is performed.
    archive_write_request: ObjectStoreWriteRequest
    max_archive_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_model_bytes: int = Field(strict=True, gt=0, le=32_000_000)
    max_prediction_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_dataset_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_rows: int = Field(strict=True, gt=0, le=1_000_000)
    max_total_payload_bytes: int = Field(strict=True, gt=0, le=192_000_000)

    @model_validator(mode="after")
    def check_reference(self) -> MlRandomForestPublicationRequest:
        if self.request_id != self.request_id.strip():
            raise ValueError("publication reference must be trimmed")
        return self


class MlRandomForestPublicationReceipt(_PublicationModel):
    contract_version: Literal["chem_compute_ml.random_forest_publication_receipt.v1"] = (
        "chem_compute_ml.random_forest_publication_receipt.v1"
    )
    request: MlRandomForestPublicationRequest
    write_receipts: tuple[ObjectStoreWriteReceipt, ...] = Field(min_length=3, max_length=3)
    handoff: MlRandomForestHandoffReceipt
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class MlRandomForestPublicationError(RuntimeError):
    """Preserve confirmed progress and the last attempted write for reconciliation.

    ``completed_writes`` may be serialized and supplied explicitly on resume.
    ``attempted_write`` is not evidence that a write failed or succeeded. Even
    when ``last_write_receipt`` exists, a failed readback is not a checkpoint.
    """

    def __init__(
        self,
        stage: str,
        completed_writes: Iterable[ObjectStoreWriteReceipt],
        attempted_write: ObjectStoreWriteRequest | None,
        last_write_receipt: ObjectStoreWriteReceipt | None,
    ) -> None:
        super().__init__(f"random forest publication stopped at {stage}; reconcile before retry")
        self.stage = stage
        self.completed_writes = tuple(completed_writes)
        self.attempted_write = attempted_write
        self.last_write_receipt = last_write_receipt


def _derived(
    template: ObjectStoreWriteRequest,
    *,
    content: bytes,
    prefix: str,
    suffix: str,
    role: str,
    media_type: str,
    run_id: str | None,
) -> ObjectStoreWriteRequest:
    digest = sha256(content).hexdigest()
    return ObjectStoreWriteRequest.model_validate(
        {
            **template.model_dump(),
            "object_key": f"{prefix}/{digest}.{suffix}",
            "content": content,
            "role": role,
            "media_type": media_type,
            "producing_run_id": run_id,
            "idempotency_key": f"{template.idempotency_key}.{role}.{digest}",
            "expected_existing_manifest_sha256": None,
        }
    )


def _verified_read(
    write: ObjectStoreWriteRequest,
    receipt: ObjectStoreWriteReceipt,
    artifact_store: ArtifactStore,
) -> ObjectStoreReadRequest:
    receipt = ObjectStoreWriteReceipt.model_validate(receipt.model_dump())
    if (
        receipt.status != ObjectStoreWriteStatus.STORED
        or receipt.blockers
        or receipt.authorization_gate.status != GateStatus.PASS
        or receipt.authorization_gate.blockers
        or receipt.profile_id != write.profile.profile_id
        or receipt.namespace_id != write.namespace_policy.namespace_id
        or receipt.object_key != write.object_key
        or receipt.content_sha256 != sha256(write.content).hexdigest()
        or receipt.byte_size != len(write.content)
        or receipt.producer_ref != write.producer_ref
        or receipt.persistent_write_scope != write.profile.persistent_write_scope
        or receipt.artifact_receipt is None
        or not receipt.object_uri
        or not receipt.manifest_uri
        or not receipt.manifest_sha256
    ):
        raise ArtifactStoreIntegrityError("publication stored receipt binding mismatch")
    read = ObjectStoreReadRequest(
        profile=write.profile,
        namespace_policy=write.namespace_policy,
        object_key=write.object_key,
        expected_sha256=receipt.content_sha256,
        expected_manifest_sha256=receipt.manifest_sha256,
    )
    read_receipt = _read_output(
        read,
        artifact_store=artifact_store,
        expected_content=write.content,
        media_type=write.media_type,
        role=write.role,
        producer=write.producer_ref,
        run_id=write.producing_run_id,
        return_receipt=True,
    )
    if (
        read_receipt.artifact_receipt != receipt.artifact_receipt
        or read_receipt.object_uri != receipt.object_uri
        or read_receipt.manifest_uri != receipt.manifest_uri
        or read_receipt.authorization_receipt_ref != receipt.authorization_receipt_ref
    ):
        raise ArtifactStoreIntegrityError("publication write/read artifact mismatch")
    return read


def publish_ml_random_forest_validation(
    request: MlRandomForestPublicationRequest,
    *,
    artifact_store: ArtifactStore,
    completed_writes: tuple[ObjectStoreWriteReceipt, ...] = (),
    on_checkpoint: Callable[[tuple[ObjectStoreWriteReceipt, ...]], None] | None = None,
) -> MlRandomForestPublicationReceipt:
    """Publish archive/model/predictions and reuse the original evaluator/handoff.

    The original archive write supplies authorization for each derived write.
    All three keys must already fit its namespace. A supplied checkpoint is a
    prefix of original confirmed receipts, re-read before further writes. An
    unknown existing object is never adopted, overwritten or automatically
    retried. Exceptions retain confirmed progress and the attempted request.
    The optional callback receives each original receipt prefix only after
    verified readback, including replayed prefixes. A callback failure stops
    before the next write and retains that confirmed prefix in the exception;
    the caller must reconcile any uncertain checkpoint-file publication.
    """
    return _publish(
        request, artifact_store, completed_writes, read_only=False, on_checkpoint=on_checkpoint
    )


def _publish(
    request: MlRandomForestPublicationRequest,
    artifact_store: ArtifactStore,
    completed_writes: Iterable[ObjectStoreWriteReceipt],
    *,
    read_only: bool,
    on_checkpoint: Callable[[tuple[ObjectStoreWriteReceipt, ...]], None] | None = None,
) -> MlRandomForestPublicationReceipt:
    request = MlRandomForestPublicationRequest.model_validate(request.model_dump())
    completed_writes = tuple(
        ObjectStoreWriteReceipt.model_validate(item.model_dump()) for item in completed_writes
    )
    if len(completed_writes) > 3 or (read_only and len(completed_writes) != 3):
        raise ValueError("publication requires an ordered prefix of at most three receipts")
    template = request.archive_write_request
    if (
        template.profile.backend != ObjectStoreBackend.LOCAL_FILE
        or artifact_store.profile_id != template.profile.profile_id
    ):
        raise ValueError("publication requires the original local store profile")
    recovered = _decode(template.content, request.max_archive_bytes)
    spec = recovered.document.spec
    snapshot = (
        spec.training_request.manifest.request.training_preparation.input_preview.dataset_snapshot
    )
    if (
        template.object_key != _key(sha256(template.content).hexdigest())
        or template.media_type != _MEDIA_TYPE
        or template.role != _ROLE
        or template.producer_ref != spec.producer_ref
        or template.producing_run_id != spec.training_run_id
    ):
        raise ValueError("publication archive write metadata mismatch")
    if (
        len(recovered.model_bytes) > request.max_model_bytes
        or len(template.content) + len(recovered.model_bytes) + request.max_prediction_bytes
        > request.max_total_payload_bytes
        or snapshot.row_count > request.max_rows
        or any(
            local_reference_path(item.source_path).stat().st_size > request.max_dataset_bytes
            for item in snapshot.source_hashes
        )
    ):
        raise ValueError("publication model, dataset or total byte budget exceeded")
    metrics = tuple(spec.training_request.manifest.request.training_preparation.metrics)
    if not metrics or len(set(metrics)) != len(metrics) or set(metrics) - {"mae", "rmse"}:
        raise ValueError("publication requires original validation-supported metrics")
    model_write = _derived(
        template,
        content=recovered.model_bytes,
        prefix="ml/models",
        suffix="skops",
        role="model",
        media_type="application/x-skops",
        run_id=spec.training_run_id,
    )
    # These two payloads are already known. Prediction bytes bind the observed
    # stored model ID, so their exact key/admission is checked after model readback.
    # Do not probe a fictitious digest: a policy may permit only the actual key.
    for index, write in enumerate((template, model_write)):
        if index < len(completed_writes):
            continue  # A read-only replay never renews or consumes write authority.
        admission = evaluate_object_store_write_admission(write, adapter_profile=template.profile)
        if not admission.allowed:
            raise ValueError(f"publication write admission denied: {admission.blockers}")
    confirmed: list[ObjectStoreWriteReceipt] = []
    attempted: ObjectStoreWriteRequest | None = None
    last_receipt: ObjectStoreWriteReceipt | None = None
    stage = "archive"

    def store_or_replay(write: ObjectStoreWriteRequest) -> ObjectStoreReadRequest:
        nonlocal attempted, last_receipt
        index = len(confirmed)
        if index < len(completed_writes):
            receipt = completed_writes[index]
        else:
            admission = evaluate_object_store_write_admission(
                write, adapter_profile=template.profile
            )
            if not admission.allowed:
                raise ValueError(f"publication write admission denied: {admission.blockers}")
            attempted, last_receipt = write, None
            receipt = (
                write_ml_random_forest_archive(write, artifact_store=artifact_store)
                if index == 0
                else artifact_store.write(write)
            )
            last_receipt = receipt
        read = _verified_read(write, receipt, artifact_store)
        confirmed.append(ObjectStoreWriteReceipt.model_validate(receipt.model_dump()))
        if on_checkpoint is not None:
            on_checkpoint(tuple(confirmed))
        attempted = last_receipt = None
        return read

    try:
        archive_read = store_or_replay(template)
        stage = "model"
        model_read = store_or_replay(model_write)
        stage = "predictions"
        output = prepare_ml_random_forest_validation_predictions(
            archive_read,
            model_read,
            artifact_store=artifact_store,
            max_archive_bytes=request.max_archive_bytes,
            max_model_bytes=request.max_model_bytes,
            max_prediction_bytes=request.max_prediction_bytes,
        )
        prediction_write = _derived(
            template,
            content=output.content,
            prefix="ml/validation",
            suffix="json",
            role="raw_output",
            media_type="application/json",
            run_id=spec.validation_run_id,
        )
        prediction_read = store_or_replay(prediction_write)
        stage = "evaluation"
        validation = evaluate_ml_random_forest_validation(
            MlRandomForestValidationRequest(
                contract_version="chem_compute_ml.random_forest_validation.v1",
                request_id=f"{request.request_id}.validation",
                archive_request=archive_read,
                model_request=model_read,
                prediction_request=prediction_read,
                # Checked above: metrics are a unique subset of {"mae", "rmse"}.
                metric_names=cast(
                    tuple[Literal["mae", "rmse"], ...],
                    tuple(spec.training_request.manifest.request.training_preparation.metrics),
                ),
                max_archive_bytes=request.max_archive_bytes,
                max_model_bytes=request.max_model_bytes,
                max_prediction_bytes=request.max_prediction_bytes,
                max_dataset_bytes=request.max_dataset_bytes,
                max_rows=request.max_rows,
            ),
            artifact_store=artifact_store,
        )
        stage = "handoff"
        handoff = compile_ml_random_forest_handoff(
            MlRandomForestHandoffRequest(
                contract_version="chem_compute_ml.random_forest_handoff.v1",
                request_id=f"{request.request_id}.handoff",
                validation_receipt=validation,
            ),
            artifact_store=artifact_store,
        )
    except Exception as exc:
        raise MlRandomForestPublicationError(stage, confirmed, attempted, last_receipt) from exc
    payload = {
        "contract_version": "chem_compute_ml.random_forest_publication_receipt.v1",
        "request": request.model_dump(mode="json"),
        "write_receipts": [item.model_dump(mode="json") for item in confirmed],
        "handoff": handoff.model_dump(mode="json"),
    }
    return MlRandomForestPublicationReceipt(
        request=request,
        write_receipts=tuple(confirmed),
        handoff=handoff,
        receipt_sha256=sha256(_canonical(payload)).hexdigest(),
    )


def validate_ml_random_forest_publication_receipt(
    receipt: MlRandomForestPublicationReceipt, *, artifact_store: ArtifactStore
) -> MlRandomForestPublicationReceipt:
    """Re-read all original objects/sources and rebuild evaluation, without writes."""
    original = _canonical(receipt.model_dump(mode="json"))
    receipt = MlRandomForestPublicationReceipt.model_validate(receipt.model_dump())
    replayed = _publish(receipt.request, artifact_store, receipt.write_receipts, read_only=True)
    if _canonical(replayed.model_dump(mode="json")) != original:
        raise ValueError("publication receipt drift")
    return replayed
