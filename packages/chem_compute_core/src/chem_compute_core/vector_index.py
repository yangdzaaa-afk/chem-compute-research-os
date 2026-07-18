from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .authorization import AuthorizationTicketModel, SideEffectLevel
from .contracts import DomainRef, GateResult, SecretRef
from .lifecycle_events import StoragePlane

VECTOR_INDEX_CONTRACT_VERSION = "chem_compute_core.vector_index.v1"
_VECTOR_INDEX_CONTRACT_VERSION_PATTERN = r"^chem_compute_core\.vector_index\.v1$"
_SAFE_QDRANT_COLLECTION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class VectorIndexBackend(StrEnum):
    LOCAL_JSONL = "local_jsonl"
    QDRANT = "qdrant"


class VectorIndexDistance(StrEnum):
    COSINE = "cosine"
    DOT = "dot"
    EUCLID = "euclid"
    MANHATTAN = "manhattan"


class VectorIndexWriteStatus(StrEnum):
    STORED = "stored"
    DENIED = "denied"


class VectorIndexRebuildStatus(StrEnum):
    REBUILT = "rebuilt"
    UNCHANGED = "unchanged"
    DENIED = "denied"
    FAILED = "failed"


class VectorIndexRollbackStatus(StrEnum):
    ROLLED_BACK = "rolled_back"
    DENIED = "denied"
    FAILED = "failed"


class VectorIndexProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=VECTOR_INDEX_CONTRACT_VERSION,
        pattern=_VECTOR_INDEX_CONTRACT_VERSION_PATTERN,
    )
    profile_id: str = Field(min_length=1)
    backend: VectorIndexBackend
    index_uri: str = Field(min_length=1)
    collection_name: str = Field(min_length=1)
    dimension: int = Field(gt=0)
    distance: VectorIndexDistance | None = None
    provider_id: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    target_environment: str = Field(default="local", min_length=1)
    storage_plane: StoragePlane = StoragePlane.QDRANT
    local_only: bool = True
    shared_infrastructure_allowed: bool = False
    persistent_write_scope: str = "local_vector_index_only"
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P3
    max_vectors: int = Field(default=1000, gt=0)
    api_key_secret_ref: SecretRef | None = None
    verify_tls: bool = True
    timeout_seconds: int = Field(default=30, ge=1, le=300)

    @model_validator(mode="after")
    def validate_profile_boundary(self) -> VectorIndexProfile:
        if self.storage_plane != StoragePlane.QDRANT:
            raise ValueError("vector index profiles must target the Qdrant vector plane")
        if _SAFE_QDRANT_COLLECTION.fullmatch(self.collection_name) is None:
            raise ValueError("vector index profiles require a safe collection name")
        if self.backend == VectorIndexBackend.LOCAL_JSONL:
            if not self.index_uri.startswith("file://"):
                raise ValueError("local vector index profiles require file:// index_uri")
            if not Path(self.index_uri.removeprefix("file://")).is_absolute():
                raise ValueError("local vector index profiles require an absolute index path")
            if self.shared_infrastructure_allowed:
                raise ValueError("local vector index cannot allow shared infrastructure")
            if not self.local_only:
                raise ValueError("local vector index profiles must be local_only")
            if self.persistent_write_scope != "local_vector_index_only":
                raise ValueError(
                    "local vector index profiles must use local_vector_index_only scope"
                )
            if self.distance is not None or self.api_key_secret_ref is not None:
                raise ValueError("local vector index profiles cannot bind Qdrant settings")
            return self

        parsed = urlsplit(self.index_uri)
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.hostname is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Qdrant index_uri must be a credential-free service root")
        if self.distance is None:
            raise ValueError("Qdrant profiles require an explicit vector distance")
        if self.local_only:
            raise ValueError("Qdrant profiles cannot be local_only")
        if self.persistent_write_scope != "qdrant_collection_alias_only":
            raise ValueError(
                "Qdrant profiles must use qdrant_collection_alias_only write scope"
            )
        if self.requested_side_effect_level not in {
            SideEffectLevel.P4,
            SideEffectLevel.P5,
            SideEffectLevel.P6,
        }:
            raise ValueError("Qdrant profiles require a P4+ side-effect level")
        if self.shared_infrastructure_allowed:
            if parsed.scheme != "https" or not self.verify_tls:
                raise ValueError("shared Qdrant profiles require verified HTTPS")
            if self.api_key_secret_ref is None:
                raise ValueError("shared Qdrant profiles require an API-key SecretRef")
        elif parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("isolated Qdrant profiles must use a loopback endpoint")
        return self


class VectorIndexRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    vector_id: str = Field(min_length=1)
    embedding: tuple[float, ...] = Field(min_length=1)
    metadata: dict[str, str] = Field(default_factory=dict)
    source_ref: str = Field(min_length=1)
    artifact_receipt_refs: tuple[str, ...] = ()

    @field_validator("artifact_receipt_refs")
    @classmethod
    def validate_artifact_receipt_refs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not ref.strip() for ref in value):
            raise ValueError("artifact receipt refs cannot be blank")
        if len(set(value)) != len(value):
            raise ValueError("artifact receipt refs must be unique")
        return value


class VectorIndexWriteRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: VectorIndexProfile
    records: tuple[VectorIndexRecord, ...] = Field(min_length=1)
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)


class VectorIndexWriteReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=VECTOR_INDEX_CONTRACT_VERSION,
        pattern=_VECTOR_INDEX_CONTRACT_VERSION_PATTERN,
    )
    status: VectorIndexWriteStatus
    profile_id: str = Field(min_length=1)
    collection_name: str = Field(min_length=1)
    record_ids: tuple[str, ...] = ()
    vector_count: int = Field(ge=0)
    dimension: int = Field(gt=0)
    index_uri: str | None = None
    authorization_gate: GateResult
    blockers: tuple[str, ...] = ()
    source_refs: tuple[str, ...] = ()
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "local_vector_index_only"


class VectorIndexRebuildRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: VectorIndexProfile
    records: tuple[VectorIndexRecord, ...] = Field(min_length=1)
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    authoritative_source_ref: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_rebuild_boundary(self) -> VectorIndexRebuildRequest:
        if self.profile.backend != VectorIndexBackend.QDRANT:
            raise ValueError("Qdrant rebuild requests require a Qdrant profile")
        if len(self.records) > self.profile.max_vectors:
            raise ValueError("vector count exceeds the profile limit")
        seen: set[str] = set()
        for record in self.records:
            if record.vector_id in seen:
                raise ValueError(f"duplicate vector id: {record.vector_id}")
            seen.add(record.vector_id)
            if len(record.embedding) != self.profile.dimension:
                raise ValueError(f"embedding dimension mismatch: {record.vector_id}")
            if not record.artifact_receipt_refs:
                raise ValueError(
                    f"Qdrant records require artifact receipt refs: {record.vector_id}"
                )
        return self


class VectorIndexSnapshotMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    collection_name: str = Field(min_length=1)
    snapshot_name: str = Field(min_length=1)
    checksum: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    created_at: datetime | None = None


class VectorIndexRollbackPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: str = Field(min_length=1)
    alias_name: str = Field(min_length=1)
    replacement_collection_name: str = Field(min_length=1)
    previous_collection_name: str | None = None
    record_set_sha256: str = Field(min_length=64, max_length=64)
    authoritative_source_ref: str = Field(min_length=1)
    snapshot: VectorIndexSnapshotMetadata | None = None

    @field_validator("record_set_sha256")
    @classmethod
    def validate_record_set_sha256(cls, value: str) -> str:
        if _SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("record_set_sha256 must be a lowercase SHA-256 digest")
        return value


class VectorIndexRebuildReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=VECTOR_INDEX_CONTRACT_VERSION,
        pattern=_VECTOR_INDEX_CONTRACT_VERSION_PATTERN,
    )
    status: VectorIndexRebuildStatus
    profile_id: str = Field(min_length=1)
    collection_name: str = Field(min_length=1)
    active_collection_name: str | None = None
    previous_collection_name: str | None = None
    record_set_sha256: str = Field(min_length=64, max_length=64)
    record_ids: tuple[str, ...] = ()
    vector_count: int = Field(ge=0)
    dimension: int = Field(gt=0)
    source_refs: tuple[str, ...] = ()
    artifact_receipt_refs: tuple[str, ...] = ()
    authoritative_source_ref: str = Field(min_length=1)
    snapshot: VectorIndexSnapshotMetadata | None = None
    rollback_plan: VectorIndexRollbackPlan | None = None
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    rebuild_performed: bool = False
    snapshot_created: bool = False
    alias_switched: bool = False
    idempotent_replay: bool = False
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "qdrant_collection_alias_only"

    @field_validator("record_set_sha256")
    @classmethod
    def validate_rebuild_sha256(cls, value: str) -> str:
        if _SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("record_set_sha256 must be a lowercase SHA-256 digest")
        return value


class VectorIndexRollbackRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: VectorIndexProfile
    plan: VectorIndexRollbackPlan
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_rollback_boundary(self) -> VectorIndexRollbackRequest:
        if self.profile.backend != VectorIndexBackend.QDRANT:
            raise ValueError("Qdrant rollback requests require a Qdrant profile")
        if self.plan.profile_id != self.profile.profile_id:
            raise ValueError("rollback plan profile does not match the request profile")
        if self.plan.alias_name != self.profile.collection_name:
            raise ValueError("rollback plan alias does not match the profile collection")
        return self


class VectorIndexRollbackReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=VECTOR_INDEX_CONTRACT_VERSION,
        pattern=_VECTOR_INDEX_CONTRACT_VERSION_PATTERN,
    )
    status: VectorIndexRollbackStatus
    profile_id: str = Field(min_length=1)
    collection_name: str = Field(min_length=1)
    restored_collection_name: str | None = None
    removed_collection_name: str | None = None
    snapshot: VectorIndexSnapshotMetadata | None = None
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    rollback_performed: bool = False
    alias_switched: bool = False
    replacement_collection_deleted: bool = False
    idempotent_replay: bool = False
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "qdrant_collection_alias_only"


def build_local_vector_index_profile(
    *,
    profile_id: str,
    index_path: str,
    collection_name: str,
    dimension: int,
    provider_id: str,
    authorization_ref: str,
    max_vectors: int = 1000,
) -> VectorIndexProfile:
    return VectorIndexProfile(
        profile_id=profile_id,
        backend=VectorIndexBackend.LOCAL_JSONL,
        index_uri=f"file://{index_path}",
        collection_name=collection_name,
        dimension=dimension,
        provider_id=provider_id,
        authorization_ref=authorization_ref,
        max_vectors=max_vectors,
    )


def build_qdrant_vector_index_profile(
    *,
    profile_id: str,
    index_uri: str,
    collection_name: str,
    dimension: int,
    distance: VectorIndexDistance,
    provider_id: str,
    authorization_ref: str,
    target_environment: str,
    api_key_secret_ref: SecretRef | None = None,
    shared_infrastructure_allowed: bool = False,
    verify_tls: bool = True,
    timeout_seconds: int = 30,
    max_vectors: int = 1000,
) -> VectorIndexProfile:
    return VectorIndexProfile(
        profile_id=profile_id,
        backend=VectorIndexBackend.QDRANT,
        index_uri=index_uri,
        collection_name=collection_name,
        dimension=dimension,
        distance=distance,
        provider_id=provider_id,
        authorization_ref=authorization_ref,
        target_environment=target_environment,
        local_only=False,
        shared_infrastructure_allowed=shared_infrastructure_allowed,
        persistent_write_scope="qdrant_collection_alias_only",
        requested_side_effect_level=SideEffectLevel.P4,
        max_vectors=max_vectors,
        api_key_secret_ref=api_key_secret_ref,
        verify_tls=verify_tls,
        timeout_seconds=timeout_seconds,
    )


def vector_index_rebuild_sha256(request: VectorIndexRebuildRequest) -> str:
    payload = {
        "contract_version": VECTOR_INDEX_CONTRACT_VERSION,
        "profile": {
            "profile_id": request.profile.profile_id,
            "dimension": request.profile.dimension,
            "distance": request.profile.distance,
            "provider_id": request.profile.provider_id,
        },
        "authoritative_source_ref": request.authoritative_source_ref,
        "records": [
            record.model_dump(mode="json")
            for record in sorted(request.records, key=lambda item: item.vector_id)
        ],
    }
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
