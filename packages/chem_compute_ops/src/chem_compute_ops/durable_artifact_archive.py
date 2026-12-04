"""Durable latest-checkpoint ownership around the existing artifact archiver.

The caller selects and scopes the state store. A pending write or abandoned
active claim requires explicit reconciliation; this executor never takes it
over, searches for objects, retries an uncertain write or accepts old history.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.durable_state import (
    durable_state_payload_sha256 as digest,
)
from chem_compute_core.object_store import (
    ArtifactStore,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ops.ssh_slurm_artifact_archive import (
    SshSlurmArtifactArchiveCheckpoint,
    SshSlurmArtifactArchiveRead,
    SshSlurmArtifactArchiveRequest,
    _request_binding,
    archive_ssh_slurm_artifact,
    read_ssh_slurm_artifact_archive,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner

DURABLE_ARTIFACT_ARCHIVE_VERSION = "chem_compute_ops.durable_artifact_archive.v1"
_SHA256 = "^[0-9a-f]{64}$"


class _ArchiveState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request: SshSlurmArtifactArchiveRequest
    source_sha256: str = Field(strict=True, pattern=_SHA256)
    collection_sha256: str = Field(strict=True, pattern=_SHA256)
    owner_id: str = Field(strict=True, pattern="^[0-9a-f]{32}$")
    active: bool = Field(strict=True)
    checkpoint: SshSlurmArtifactArchiveCheckpoint | None = None

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        checkpoint = self.checkpoint
        if checkpoint is not None and (
            _request_binding(checkpoint.request) != _request_binding(self.request)
            or checkpoint.source.filename != self.request.filename
            or digest(checkpoint.source.collection_result.model_dump(mode="json"))
            != self.collection_sha256
            or digest(
                checkpoint.source.collection_request.model_dump(
                    mode="json", exclude={"authorization"}
                )
            )
            != digest(
                self.request.collection_request.model_dump(mode="json", exclude={"authorization"})
            )
        ):
            raise ValueError("durable archive checkpoint source binding mismatch")
        if checkpoint is not None and checkpoint.pending_write is not None and not self.active:
            raise ValueError("durable archive pending write requires an active claim")
        return self


@dataclass(frozen=True)
class DurableArtifactArchiveOutcome:
    record: DurableStateRecord
    readback: SshSlurmArtifactArchiveRead


class DurableArtifactArchiveError(RuntimeError):
    """Expose trusted latest progress separately from an unverified exception."""

    def __init__(
        self, *, latest_record: DurableStateRecord | None, original_error: Exception
    ) -> None:
        super().__init__("durable artifact archive refused or stopped; inspect latest state")
        self.latest_record: DurableStateRecord | None = latest_record
        self.original_error: Exception = original_error
        self.record = latest_record
        self.error = original_error


def _request(value: SshSlurmArtifactArchiveRequest) -> SshSlurmArtifactArchiveRequest:
    if not isinstance(value, SshSlurmArtifactArchiveRequest):
        raise ValueError("durable archive requires a validated archive request")
    checked = SshSlurmArtifactArchiveRequest.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    return SshSlurmArtifactArchiveRequest.model_validate_json(
        checked.model_dump_json(), strict=True
    )


def archive_id_for(request: SshSlurmArtifactArchiveRequest) -> str:
    """Lock a physical destination independently of mutable source/authority data."""
    request = _request(request)
    destination = request.destination
    base_uri = destination.profile.base_uri
    if destination.profile.backend.value == "local_file":
        base_uri = Path(base_uri.removeprefix("file://")).resolve().as_uri()
    else:
        base_uri = base_uri.rstrip("/")
    return "artifact-archive." + digest(
        {
            "base_uri": base_uri,
            "namespace_id": destination.namespace_policy.namespace_id,
            "object_key": destination.object_key,
        }
    )


class DurableArtifactArchiver:
    def __init__(self, *, store: DurableStateStorePort, state_namespace: str = "vasp_submission") -> None:
        if not isinstance(store, DurableStateStorePort):
            raise ValueError("durable archive requires a DurableStateStorePort")
        DurableStateKey(scope=state_namespace, entity_id="namespace-check")
        self.store = store
        self.scope = "ops.artifact_archives." + state_namespace

    archive_id_for = staticmethod(archive_id_for)

    def _key(self, archive_id: str) -> DurableStateKey:
        if (
            not isinstance(archive_id, str)
            or re.fullmatch(r"artifact-archive\.[0-9a-f]{64}", archive_id) is None
        ):
            raise ValueError("durable archive ID is invalid")
        return DurableStateKey(scope=self.scope, entity_id=archive_id)

    def read(self, archive_id: str) -> DurableStateRecord | None:
        key = self._key(archive_id)
        record = self.store.read(key)
        if record is None:
            return None
        if not isinstance(record, DurableStateRecord):
            raise ValueError("durable archive store returned an invalid record")
        record = DurableStateRecord.model_validate(record.model_dump(mode="python"), strict=True)
        record = DurableStateRecord.model_validate_json(record.model_dump_json(), strict=True)
        if record.key != key or record.schema_ref != DURABLE_ARTIFACT_ARCHIVE_VERSION:
            raise ValueError("durable archive record key or schema mismatch")
        state = _ArchiveState.model_validate_json(json.dumps(record.payload), strict=True)
        if digest(state.model_dump(mode="json")) != record.payload_sha256:
            raise ValueError("durable archive record model identity mismatch")
        if archive_id_for(state.request) != archive_id:
            raise ValueError("durable archive destination identity mismatch")
        return record

    def _commit(
        self, archive_id: str, state: _ArchiveState, previous: DurableStateRecord | None
    ) -> DurableStateRecord:
        revision = previous.revision if previous is not None else 0
        payload = state.model_dump(mode="json")
        receipt = self.store.compare_and_set(
            DurableStateWriteRequest(
                key=self._key(archive_id),
                schema_ref=DURABLE_ARTIFACT_ARCHIVE_VERSION,
                expected_revision=revision,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        if not isinstance(receipt, DurableStateWriteReceipt):
            raise ValueError("durable archive compare-and-set returned an invalid receipt")
        receipt = DurableStateWriteReceipt.model_validate(
            receipt.model_dump(mode="python"), strict=True
        )
        expected_status = (
            DurableStateWriteStatus.UPDATED if previous else DurableStateWriteStatus.CREATED
        )
        if (
            receipt.status != expected_status
            or receipt.current_revision != revision + 1
            or receipt.record is None
            or receipt.record.key != self._key(archive_id)
            or receipt.record.schema_ref != DURABLE_ARTIFACT_ARCHIVE_VERSION
            or receipt.record.payload != payload
        ):
            raise ValueError("durable archive ownership or revision was not acquired")
        latest = self.read(archive_id)
        if latest is None or latest != receipt.record:
            raise ValueError("durable archive checkpoint readback mismatch")
        return latest

    def execute(
        self,
        request: SshSlurmArtifactArchiveRequest,
        *,
        runner: SshSlurmRunner,
        artifact_store: ArtifactStore,
        source_sha256: str,
        expected_collection_sha256: str,
        guard: Callable[[], None],
    ) -> DurableArtifactArchiveOutcome:
        archive_id: str | None = None
        owner_id: str | None = None
        commit_uncertain = False
        latest: DurableStateRecord | None = None
        try:
            request = _request(request)
            archive_id = owned_id = archive_id_for(request)
            latest = self.read(archive_id)
            state = _ArchiveState(
                request=request,
                source_sha256=source_sha256,
                collection_sha256=expected_collection_sha256,
                owner_id=uuid4().hex,
                active=True,
            )
            if not callable(guard):
                raise ValueError("durable archive requires a current-operation guard")
            checkpoint = None
            if latest is not None:
                previous = _ArchiveState.model_validate(latest.payload)
                if (
                    _request_binding(previous.request) != _request_binding(request)
                    or previous.source_sha256 != source_sha256
                    or previous.collection_sha256 != expected_collection_sha256
                ):
                    raise ValueError("durable archive request or source pins changed")
                checkpoint = previous.checkpoint
                if previous.active or (
                    checkpoint is not None and checkpoint.pending_write is not None
                ):
                    raise ValueError("durable archive has an active or unknown operation")
                if checkpoint is not None and checkpoint.complete:
                    readback = read_ssh_slurm_artifact_archive(
                        checkpoint,
                        runner=runner,
                        artifact_store=artifact_store,
                        collection_request=request.collection_request,
                    )
                    if readback.original_artifact.byte_size > request.max_bytes:
                        raise ValueError("durable archive recovery exceeds caller byte budget")
                    return DurableArtifactArchiveOutcome(latest, readback)
            collection = runner.read_artifact_collection(request.collection_request)
            if (
                collection is None
                or digest(collection.model_dump(mode="json")) != expected_collection_sha256
            ):
                raise ValueError("durable archive original collection pin mismatch")
            guard()
            state = state.model_copy(update={"checkpoint": checkpoint})
            try:
                latest = self._commit(owned_id, state, latest)
            except Exception:
                commit_uncertain = True
                raise
            owner_id = state.owner_id

            def assert_owned_latest() -> None:
                nonlocal commit_uncertain
                current = self.read(owned_id)
                if (
                    current is None
                    or current != latest
                    or current.payload["owner_id"] != owner_id
                    or not current.payload["active"]
                ):
                    commit_uncertain = True
                    raise ValueError("durable archive progress lost its owner")

            def save(value: SshSlurmArtifactArchiveCheckpoint) -> None:
                nonlocal latest, state, commit_uncertain
                assert_owned_latest()
                guard()
                assert_owned_latest()
                state = state.model_copy(update={"checkpoint": value})
                # Validate the detached checkpoint and all its pinned source facts.
                state = _ArchiveState.model_validate_json(state.model_dump_json(), strict=True)
                try:
                    latest = self._commit(owned_id, state, latest)
                except Exception:
                    commit_uncertain = True
                    raise

            class OwnedStore:
                def __getattr__(self, name: str) -> Any:
                    return getattr(artifact_store, name)

                def read(self, request: ObjectStoreReadRequest) -> ObjectStoreReadReceipt:
                    return artifact_store.read(request)

                def write(self, request: ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt:
                    assert_owned_latest()
                    guard()
                    assert_owned_latest()
                    result = artifact_store.write(request)
                    assert_owned_latest()
                    guard()
                    assert_owned_latest()
                    return result

            assert_owned_latest()
            guard()
            assert_owned_latest()
            completed = archive_ssh_slurm_artifact(
                request,
                runner=runner,
                artifact_store=OwnedStore(),
                on_checkpoint=save,
                resume_from=checkpoint,
            )
            readback = read_ssh_slurm_artifact_archive(
                completed,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=request.collection_request,
            )
            assert_owned_latest()
            guard()
            assert_owned_latest()
            try:
                latest = self._commit(owned_id, state.model_copy(update={"active": False}), latest)
            except Exception:
                commit_uncertain = True
                raise
            return DurableArtifactArchiveOutcome(latest, readback)
        except Exception as error:
            try:
                latest = self.read(archive_id) if archive_id is not None else None
                if (
                    owner_id is not None
                    and archive_id is not None
                    and not commit_uncertain
                    and latest is not None
                ):
                    current = _ArchiveState.model_validate(latest.payload)
                    if (
                        current.active
                        and current.owner_id == owner_id
                        and (current.checkpoint is None or current.checkpoint.pending_write is None)
                    ):
                        # The acquired claim authorizes its own known-error cleanup.
                        # No object is written and no unconfirmed checkpoint is adopted.
                        latest = self._commit(
                            archive_id, current.model_copy(update={"active": False}), latest
                        )
            except Exception:
                # A failed cleanup/ack is itself uncertain: retain actual latest,
                # never retry a CAS or replace it with the archiver's memory state.
                try:
                    latest = self.read(archive_id) if archive_id is not None else None
                except Exception:
                    latest = None
            raise DurableArtifactArchiveError(latest_record=latest, original_error=error) from error
