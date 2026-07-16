from __future__ import annotations

import json
from collections.abc import Callable
from hashlib import sha256
from itertools import pairwise
from typing import Any, Literal

from nats.js.api import Header
from nats.js.errors import NotFoundError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from chem_compute_core import (
    LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    DomainRef,
    LifecycleEventBrokerProfile,
    LifecycleEventEnvelopeModel,
    LifecycleEventState,
    LifecycleEventStream,
    LifecycleEventTopicRegistry,
    RecoveryRetryPolicyModel,
    SideEffectLevel,
    canonical_lifecycle_event_bytes,
    evaluate_authorization_ticket_for_side_effect,
    lifecycle_event_envelope_semantic_blockers,
    lifecycle_event_wire_subject,
)
from chem_compute_ops.event_replay import (
    LifecycleReplayReductionModel,
    LifecycleReplayReductionRequest,
    reduce_lifecycle_event_stream,
)
from chem_compute_ops.recovery_reconstruction import (
    DurableRecoveryReconstructionModel,
    DurableRecoveryReconstructionRequest,
    reconstruct_durable_recovery_state,
)

_REPLAY_READ_ACTION = "event_bus.replay_read"
_SIDE_EFFECT_LEVEL_ORDER = {
    level: index for index, level in enumerate(SideEffectLevel)
}
_EMPTY_EVENT_SET_SHA256 = sha256(b"[]").hexdigest()

DurableLifecycleReplayStatus = Literal[
    "denied",
    "failed",
    "invalid",
    "empty",
    "completed",
    "completed_with_gaps",
]


class DurableLifecycleReplayRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    replay_id: str = Field(min_length=1)
    profile: LifecycleEventBrokerProfile
    topic_registry: LifecycleEventTopicRegistry
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    authoritative_state_refs: list[str] = Field(min_length=1)
    artifact_receipt_refs: list[str] = Field(default_factory=list)
    expected_states: dict[str, LifecycleEventState] = Field(default_factory=dict)
    recovery_retry_policies: dict[str, RecoveryRetryPolicyModel] = Field(
        default_factory=dict
    )
    streams: tuple[LifecycleEventStream, ...] = Field(
        default_factory=lambda: tuple(LifecycleEventStream),
        min_length=1,
    )
    max_message_reads: int = Field(ge=1)
    max_payload_bytes: int = Field(ge=1)

    @field_validator("streams")
    @classmethod
    def validate_unique_streams(
        cls,
        value: tuple[LifecycleEventStream, ...],
    ) -> tuple[LifecycleEventStream, ...]:
        if len(value) != len(set(value)):
            raise ValueError("durable replay streams must be unique")
        return value

    @field_validator("recovery_retry_policies")
    @classmethod
    def validate_recovery_retry_policies(
        cls,
        value: dict[str, RecoveryRetryPolicyModel],
    ) -> dict[str, RecoveryRetryPolicyModel]:
        if any(object_ref != policy.object_ref for object_ref, policy in value.items()):
            raise ValueError("recovery retry policy keys must match object refs")
        return value


class DurableLifecycleReplayStreamAudit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stream: LifecycleEventStream
    broker_stream_name: str
    broker_message_count: int = Field(ge=0)
    first_broker_sequence: int = Field(ge=0)
    last_broker_sequence: int = Field(ge=0)
    read_attempts: int = Field(ge=0)
    message_sequences: tuple[int, ...]
    missing_broker_sequences: tuple[int, ...]
    event_ids: tuple[str, ...]
    payload_bytes: int = Field(ge=0)
    event_set_sha256: str = Field(min_length=64, max_length=64)


class DurableLifecycleReplayInvalidMessage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stream: LifecycleEventStream
    broker_stream_name: str
    broker_sequence: int = Field(ge=1)
    reasons: tuple[str, ...] = Field(min_length=1)


class DurableLifecycleReplayReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    replay_id: str
    profile_id: str
    topic_registry_id: str
    status: DurableLifecycleReplayStatus
    authorization_receipt_ref: DomainRef | None = None
    streams: tuple[DurableLifecycleReplayStreamAudit, ...] = ()
    event_count: int = Field(default=0, ge=0)
    payload_bytes_read: int = Field(default=0, ge=0)
    event_set_sha256: str = Field(
        default=_EMPTY_EVENT_SET_SHA256,
        min_length=64,
        max_length=64,
    )
    invalid_messages: tuple[DurableLifecycleReplayInvalidMessage, ...] = ()
    reduction: LifecycleReplayReductionModel | None = None
    recovery_reconstruction: DurableRecoveryReconstructionModel | None = None
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    consumer_started: Literal[False] = False
    direct_reads: bool = False
    side_effects_replayed: Literal[False] = False
    state_authority_mutated: Literal[False] = False

    @model_validator(mode="after")
    def validate_recovery_reduction_binding(self) -> DurableLifecycleReplayReceipt:
        if self.recovery_reconstruction is not None:
            if self.reduction is None:
                raise ValueError("recovery reconstruction requires replay reduction")
            if self.recovery_reconstruction.replay_reduction != self.reduction:
                raise ValueError(
                    "recovery reconstruction must preserve the replay reduction"
                )
        return self


def snapshot_durable_lifecycle_replay_request(
    request: DurableLifecycleReplayRequest,
) -> DurableLifecycleReplayRequest:
    return DurableLifecycleReplayRequest.model_validate_json(request.model_dump_json())


def evaluate_durable_lifecycle_replay_authorization(
    request: DurableLifecycleReplayRequest,
    *,
    adapter_profile: LifecycleEventBrokerProfile,
    adapter_topic_registry: LifecycleEventTopicRegistry,
) -> tuple[tuple[str, ...], DomainRef]:
    blockers: list[str] = []
    if request.profile != adapter_profile:
        blockers.append("adapter_profile_mismatch")
    if request.topic_registry != adapter_topic_registry:
        blockers.append("adapter_topic_registry_mismatch")

    registered_streams = {
        policy.stream for policy in adapter_topic_registry.streams
    }
    if any(stream not in registered_streams for stream in request.streams):
        blockers.append("unregistered_replay_stream")
    if request.authorization_ticket is not None and (
        _SIDE_EFFECT_LEVEL_ORDER[request.authorization_ticket.side_effect_level]
        < _SIDE_EFFECT_LEVEL_ORDER[adapter_profile.requested_side_effect_level]
    ):
        blockers.append("insufficient_side_effect_level")

    request_sha256 = _replay_request_sha256(request)
    authorization = evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action=_REPLAY_READ_ACTION,
        target_environment=request.profile.target_environment,
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            request.profile.authorization_ref,
            request.topic_registry.registry_id,
            LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
            f"replay_request_sha256:{request_sha256}",
        ],
        runner_profile_ref=request.profile.profile_id,
        requested_resources={
            "stream_reads": len(request.streams),
            "message_reads": request.max_message_reads,
            "payload_bytes": request.max_payload_bytes,
        },
    )
    blockers.extend(authorization.gate.blockers)
    return tuple(dict.fromkeys(blockers)), authorization.receipt.ref()


def denied_durable_lifecycle_replay_receipt(
    request: DurableLifecycleReplayRequest,
    *,
    authorization_receipt_ref: DomainRef,
    blockers: tuple[str, ...],
) -> DurableLifecycleReplayReceipt:
    return DurableLifecycleReplayReceipt(
        replay_id=request.replay_id,
        profile_id=request.profile.profile_id,
        topic_registry_id=request.topic_registry.registry_id,
        status="denied",
        authorization_receipt_ref=authorization_receipt_ref,
        blockers=blockers,
    )


