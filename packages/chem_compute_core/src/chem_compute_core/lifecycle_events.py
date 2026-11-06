from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from chem_compute_core.authorization import SideEffectLevel

LIFECYCLE_STATE_EVENT_SOURCE_ANCHORS = (
    "03_执行与数据/10_事件总线_队列主题_重放策略.md:14",
    "02_控制与编排/07_正式状态机与状态转移规则.md:3",
    "07_附录/06_状态转移矩阵.md:3",
)


class LifecycleStateEventAuditStatus(StrEnum):
    IMPLEMENTED = "implemented"
    PARTIAL = "partial"
    MISSING = "missing"


@dataclass(frozen=True)
class LifecycleStateEventAuditFinding:
    coverage_area: str
    status: LifecycleStateEventAuditStatus
    source_anchors: tuple[str, ...]
    required_refs: tuple[str, ...]
    implemented_refs: tuple[str, ...] = ()
    missing_refs: tuple[str, ...] = ()
    forbidden_transitions: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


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


class LifecycleEventStream(StrEnum):
    MISSION = "mission_stream"
    PLANNING = "planning_stream"
    EXECUTION = "execution_stream"
    ARTIFACT = "artifact_stream"
    PARSER = "parser_stream"
    ANALYSIS = "analysis_stream"
    EVIDENCE = "evidence_stream"
    REPAIR = "repair_stream"
    PROJECTION = "projection_stream"


class LifecycleEventTopic(StrEnum):
    MISSION_CREATED = "mission.created"
    MISSION_REPLANNED = "mission.replanned"
    TASK_GRAPH_VALIDATED = "task_graph.validated"
    NODE_READY = "node.ready"
    NODE_SUBMITTED = "node.submitted"
    NODE_RUNNING = "node.running"
    NODE_COLLECTED = "node.collected"
    ARTIFACT_REGISTERED = "artifact.registered"
    PARSER_REQUESTED = "parser.requested"
    PARSER_COMPLETED = "parser.completed"
    ANALYSIS_REQUESTED = "analysis.requested"
    ANALYSIS_COMPLETED = "analysis.completed"
    EVIDENCE_BOUND = "evidence.bound"
    CLAIM_REVIEW_REQUESTED = "claim.review_requested"
    REPAIR_ADMITTED = "repair.admitted"
    REPAIR_VALIDATION_COMPLETED = "repair.validation_completed"
    PROJECTION_REFRESH_REQUESTED = "projection.refresh_requested"


_TOPIC_STREAM_POLICY = {
    LifecycleEventTopic.MISSION_CREATED: LifecycleEventStream.MISSION,
    LifecycleEventTopic.MISSION_REPLANNED: LifecycleEventStream.MISSION,
    LifecycleEventTopic.TASK_GRAPH_VALIDATED: LifecycleEventStream.PLANNING,
    LifecycleEventTopic.NODE_READY: LifecycleEventStream.PLANNING,
    LifecycleEventTopic.NODE_SUBMITTED: LifecycleEventStream.EXECUTION,
    LifecycleEventTopic.NODE_RUNNING: LifecycleEventStream.EXECUTION,
    LifecycleEventTopic.NODE_COLLECTED: LifecycleEventStream.EXECUTION,
    LifecycleEventTopic.ARTIFACT_REGISTERED: LifecycleEventStream.ARTIFACT,
    LifecycleEventTopic.PARSER_REQUESTED: LifecycleEventStream.PARSER,
    LifecycleEventTopic.PARSER_COMPLETED: LifecycleEventStream.PARSER,
    LifecycleEventTopic.ANALYSIS_REQUESTED: LifecycleEventStream.ANALYSIS,
    LifecycleEventTopic.ANALYSIS_COMPLETED: LifecycleEventStream.ANALYSIS,
    LifecycleEventTopic.EVIDENCE_BOUND: LifecycleEventStream.EVIDENCE,
    LifecycleEventTopic.CLAIM_REVIEW_REQUESTED: LifecycleEventStream.EVIDENCE,
    LifecycleEventTopic.REPAIR_ADMITTED: LifecycleEventStream.REPAIR,
    LifecycleEventTopic.REPAIR_VALIDATION_COMPLETED: LifecycleEventStream.REPAIR,
    LifecycleEventTopic.PROJECTION_REFRESH_REQUESTED: LifecycleEventStream.PROJECTION,
}


