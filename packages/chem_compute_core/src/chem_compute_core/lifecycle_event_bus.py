from __future__ import annotations

import json
import re
from collections.abc import Sequence
from enum import StrEnum
from hashlib import sha256
from typing import Final, Literal, Protocol, runtime_checkable
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    SideEffectLevel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, SecretRef
from chem_compute_core.lifecycle_events import (
    LifecycleEventEnvelopeModel,
    LifecycleEventState,
    LifecycleEventStream,
    LifecycleEventTopic,
    LifecycleObjectKind,
    lifecycle_event_stream_for_topic,
)

LIFECYCLE_EVENT_BUS_CONTRACT_VERSION: Final[
    Literal["chem_compute_core.lifecycle_event_bus.v1"]
] = "chem_compute_core.lifecycle_event_bus.v1"
LIFECYCLE_EVENT_TOPIC_REGISTRY_ID: Final[
    Literal["chem_compute.lifecycle_topics.v1"]
] = "chem_compute.lifecycle_topics.v1"

_REGISTER_ACTION = "event_bus.register"
_PUBLISH_ACTION = "event_bus.publish"
_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_SUBJECT_PREFIX_PATTERN = re.compile(r"^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*$")
_SIDE_EFFECT_LEVEL_ORDER = {
    SideEffectLevel.P0: 0,
    SideEffectLevel.P1: 1,
    SideEffectLevel.P2: 2,
    SideEffectLevel.P3: 3,
    SideEffectLevel.P4: 4,
    SideEffectLevel.P5: 5,
    SideEffectLevel.P6: 6,
}
_TOPIC_OBJECT_KIND_POLICY = {
    LifecycleEventTopic.MISSION_CREATED: {LifecycleObjectKind.MISSION},
    LifecycleEventTopic.MISSION_REPLANNED: {LifecycleObjectKind.MISSION},
    LifecycleEventTopic.TASK_GRAPH_VALIDATED: {LifecycleObjectKind.TASK_GRAPH},
    LifecycleEventTopic.NODE_READY: {LifecycleObjectKind.NODE_EXECUTION},
    LifecycleEventTopic.NODE_SUBMITTED: {LifecycleObjectKind.NODE_EXECUTION},
    LifecycleEventTopic.NODE_RUNNING: {LifecycleObjectKind.NODE_EXECUTION},
    LifecycleEventTopic.NODE_COLLECTED: {LifecycleObjectKind.NODE_EXECUTION},
    LifecycleEventTopic.ARTIFACT_REGISTERED: {LifecycleObjectKind.ARTIFACT},
    LifecycleEventTopic.PARSER_REQUESTED: {LifecycleObjectKind.ARTIFACT},
    LifecycleEventTopic.PARSER_COMPLETED: {LifecycleObjectKind.ARTIFACT},
    LifecycleEventTopic.ANALYSIS_REQUESTED: {LifecycleObjectKind.ARTIFACT},
    LifecycleEventTopic.ANALYSIS_COMPLETED: {LifecycleObjectKind.ARTIFACT},
    LifecycleEventTopic.EVIDENCE_BOUND: {LifecycleObjectKind.EVIDENCE_RECORD},
    LifecycleEventTopic.CLAIM_REVIEW_REQUESTED: {LifecycleObjectKind.CLAIM},
    LifecycleEventTopic.REPAIR_ADMITTED: {LifecycleObjectKind.REPAIR_ATTEMPT},
    LifecycleEventTopic.REPAIR_VALIDATION_COMPLETED: {
        LifecycleObjectKind.REPAIR_ATTEMPT
    },
    LifecycleEventTopic.PROJECTION_REFRESH_REQUESTED: {
        LifecycleObjectKind.PROJECTION
    },
}
_TOPIC_STATE_POLICY = {
    LifecycleEventTopic.MISSION_CREATED: {LifecycleEventState.CREATED},
    LifecycleEventTopic.MISSION_REPLANNED: {LifecycleEventState.PREPARED},
    LifecycleEventTopic.TASK_GRAPH_VALIDATED: {LifecycleEventState.PREPARED},
    LifecycleEventTopic.NODE_READY: {LifecycleEventState.PREPARED},
    LifecycleEventTopic.NODE_SUBMITTED: {LifecycleEventState.SUBMITTED},
    LifecycleEventTopic.NODE_RUNNING: {
        LifecycleEventState.RUNNING,
        LifecycleEventState.FAILED,
        LifecycleEventState.CANCELLED,
    },
    LifecycleEventTopic.NODE_COLLECTED: {
        LifecycleEventState.COLLECTED,
        LifecycleEventState.COMPLETED,
    },
    LifecycleEventTopic.ARTIFACT_REGISTERED: {LifecycleEventState.RECORDED},
    LifecycleEventTopic.PARSER_REQUESTED: {LifecycleEventState.PREPARED},
    LifecycleEventTopic.PARSER_COMPLETED: {
        LifecycleEventState.COMPLETED,
        LifecycleEventState.FAILED,
    },
    LifecycleEventTopic.ANALYSIS_REQUESTED: {LifecycleEventState.PREPARED},
    LifecycleEventTopic.ANALYSIS_COMPLETED: {
        LifecycleEventState.COMPLETED,
        LifecycleEventState.FAILED,
    },
    LifecycleEventTopic.EVIDENCE_BOUND: {LifecycleEventState.RECORDED},
    LifecycleEventTopic.CLAIM_REVIEW_REQUESTED: {LifecycleEventState.PREPARED},
    LifecycleEventTopic.REPAIR_ADMITTED: {LifecycleEventState.PREPARED},
    LifecycleEventTopic.REPAIR_VALIDATION_COMPLETED: {
        LifecycleEventState.COMPLETED,
        LifecycleEventState.FAILED,
    },
    LifecycleEventTopic.PROJECTION_REFRESH_REQUESTED: {
        LifecycleEventState.PREPARED
    },
}