def failed_durable_lifecycle_replay_receipt(
    request: DurableLifecycleReplayRequest,
    *,
    authorization_receipt_ref: DomainRef | None,
    blockers: tuple[str, ...],
    failure_class: str,
    direct_reads: bool = False,
) -> DurableLifecycleReplayReceipt:
    return DurableLifecycleReplayReceipt(
        replay_id=request.replay_id,
        profile_id=request.profile.profile_id,
        topic_registry_id=request.topic_registry.registry_id,
        status="failed",
        authorization_receipt_ref=authorization_receipt_ref,
        blockers=blockers,
        failure_class=failure_class,
        direct_reads=direct_reads,
    )


async def read_and_reduce_durable_lifecycle_events(
    jetstream: Any,
    request: DurableLifecycleReplayRequest,
    *,
    authorization_receipt_ref: DomainRef,
    authorization_receipt_resolver: Callable[
        [DomainRef | str],
        AuthorizationEvidenceReceiptModel,
    ],
    stream_infos: tuple[tuple[LifecycleEventStream, str, Any], ...],
    stream_config_blockers: tuple[str, ...],
) -> DurableLifecycleReplayReceipt:
    policy_by_stream = {
        policy.stream: policy for policy in request.topic_registry.streams
    }
    total_read_attempts = 0
    total_stored_bytes = 0
    for _stream, _stream_name, info in stream_infos:
        first_sequence = int(info.state.first_seq or 0)
        last_sequence = int(info.state.last_seq or 0)
        if first_sequence and last_sequence >= first_sequence:
            total_read_attempts += last_sequence - first_sequence + 1
        total_stored_bytes += int(info.state.bytes or 0)

    if stream_config_blockers:
        return DurableLifecycleReplayReceipt(
            replay_id=request.replay_id,
            profile_id=request.profile.profile_id,
            topic_registry_id=request.topic_registry.registry_id,
            status="invalid",
            authorization_receipt_ref=authorization_receipt_ref,
            blockers=tuple(dict.fromkeys(stream_config_blockers)),
            failure_class="durable_replay_stream_config_mismatch",
        )
    if total_read_attempts > request.max_message_reads:
        return failed_durable_lifecycle_replay_receipt(
            request,
            authorization_receipt_ref=authorization_receipt_ref,
            blockers=("message_read_budget_insufficient",),
            failure_class="durable_replay_read_budget_exceeded",
        )
    if total_stored_bytes > request.max_payload_bytes:
        return failed_durable_lifecycle_replay_receipt(
            request,
            authorization_receipt_ref=authorization_receipt_ref,
            blockers=("payload_read_budget_insufficient",),
            failure_class="durable_replay_payload_budget_exceeded",
        )

    events: list[LifecycleEventEnvelopeModel] = []
    event_locations: list[tuple[LifecycleEventEnvelopeModel, dict[str, str]]] = []
    event_hash_entries: list[dict[str, object]] = []
    invalid_messages: list[DurableLifecycleReplayInvalidMessage] = []
    stream_audits: list[DurableLifecycleReplayStreamAudit] = []
    payload_bytes_read = 0
    seen_event_ids: set[str] = set()
    seen_idempotency_keys: set[str] = set()

    for stream, stream_name, info in stream_infos:
        first_sequence = int(info.state.first_seq or 0)
        last_sequence = int(info.state.last_seq or 0)
        message_sequences: list[int] = []
        missing_sequences: list[int] = []
        event_ids: list[str] = []
        stream_hash_entries: list[dict[str, object]] = []
        stream_payload_bytes = 0
        read_attempts = 0
        last_broker_sequence_by_subject: dict[str, int] = {}
        subject_history_unknown = False

        sequence_range = (
            range(first_sequence, last_sequence + 1)
            if first_sequence and last_sequence >= first_sequence
            else ()
        )
        for broker_sequence in sequence_range:
            read_attempts += 1
            try:
                message = await jetstream.get_msg(
                    stream_name,
                    seq=broker_sequence,
                    direct=True,
                )
            except NotFoundError:
                missing_sequences.append(broker_sequence)
                subject_history_unknown = True
                continue

            payload = message.data or b""
            if payload_bytes_read + len(payload) > request.max_payload_bytes:
                return failed_durable_lifecycle_replay_receipt(
                    request,
                    authorization_receipt_ref=authorization_receipt_ref,
                    blockers=("payload_read_budget_insufficient",),
                    failure_class="durable_replay_payload_budget_exceeded",
                    direct_reads=True,
                )
            payload_bytes_read += len(payload)
            stream_payload_bytes += len(payload)
            message_sequences.append(broker_sequence)
            message_subject = message.subject if isinstance(message.subject, str) else None
            expected_last_subject_sequence = (
                last_broker_sequence_by_subject.get(message_subject)
                if message_subject is not None
                else None
            )

            envelope, reasons = _validated_durable_message(
                message,
                payload=payload,
                stream=stream,
                stream_name=stream_name,
                broker_sequence=broker_sequence,
                profile=request.profile,
                policy=policy_by_stream[stream],
                topic_registry=request.topic_registry,
                expected_last_subject_sequence=expected_last_subject_sequence,
                subject_history_unknown=subject_history_unknown,
                authorization_receipt_resolver=authorization_receipt_resolver,
            )
            if message_subject is not None:
                last_broker_sequence_by_subject[message_subject] = broker_sequence
            reason_list = list(reasons)
            if envelope is not None:
                if envelope.event_id in seen_event_ids:
                    reason_list.append("duplicate_event_id")
                if envelope.idempotency_key in seen_idempotency_keys:
                    reason_list.append("duplicate_idempotency_key")
                seen_event_ids.add(envelope.event_id)
                seen_idempotency_keys.add(envelope.idempotency_key)
            reasons = tuple(dict.fromkeys(reason_list))
            if reasons:
                invalid_messages.append(
                    DurableLifecycleReplayInvalidMessage(
                        stream=stream,
                        broker_stream_name=stream_name,
                        broker_sequence=broker_sequence,
                        reasons=reasons,
                    )
                )
                continue
            assert envelope is not None
            payload_sha256 = sha256(payload).hexdigest()
            hash_entry: dict[str, object] = {
                "stream": stream.value,
                "broker_sequence": broker_sequence,
                "payload_sha256": payload_sha256,
            }
            events.append(envelope)
            event_locations.append((envelope, dict(message.headers or {})))
            event_hash_entries.append(hash_entry)
            stream_hash_entries.append(hash_entry)
            event_ids.append(envelope.event_id)

        stream_audits.append(
            DurableLifecycleReplayStreamAudit(
                stream=stream,
                broker_stream_name=stream_name,
                broker_message_count=int(info.state.messages or 0),
                first_broker_sequence=first_sequence,
                last_broker_sequence=last_sequence,
                read_attempts=read_attempts,
                message_sequences=tuple(message_sequences),
                missing_broker_sequences=tuple(missing_sequences),
                event_ids=tuple(event_ids),
                payload_bytes=stream_payload_bytes,
                event_set_sha256=_event_set_sha256(stream_hash_entries),
            )
        )

    event_set_sha256 = _event_set_sha256(event_hash_entries)
    if invalid_messages:
        return DurableLifecycleReplayReceipt(
            replay_id=request.replay_id,
            profile_id=request.profile.profile_id,
            topic_registry_id=request.topic_registry.registry_id,
            status="invalid",
            authorization_receipt_ref=authorization_receipt_ref,
            streams=tuple(stream_audits),
            event_count=len(events),
            payload_bytes_read=payload_bytes_read,
            event_set_sha256=event_set_sha256,
            invalid_messages=tuple(invalid_messages),
            blockers=("invalid_durable_event_messages",),
            failure_class="durable_event_integrity_failure",
            direct_reads=total_read_attempts > 0,
        )
    if not events:
        return DurableLifecycleReplayReceipt(
            replay_id=request.replay_id,
            profile_id=request.profile.profile_id,
            topic_registry_id=request.topic_registry.registry_id,
            status="empty",
            authorization_receipt_ref=authorization_receipt_ref,
            streams=tuple(stream_audits),
            payload_bytes_read=payload_bytes_read,
            event_set_sha256=event_set_sha256,
            direct_reads=total_read_attempts > 0,
        )

    reduction = reduce_lifecycle_event_stream(
        LifecycleReplayReductionRequest(
            replay_id=request.replay_id,
            events=events,
            authoritative_state_refs=list(request.authoritative_state_refs),
            artifact_receipt_refs=list(request.artifact_receipt_refs),
            expected_states=dict(request.expected_states),
        )
    )
    sequence_warnings = _logical_sequence_warnings(event_locations)
    if sequence_warnings:
        reduction = LifecycleReplayReductionModel.model_validate(
            reduction.model_dump()
            | {
                "divergence_warnings": [
                    *reduction.divergence_warnings,
                    *sequence_warnings,
                ]
            }
        )
    recovery_reconstruction = reconstruct_durable_recovery_state(
        DurableRecoveryReconstructionRequest(
            reconstruction_id=f"recovery.reconstruction.{request.replay_id}",
            replay_id=request.replay_id,
            source_replay_receipt_ref=(
                "durable_replay_receipt:"
                f"{request.profile.profile_id}:{request.replay_id}:{event_set_sha256}"
            ),
            source_event_set_sha256=event_set_sha256,
            events=tuple(events),
            authoritative_state_refs=tuple(request.authoritative_state_refs),
            artifact_receipt_refs=tuple(request.artifact_receipt_refs),
            retry_policies=dict(request.recovery_retry_policies),
            expected_states=dict(request.expected_states),
        )
    )
    if sequence_warnings:
        recovery_reconstruction = DurableRecoveryReconstructionModel.model_validate(
            recovery_reconstruction.model_dump()
            | {"replay_reduction": reduction}
        )
    has_gaps = any(audit.missing_broker_sequences for audit in stream_audits)
    return DurableLifecycleReplayReceipt(
        replay_id=request.replay_id,
        profile_id=request.profile.profile_id,
        topic_registry_id=request.topic_registry.registry_id,
        status="completed_with_gaps" if has_gaps else "completed",
        authorization_receipt_ref=authorization_receipt_ref,
        streams=tuple(stream_audits),
        event_count=len(events),
        payload_bytes_read=payload_bytes_read,
        event_set_sha256=event_set_sha256,
        reduction=reduction,
        recovery_reconstruction=recovery_reconstruction,
        direct_reads=total_read_attempts > 0,
    )


