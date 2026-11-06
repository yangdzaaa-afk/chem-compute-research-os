"""Exclusive local materialization of a confirmed original artifact archive.

Callers retain receipts in their trusted scope. A failed or interrupted publish
is uncertain: no final file is deleted, adopted or automatically overwritten.
Readback uses the original receipt and never renews authority or writes files.
"""

from __future__ import annotations

import json
import math
import stat
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Final, Literal, Self, TypeVar

from chem_compute_core.authorization import (
    AuthorizationDecisionEvaluationModel,
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import ArtifactReceipt, GateStatus, RunnerArtifactCollectionRequest
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.file_output import PinnedOutputDirectory, publish_new_bytes
from chem_compute_core.object_store import ArtifactStore
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ops.ssh_slurm_artifact_archive import (
    SshSlurmArtifactArchiveCheckpoint,
    SshSlurmArtifactArchiveRead,
    read_ssh_slurm_artifact_archive,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner

ARTIFACT_MATERIALIZATION_PROFILE = "ops.artifact_materialization.v1"
_VERSION: Final = "chem_compute_ops.artifact_local_materialization.v1"
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
IdentityInt = Annotated[int, Field(strict=True, ge=0)]
_M = TypeVar("_M", bound=BaseModel)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _directory(path: str | Path) -> Path:
    value = str(path)
    result = Path(value)
    if (
        not result.is_absolute()
        or str(result) != value
        or ".." in result.parts
        or any(c in value for c in "\r\n\0")
    ):
        raise ValueError("materialization requires an explicit normalized absolute directory")
    return result


def artifact_materialization_command(
    directory: str | Path, artifact: ArtifactReceipt, *, filename: str
) -> str:
    """Exact authorization scope, serialized as data; never executed as a shell command."""
    if filename in {"", ".", ".."} or any(c in filename for c in "/\\\r\n\0"):
        raise ValueError("materialization requires one original filename")
    return json.dumps(
        {
            "action": "artifact.materialize",
            "directory": str(_directory(directory)),
            "filename": filename,
            "original_artifact": artifact.model_dump(mode="json"),
            "profile": ARTIFACT_MATERIALIZATION_PROFILE,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )


class ArtifactMaterializationRequest(_Model):
    checkpoint: SshSlurmArtifactArchiveCheckpoint
    collection_request: RunnerArtifactCollectionRequest
    destination_directory: str
    max_bytes: int = Field(strict=True, ge=0)
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        _directory(self.destination_directory)
        if not self.checkpoint.complete:
            raise ValueError("materialization requires a complete confirmed archive")
        if self.authorization_ticket is not None:
            budget = self.authorization_ticket.resource_limits.get("storage_bytes")
            if budget is not None:
                try:
                    valid_budget = not isinstance(budget, bool) and math.isfinite(float(budget))
                except (ValueError, TypeError, OverflowError):
                    valid_budget = False
                if not valid_budget:
                    raise ValueError("materialization requires a finite numeric storage budget")
        return self


class ArtifactMaterializationReceipt(_Model):
    contract_version: Literal["chem_compute_ops.artifact_local_materialization.v1"] = _VERSION
    receipt_id: str
    request: ArtifactMaterializationRequest
    archive_checkpoint_sha256: Digest
    collection_result_sha256: Digest
    original_artifact: ArtifactReceipt
    archived_artifact: ArtifactReceipt
    directory_identity: tuple[IdentityInt, IdentityInt]
    file_identity: tuple[
        IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt
    ]
    authorization_receipt: AuthorizationEvidenceReceiptModel

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        expected = "artifact.materialization." + durable_state_payload_sha256(
            self.model_dump(mode="json", exclude={"receipt_id"})
        )
        if self.receipt_id != expected:
            raise ValueError("materialization receipt content identity mismatch")
        return self

    @property
    def path(self) -> Path:
        return Path(self.request.destination_directory) / self.request.checkpoint.request.filename


class ArtifactMaterializationPreparation(_Model):
    """Caller-retained proof of the exact prepared file before final publication."""

    contract_version: Literal["chem_compute_ops.artifact_materialization_preparation.v1"] = (
        "chem_compute_ops.artifact_materialization_preparation.v1"
    )
    preparation_id: str
    request: ArtifactMaterializationRequest
    archive_checkpoint_sha256: Digest
    collection_result_sha256: Digest
    original_artifact: ArtifactReceipt
    archived_artifact: ArtifactReceipt
    directory_identity: tuple[IdentityInt, IdentityInt]
    staging_filename: str = Field(pattern=r"^\.chem-publish-[0-9a-f]{32}\.tmp$")
    staged_file_identity: tuple[
        IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt
    ]
    authorization_receipt: AuthorizationEvidenceReceiptModel

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        expected = "artifact.materialization.preparation." + durable_state_payload_sha256(
            self.model_dump(mode="json", exclude={"preparation_id"})
        )
        if (
            self.preparation_id != expected
            or self.staging_filename == self.request.checkpoint.request.filename
            or not stat.S_ISREG(self.staged_file_identity[2])
            or self.staged_file_identity[3] != self.original_artifact.byte_size
            or self.staged_file_identity[6] != 1
        ):
            raise ValueError("materialization preparation identity mismatch")
        return self


class ArtifactMaterializationReconciliation(_Model):
    """Explicit recovery binds the original preparation and newly observed full receipt."""

    contract_version: Literal["chem_compute_ops.artifact_materialization_reconciliation.v1"] = (
        "chem_compute_ops.artifact_materialization_reconciliation.v1"
    )
    reconciliation_id: str
    preparation: ArtifactMaterializationPreparation
    receipt: ArtifactMaterializationReceipt

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        expected = "artifact.materialization.reconciliation." + durable_state_payload_sha256(
            self.model_dump(mode="json", exclude={"reconciliation_id"})
        )
        fields = (
            "request",
            "archive_checkpoint_sha256",
            "collection_result_sha256",
            "original_artifact",
            "archived_artifact",
            "directory_identity",
            "authorization_receipt",
        )
        if (
            self.reconciliation_id != expected
            or durable_state_payload_sha256(
                self.preparation.model_dump(mode="json", include=set(fields))
            )
            != durable_state_payload_sha256(
                self.receipt.model_dump(mode="json", include=set(fields))
            )
            or self.receipt.file_identity[:5] != self.preparation.staged_file_identity[:5]
            or self.receipt.file_identity[6] != 1
        ):
            raise ValueError("materialization reconciliation identity mismatch")
        return self


class ArtifactMaterializationError(RuntimeError):
    def __init__(
        self,
        stage: str,
        *,
        authorization_receipt: AuthorizationEvidenceReceiptModel,
        publication_may_have_occurred: bool = False,
    ) -> None:
        super().__init__(f"artifact materialization stopped at {stage}; inspect without overwrite")
        self.stage = stage
        self.authorization_receipt = _snapshot(authorization_receipt)
        self.publication_may_have_occurred = publication_may_have_occurred


def _digest(model: BaseModel) -> str:
    return durable_state_payload_sha256(model.model_dump(mode="json"))


def _snapshot(model: _M) -> _M:
    checked = type(model).model_validate_json(model.model_dump_json())
    if _digest(checked) != _digest(model):
        raise ValueError("materialization model JSON identity changed during validation")
    return checked


def _admission(
    request: ArtifactMaterializationRequest,
    artifact: ArtifactReceipt,
    *,
    now: datetime | None = None,
) -> AuthorizationDecisionEvaluationModel:
    return evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action="artifact.materialize",
        target_environment="local",
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            "archive.checkpoint." + _digest(request.checkpoint),
            request.collection_request.request_id,
            artifact.artifact_id,
            request.collection_request.run_handle.run_id,
        ],
        runner_profile_ref=ARTIFACT_MATERIALIZATION_PROFILE,
        command=artifact_materialization_command(
            request.destination_directory, artifact, filename=request.checkpoint.request.filename
        ),
        requested_resources={"storage_bytes": artifact.byte_size},
        now=now,
    )


def _archive(
    request: ArtifactMaterializationRequest,
    runner: SshSlurmRunner,
    store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
) -> SshSlurmArtifactArchiveRead:
    # Reject over-budget requests before the potentially large archive read.
    source = request.checkpoint.source
    names = source.collection_request.collection_package.expected_required_files
    artifact = source.collection_result.artifact_bundle.artifacts[names.index(source.filename)]
    if artifact.byte_size > request.max_bytes:
        raise ValueError("materialization exceeds caller byte budget")
    result = read_ssh_slurm_artifact_archive(
        request.checkpoint,
        runner=runner,
        artifact_store=store,
        collection_request=collection_request,
    )
    if not result.complete or len(result.content) > request.max_bytes:
        raise ValueError("materialization requires complete archive within caller byte budget")
    return result


def _verify_content(
    directory: PinnedOutputDirectory,
    filename: str,
    request: ArtifactMaterializationRequest,
    original: ArtifactReceipt,
) -> tuple[int, ...]:
    content, identity = directory.read_bytes(filename, max_bytes=request.max_bytes)
    if len(content) != original.byte_size or sha256(content).hexdigest() != original.sha256:
        raise ValueError("materialized content differs from original artifact")
    return identity


def materialize_archived_artifact(
    request: ArtifactMaterializationRequest,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    revalidate: Callable[[], None] | None = None,
    on_prepared: Callable[[ArtifactMaterializationPreparation], None] | None = None,
) -> ArtifactMaterializationReceipt:
    """Write one original filename into an existing directory, with independent authority.

    Existing names always fail, even identical bytes. Save the returned receipt
    for read_materialized_artifact. Failure after publication requires explicit
    inspection; repeating this function never adopts an unreceipted file.
    An optional synchronous application guard must return None or raise. It runs
    immediately before publication and after verified readback on the pinned
    directory; it is not retained or invoked during historical receipt reads.
    Optional on_prepared must persist the detached original preparation and
    return None before final publication. Sources/authority are checked again
    afterwards. Only an explicitly retained preparation can reconcile a lost
    publication reply; omitting it preserves the original v1 behavior.
    """
    if on_prepared is not None and not callable(on_prepared):
        raise ValueError("materialization preparation callback must be callable")
    request = _snapshot(request)
    recovered = _archive(request, runner, artifact_store, request.collection_request)
    original = recovered.original_artifact
    filename = request.checkpoint.request.filename
    with PinnedOutputDirectory(Path(request.destination_directory)) as directory:
        identity = directory.identity
        admission = _admission(request, original)
        if admission.gate.status != GateStatus.PASS:
            raise ArtifactMaterializationError("admission", authorization_receipt=admission.receipt)
        try:
            if revalidate is not None and revalidate() is not None:
                raise ValueError("materialization revalidation must return None")
        except Exception as error:
            raise ArtifactMaterializationError(
                "current_source_or_authority", authorization_receipt=admission.receipt
            ) from error
        try:
            directory.verify()

            def prepared(staging_filename: str, staged_identity: tuple[int, ...]) -> None:
                payload = {
                    **_materialization_payload(request, recovered, identity, admission.receipt),
                    "staging_filename": staging_filename,
                    "staged_file_identity": staged_identity,
                }
                digest = durable_state_payload_sha256(
                    json.loads(
                        json.dumps(
                            {
                                "contract_version": "chem_compute_ops.artifact_materialization_preparation.v1",
                                **payload,
                            },
                            default=_json_value,
                        )
                    )
                )
                preparation = ArtifactMaterializationPreparation(
                    preparation_id="artifact.materialization.preparation." + digest, **payload
                )
                # Only installed as on_staged when on_prepared is provided.
                if on_prepared is not None and on_prepared(_snapshot(preparation)) is not None:
                    raise ValueError("materialization preparation callback must return None")
                directory.verify()
                if _admission(request, original).gate.status != GateStatus.PASS:
                    raise ValueError("materialization authority expired during preparation")
                if revalidate is not None and revalidate() is not None:
                    raise ValueError("materialization revalidation must return None")
                directory.verify()

            publish_new_bytes(
                Path(filename),
                recovered.content,
                parent_fd=directory.fd,
                **({"on_staged": prepared} if on_prepared is not None else {}),
            )
            file_identity = _verify_content(directory, filename, request, original)
            if directory.identity != identity:
                raise ValueError("materialization directory identity changed")
            if revalidate is not None and revalidate() is not None:
                raise ValueError("materialization revalidation must return None")
            directory.verify()
        except Exception as error:
            raise ArtifactMaterializationError(
                "publication_or_verification",
                authorization_receipt=admission.receipt,
                publication_may_have_occurred=True,
            ) from error
    return _materialization_receipt(
        {
            **_materialization_payload(request, recovered, identity, admission.receipt),
            "file_identity": file_identity,
        }
    )


def _materialization_payload(
    request: ArtifactMaterializationRequest,
    recovered: SshSlurmArtifactArchiveRead,
    identity: tuple[int, ...],
    authorization_receipt: AuthorizationEvidenceReceiptModel,
) -> dict[str, Any]:
    return dict(
        request=request,
        archive_checkpoint_sha256=_digest(request.checkpoint),
        collection_result_sha256=_digest(request.checkpoint.source.collection_result),
        original_artifact=recovered.original_artifact,
        archived_artifact=recovered.archived_artifact,
        directory_identity=identity,
        authorization_receipt=authorization_receipt,
    )


def _materialization_receipt(payload: dict[str, Any]) -> ArtifactMaterializationReceipt:
    unsigned = {"contract_version": _VERSION, **payload}
    # Normalize models and tuples to their exact JSON representation.
    digest = durable_state_payload_sha256(json.loads(json.dumps(unsigned, default=_json_value)))
    return ArtifactMaterializationReceipt(
        receipt_id="artifact.materialization." + digest, **payload
    )


def _json_value(value: BaseModel) -> Any:
    return value.model_dump(mode="json")


def read_materialized_artifact(
    receipt: ArtifactMaterializationReceipt,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
) -> ArtifactMaterializationReceipt:
    """Recheck original archive, historical write authority and unchanged local identity.

    This performs only reads. Expired historical authority is evaluated at its
    original receipt time. No current ticket is requested and nothing is repaired.
    """
    receipt = _snapshot(receipt)
    collection_request = _snapshot(collection_request)
    request = receipt.request
    recovered = _archive(request, runner, artifact_store, collection_request)
    admission = _admission(
        request, recovered.original_artifact, now=receipt.authorization_receipt.created_at
    )
    if (
        receipt.archive_checkpoint_sha256 != _digest(request.checkpoint)
        or receipt.collection_result_sha256 != _digest(request.checkpoint.source.collection_result)
        or receipt.original_artifact != recovered.original_artifact
        or receipt.archived_artifact != recovered.archived_artifact
        or admission.gate.status != GateStatus.PASS
        or _digest(admission.receipt) != _digest(receipt.authorization_receipt)
    ):
        raise ValueError("materialization original archive or historical admission mismatch")
    with PinnedOutputDirectory(Path(request.destination_directory)) as directory:
        if directory.identity != receipt.directory_identity:
            raise ValueError("materialization directory identity changed")
        identity = _verify_content(
            directory, request.checkpoint.request.filename, request, recovered.original_artifact
        )
        if identity != receipt.file_identity:
            raise ValueError("materialization file identity changed")
    return receipt


def reconcile_materialized_artifact(
    preparation: ArtifactMaterializationPreparation,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
) -> ArtifactMaterializationReconciliation:
    """Read an explicitly prepared publication after lost acknowledgement.

    This does not adopt an arbitrary matching file. The final name must still
    identify the exact staged dev/inode/mode/size/mtime and original bytes, in
    the original directory. Link/unlink changes ctime/link count, so the newly
    observed full identity is bound by the reconciliation receipt. No write,
    current authority renewal, publication, cleanup or automatic retry occurs.
    """
    if not isinstance(preparation, ArtifactMaterializationPreparation):
        raise TypeError("explicit materialization preparation is required")
    preparation = _snapshot(preparation)
    collection_request = _snapshot(collection_request)
    request = preparation.request
    expected = _prepared_archive(preparation, runner, artifact_store, collection_request)
    with PinnedOutputDirectory(Path(request.destination_directory)) as directory:
        if directory.identity != preparation.directory_identity:
            raise ValueError("materialization prepared directory identity changed")
        identity = _verify_content(
            directory, request.checkpoint.request.filename, request, preparation.original_artifact
        )
        if identity[:5] != preparation.staged_file_identity[:5]:
            raise ValueError("materialized file is not the original staged identity")
    receipt = _materialization_receipt({**expected, "file_identity": identity})
    read_materialized_artifact(
        receipt, runner=runner, artifact_store=artifact_store, collection_request=collection_request
    )
    payload: dict[str, Any] = {"preparation": preparation, "receipt": receipt}
    digest = durable_state_payload_sha256(
        json.loads(
            json.dumps(
                {
                    "contract_version": "chem_compute_ops.artifact_materialization_reconciliation.v1",
                    **payload,
                },
                default=_json_value,
            )
        )
    )
    return ArtifactMaterializationReconciliation(
        reconciliation_id="artifact.materialization.reconciliation." + digest, **payload
    )


def _prepared_archive(
    preparation: ArtifactMaterializationPreparation,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
) -> dict[str, Any]:
    """Shared original archive and historical preparation admission validation."""
    request = preparation.request
    recovered = _archive(request, runner, artifact_store, collection_request)
    admission = _admission(
        request, recovered.original_artifact, now=preparation.authorization_receipt.created_at
    )
    expected = _materialization_payload(
        request, recovered, preparation.directory_identity, admission.receipt
    )
    actual = preparation.model_dump(mode="json", include=set(expected))
    if admission.gate.status != GateStatus.PASS or durable_state_payload_sha256(
        actual
    ) != durable_state_payload_sha256(json.loads(json.dumps(expected, default=_json_value))):
        raise ValueError("materialization preparation archive or historical admission mismatch")
    return expected


def read_materialization_reconciliation(
    reconciliation: ArtifactMaterializationReconciliation,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
) -> ArtifactMaterializationReconciliation:
    """Recheck a retained reconciliation without refreshing any file identity."""
    if not isinstance(reconciliation, ArtifactMaterializationReconciliation):
        raise TypeError("explicit materialization reconciliation is required")
    reconciliation = _snapshot(reconciliation)
    observed = reconcile_materialized_artifact(
        reconciliation.preparation,
        runner=runner,
        artifact_store=artifact_store,
        collection_request=collection_request,
    )
    if _digest(observed) != _digest(reconciliation):
        raise ValueError("materialization reconciliation changed after original observation")
    return reconciliation