class LifecycleEventBrokerBackend(StrEnum):
    NATS_JETSTREAM = "nats_jetstream"


class LifecycleEventStorage(StrEnum):
    FILE = "file"


class LifecycleEventDiscardPolicy(StrEnum):
    OLD = "old"


class LifecycleEventBusWriteStatus(StrEnum):
    REGISTERED = "registered"
    STORED = "stored"
    STORED_UNVERIFIED = "stored_unverified"
    DENIED = "denied"
    DUPLICATE = "duplicate"
    OUT_OF_ORDER = "out_of_order"
    CONFLICT = "conflict"
    FAILED = "failed"
    OUTCOME_UNKNOWN = "outcome_unknown"


class LifecycleEventRetentionPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_age_seconds: int = Field(gt=0)
    max_messages_per_stream: int = Field(gt=0)
    max_bytes_per_stream: int = Field(gt=0)
    duplicate_window_seconds: int = Field(gt=0)
    max_message_bytes: int = Field(gt=0)
    storage: LifecycleEventStorage = LifecycleEventStorage.FILE
    discard_policy: LifecycleEventDiscardPolicy = LifecycleEventDiscardPolicy.OLD
    replicas: int = Field(default=1, ge=1)

    @field_validator(
        "max_age_seconds",
        "max_messages_per_stream",
        "max_bytes_per_stream",
        "duplicate_window_seconds",
        "max_message_bytes",
        "replicas",
    )
    @classmethod
    def validate_integer_budget(cls, value: int) -> int:
        if type(value) is not int:
            raise ValueError("event retention budgets must be integers")
        return value

    @model_validator(mode="after")
    def validate_retention_boundary(self) -> LifecycleEventRetentionPolicy:
        if self.duplicate_window_seconds > self.max_age_seconds:
            raise ValueError("duplicate window cannot exceed retention age")
        if self.max_message_bytes > self.max_bytes_per_stream:
            raise ValueError("message size cannot exceed stream byte retention")
        return self


class LifecycleEventStreamPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stream: LifecycleEventStream
    topics: tuple[LifecycleEventTopic, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_topic_ownership(self) -> LifecycleEventStreamPolicy:
        if len(self.topics) != len(set(self.topics)):
            raise ValueError("stream policy topics must be unique")
        if any(
            lifecycle_event_stream_for_topic(topic) != self.stream
            for topic in self.topics
        ):
            raise ValueError("stream policy contains a topic owned by another stream")
        return self


class LifecycleEventTopicRegistry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    registry_id: Literal["chem_compute.lifecycle_topics.v1"] = (
        LIFECYCLE_EVENT_TOPIC_REGISTRY_ID
    )
    streams: tuple[LifecycleEventStreamPolicy, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_complete_registry(self) -> LifecycleEventTopicRegistry:
        stream_ids = [policy.stream for policy in self.streams]
        if len(stream_ids) != len(set(stream_ids)):
            raise ValueError("topic registry stream policies must be unique")
        if set(stream_ids) != set(LifecycleEventStream):
            raise ValueError("topic registry must cover every lifecycle stream")
        topics = [topic for policy in self.streams for topic in policy.topics]
        if len(topics) != len(set(topics)):
            raise ValueError("topic registry topics must be unique")
        if set(topics) != set(LifecycleEventTopic):
            raise ValueError("topic registry must cover every lifecycle topic")
        return self


class LifecycleEventBrokerProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_core.lifecycle_event_bus.v1"] = (
        LIFECYCLE_EVENT_BUS_CONTRACT_VERSION
    )
    profile_id: str = Field(min_length=1)
    backend: LifecycleEventBrokerBackend = (
        LifecycleEventBrokerBackend.NATS_JETSTREAM
    )
    servers: tuple[str, ...] = Field(min_length=1)
    stream_name_prefix: str = Field(min_length=1)
    subject_prefix: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    retention: LifecycleEventRetentionPolicy
    target_environment: str = Field(min_length=1)
    local_only: bool
    shared_infrastructure_allowed: bool
    tls_required: bool
    credential_refs: dict[str, SecretRef] = Field(default_factory=dict)
    requested_side_effect_level: SideEffectLevel
    connect_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    operation_timeout_seconds: float = Field(default=10.0, gt=0, le=120)

    @field_validator("stream_name_prefix")
    @classmethod
    def validate_stream_prefix(cls, value: str) -> str:
        if not _IDENTIFIER_PATTERN.fullmatch(value):
            raise ValueError("stream name prefix contains unsafe characters")
        return value

    @field_validator("subject_prefix")
    @classmethod
    def validate_subject_prefix(cls, value: str) -> str:
        if not _SUBJECT_PREFIX_PATTERN.fullmatch(value):
            raise ValueError("subject prefix contains unsafe characters")
        return value

    @field_validator("credential_refs")
    @classmethod
    def validate_credential_refs(
        cls,
        value: dict[str, SecretRef],
    ) -> dict[str, SecretRef]:
        allowed_keys = {
            "token",
            "user",
            "password",
            "credentials",
            "provisioner_user",
            "provisioner_password",
            "publisher_user",
            "publisher_password",
            "replay_reader_user",
            "replay_reader_password",
        }
        if not set(value).issubset(allowed_keys):
            raise ValueError("unsupported broker credential environment reference")
        has_user_password = {"user", "password"}.issubset(value)
        has_single_credential = "token" in value or "credentials" in value
        has_separate_roles = {
            "provisioner_user",
            "provisioner_password",
            "publisher_user",
            "publisher_password",
            "replay_reader_user",
            "replay_reader_password",
        }.issubset(value)
        if value and not (
            has_user_password or has_single_credential or has_separate_roles
        ):
            raise ValueError("broker credential references are incomplete")
        if has_separate_roles:
            role_refs = [
                value[key]
                for key in (
                    "provisioner_user",
                    "provisioner_password",
                    "publisher_user",
                    "publisher_password",
                    "replay_reader_user",
                    "replay_reader_password",
                )
            ]
            if len({ref.secret_id for ref in role_refs}) != len(role_refs) or len(
                {ref.env_var for ref in role_refs}
            ) != len(role_refs):
                raise ValueError(
                    "broker roles require distinct secret references"
                )
        return value

    @model_validator(mode="after")
    def validate_profile_boundary(self) -> LifecycleEventBrokerProfile:
        parsed_servers = [urlparse(server) for server in self.servers]
        for parsed in parsed_servers:
            if parsed.scheme not in {"nats", "tls"} or not parsed.hostname:
                raise ValueError("broker servers must use nats:// or tls:// URLs")
            if parsed.username or parsed.password:
                raise ValueError("broker URLs cannot contain embedded credentials")
            if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
                raise ValueError("broker server URLs cannot contain paths or queries")

        if self.local_only:
            if self.target_environment != "local":
                raise ValueError("local broker profiles must target local")
            if self.shared_infrastructure_allowed:
                raise ValueError("local broker profiles cannot allow shared infrastructure")
            if self.retention.replicas != 1:
                raise ValueError("local broker profiles require one replica")
            if self.tls_required:
                raise ValueError("local loopback broker profiles do not require TLS")
            if any(
                parsed.scheme != "nats" or parsed.hostname != "127.0.0.1"
                for parsed in parsed_servers
            ):
                raise ValueError("local broker profiles require 127.0.0.1 loopback URLs")
            if _SIDE_EFFECT_LEVEL_ORDER[self.requested_side_effect_level] < (
                _SIDE_EFFECT_LEVEL_ORDER[SideEffectLevel.P3]
            ):
                raise ValueError("local broker profiles require P3 or higher")
            if set(self.credential_refs) != {
                "provisioner_user",
                "provisioner_password",
                "publisher_user",
                "publisher_password",
                "replay_reader_user",
                "replay_reader_password",
            }:
                raise ValueError(
                    "local broker profiles require separate environment-backed "
                    "provisioner, publisher, and replay reader user/password "
                    "credentials"
                )
        else:
            if not self.shared_infrastructure_allowed:
                raise ValueError("non-local broker profiles must declare shared infrastructure")
            if self.target_environment == "local":
                raise ValueError("shared broker profiles cannot target local")
            if not self.tls_required or any(
                parsed.scheme != "tls" for parsed in parsed_servers
            ):
                raise ValueError("shared broker profiles require tls:// servers")
            if not self.credential_refs:
                raise ValueError("shared broker profiles require credential environment refs")
            if self.requested_side_effect_level not in {
                SideEffectLevel.P4,
                SideEffectLevel.P5,
                SideEffectLevel.P6,
            }:
                raise ValueError("shared broker profiles require P4 or higher")
        return self


class LifecycleEventBusRegistrationRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile: LifecycleEventBrokerProfile
    topic_registry: LifecycleEventTopicRegistry
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)