def lifecycle_event_stream_for_topic(
    topic: LifecycleEventTopic,
) -> LifecycleEventStream:
    return _TOPIC_STREAM_POLICY[topic]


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


class LifecycleEventEnvelopeCreate(BaseModel):
    event_id: str = Field(min_length=1)
    stream: LifecycleEventStream
    topic: LifecycleEventTopic
    object_kind: LifecycleObjectKind
    object_ref: str = Field(min_length=1)
    lifecycle_state: LifecycleEventState
    ordering_key: str = Field(min_length=1)
    sequence_number: int = Field(ge=0)
    idempotency_key: str = Field(min_length=1)
    authoritative_refs: list[str] = Field(min_length=1)
    artifact_receipt_refs: list[str] = Field(default_factory=list)
    replay_metadata: dict[str, Any] = Field(default_factory=dict)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P0
    payload_summary: dict[str, Any] = Field(default_factory=dict)


class LifecycleEventEnvelopeModel(LifecycleEventEnvelopeCreate):
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    replay_metadata: dict[str, Any]
    side_effects_replayable: Literal[False] = False

    @model_validator(mode="after")
    def validate_replay_boundary(self) -> LifecycleEventEnvelopeModel:
        if self.requested_side_effect_level != SideEffectLevel.P0:
            raise ValueError("lifecycle event envelopes require P0 metadata")
        expected_metadata = {
            "replay_policy": "projection_rebuild_only",
            "ordering_key": self.ordering_key,
            "stream": self.stream.value,
            "topic": self.topic.value,
        }
        for key, expected in expected_metadata.items():
            if key == "replay_policy" and key not in self.replay_metadata:
                raise ValueError("replay metadata requires projection-only policy")
            if key in self.replay_metadata and self.replay_metadata[key] != expected:
                raise ValueError(f"replay metadata cannot override {key}")
        return self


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


def build_lifecycle_event_envelope(
    request: LifecycleEventEnvelopeCreate,
    *,
    prior_envelopes: list[LifecycleEventEnvelopeModel] | None = None,
) -> LifecycleEventEnvelopeModel:
    if request.requested_side_effect_level != SideEffectLevel.P0:
        raise ValueError("lifecycle event envelopes only support P0 local metadata")
    expected_stream = _TOPIC_STREAM_POLICY[request.topic]
    if request.stream != expected_stream:
        raise ValueError(
            f"topic does not belong to stream: {request.topic.value} -> {request.stream.value}"
        )

    prior = prior_envelopes or []
    if any(envelope.idempotency_key == request.idempotency_key for envelope in prior):
        raise ValueError(f"duplicate idempotency key: {request.idempotency_key}")
    same_ordering_key = [
        envelope.sequence_number
        for envelope in prior
        if envelope.ordering_key == request.ordering_key
    ]
    if same_ordering_key and request.sequence_number <= max(same_ordering_key):
        raise ValueError(f"out-of-order event sequence for {request.ordering_key}")

    protected_replay_metadata = {
        "replay_policy": "projection_rebuild_only",
        "ordering_key": request.ordering_key,
        "stream": request.stream.value,
        "topic": request.topic.value,
    }
    for key, expected in protected_replay_metadata.items():
        if key in request.replay_metadata and request.replay_metadata[key] != expected:
            raise ValueError(f"replay metadata cannot override {key}")
    replay_metadata = dict(request.replay_metadata)
    replay_metadata.update(protected_replay_metadata)
    data = request.model_dump()
    data["replay_metadata"] = replay_metadata
    return LifecycleEventEnvelopeModel(**data)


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