def _validated_durable_message(
    message: Any,
    *,
    payload: bytes,
    stream: LifecycleEventStream,
    stream_name: str,
    broker_sequence: int,
    profile: LifecycleEventBrokerProfile,
    policy: Any,
    topic_registry: LifecycleEventTopicRegistry,
    expected_last_subject_sequence: int | None,
    subject_history_unknown: bool,
    authorization_receipt_resolver: Callable[
        [DomainRef | str],
        AuthorizationEvidenceReceiptModel,
    ],
) -> tuple[LifecycleEventEnvelopeModel | None, tuple[str, ...]]:
    reasons: list[str] = []
    if message.seq != broker_sequence:
        reasons.append("broker_sequence_mismatch")
    if message.stream not in {None, stream_name}:
        reasons.append("broker_stream_mismatch")
    if not payload:
        return None, tuple((*reasons, "missing_payload"))

    try:
        envelope = LifecycleEventEnvelopeModel.model_validate_json(payload)
    except ValidationError:
        return None, tuple((*reasons, "invalid_lifecycle_envelope"))
    if canonical_lifecycle_event_bytes(envelope) != payload:
        reasons.append("canonical_payload_mismatch")
    if envelope.stream != stream:
        reasons.append("envelope_stream_mismatch")
    if envelope.topic not in policy.topics:
        reasons.append("topic_registry_mismatch")
    reasons.extend(
        lifecycle_event_envelope_semantic_blockers(
            envelope,
            profile=profile,
            topic_registry=topic_registry,
        )
    )

    expected_subject = lifecycle_event_wire_subject(profile, envelope)
    if message.subject != expected_subject:
        reasons.append("broker_subject_mismatch")
    headers = dict(message.headers or {})
    expected_headers = {
        Header.MSG_ID.value: envelope.idempotency_key,
        Header.EXPECTED_STREAM.value: stream_name,
        "Chem-Compute-Contract": LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
        "Chem-Compute-Topic": envelope.topic.value,
        "Chem-Compute-Ordering-Key-SHA256": expected_subject.rsplit(".", 1)[-1],
    }
    for key, expected in expected_headers.items():
        if headers.get(key) != expected:
            reasons.append(f"header_mismatch:{key}")

    expected_last = headers.get(Header.EXPECTED_LAST_SUBJECT_SEQUENCE.value)
    try:
        expected_last_sequence = int(expected_last) if expected_last is not None else -1
    except (TypeError, ValueError):
        expected_last_sequence = -1
    if (
        expected_last_sequence < 0
        or expected_last_sequence >= broker_sequence
        or (
            expected_last_subject_sequence is not None
            and not subject_history_unknown
            and expected_last_sequence != expected_last_subject_sequence
        )
    ):
        reasons.append(
            f"header_mismatch:{Header.EXPECTED_LAST_SUBJECT_SEQUENCE.value}"
        )

    authorization_ref = headers.get("Chem-Compute-Authorization-Receipt")
    if not _is_authorization_receipt_ref(authorization_ref):
        reasons.append("header_mismatch:Chem-Compute-Authorization-Receipt")
    anchor_ref = headers.get("Chem-Compute-Sequence-Anchor-Ref")
    anchor_sha256 = headers.get("Chem-Compute-Sequence-Anchor-SHA256")
    rebased = headers.get("Chem-Compute-Sequence-History-Rebased")
    if rebased not in {"true", "false"}:
        reasons.append("header_mismatch:Chem-Compute-Sequence-History-Rebased")
    elif rebased == "true":
        if not _is_domain_ref(anchor_ref):
            reasons.append("header_mismatch:Chem-Compute-Sequence-Anchor-Ref")
        if not _is_sha256(anchor_sha256):
            reasons.append("header_mismatch:Chem-Compute-Sequence-Anchor-SHA256")
    elif anchor_ref != "none" or anchor_sha256 != "none":
        reasons.append("sequence_anchor_header_misbinding")
    if _is_authorization_receipt_ref(authorization_ref):
        assert isinstance(authorization_ref, str)
        reasons.extend(
            _authorization_receipt_blockers(
                authorization_ref,
                resolver=authorization_receipt_resolver,
                envelope=envelope,
                profile=profile,
                payload=payload,
                headers=headers,
            )
        )
    return envelope, tuple(dict.fromkeys(reasons))