class LifecycleEventBusRegistrationAdmission(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    allowed: bool
    stream_count: int = Field(ge=0)
    reserved_message_capacity: int = Field(ge=0)
    reserved_storage_bytes: int = Field(ge=0)
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    blockers: tuple[str, ...] = ()


class LifecycleEventStreamRegistrationReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stream: LifecycleEventStream
    broker_stream_name: str = Field(min_length=1)
    subject_filter: str = Field(min_length=1)
    created: bool
    message_count: int = Field(ge=0)
    storage_bytes: int = Field(ge=0)


class LifecycleEventBusRegistrationReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_core.lifecycle_event_bus.v1"] = (
        LIFECYCLE_EVENT_BUS_CONTRACT_VERSION
    )
    profile_id: str = Field(min_length=1)
    topic_registry_id: str = Field(min_length=1)
    status: LifecycleEventBusWriteStatus
    streams: tuple[LifecycleEventStreamRegistrationReceipt, ...] = ()
    authorization_receipt_ref: DomainRef
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    shared_infrastructure_touched: bool = False

    @model_validator(mode="after")
    def validate_registration_status(self) -> LifecycleEventBusRegistrationReceipt:
        if self.status == LifecycleEventBusWriteStatus.REGISTERED:
            if not self.streams:
                raise ValueError("registered event bus receipt requires streams")
            if self.blockers or self.failure_class:
                raise ValueError("registered event bus receipt cannot report failure")
        return self


class LifecycleEventSequenceAnchor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_core.lifecycle_sequence_anchor.v1"] = (
        "chem_compute_core.lifecycle_sequence_anchor.v1"
    )
    object_ref: str = Field(min_length=1)
    ordering_key: str = Field(min_length=1)
    last_sequence_number: int = Field(ge=1)
    last_event_id: str = Field(min_length=1)
    authoritative_state_ref: DomainRef
    authorization_ref: str = Field(min_length=1)

    @field_validator("authoritative_state_ref")
    @classmethod
    def validate_authoritative_state_ref(cls, value: DomainRef) -> DomainRef:
        if value.ref_type != "authoritative_state":
            raise ValueError(
                "sequence anchor requires an authoritative state reference"
            )
        return value

    def canonical_bytes(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")

    def content_sha256(self) -> str:
        return sha256(self.canonical_bytes()).hexdigest()

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=f"lifecycle.sequence_anchor.v1.{self.content_sha256()}",
            ref_type="lifecycle_sequence_anchor",
        )


class LifecycleEventPublishRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile: LifecycleEventBrokerProfile
    envelope: LifecycleEventEnvelopeModel
    authorization_ticket: AuthorizationTicketModel | None = None
    authoritative_sequence_ref: DomainRef | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)