def audit_lifecycle_state_event_contracts() -> tuple[LifecycleStateEventAuditFinding, ...]:
    anchors = LIFECYCLE_STATE_EVENT_SOURCE_ANCHORS
    return (
        LifecycleStateEventAuditFinding(
            coverage_area="event_topic_policy",
            status=LifecycleStateEventAuditStatus.PARTIAL,
            source_anchors=anchors,
            required_refs=(
                "mission.created",
                "mission.replanned",
                "task_graph.validated",
                "node.ready",
                "node.submitted",
                "node.running",
                "node.collected",
                "artifact.registered",
                "parser.requested",
                "parser.completed",
                "analysis.requested",
                "analysis.completed",
                "evidence.bound",
                "claim.review_requested",
                "repair.admitted",
                "repair.validation_completed",
                "projection.refresh_requested",
                "consumer_mapping_registry",
            ),
            implemented_refs=(
                "LifecycleEventStream",
                "LifecycleEventTopic",
                "LifecycleEventEnvelopeCreate.ordering_key",
                "LifecycleEventEnvelopeCreate.sequence_number",
                "LifecycleEventRequest.stream",
                "LifecycleEventRequest.topic",
                "LifecycleEventRequest.idempotency_key",
                "LifecycleEventModel.replay_policy",
                "mission.created",
                "node.submitted",
                "node.collected",
                "projection.refresh_requested",
            ),
            missing_refs=("consumer_mapping_registry",),
            notes=(
                "topics are local event metadata only",
                "consumer ack cannot prove scientific completion",
            ),
        ),
        LifecycleStateEventAuditFinding(
            coverage_area="state_transition_rules",
            status=LifecycleStateEventAuditStatus.PARTIAL,
            source_anchors=anchors,
            required_refs=(
                "MissionState transition matrix",
                "TaskGraphState transition matrix",
                "NodeExecutionState transition matrix",
                "CapabilityState promotion ladder",
                "ClaimState release ladder",
                "RepairState reentry ladder",
            ),
            implemented_refs=(
                "StateTransitionRequest.previous_state",
                "StateTransitionRequest.current_state",
                "StateTransitionRequest.evidence_refs",
                "LifecycleEventRequest.authoritative_refs",
            ),
            missing_refs=(
                "typed_state_family_transition_matrix",
                "transition_actor_policy",
                "high_risk_transition_authorization_refs",
            ),
            forbidden_transitions=(
                "mission:drafted->closed",
                "task_graph:validated->closed",
                "node_execution:submitted->completed",
                "capability:experimental->promoted_internal",
                "claim:draft->external_release",
                "repair:admitted->approved_for_reentry",
            ),
            notes=(
                "formal transitions require ProvenanceEvent refs",
                "success states remain separate from qualification and claim release",
            ),
        ),
        LifecycleStateEventAuditFinding(
            coverage_area="replay_authority_boundary",
            status=LifecycleStateEventAuditStatus.IMPLEMENTED,
            source_anchors=anchors,
            required_refs=(
                "event replay rebuilds projections only",
                "replay does not authorize side effects",
                "authoritative refs must be supplied before projection refresh",
            ),
            implemented_refs=(
                "LifecycleEventModel.replay_policy",
                "LifecycleEventModel.side_effects_replayable",
                "EventReplayPlanModel.replay_mode",
                "EventReplayPlanModel.side_effects_replayed",
            ),
            notes=(
                "event replay is not authoritative state replay",
                "projection refresh cannot release claims",
            ),
        ),
    )


def _blob_plane(request: StoragePlacementRequest) -> StoragePlane | None:
    if request.object_kind in {LifecycleObjectKind.ARTIFACT, LifecycleObjectKind.REPORT}:
        return StoragePlane.S3
    if any(
        role in {"raw_input", "raw_output", "log", "trajectory", "checkpoint"}
        for role in request.payload_roles
    ):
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
