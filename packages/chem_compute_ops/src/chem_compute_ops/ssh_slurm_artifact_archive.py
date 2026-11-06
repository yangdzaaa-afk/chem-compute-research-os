"""Checkpointed single-file archival over the original runner and ArtifactStore.

The caller durably retains every latest checkpoint in its trusted scope. Pending
writes are uncertain after interruption and are never automatically reissued.
No artifact store, queue, local materializer or authorization issuer lives here.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Final, Literal, Self, TypeVar

from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    build_compute_authorization_evidence_receipt,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    ArtifactReceipt,
    GateStatus,
    RunnerArtifactCollectionRequest,
    RunnerArtifactCollectionResult,
)
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.object_store import (
    ARTIFACT_STORE_CONTRACT_VERSION,
    ArtifactStore,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    evaluate_object_store_write_admission,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ops.remote_artifact_bytes import artifact_bytes_command
from chem_compute_ops.remote_artifact_manifest import validate_manifest_request
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner

ARCHIVE_VERSION: Final = "chem_compute_ops.ssh_slurm_artifact_archive.v1"
_ARCHIVE_MEDIA = "application/vnd.chem-compute.ssh-slurm-artifact-archive+json"
_ARCHIVE_ROLE = "artifact_archive"

_M = TypeVar("_M", bound=BaseModel)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SshSlurmArtifactArchiveDestination(_Model):
    profile: ObjectStoreProfile
    namespace_policy: ObjectStoreNamespacePolicy
    object_key: str = Field(min_length=1)
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    authorization_command: str | None = None
    retain_until: datetime | None = None


class SshSlurmArtifactArchiveRequest(_Model):
    collection_request: RunnerArtifactCollectionRequest
    filename: str
    max_bytes: int = Field(strict=True, ge=0)
    destination: SshSlurmArtifactArchiveDestination

    @model_validator(mode="after")
    def validate_bound(self) -> Self:
        validate_manifest_request([self.filename], self.max_bytes)
        return self


class _Source(_Model):
    collection_request: RunnerArtifactCollectionRequest
    collection_result: RunnerArtifactCollectionResult
    filename: str
    read_authorization_receipt: AuthorizationEvidenceReceiptModel


class SshSlurmArtifactArchiveCheckpoint(_Model):
    contract_version: Literal["chem_compute_ops.ssh_slurm_artifact_archive.v1"] = ARCHIVE_VERSION
    request: SshSlurmArtifactArchiveRequest
    source: _Source
    raw_write_receipt: ObjectStoreWriteReceipt | None = None
    raw_admission_receipt: AuthorizationEvidenceReceiptModel | None = None
    descriptor_write_receipt: ObjectStoreWriteReceipt | None = None
    descriptor_admission_receipt: AuthorizationEvidenceReceiptModel | None = None
    descriptor_destination: SshSlurmArtifactArchiveDestination | None = None
    pending_write: Literal["raw", "descriptor"] | None = None

    @model_validator(mode="after")
    def validate_prefix(self) -> Self:
        if self.raw_write_receipt is not None and self.raw_admission_receipt is None:
            raise ValueError("raw archive receipt requires its admission receipt")
        if self.descriptor_write_receipt is not None and (
            self.raw_write_receipt is None
            or self.descriptor_admission_receipt is None
            or self.descriptor_destination is None
        ):
            raise ValueError("descriptor archive receipt requires its completed prefix")
        if (self.pending_write == "raw" and self.raw_write_receipt is not None) or (
            self.pending_write == "descriptor"
            and (self.raw_write_receipt is None or self.descriptor_write_receipt is not None)
        ):
            raise ValueError("archive pending write conflicts with its completed prefix")
        return self

    @property
    def complete(self) -> bool:
        return self.descriptor_write_receipt is not None and self.pending_write is None


@dataclass(frozen=True)
class SshSlurmArtifactArchiveRead:
    checkpoint: SshSlurmArtifactArchiveCheckpoint
    content: bytes
    original_artifact: ArtifactReceipt
    archived_artifact: ArtifactReceipt
    complete: bool


class SshSlurmArtifactArchiveError(RuntimeError):
    def __init__(
        self,
        stage: str,
        checkpoint: SshSlurmArtifactArchiveCheckpoint,
        *,
        last_write_receipt: ObjectStoreWriteReceipt | None = None,
        admission_receipt: AuthorizationEvidenceReceiptModel | None = None,
    ) -> None:
        super().__init__(f"artifact archive stopped at {stage}; retain checkpoint and reconcile")
        self.stage = stage
        self.checkpoint = _snapshot(checkpoint)
        self.last_write_receipt = (
            _snapshot(last_write_receipt) if last_write_receipt is not None else None
        )
        self.admission_receipt = (
            _snapshot(admission_receipt) if admission_receipt is not None else None
        )


def _snapshot(model: _M) -> _M:
    checked = type(model).model_validate_json(model.model_dump_json())
    if _digest(checked) != _digest(model):
        raise ValueError("archive model JSON identity changed during validation")
    return checked


def _digest(model: BaseModel) -> str:
    return durable_state_payload_sha256(model.model_dump(mode="json"))


def _collection_binding(request: RunnerArtifactCollectionRequest) -> str:
    return durable_state_payload_sha256(request.model_dump(mode="json", exclude={"authorization"}))


def _request_binding(request: SshSlurmArtifactArchiveRequest) -> str:
    payload = request.model_dump(mode="json", exclude={"max_bytes"})
    payload["collection_request"].pop("authorization")
    for field in ("authorization_ticket", "operator", "purpose"):
        payload["destination"].pop(field)
    return durable_state_payload_sha256(payload)


def _source_artifact(source: _Source) -> ArtifactReceipt:
    names = source.collection_request.collection_package.expected_required_files
    if source.filename not in names:
        raise ValueError("archive filename is absent from original collection")
    return source.collection_result.artifact_bundle.artifacts[names.index(source.filename)]


def _verify_source(
    source: _Source,
    *,
    runner: SshSlurmRunner,
    current_request: RunnerArtifactCollectionRequest,
) -> ArtifactReceipt:
    if _collection_binding(source.collection_request) != _collection_binding(current_request):
        raise ValueError("archive original collection request mismatch")
    collection = runner.read_artifact_collection(_snapshot(current_request))
    if collection is None or _digest(collection) != _digest(source.collection_result):
        raise ValueError("archive original completed collection changed or is missing")
    artifact = _source_artifact(source)
    receipt = source.read_authorization_receipt
    command = artifact_bytes_command(
        source.filename, expected_sha256=artifact.sha256, byte_size=artifact.byte_size
    )
    authorization = source.collection_request.authorization
    gate = runner._authorization_gate(
        authorization=authorization,
        action="run.collect",
        command=command,
        requested_profile_id=current_request.run_handle.runner_profile_id,
        now=receipt.created_at,
    )
    expected = build_compute_authorization_evidence_receipt(
        authorization,
        gate=gate,
        action="run.collect",
        target_environment=f"cluster:{runner.target}",
        authoritative_refs=[
            current_request.run_handle.run_id,
            current_request.request_id,
            artifact.artifact_id,
        ],
        runner_profile_ref=current_request.run_handle.runner_profile_id,
        command=" ".join(command),
        now=receipt.created_at,
    )
    if (
        gate.status != GateStatus.PASS
        or _digest(receipt) != _digest(expected)
        or artifact.byte_size > authorization.max_storage_gb * 1024**3
    ):
        raise ValueError("archive historical byte-read authority mismatch")
    return artifact.model_copy(deep=True)


def _write_request(
    request: SshSlurmArtifactArchiveRequest,
    content: bytes,
    *,
    artifact: ArtifactReceipt,
    descriptor: bool = False,
) -> ObjectStoreWriteRequest:
    target = request.destination
    return ObjectStoreWriteRequest(
        **target.model_dump(exclude={"object_key", "idempotency_key"}),
        object_key=target.object_key + (".archive.json" if descriptor else ""),
        idempotency_key=target.idempotency_key + (".archive" if descriptor else ""),
        content=content,
        role=_ARCHIVE_ROLE if descriptor else artifact.role,
        media_type=_ARCHIVE_MEDIA if descriptor else artifact.media_type,
        producer_ref=request.collection_request.request_id,
        producing_run_id=artifact.producing_run_id,
    )


def _descriptor_content(checkpoint: SshSlurmArtifactArchiveCheckpoint) -> bytes:
    payload = checkpoint.model_dump(
        mode="json",
        include={
            "contract_version",
            "request",
            "source",
            "raw_write_receipt",
            "raw_admission_receipt",
        },
    )
    return (
        json.dumps(
            payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
        )
        + "\n"
    ).encode()


def _verify_write(write: ObjectStoreWriteRequest, receipt: ObjectStoreWriteReceipt) -> None:
    artifact = receipt.artifact_receipt
    if (
        receipt.status != ObjectStoreWriteStatus.STORED
        or receipt.blockers
        or receipt.authorization_gate.status != GateStatus.PASS
        or receipt.authorization_gate.blockers
        or receipt.profile_id != write.profile.profile_id
        or receipt.namespace_id != write.namespace_policy.namespace_id
        or receipt.object_key != write.object_key
        or receipt.content_sha256 != sha256(write.content).hexdigest()
        or type(receipt.byte_size) is not int
        or receipt.byte_size != len(write.content)
        or receipt.producer_ref != write.producer_ref
        or receipt.persistent_write_scope != write.profile.persistent_write_scope
        or not receipt.object_uri
        or not receipt.manifest_uri
        or not receipt.manifest_sha256
        or receipt.authorization_receipt_ref.ref_type != "authorization_receipt"
        or artifact is None
        or artifact.sha256 != receipt.content_sha256
        or artifact.byte_size != receipt.byte_size
        or type(artifact.byte_size) is not int
        or artifact.uri != receipt.object_uri
        or str(artifact.role) != str(write.role)
        or artifact.media_type != write.media_type
        or artifact.producer_ref != write.producer_ref
        or artifact.producing_run_id != write.producing_run_id
    ):
        raise ValueError("archive object write receipt binding mismatch")


def _verified_read(
    write: ObjectStoreWriteRequest,
    receipt: ObjectStoreWriteReceipt,
    store: ArtifactStore,
    *,
    readback: ObjectStoreReadReceipt | None = None,
) -> ObjectStoreReadReceipt:
    receipt = _snapshot(receipt)
    _verify_write(write, receipt)
    manifest_sha256 = receipt.manifest_sha256
    receipt_artifact = receipt.artifact_receipt
    if manifest_sha256 is None or receipt_artifact is None:
        raise ValueError("archive object write receipt binding mismatch")
    result = (
        readback
        if readback is not None
        else store.read(
            ObjectStoreReadRequest(
                profile=write.profile,
                namespace_policy=write.namespace_policy,
                object_key=write.object_key,
                expected_sha256=receipt.content_sha256,
                expected_manifest_sha256=manifest_sha256,
                object_version_id=receipt.object_version_id,
                manifest_version_id=receipt.manifest_version_id,
            )
        )
    )
    # JSON metadata identity matters, including bool/int differences; binary is
    # separately hashed and never passed through JSON's UTF-8 bytes conversion.
    if type(result.content) is not bytes:
        raise ValueError("archive object read content is not bytes")
    original_metadata = durable_state_payload_sha256(
        result.model_dump(mode="json", exclude={"content"})
    )
    result = ObjectStoreReadReceipt.model_validate(result.model_dump())
    if original_metadata != durable_state_payload_sha256(
        result.model_dump(mode="json", exclude={"content"})
    ):
        raise ValueError("archive object read metadata JSON identity mismatch")
    expected = {
        "profile_id": receipt.profile_id,
        "namespace_id": receipt.namespace_id,
        "object_key": receipt.object_key,
        "object_uri": receipt.object_uri,
        "manifest_uri": receipt.manifest_uri,
        "content_sha256": receipt.content_sha256,
        "manifest_sha256": receipt.manifest_sha256,
        "producer_ref": write.producer_ref,
        "producing_run_id": write.producing_run_id,
        "media_type": write.media_type,
        "role": str(write.role),
        "authorization_receipt_ref": receipt.authorization_receipt_ref.model_dump(mode="json"),
        "artifact_receipt": receipt_artifact.model_dump(mode="json"),
        "object_version_id": receipt.object_version_id,
        "manifest_version_id": receipt.manifest_version_id,
        "retention_mode": receipt.retention_mode,
        "retain_until": receipt.retain_until,
        "retention_verified": receipt.retention_verified,
    }
    actual = result.model_dump(mode="python")
    actual["role"] = str(result.role)
    actual["authorization_receipt_ref"] = result.authorization_receipt_ref.model_dump(mode="json")
    actual["artifact_receipt"] = result.artifact_receipt.model_dump(mode="json")
    if (
        result.contract_version != ARTIFACT_STORE_CONTRACT_VERSION
        or any(actual[k] != v for k, v in expected.items())
        or result.integrity_verified is not True
        or type(result.content) is not bytes
        or result.content != write.content
    ):
        raise ValueError("archive object readback binding mismatch")
    return result


def _verify_admission(
    write: ObjectStoreWriteRequest, receipt: AuthorizationEvidenceReceiptModel | None
) -> None:
    if receipt is None:
        raise ValueError("archive historical object admission mismatch")
    expected = evaluate_authorization_ticket_for_side_effect(
        write.authorization_ticket,
        action="object_store.write",
        target_environment=write.profile.target_environment,
        operator=write.operator,
        purpose=write.purpose,
        authoritative_refs=[
            write.profile.authorization_ref,
            write.producer_ref,
            *([write.producing_run_id] if write.producing_run_id else []),
        ],
        runner_profile_ref=write.profile.profile_id,
        command=write.authorization_command,
        requested_resources={"storage_bytes": len(write.content)},
        now=receipt.created_at,
    )
    if expected.gate.status != GateStatus.PASS or _digest(expected.receipt) != _digest(receipt):
        raise ValueError("archive historical object admission mismatch")


def read_ssh_slurm_artifact_archive(
    checkpoint: SshSlurmArtifactArchiveCheckpoint,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
) -> SshSlurmArtifactArchiveRead:
    """Read the confirmed prefix only. Does not renew authority, write or use transport."""
    checkpoint = _snapshot(checkpoint)
    collection_request = _snapshot(collection_request)
    _check_store(checkpoint.request, artifact_store)
    if checkpoint.source.filename != checkpoint.request.filename or _digest(
        checkpoint.source.collection_request
    ) != _digest(checkpoint.request.collection_request):
        raise ValueError("archive checkpoint original request mismatch")
    if checkpoint.raw_write_receipt is None:
        raise ValueError("archive checkpoint has no confirmed raw object")
    artifact = _verify_source(checkpoint.source, runner=runner, current_request=collection_request)
    if artifact.byte_size > checkpoint.request.max_bytes:
        raise ValueError("archive checkpoint exceeds original caller byte budget")
    # The original object bytes are read using their pinned stored hashes first;
    # request metadata below is reconstructed with these actual bytes.
    target = checkpoint.request.destination
    receipt = checkpoint.raw_write_receipt
    if receipt.manifest_sha256 is None:
        raise ValueError("archive checkpoint raw receipt has no manifest digest")
    raw = artifact_store.read(
        ObjectStoreReadRequest(
            profile=target.profile,
            namespace_policy=target.namespace_policy,
            object_key=target.object_key,
            expected_sha256=artifact.sha256,
            expected_manifest_sha256=receipt.manifest_sha256,
            object_version_id=receipt.object_version_id,
            manifest_version_id=receipt.manifest_version_id,
        )
    )
    content = raw.content
    if (
        type(content) is not bytes
        or len(content) != artifact.byte_size
        or sha256(content).hexdigest() != artifact.sha256
    ):
        raise ValueError("archive raw bytes differ from original collection")
    write = _write_request(checkpoint.request, content, artifact=artifact)
    _verify_admission(write, checkpoint.raw_admission_receipt)
    read = _verified_read(write, receipt, artifact_store, readback=raw)
    if checkpoint.descriptor_write_receipt is not None:
        descriptor_request = _snapshot(
            checkpoint.request.model_copy(update={"destination": checkpoint.descriptor_destination})
        )
        if _request_binding(descriptor_request) != _request_binding(checkpoint.request):
            raise ValueError("archive descriptor destination binding mismatch")
        write = _write_request(
            descriptor_request, _descriptor_content(checkpoint), artifact=artifact, descriptor=True
        )
        _verify_admission(write, checkpoint.descriptor_admission_receipt)
        _verified_read(write, checkpoint.descriptor_write_receipt, artifact_store)
        # Descriptor writes may use a renewed ticket/actor. Its actual receipt
        # remains in the checkpoint; the immutable descriptor binds raw history.
    _verify_source(checkpoint.source, runner=runner, current_request=collection_request)
    return SshSlurmArtifactArchiveRead(
        checkpoint=checkpoint,
        content=bytes(read.content),
        original_artifact=artifact,
        archived_artifact=read.artifact_receipt.model_copy(deep=True),
        complete=checkpoint.complete,
    )


def _check_store(request: SshSlurmArtifactArchiveRequest, store: ArtifactStore) -> None:
    if (
        store.contract_version != ARTIFACT_STORE_CONTRACT_VERSION
        or store.profile_id != request.destination.profile.profile_id
    ):
        raise ValueError("archive ArtifactStore profile or contract mismatch")


def archive_ssh_slurm_artifact(
    request: SshSlurmArtifactArchiveRequest,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    on_checkpoint: Callable[[SshSlurmArtifactArchiveCheckpoint], None],
    resume_from: SshSlurmArtifactArchiveCheckpoint | None = None,
) -> SshSlurmArtifactArchiveCheckpoint:
    """Archive exact bytes then their provenance, retaining each write intent.

    Persist each latest detached checkpoint before returning from on_checkpoint.
    Unknown writes require reconciliation; rollback/loss of caller checkpoints
    cannot be detected here. Completed replay uses reads only. Later writes need
    current object authority; archived history does not grant present permission.
    """
    request = _snapshot(request)
    _check_store(request, artifact_store)
    checkpoint = _snapshot(resume_from) if resume_from is not None else None
    if checkpoint is not None:
        if _request_binding(request) != _request_binding(checkpoint.request):
            raise ValueError("archive resume request binding mismatch")
        if _source_artifact(checkpoint.source).byte_size > request.max_bytes:
            raise ValueError("archive resume exceeds caller byte budget")
        if checkpoint.pending_write is not None:
            raise SshSlurmArtifactArchiveError("unknown_" + checkpoint.pending_write, checkpoint)
        recovered = read_ssh_slurm_artifact_archive(
            checkpoint,
            runner=runner,
            artifact_store=artifact_store,
            collection_request=request.collection_request,
        )
        if recovered.original_artifact.byte_size > request.max_bytes:
            raise ValueError("archive resume exceeds caller byte budget")
        if checkpoint.complete:
            return _snapshot(checkpoint)
        content, artifact = recovered.content, recovered.original_artifact
    else:
        collection = runner.read_artifact_collection(request.collection_request)
        if collection is None:
            raise ValueError("archive requires original saved completed collection")
        result = runner.read_artifact_bytes(
            request.collection_request, filename=request.filename, max_bytes=request.max_bytes
        )
        source = _Source(
            collection_request=request.collection_request,
            collection_result=collection,
            filename=request.filename,
            read_authorization_receipt=runner.get_authorization_receipt(
                result.authorization_receipt_ref
            ),
        )
        artifact = _verify_source(source, runner=runner, current_request=request.collection_request)
        if _digest(artifact) != _digest(
            result.artifact
        ) or result.collection_result_sha256 != _digest(collection):
            raise ValueError("archive byte read original identity mismatch")
        content = result.content
        if (
            type(content) is not bytes
            or len(content) != artifact.byte_size
            or sha256(content).hexdigest() != artifact.sha256
        ):
            raise ValueError("archive byte read content mismatch")
        checkpoint = SshSlurmArtifactArchiveCheckpoint(request=request, source=source)
    if artifact.byte_size > request.max_bytes:
        raise ValueError("archive resume exceeds caller byte budget")
    for descriptor in (False, True):
        if not descriptor and checkpoint.raw_write_receipt is not None:
            continue
        content_to_write = _descriptor_content(checkpoint) if descriptor else content
        write = _write_request(request, content_to_write, artifact=artifact, descriptor=descriptor)
        admission = evaluate_object_store_write_admission(
            write, adapter_profile=request.destination.profile
        )
        if not admission.allowed:
            raise SshSlurmArtifactArchiveError(
                "descriptor_admission" if descriptor else "raw_admission",
                checkpoint,
                admission_receipt=admission.authorization_receipt,
            )
        kind = "descriptor" if descriptor else "raw"
        updates: dict[str, object] = {
            "pending_write": kind,
            kind + "_admission_receipt": admission.authorization_receipt,
        }
        if descriptor:
            updates["descriptor_destination"] = request.destination
        checkpoint = _snapshot(checkpoint.model_copy(update=updates))
        receipt: ObjectStoreWriteReceipt | None = None
        try:
            on_checkpoint(_snapshot(checkpoint))
            _verify_source(
                checkpoint.source, runner=runner, current_request=request.collection_request
            )
            receipt = _snapshot(artifact_store.write(write.model_copy(deep=True)))
            _verified_read(write, receipt, artifact_store)
            _verify_source(
                checkpoint.source, runner=runner, current_request=request.collection_request
            )
            checkpoint = _snapshot(
                checkpoint.model_copy(
                    update={kind + "_write_receipt": receipt, "pending_write": None}
                )
            )
            on_checkpoint(_snapshot(checkpoint))
        except Exception as exc:
            raise SshSlurmArtifactArchiveError(
                kind, checkpoint, last_write_receipt=locals().get("receipt")
            ) from exc
    try:
        read_ssh_slurm_artifact_archive(
            checkpoint,
            runner=runner,
            artifact_store=artifact_store,
            collection_request=request.collection_request,
        )
    except Exception as exc:
        raise SshSlurmArtifactArchiveError("final_readback", checkpoint) from exc
    return _snapshot(checkpoint)
