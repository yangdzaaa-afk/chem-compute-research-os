from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path

from chem_compute_core.authorization import validate_authorization_ticket_for_side_effect
from chem_compute_core.contracts import GateResult, GateStatus, Severity
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core import (
    AuthorizationTicketModel,
    SideEffectLevel,
    StoragePlane,
)


class VectorIndexBackend(StrEnum):
    LOCAL_JSONL = "local_jsonl"
    QDRANT = "qdrant"


class VectorIndexWriteStatus(StrEnum):
    STORED = "stored"
    DENIED = "denied"


class VectorIndexProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: str = Field(min_length=1)
    backend: VectorIndexBackend
    index_uri: str = Field(min_length=1)
    collection_name: str = Field(min_length=1)
    dimension: int = Field(gt=0)
    provider_id: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    storage_plane: StoragePlane = StoragePlane.QDRANT
    local_only: bool = True
    shared_infrastructure_allowed: bool = False
    persistent_write_scope: str = "local_vector_index_only"
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P3
    max_vectors: int = Field(default=1000, gt=0)
    secret_env_var_refs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_profile_boundary(self) -> VectorIndexProfile:
        if self.storage_plane != StoragePlane.QDRANT:
            raise ValueError("vector index profiles must target the Qdrant vector plane")
        if self.backend == VectorIndexBackend.LOCAL_JSONL:
            if not self.index_uri.startswith("file://"):
                raise ValueError("local vector index profiles require file:// index_uri")
            if self.shared_infrastructure_allowed:
                raise ValueError("local vector index cannot allow shared infrastructure")
            if not self.local_only:
                raise ValueError("local vector index profiles must be local_only")
            if self.persistent_write_scope != "local_vector_index_only":
                raise ValueError(
                    "local vector index profiles must use local_vector_index_only scope"
                )
        if any("=" in ref or not ref.strip() for ref in self.secret_env_var_refs):
            raise ValueError("secret_env_var_refs must contain names only, not values")
        return self


class VectorIndexRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    vector_id: str = Field(min_length=1)
    embedding: tuple[float, ...] = Field(min_length=1)
    metadata: dict[str, str] = Field(default_factory=dict)
    source_ref: str = Field(min_length=1)
    artifact_receipt_refs: tuple[str, ...] = ()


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


def write_local_vector_index_records(
    request: VectorIndexWriteRequest,
) -> VectorIndexWriteReceipt:
    serialized_records = tuple(_record_json(record) for record in request.records)
    storage_bytes = sum(len(line.encode("utf-8")) + 1 for line in serialized_records)
    blockers = _vector_write_blockers(request)
    authorization_gate = validate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action="vector_index.write",
        target_environment="local",
        operator=request.operator,
        purpose=request.purpose,
        runner_profile_ref=request.profile.profile_id,
        requested_resources={
            "vector_count": len(request.records),
            "storage_bytes": storage_bytes,
        },
    )
    blockers.extend(authorization_gate.blockers)

    if blockers:
        return _denied_receipt(request, blockers, authorization_gate)

    index_path = _local_index_path(request.profile)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with index_path.open("a", encoding="utf-8", newline="\n") as handle:
        for line in serialized_records:
            handle.write(line)
            handle.write("\n")

    return VectorIndexWriteReceipt(
        status=VectorIndexWriteStatus.STORED,
        profile_id=request.profile.profile_id,
        collection_name=request.profile.collection_name,
        record_ids=tuple(record.vector_id for record in request.records),
        vector_count=len(request.records),
        dimension=request.profile.dimension,
        index_uri=request.profile.index_uri,
        authorization_gate=authorization_gate,
        source_refs=tuple(record.source_ref for record in request.records),
    )


def read_local_vector_index_records(profile: VectorIndexProfile) -> tuple[VectorIndexRecord, ...]:
    index_path = _local_index_path(profile)
    if not index_path.exists():
        return ()
    records: list[VectorIndexRecord] = []
    with index_path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                records.append(VectorIndexRecord(**json.loads(line)))
    return tuple(records)


def _vector_write_blockers(request: VectorIndexWriteRequest) -> list[str]:
    blockers: list[str] = []
    profile = request.profile
    if profile.backend != VectorIndexBackend.LOCAL_JSONL:
        blockers.append("qdrant_adapter_not_implemented")
    if profile.shared_infrastructure_allowed:
        blockers.append("shared_infrastructure_write_blocked")
    if profile.storage_plane != StoragePlane.QDRANT:
        blockers.append("wrong_storage_plane")
    if profile.persistent_write_scope != "local_vector_index_only":
        blockers.append("persistent_write_scope_not_local")
    if len(request.records) > profile.max_vectors:
        blockers.append("vector_count_exceeds_profile_limit")
    if any("=" in ref or not ref.strip() for ref in profile.secret_env_var_refs):
        blockers.append("inline_secret_or_blank_secret_ref")
    seen: set[str] = set()
    for record in request.records:
        if record.vector_id in seen:
            blockers.append(f"duplicate_vector_id:{record.vector_id}")
        seen.add(record.vector_id)
        if len(record.embedding) != profile.dimension:
            blockers.append(f"embedding_dimension_mismatch:{record.vector_id}")
    return blockers


def _denied_receipt(
    request: VectorIndexWriteRequest,
    blockers: list[str],
    authorization_gate: GateResult,
) -> VectorIndexWriteReceipt:
    if authorization_gate.status == GateStatus.PASS:
        gate = GateResult(
            gate_id="knowledge.vector_index.write",
            status=GateStatus.FAIL,
            severity=Severity.HIGH,
            message="Vector index write denied.",
            evidence_refs=authorization_gate.evidence_refs,
            blockers=blockers,
            recommendations=[
                "Use an authorized local vector index profile before writing vectors."
            ],
        )
    else:
        gate = authorization_gate.model_copy(update={"blockers": blockers})
    return VectorIndexWriteReceipt(
        status=VectorIndexWriteStatus.DENIED,
        profile_id=request.profile.profile_id,
        collection_name=request.profile.collection_name,
        vector_count=0,
        dimension=request.profile.dimension,
        authorization_gate=gate,
        blockers=tuple(blockers),
        source_refs=tuple(record.source_ref for record in request.records),
        persistent_write_scope=request.profile.persistent_write_scope,
    )


def _record_json(record: VectorIndexRecord) -> str:
    return json.dumps(record.model_dump(mode="json"), sort_keys=True)


def _local_index_path(profile: VectorIndexProfile) -> Path:
    if profile.backend != VectorIndexBackend.LOCAL_JSONL:
        raise ValueError("local vector index reads require local_jsonl profile")
    return Path(profile.index_uri.removeprefix("file://"))