class LifecycleEventPublishAdmission(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    allowed: bool
    content_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    message_bytes: int = Field(ge=0)
    wire_subject: str = Field(min_length=1)
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    authorization_receipt: AuthorizationEvidenceReceiptModel
    authoritative_sequence_ref: DomainRef | None = None
    sequence_anchor_sha256: str | None = Field(
        default=None,
        pattern="^[0-9a-f]{64}$",
    )
    sequence_history_rebased: bool = False
    blockers: tuple[str, ...] = ()


class LifecycleEventPublishReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_core.lifecycle_event_bus.v1"] = (
        LIFECYCLE_EVENT_BUS_CONTRACT_VERSION
    )
    profile_id: str = Field(min_length=1)
    event_id: str = Field(min_length=1)
    stream: LifecycleEventStream
    topic: LifecycleEventTopic
    ordering_key: str = Field(min_length=1)
    sequence_number: int = Field(ge=0)
    idempotency_key: str = Field(min_length=1)
    status: LifecycleEventBusWriteStatus
    content_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    message_bytes: int = Field(ge=0)
    broker_stream_name: str | None = None
    broker_subject: str | None = None
    broker_sequence: int | None = Field(default=None, ge=0)
    authorization_receipt_ref: DomainRef
    authoritative_sequence_ref: DomainRef | None = None
    sequence_anchor_sha256: str | None = Field(
        default=None,
        pattern="^[0-9a-f]{64}$",
    )
    sequence_history_rebased: bool = False
    readback_verified: bool = False
    publish_acknowledgement_reconciled: bool = False
    duplicate: bool = False
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    shared_infrastructure_touched: bool = False

    @model_validator(mode="after")
    def validate_publish_status(self) -> LifecycleEventPublishReceipt:
        broker_bound = bool(
            self.broker_stream_name
            and self.broker_subject
            and self.broker_sequence is not None
        )
        if self.status == LifecycleEventBusWriteStatus.STORED:
            if not broker_bound or not self.readback_verified:
                raise ValueError("stored event receipt requires verified broker binding")
            if self.duplicate or self.blockers or self.failure_class:
                raise ValueError("stored event receipt cannot report failure")
        if self.status == LifecycleEventBusWriteStatus.DUPLICATE and (
            not broker_bound or not self.readback_verified or not self.duplicate
        ):
            raise ValueError("duplicate event receipt requires verified original")
        if self.status == LifecycleEventBusWriteStatus.STORED_UNVERIFIED:
            if not self.broker_stream_name or not self.broker_subject:
                raise ValueError("stored-unverified receipt requires broker target")
            if self.readback_verified:
                raise ValueError("stored-unverified receipt cannot be readback verified")
        if self.publish_acknowledgement_reconciled and (
            self.status != LifecycleEventBusWriteStatus.STORED
            or not self.readback_verified
        ):
            raise ValueError(
                "reconciled publish acknowledgement requires verified stored event"
            )
        if self.sequence_history_rebased and not (
            self.authoritative_sequence_ref and self.sequence_anchor_sha256
        ):
            raise ValueError("sequence rebase requires a verified anchor")
        return self


@runtime_checkable
class LifecycleEventBus(Protocol):
    contract_version: str

    async def register(
        self,
        request: LifecycleEventBusRegistrationRequest,
    ) -> LifecycleEventBusRegistrationReceipt: ...

    async def publish(
        self,
        request: LifecycleEventPublishRequest,
    ) -> LifecycleEventPublishReceipt: ...


def build_lifecycle_event_topic_registry() -> LifecycleEventTopicRegistry:
    return LifecycleEventTopicRegistry(
        streams=tuple(
            LifecycleEventStreamPolicy(
                stream=stream,
                topics=tuple(
                    topic
                    for topic in LifecycleEventTopic
                    if lifecycle_event_stream_for_topic(topic) == stream
                ),
            )
            for stream in LifecycleEventStream
        )
    )


def build_local_lifecycle_event_broker_profile(
    *,
    profile_id: str,
    servers: tuple[str, ...],
    stream_name_prefix: str,
    subject_prefix: str,
    authorization_ref: str,
    retention: LifecycleEventRetentionPolicy,
    credential_refs: dict[str, SecretRef] | None = None,
    connect_timeout_seconds: float = 5.0,
    operation_timeout_seconds: float = 10.0,
) -> LifecycleEventBrokerProfile:
    return LifecycleEventBrokerProfile(
        profile_id=profile_id,
        servers=servers,
        stream_name_prefix=stream_name_prefix,
        subject_prefix=subject_prefix,
        authorization_ref=authorization_ref,
        retention=retention,
        target_environment="local",
        local_only=True,
        shared_infrastructure_allowed=False,
        tls_required=False,
        credential_refs=credential_refs or {},
        requested_side_effect_level=SideEffectLevel.P3,
        connect_timeout_seconds=connect_timeout_seconds,
        operation_timeout_seconds=operation_timeout_seconds,
    )


