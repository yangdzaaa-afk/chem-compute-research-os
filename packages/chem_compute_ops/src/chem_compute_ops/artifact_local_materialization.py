"""Exclusive local materialization of a confirmed original artifact archive.

Callers retain receipts in their trusted scope. A failed or interrupted publish
is uncertain: no final file is deleted, adopted or automatically overwritten.
Readback uses the original receipt and never renews authority or writes files.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from chem_compute_core.authorization import (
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
    read_ssh_slurm_artifact_archive,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner

ARTIFACT_MATERIALIZATION_PROFILE = "ops.artifact_materialization.v1"
_VERSION = "chem_compute_ops.artifact_local_materialization.v1"
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
IdentityInt = Annotated[int, Field(strict=True, ge=0)]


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
    def validate_scope(self):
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
    def validate_identity(self):
        expected = "artifact.materialization." + durable_state_payload_sha256(
            self.model_dump(mode="json", exclude={"receipt_id"})
        )
        if self.receipt_id != expected:
            raise ValueError("materialization receipt content identity mismatch")
        return self

    @property
    def path(self) -> Path:
        return Path(self.request.destination_directory) / self.request.checkpoint.request.filename


class ArtifactMaterializationError(RuntimeError):
    def __init__(self, stage, *, authorization_receipt, publication_may_have_occurred=False):
        super().__init__(f"artifact materialization stopped at {stage}; inspect without overwrite")
        self.stage = stage
        self.authorization_receipt = _snapshot(authorization_receipt)
        self.publication_may_have_occurred = publication_may_have_occurred


def _digest(model):
    return durable_state_payload_sha256(model.model_dump(mode="json"))


def _snapshot(model):
    checked = type(model).model_validate_json(model.model_dump_json())
    if _digest(checked) != _digest(model):
        raise ValueError("materialization model JSON identity changed during validation")
    return checked


def _admission(request, artifact, *, now: datetime | None = None):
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


def _archive(request, runner, store, collection_request):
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


def _verify_content(directory, filename, request, original):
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
) -> ArtifactMaterializationReceipt:
    """Write one original filename into an existing directory, with independent authority.

    Existing names always fail, even identical bytes. Save the returned receipt
    for read_materialized_artifact. Failure after publication requires explicit
    inspection; repeating this function never adopts an unreceipted file.
    An optional synchronous application guard must return None or raise. It runs
    immediately before publication and after verified readback on the pinned
    directory; it is not retained or invoked during historical receipt reads.
    """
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
            publish_new_bytes(Path(filename), recovered.content, parent_fd=directory.fd)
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
    payload = dict(
        request=request,
        archive_checkpoint_sha256=_digest(request.checkpoint),
        collection_result_sha256=_digest(request.checkpoint.source.collection_result),
        original_artifact=original,
        archived_artifact=recovered.archived_artifact,
        directory_identity=identity,
        file_identity=file_identity,
        authorization_receipt=admission.receipt,
    )
    unsigned = {"contract_version": _VERSION, **payload}
    # Normalize models and tuples to their exact JSON representation.
    digest = durable_state_payload_sha256(json.loads(json.dumps(unsigned, default=_json_value)))
    return ArtifactMaterializationReceipt(
        receipt_id="artifact.materialization." + digest, **payload
    )


def _json_value(value):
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