def _authorization_receipt_blockers(
    receipt_id: str,
    *,
    resolver: Callable[
        [DomainRef | str],
        AuthorizationEvidenceReceiptModel,
    ],
    envelope: LifecycleEventEnvelopeModel,
    profile: LifecycleEventBrokerProfile,
    payload: bytes,
    headers: dict[str, str],
) -> tuple[str, ...]:
    try:
        resolved = resolver(receipt_id)
        receipt = AuthorizationEvidenceReceiptModel.model_validate_json(
            resolved.model_dump_json()
        )
    except (AttributeError, KeyError, TypeError, ValidationError, ValueError):
        return ("authorization_receipt_unresolved",)

    expected_refs = {
        profile.authorization_ref,
        envelope.event_id,
        f"event_content_sha256:{sha256(payload).hexdigest()}",
        *envelope.authoritative_refs,
    }
    if headers.get("Chem-Compute-Sequence-History-Rebased") == "true":
        sequence_anchor_ref = headers.get("Chem-Compute-Sequence-Anchor-Ref")
        sequence_anchor_sha256 = headers.get(
            "Chem-Compute-Sequence-Anchor-SHA256"
        )
        if sequence_anchor_ref not in {None, "none"}:
            expected_refs.add(
                f"authoritative_sequence_ref:{sequence_anchor_ref}"
            )
        if sequence_anchor_sha256 not in {None, "none"}:
            expected_refs.add(
                f"sequence_anchor_sha256:{sequence_anchor_sha256}"
            )

    if (
        receipt.receipt_id != receipt_id
        or receipt.authorization_status != "approved"
        or receipt.gate_status.value != "pass"
        or receipt.blockers
        or receipt.action != "event_bus.publish"
        or receipt.target_environment != profile.target_environment
        or receipt.runner_profile_ref != profile.profile_id
        or receipt.requested_resources.get("message_count") != 1
        or receipt.requested_resources.get("message_bytes") != len(payload)
        or not expected_refs.issubset(set(receipt.authoritative_refs))
    ):
        return ("authorization_receipt_binding_mismatch",)
    return ()