def evaluate_lifecycle_event_bus_registration_admission(
    request: LifecycleEventBusRegistrationRequest,
    *,
    adapter_profile: LifecycleEventBrokerProfile,
    adapter_topic_registry: LifecycleEventTopicRegistry,
) -> LifecycleEventBusRegistrationAdmission:
    blockers: list[str] = []
    if request.profile != adapter_profile:
        blockers.append("adapter_profile_mismatch")
    if request.topic_registry != adapter_topic_registry:
        blockers.append("adapter_topic_registry_mismatch")
    stream_count = len(request.topic_registry.streams)
    reserved_message_capacity = (
        stream_count * request.profile.retention.max_messages_per_stream
    )
    reserved_storage_bytes = (
        stream_count * request.profile.retention.max_bytes_per_stream
    )
    registration_sha256 = sha256(
        json.dumps(
            {
                "profile": request.profile.model_dump(mode="json"),
                "topic_registry": request.topic_registry.model_dump(mode="json"),
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()
    blockers.extend(
        _side_effect_level_blockers(
            request.authorization_ticket,
            required_level=adapter_profile.requested_side_effect_level,
        )
    )
    authorization = evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action=_REGISTER_ACTION,
        target_environment=request.profile.target_environment,
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            request.profile.authorization_ref,
            request.topic_registry.registry_id,
            LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
            f"registration_sha256:{registration_sha256}",
        ],
        runner_profile_ref=request.profile.profile_id,
        requested_resources={
            "stream_count": stream_count,
            "retained_message_capacity": reserved_message_capacity,
            "storage_bytes": reserved_storage_bytes,
        },
    )
    blockers.extend(authorization.gate.blockers)
    unique_blockers = tuple(dict.fromkeys(blockers))
    return LifecycleEventBusRegistrationAdmission(
        allowed=authorization.gate.status == GateStatus.PASS and not unique_blockers,
        stream_count=stream_count,
        reserved_message_capacity=reserved_message_capacity,
        reserved_storage_bytes=reserved_storage_bytes,
        authorization_gate=authorization.gate,
        authorization_receipt_ref=authorization.receipt.ref(),
        blockers=unique_blockers,
    )


def lifecycle_event_envelope_semantic_blockers(
    envelope: LifecycleEventEnvelopeModel,
    *,
    profile: LifecycleEventBrokerProfile,
    topic_registry: LifecycleEventTopicRegistry,
) -> tuple[str, ...]:
    content = canonical_lifecycle_event_bytes(envelope)
    blockers: list[str] = []
    if lifecycle_event_stream_for_topic(envelope.topic) != envelope.stream:
        blockers.append("topic_stream_mismatch")
    registered_topics = {
        topic for policy in topic_registry.streams for topic in policy.topics
    }
    if envelope.topic not in registered_topics:
        blockers.append("topic_not_registered")
    if envelope.object_kind not in _TOPIC_OBJECT_KIND_POLICY[envelope.topic]:
        blockers.append("topic_object_kind_mismatch")
    if envelope.lifecycle_state not in _TOPIC_STATE_POLICY[envelope.topic]:
        blockers.append("topic_state_mismatch")
    if envelope.ordering_key != envelope.object_ref:
        blockers.append("ordering_key_object_ref_mismatch")
    if envelope.idempotency_key != envelope.event_id:
        blockers.append("event_idempotency_key_mismatch")
    if len(content) > profile.retention.max_message_bytes:
        blockers.append("message_size_exceeded")
    return tuple(blockers)


def evaluate_lifecycle_event_publish_admission(
    request: LifecycleEventPublishRequest,
    *,
    adapter_profile: LifecycleEventBrokerProfile,
    topic_registry: LifecycleEventTopicRegistry,
    prior_envelopes: Sequence[LifecycleEventEnvelopeModel] = (),
    sequence_history_complete: bool = True,
    require_authoritative_sequence_anchor: bool = False,
    resolved_sequence_anchor: LifecycleEventSequenceAnchor | None = None,
) -> LifecycleEventPublishAdmission:
    envelope = request.envelope
    content = canonical_lifecycle_event_bytes(envelope)
    content_sha256 = sha256(content).hexdigest()
    blockers = list(
        lifecycle_event_envelope_semantic_blockers(
            envelope,
            profile=request.profile,
            topic_registry=topic_registry,
        )
    )
    if request.profile != adapter_profile:
        blockers.append("adapter_profile_mismatch")
    if any(prior.event_id == envelope.event_id for prior in prior_envelopes):
        blockers.append("duplicate_event_id")
    if any(
        prior.idempotency_key == envelope.idempotency_key
        for prior in prior_envelopes
    ):
        blockers.append("duplicate_idempotency_key")
    prior_sequences = [
        prior.sequence_number
        for prior in prior_envelopes
        if prior.ordering_key == envelope.ordering_key
    ]
    sequence_history_rebased = False
    sequence_anchor_sha256: str | None = None
    if prior_sequences:
        if envelope.sequence_number != max(prior_sequences) + 1:
            blockers.append("out_of_order_event_sequence")
    elif sequence_history_complete and envelope.sequence_number != 1:
        blockers.append("out_of_order_event_sequence")
    elif (
        require_authoritative_sequence_anchor
        and envelope.sequence_number != 1
    ):
        if request.authoritative_sequence_ref is None:
            blockers.append("authoritative_sequence_ref_required")
        elif resolved_sequence_anchor is None:
            blockers.append("authoritative_sequence_anchor_unresolved")
        else:
            anchor = resolved_sequence_anchor
            anchor_blockers = []
            if request.authoritative_sequence_ref != anchor.ref():
                anchor_blockers.append("authoritative_sequence_ref_invalid")
            if anchor.object_ref != envelope.object_ref:
                anchor_blockers.append("authoritative_sequence_object_mismatch")
            if anchor.ordering_key != envelope.ordering_key:
                anchor_blockers.append("authoritative_sequence_ordering_mismatch")
            if anchor.last_sequence_number != envelope.sequence_number - 1:
                anchor_blockers.append("authoritative_sequence_number_mismatch")
            if anchor.authorization_ref != request.profile.authorization_ref:
                anchor_blockers.append("authoritative_sequence_authorization_mismatch")
            blockers.extend(anchor_blockers)
            if not anchor_blockers:
                sequence_history_rebased = True
                sequence_anchor_sha256 = anchor.content_sha256()

    blockers.extend(
        _side_effect_level_blockers(
            request.authorization_ticket,
            required_level=adapter_profile.requested_side_effect_level,
        )
    )

    authorization = evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action=_PUBLISH_ACTION,
        target_environment=request.profile.target_environment,
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            request.profile.authorization_ref,
            envelope.event_id,
            f"event_content_sha256:{content_sha256}",
            *(
                [
                    "authoritative_sequence_ref:"
                    f"{request.authoritative_sequence_ref.ref_type}:"
                    f"{request.authoritative_sequence_ref.ref_id}"
                ]
                if request.authoritative_sequence_ref is not None
                else []
            ),
            *(
                [f"sequence_anchor_sha256:{sequence_anchor_sha256}"]
                if sequence_anchor_sha256 is not None
                else []
            ),
            *envelope.authoritative_refs,
        ],
        runner_profile_ref=request.profile.profile_id,
        requested_resources={"message_count": 1, "message_bytes": len(content)},
    )
    blockers.extend(authorization.gate.blockers)
    unique_blockers = tuple(dict.fromkeys(blockers))
    return LifecycleEventPublishAdmission(
        allowed=authorization.gate.status == GateStatus.PASS and not unique_blockers,
        content_sha256=content_sha256,
        message_bytes=len(content),
        wire_subject=lifecycle_event_wire_subject(request.profile, envelope),
        authorization_gate=authorization.gate,
        authorization_receipt_ref=authorization.receipt.ref(),
        authorization_receipt=authorization.receipt,
        authoritative_sequence_ref=request.authoritative_sequence_ref,
        sequence_anchor_sha256=sequence_anchor_sha256,
        sequence_history_rebased=sequence_history_rebased,
        blockers=unique_blockers,
    )


