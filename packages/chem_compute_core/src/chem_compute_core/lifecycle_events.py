from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from chem_compute_core.authorization import SideEffectLevel


class LifecycleObjectKind(StrEnum):
    MISSION = "mission"
    CAMPAIGN = "campaign"
    TASK_GRAPH = "task_graph"
    NODE_EXECUTION = "node_execution"
    ARTIFACT = "artifact"
    EVIDENCE_RECORD = "evidence_record"
    CLAIM = "claim"
    REPAIR_ATTEMPT = "repair_attempt"
    REPORT = "report"
    PROJECTION = "projection"


class LifecycleEventState(StrEnum):
    CREATED = "created"
    PREPARED = "prepared"
    SUBMITTED = "submitted"
    RUNNING = "running"
    COLLECTED = "collected"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RECORDED = "recorded"
    CLOSED = "closed"


class StoragePlane(StrEnum):
    POSTGRESQL = "postgresql_metadata"
    S3 = "s3_object_payload"
    QDRANT = "qdrant_vector_index"
    REDIS_CACHE = "redis_cache"
    UI_STORE = "ui_store"


class LifecycleEventRequest(BaseModel):
    event_id: str = Field(min_length=1)
    stream: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    object_kind: LifecycleObjectKind
    object_ref: str = Field(min_length=1)
    lifecycle_state: LifecycleEventState
    idempotency_key: str = Field(min_length=1)
    authoritative_refs: list[str] = Field(min_length=1)
    artifact_receipt_refs: list[str] = Field(default_factory=list)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P0
    payload_summary: dict[str, Any] = Field(default_factory=dict)


class LifecycleEventModel(LifecycleEventRequest):
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    replay_policy: str = "projection_rebuild_only"
    side_effects_replayable: bool = False
    durability_note: str = (
        "Metadata event only; persist through the future authoritative store before "
        "projection refresh."
    )


class StoragePlacementRequest(BaseModel):
    object_kind: LifecycleObjectKind
    object_ref: str = Field(min_length=1)
    payload_roles: list[str] = Field(default_factory=list)
    authoritative_refs: list[str] = Field(min_length=1)


class StoragePlacementPlanModel(BaseModel):
    object_kind: LifecycleObjectKind
    object_ref: str
    metadata_plane: StoragePlane
    blob_plane: StoragePlane | None = None
    vector_plane: StoragePlane | None = None
    rebuild_base_refs: list[str]
    forbidden_authority_planes: list[StoragePlane]
    write_performed: bool = False
    next_actions: list[str]


def build_lifecycle_event(request: LifecycleEventRequest) -> LifecycleEventModel:
    if request.requested_side_effect_level != SideEffectLevel.P0:
        raise ValueError("lifecycle event records only support P0 local metadata")
    return LifecycleEventModel(**request.model_dump())


def build_storage_placement_plan(
    request: StoragePlacementRequest,
) -> StoragePlacementPlanModel:
    return StoragePlacementPlanModel(
        object_kind=request.object_kind,
        object_ref=request.object_ref,
        metadata_plane=StoragePlane.POSTGRESQL,
        blob_plane=_blob_plane(request),
        vector_plane=_vector_plane(request),
        rebuild_base_refs=list(request.authoritative_refs),
        forbidden_authority_planes=[
            StoragePlane.QDRANT,
            StoragePlane.REDIS_CACHE,
            StoragePlane.UI_STORE,
        ],
        next_actions=_next_actions(request),
    )


def _blob_plane(request: StoragePlacementRequest) -> StoragePlane | None:
    if request.object_kind in {LifecycleObjectKind.ARTIFACT, LifecycleObjectKind.REPORT}:
        return StoragePlane.S3
    if any(role in {"raw_input", "raw_output", "log", "trajectory", "checkpoint"} for role in request.payload_roles):
        return StoragePlane.S3
    return None


def _vector_plane(request: StoragePlacementRequest) -> StoragePlane | None:
    if request.object_kind in {LifecycleObjectKind.EVIDENCE_RECORD, LifecycleObjectKind.REPORT}:
        return StoragePlane.QDRANT
    return None


def _next_actions(request: StoragePlacementRequest) -> list[str]:
    actions = ["Persist metadata before refreshing projections."]
    if request.object_kind == LifecycleObjectKind.ARTIFACT:
        actions.append("Register artifact receipts before binding evidence.")
    if request.object_kind == LifecycleObjectKind.EVIDENCE_RECORD:
        actions.append("Bind evidence to artifact and gate refs before claim review.")
    return actions