def _logical_sequence_warnings(
    event_locations: list[tuple[LifecycleEventEnvelopeModel, dict[str, str]]],
) -> list[str]:
    by_ordering_key: dict[
        str,
        list[tuple[LifecycleEventEnvelopeModel, dict[str, str]]],
    ] = {}
    for event, headers in event_locations:
        by_ordering_key.setdefault(event.ordering_key, []).append((event, headers))

    warnings: list[str] = []
    for ordering_key, entries in sorted(by_ordering_key.items()):
        ordered = sorted(entries, key=lambda item: item[0].sequence_number)
        first_event, first_headers = ordered[0]
        if (
            first_event.sequence_number > 1
            and first_headers.get("Chem-Compute-Sequence-History-Rebased") != "true"
        ):
            warnings.append(
                f"lifecycle history incomplete for {ordering_key}: "
                f"first retained sequence is {first_event.sequence_number}"
            )
        for prior, current in pairwise(ordered):
            if current[0].sequence_number != prior[0].sequence_number + 1:
                warnings.append(
                    f"lifecycle sequence divergence for {ordering_key}: "
                    f"{prior[0].sequence_number} -> {current[0].sequence_number}"
                )
    return warnings


def _replay_request_sha256(request: DurableLifecycleReplayRequest) -> str:
    payload = {
        "replay_id": request.replay_id,
        "profile": request.profile.model_dump(mode="json"),
        "topic_registry": request.topic_registry.model_dump(mode="json"),
        "streams": [stream.value for stream in request.streams],
        "authoritative_state_refs": request.authoritative_state_refs,
        "artifact_receipt_refs": request.artifact_receipt_refs,
        "expected_states": {
            key: value.value for key, value in sorted(request.expected_states.items())
        },
        "recovery_retry_policies": {
            key: policy.model_dump(mode="json")
            for key, policy in sorted(request.recovery_retry_policies.items())
        },
        "max_message_reads": request.max_message_reads,
        "max_payload_bytes": request.max_payload_bytes,
    }
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _event_set_sha256(entries: list[dict[str, object]]) -> str:
    return sha256(
        json.dumps(
            entries,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _is_sha256(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _is_authorization_receipt_ref(value: object) -> bool:
    if not isinstance(value, str):
        return False
    prefix = "authorization.receipt.v1."
    return _is_sha256(value[len(prefix) :]) if value.startswith(prefix) else False


def _is_domain_ref(value: object) -> bool:
    if not isinstance(value, str) or value == "none":
        return False
    ref_type, separator, ref_id = value.partition(":")
    return bool(separator and ref_type and ref_id)


__all__ = [
    "DurableLifecycleReplayInvalidMessage",
    "DurableLifecycleReplayReceipt",
    "DurableLifecycleReplayRequest",
    "DurableLifecycleReplayStatus",
    "DurableLifecycleReplayStreamAudit",
]