def canonical_lifecycle_event_bytes(envelope: LifecycleEventEnvelopeModel) -> bytes:
    return json.dumps(
        envelope.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def lifecycle_event_broker_stream_name(
    profile: LifecycleEventBrokerProfile,
    stream: LifecycleEventStream,
) -> str:
    return f"{profile.stream_name_prefix}_{stream.value}"


def lifecycle_event_subject_filter(
    profile: LifecycleEventBrokerProfile,
    stream: LifecycleEventStream,
) -> str:
    return f"{profile.subject_prefix}.{stream.value}.*"


def lifecycle_event_wire_subject(
    profile: LifecycleEventBrokerProfile,
    envelope: LifecycleEventEnvelopeModel,
) -> str:
    ordering_digest = sha256(envelope.ordering_key.encode("utf-8")).hexdigest()[:32]
    return f"{profile.subject_prefix}.{envelope.stream.value}.{ordering_digest}"


def _side_effect_level_blockers(
    ticket: AuthorizationTicketModel | None,
    *,
    required_level: SideEffectLevel,
) -> tuple[str, ...]:
    if ticket is None:
        return ()
    if _SIDE_EFFECT_LEVEL_ORDER[ticket.side_effect_level] < (
        _SIDE_EFFECT_LEVEL_ORDER[required_level]
    ):
        return ("insufficient_side_effect_level",)
    return ()


def denied_lifecycle_event_bus_registration_receipt(
    request: LifecycleEventBusRegistrationRequest,
    admission: LifecycleEventBusRegistrationAdmission,
) -> LifecycleEventBusRegistrationReceipt:
    return LifecycleEventBusRegistrationReceipt(
        profile_id=request.profile.profile_id,
        topic_registry_id=request.topic_registry.registry_id,
        status=LifecycleEventBusWriteStatus.DENIED,
        authorization_receipt_ref=admission.authorization_receipt_ref,
        blockers=admission.blockers,
    )


def denied_lifecycle_event_publish_receipt(
    request: LifecycleEventPublishRequest,
    admission: LifecycleEventPublishAdmission,
    *,
    status: LifecycleEventBusWriteStatus = LifecycleEventBusWriteStatus.DENIED,
    failure_class: str | None = None,
) -> LifecycleEventPublishReceipt:
    envelope = request.envelope
    return LifecycleEventPublishReceipt(
        profile_id=request.profile.profile_id,
        event_id=envelope.event_id,
        stream=envelope.stream,
        topic=envelope.topic,
        ordering_key=envelope.ordering_key,
        sequence_number=envelope.sequence_number,
        idempotency_key=envelope.idempotency_key,
        status=status,
        content_sha256=admission.content_sha256,
        message_bytes=admission.message_bytes,
        authorization_receipt_ref=admission.authorization_receipt_ref,
        authoritative_sequence_ref=admission.authoritative_sequence_ref,
        sequence_anchor_sha256=admission.sequence_anchor_sha256,
        sequence_history_rebased=admission.sequence_history_rebased,
        blockers=admission.blockers,
        failure_class=failure_class,
    )


__all__ = [
    "LIFECYCLE_EVENT_BUS_CONTRACT_VERSION",
    "LIFECYCLE_EVENT_TOPIC_REGISTRY_ID",
    "LifecycleEventBrokerBackend",
    "LifecycleEventBrokerProfile",
    "LifecycleEventBus",
    "LifecycleEventBusRegistrationAdmission",
    "LifecycleEventBusRegistrationReceipt",
    "LifecycleEventBusRegistrationRequest",
    "LifecycleEventBusWriteStatus",
    "LifecycleEventDiscardPolicy",
    "LifecycleEventPublishAdmission",
    "LifecycleEventPublishReceipt",
    "LifecycleEventPublishRequest",
    "LifecycleEventRetentionPolicy",
    "LifecycleEventSequenceAnchor",
    "LifecycleEventStorage",
    "LifecycleEventStreamPolicy",
    "LifecycleEventStreamRegistrationReceipt",
    "LifecycleEventTopicRegistry",
    "build_lifecycle_event_topic_registry",
    "build_local_lifecycle_event_broker_profile",
    "canonical_lifecycle_event_bytes",
    "denied_lifecycle_event_bus_registration_receipt",
    "denied_lifecycle_event_publish_receipt",
    "evaluate_lifecycle_event_bus_registration_admission",
    "evaluate_lifecycle_event_publish_admission",
    "lifecycle_event_broker_stream_name",
    "lifecycle_event_envelope_semantic_blockers",
    "lifecycle_event_subject_filter",
    "lifecycle_event_wire_subject",
]
