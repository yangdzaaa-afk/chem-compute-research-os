from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable, Iterable
from hashlib import sha256
from typing import Any, Literal, Protocol, cast

import nats
from nats.errors import Error as NatsError
from nats.js.api import (
    DiscardPolicy,
    Header,
    RetentionPolicy,
    StorageType,
    StoreCompression,
    StreamConfig,
    StreamInfo,
)
from nats.js.errors import APIError, NotFoundError
from pydantic import ValidationError

from chem_compute_core import (
    LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
    AuthorizationEvidenceReceiptModel,
    AuthorizationReceiptJournal,
    DomainRef,
    LifecycleEventBrokerProfile,
    LifecycleEventBusRegistrationReceipt,
    LifecycleEventBusRegistrationRequest,
    LifecycleEventBusWriteStatus,
    LifecycleEventEnvelopeModel,
    LifecycleEventPublishAdmission,
    LifecycleEventPublishReceipt,
    LifecycleEventPublishRequest,
    LifecycleEventSequenceAnchor,
    LifecycleEventStream,
    LifecycleEventStreamPolicy,
    LifecycleEventStreamRegistrationReceipt,
    LifecycleEventTopicRegistry,
    canonical_lifecycle_event_bytes,
    denied_lifecycle_event_bus_registration_receipt,
    denied_lifecycle_event_publish_receipt,
    evaluate_lifecycle_event_bus_registration_admission,
    evaluate_lifecycle_event_publish_admission,
    lifecycle_event_broker_stream_name,
    lifecycle_event_subject_filter,
)
from chem_compute_ops.nats_event_replay import (
    DurableLifecycleReplayReceipt,
    DurableLifecycleReplayRequest,
    denied_durable_lifecycle_replay_receipt,
    evaluate_durable_lifecycle_replay_authorization,
    failed_durable_lifecycle_replay_receipt,
    read_and_reduce_durable_lifecycle_events,
    snapshot_durable_lifecycle_replay_request,
)

_ConnectFactory = Callable[..., Awaitable[Any]]
_ConnectionRole = Literal["provisioner", "publisher", "replay_reader"]


class _SequenceAnchorResolver(Protocol):
    def resolve(
        self,
        ref: DomainRef,
    ) -> LifecycleEventSequenceAnchor | None: ...


class _AuthorizationReceiptResolver(Protocol):
    def get(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel: ...


class NatsJetStreamEventBus:
    contract_version = LIFECYCLE_EVENT_BUS_CONTRACT_VERSION

    def __init__(
        self,
        profile: LifecycleEventBrokerProfile,
        topic_registry: LifecycleEventTopicRegistry,
        *,
        connect_factory: _ConnectFactory | None = None,
        sequence_anchor_resolver: _SequenceAnchorResolver | None = None,
        authorization_receipt_resolver: _AuthorizationReceiptResolver | None = None,
    ) -> None:
        validated_profile = _snapshot_broker_profile(profile)
        validated_registry = _snapshot_topic_registry(topic_registry)
        if (
            not validated_profile.local_only
            or validated_profile.shared_infrastructure_allowed
        ):
            raise ValueError(
                "the current NATS adapter accepts only local broker profiles"
            )
        self._profile_json = validated_profile.model_dump_json()
        self._topic_registry_json = validated_registry.model_dump_json()
        self._connect_factory = connect_factory or nats.connect
        self._sequence_anchor_resolver = sequence_anchor_resolver
        self._authorization_receipt_journal = AuthorizationReceiptJournal()
        self._authorization_receipt_resolver = authorization_receipt_resolver
        self._connections: dict[_ConnectionRole, Any] = {}
        self._jetstreams: dict[_ConnectionRole, Any] = {}

    async def register(
        self,
        request: LifecycleEventBusRegistrationRequest,
    ) -> LifecycleEventBusRegistrationReceipt:
        adapter_profile = LifecycleEventBrokerProfile.model_validate_json(
            self._profile_json
        )
        topic_registry = LifecycleEventTopicRegistry.model_validate_json(
            self._topic_registry_json
        )
        request = _snapshot_registration_request(request)
        admission = evaluate_lifecycle_event_bus_registration_admission(
            request,
            adapter_profile=adapter_profile,
            adapter_topic_registry=topic_registry,
        )
        if not admission.allowed:
            return denied_lifecycle_event_bus_registration_receipt(
                request,
                admission,
            )

        partial_receipts: dict[
            LifecycleEventStream,
            LifecycleEventStreamRegistrationReceipt,
        ] = {}
        try:
            jetstream = await self._ensure_jetstream(
                "provisioner",
                adapter_profile,
            )
            existing: dict[LifecycleEventStream, StreamInfo] = {}
            missing: list[LifecycleEventStreamPolicy] = []
            conflicts: list[str] = []
            for policy in topic_registry.streams:
                stream_name = lifecycle_event_broker_stream_name(
                    adapter_profile,
                    policy.stream,
                )
                expected = self._stream_config(
                    policy,
                    profile=adapter_profile,
                    topic_registry=topic_registry,
                )
                try:
                    info = await jetstream.stream_info(stream_name)
                except NotFoundError:
                    missing.append(policy)
                    continue
                existing[policy.stream] = info
                conflicts.extend(_stream_config_conflicts(info, expected))

            if conflicts:
                return LifecycleEventBusRegistrationReceipt(
                    profile_id=request.profile.profile_id,
                    topic_registry_id=request.topic_registry.registry_id,
                    status=LifecycleEventBusWriteStatus.CONFLICT,
                    authorization_receipt_ref=admission.authorization_receipt_ref,
                    blockers=tuple(dict.fromkeys(conflicts)),
                    failure_class="existing_stream_config_conflict",
                )

            for policy in topic_registry.streams:
                if policy.stream in existing:
                    partial_receipts[policy.stream] = _stream_registration_receipt(
                        adapter_profile,
                        policy,
                        existing[policy.stream],
                        created=False,
                    )

            for policy in missing:
                expected = self._stream_config(
                    policy,
                    profile=adapter_profile,
                    topic_registry=topic_registry,
                )
                stream_name = lifecycle_event_broker_stream_name(
                    adapter_profile,
                    policy.stream,
                )
                try:
                    info = await jetstream.add_stream(config=expected)
                except (APIError, NatsError, OSError, TimeoutError, ValueError) as exc:
                    if not _is_ambiguous_write_error(exc):
                        raise
                    try:
                        reconciled_info = await jetstream.stream_info(stream_name)
                    except (
                        APIError,
                        NatsError,
                        OSError,
                        TimeoutError,
                        ValueError,
                    ):
                        try:
                            await self._reset_connection("provisioner")
                            reconciliation_jetstream = await self._ensure_jetstream(
                                "provisioner",
                                adapter_profile,
                            )
                            reconciled_info = await reconciliation_jetstream.stream_info(
                                stream_name
                            )
                        except (
                            APIError,
                            NatsError,
                            OSError,
                            TimeoutError,
                            ValueError,
                        ):
                            receipts = tuple(
                                partial_receipts[item.stream]
                                for item in topic_registry.streams
                                if item.stream in partial_receipts
                            )
                            return LifecycleEventBusRegistrationReceipt(
                                profile_id=request.profile.profile_id,
                                topic_registry_id=request.topic_registry.registry_id,
                                status=LifecycleEventBusWriteStatus.OUTCOME_UNKNOWN,
                                streams=receipts,
                                authorization_receipt_ref=(
                                    admission.authorization_receipt_ref
                                ),
                                blockers=(
                                    "stream_creation_outcome_unknown",
                                    f"attempted_stream:{stream_name}",
                                    "attempted_stream_config_sha256:"
                                    f"{_stream_config_sha256(expected)}",
                                ),
                                failure_class=_failure_class(exc),
                            )
                    partial_receipts[policy.stream] = _stream_registration_receipt(
                        adapter_profile,
                        policy,
                        reconciled_info,
                        created=True,
                    )
                    reconciliation_conflicts = _stream_config_conflicts(
                        reconciled_info,
                        expected,
                    )
                    if reconciliation_conflicts:
                        receipts = tuple(
                            partial_receipts[item.stream]
                            for item in topic_registry.streams
                            if item.stream in partial_receipts
                        )
                        return LifecycleEventBusRegistrationReceipt(
                            profile_id=request.profile.profile_id,
                            topic_registry_id=request.topic_registry.registry_id,
                            status=LifecycleEventBusWriteStatus.CONFLICT,
                            streams=receipts,
                            authorization_receipt_ref=(
                                admission.authorization_receipt_ref
                            ),
                            blockers=(
                                "partial_stream_registration",
                                *tuple(reconciliation_conflicts),
                            ),
                            failure_class=(
                                "stream_creation_acknowledgement_conflict"
                            ),
                        )
                    info = reconciled_info
                existing[policy.stream] = info
                partial_receipts[policy.stream] = _stream_registration_receipt(
                    adapter_profile,
                    policy,
                    info,
                    created=True,
                )

            receipts = tuple(
                partial_receipts[policy.stream]
                for policy in topic_registry.streams
            )
            return LifecycleEventBusRegistrationReceipt(
                profile_id=request.profile.profile_id,
                topic_registry_id=request.topic_registry.registry_id,
                status=LifecycleEventBusWriteStatus.REGISTERED,
                streams=receipts,
                authorization_receipt_ref=admission.authorization_receipt_ref,
            )
        except (APIError, NatsError, OSError, TimeoutError, ValueError) as exc:
            receipts = tuple(
                partial_receipts[policy.stream]
                for policy in topic_registry.streams
                if policy.stream in partial_receipts
            )
            blockers = (
                ("partial_stream_registration",)
                if any(receipt.created for receipt in receipts)
                else ()
            )
            return LifecycleEventBusRegistrationReceipt(
                profile_id=request.profile.profile_id,
                topic_registry_id=request.topic_registry.registry_id,
                status=LifecycleEventBusWriteStatus.FAILED,
                streams=receipts,
                authorization_receipt_ref=admission.authorization_receipt_ref,
                blockers=blockers,
                failure_class=_failure_class(exc),
            )

    async def publish(
        self,
        request: LifecycleEventPublishRequest,
    ) -> LifecycleEventPublishReceipt:
        adapter_profile = LifecycleEventBrokerProfile.model_validate_json(
            self._profile_json
        )
        topic_registry = LifecycleEventTopicRegistry.model_validate_json(
            self._topic_registry_json
        )
        request = _snapshot_publish_request(request)
        admission = evaluate_lifecycle_event_publish_admission(
            request,
            adapter_profile=adapter_profile,
            topic_registry=topic_registry,
            sequence_history_complete=False,
        )
        if not admission.allowed:
            return denied_lifecycle_event_publish_receipt(request, admission)

        stream_name = lifecycle_event_broker_stream_name(
            adapter_profile,
            request.envelope.stream,
        )
        subject = admission.wire_subject
        active_admission = admission
        try:
            jetstream = await self._ensure_jetstream(
                "publisher",
                adapter_profile,
            )
            try:
                await jetstream.stream_info(stream_name)
            except NotFoundError:
                return _failed_publish_receipt(
                    request,
                    admission,
                    stream_name=stream_name,
                    subject=subject,
                    failure_class="stream_not_registered",
                )

            prior_envelopes: tuple[LifecycleEventEnvelopeModel, ...] = ()
            expected_last_subject_sequence = 0
            try:
                last_message = await jetstream.get_last_msg(stream_name, subject)
            except NotFoundError:
                last_message = None
            if last_message is not None:
                if (
                    last_message.data is None
                    or last_message.seq is None
                    or last_message.subject != subject
                ):
                    return _failed_publish_receipt(
                        request,
                        admission,
                        stream_name=stream_name,
                        subject=subject,
                        failure_class="invalid_last_message_receipt",
                    )
                try:
                    prior = LifecycleEventEnvelopeModel.model_validate_json(
                        last_message.data
                    )
                except ValidationError:
                    return _failed_publish_receipt(
                        request,
                        admission,
                        stream_name=stream_name,
                        subject=subject,
                        failure_class="invalid_last_message_envelope",
                    )
                prior_envelopes = (prior,)
                expected_last_subject_sequence = last_message.seq

            resolved_sequence_anchor: LifecycleEventSequenceAnchor | None = None
            if (
                last_message is None
                and request.authoritative_sequence_ref is not None
                and self._sequence_anchor_resolver is not None
            ):
                try:
                    candidate_anchor = self._sequence_anchor_resolver.resolve(
                        request.authoritative_sequence_ref
                    )
                    if candidate_anchor is not None:
                        resolved_sequence_anchor = (
                            LifecycleEventSequenceAnchor.model_validate_json(
                                candidate_anchor.model_dump_json()
                            )
                        )
                except (AttributeError, TypeError, ValidationError, ValueError):
                    resolved_sequence_anchor = None

            durable_admission = evaluate_lifecycle_event_publish_admission(
                request,
                adapter_profile=adapter_profile,
                topic_registry=topic_registry,
                prior_envelopes=prior_envelopes,
                sequence_history_complete=last_message is not None,
                require_authoritative_sequence_anchor=last_message is None,
                resolved_sequence_anchor=resolved_sequence_anchor,
            )
            active_admission = durable_admission
            payload = canonical_lifecycle_event_bytes(request.envelope)
            if (
                sha256(payload).hexdigest() != durable_admission.content_sha256
                or len(payload) != durable_admission.message_bytes
            ):
                raise ValueError("authorized event content changed before publish")
            headers = _publish_headers(
                request,
                durable_admission,
                stream_name=stream_name,
                subject=subject,
                expected_last_subject_sequence=expected_last_subject_sequence,
            )
            if not durable_admission.allowed:
                if (
                    last_message is not None
                    and _is_immediate_duplicate(request, last_message)
                    and _has_only_duplicate_sequence_blockers(durable_admission)
                ):
                    return _duplicate_readback_receipt(
                        request,
                        durable_admission,
                        last_message,
                        payload=payload,
                        stream_name=stream_name,
                        subject=subject,
                        expected_headers=headers,
                        authorization_receipt_journal=(
                            self._authorization_receipt_journal
                        ),
                    )
                return denied_lifecycle_event_publish_receipt(
                    request,
                    durable_admission,
                    status=_denial_status(durable_admission),
                )

            try:
                acknowledgement = await jetstream.publish(
                    subject,
                    payload,
                    timeout=adapter_profile.operation_timeout_seconds,
                    stream=stream_name,
                    headers=headers,
                )
            except APIError:
                raise
            except (NatsError, OSError, TimeoutError) as exc:
                reconciled = await _reconcile_publish_acknowledgement_loss(
                    jetstream,
                    request,
                    durable_admission,
                    payload=payload,
                    stream_name=stream_name,
                    subject=subject,
                    expected_headers=headers,
                    acknowledgement_error=exc,
                )
                if reconciled.status == LifecycleEventBusWriteStatus.STORED:
                    self._authorization_receipt_journal.record(
                        durable_admission.authorization_receipt
                    )
                return reconciled
            if acknowledgement.duplicate:
                try:
                    duplicate_readback = await jetstream.get_msg(
                        stream_name,
                        seq=acknowledgement.seq,
                    )
                except (APIError, NatsError, OSError, TimeoutError, ValueError) as exc:
                    return _failed_publish_receipt(
                        request,
                        durable_admission,
                        stream_name=stream_name,
                        subject=subject,
                        broker_sequence=acknowledgement.seq,
                        status=LifecycleEventBusWriteStatus.CONFLICT,
                        blockers=("duplicate_message_readback_unverified",),
                        failure_class=_failure_class(exc),
                    )
                return _duplicate_readback_receipt(
                    request,
                    durable_admission,
                    duplicate_readback,
                    payload=payload,
                    stream_name=stream_name,
                    subject=subject,
                    expected_headers=headers,
                    expected_broker_sequence=acknowledgement.seq,
                    authorization_receipt_journal=(
                        self._authorization_receipt_journal
                    ),
                )

            try:
                readback = await jetstream.get_msg(
                    stream_name,
                    seq=acknowledgement.seq,
                )
            except (APIError, NatsError, OSError, TimeoutError, ValueError) as exc:
                return _failed_publish_receipt(
                    request,
                    durable_admission,
                    stream_name=stream_name,
                    subject=subject,
                    broker_sequence=acknowledgement.seq,
                    status=LifecycleEventBusWriteStatus.STORED_UNVERIFIED,
                    blockers=("publish_acknowledged_readback_unverified",),
                    failure_class=_failure_class(exc),
                )
            readback_verified = _readback_matches(
                readback,
                payload=payload,
                subject=subject,
                broker_sequence=acknowledgement.seq,
                expected_headers=headers,
            )
            if not readback_verified:
                return _failed_publish_receipt(
                    request,
                    durable_admission,
                    stream_name=stream_name,
                    subject=subject,
                    broker_sequence=acknowledgement.seq,
                    status=LifecycleEventBusWriteStatus.STORED_UNVERIFIED,
                    blockers=("publish_acknowledged_readback_mismatch",),
                    failure_class="published_event_readback_mismatch",
                )

            self._authorization_receipt_journal.record(
                durable_admission.authorization_receipt
            )
            return LifecycleEventPublishReceipt(
                profile_id=request.profile.profile_id,
                event_id=request.envelope.event_id,
                stream=request.envelope.stream,
                topic=request.envelope.topic,
                ordering_key=request.envelope.ordering_key,
                sequence_number=request.envelope.sequence_number,
                idempotency_key=request.envelope.idempotency_key,
                status=LifecycleEventBusWriteStatus.STORED,
                content_sha256=durable_admission.content_sha256,
                message_bytes=durable_admission.message_bytes,
                broker_stream_name=stream_name,
                broker_subject=subject,
                broker_sequence=acknowledgement.seq,
                authorization_receipt_ref=(
                    durable_admission.authorization_receipt_ref
                ),
                authoritative_sequence_ref=(
                    durable_admission.authoritative_sequence_ref
                ),
                sequence_anchor_sha256=(
                    durable_admission.sequence_anchor_sha256
                ),
                sequence_history_rebased=(
                    durable_admission.sequence_history_rebased
                ),
                readback_verified=True,
            )
        except APIError as exc:
            description = (exc.description or "").lower()
            if (
                exc.err_code in {10071, 10164}
                or description == "wrong last sequence"
                or description.startswith("wrong last sequence:")
            ):
                return denied_lifecycle_event_publish_receipt(
                    request,
                    active_admission.model_copy(
                        update={
                            "allowed": False,
                            "blockers": ("broker_optimistic_concurrency_conflict",),
                        }
                    ),
                    status=LifecycleEventBusWriteStatus.OUT_OF_ORDER,
                    failure_class="nats_optimistic_concurrency_error",
                )
            return _failed_publish_receipt(
                request,
                active_admission,
                stream_name=stream_name,
                subject=subject,
                failure_class=_failure_class(exc),
            )
        except (NatsError, OSError, TimeoutError, ValueError) as exc:
            return _failed_publish_receipt(
                request,
                active_admission,
                stream_name=stream_name,
                subject=subject,
                failure_class=_failure_class(exc),
            )

    async def replay(
        self,
        request: DurableLifecycleReplayRequest,
    ) -> DurableLifecycleReplayReceipt:
        adapter_profile = LifecycleEventBrokerProfile.model_validate_json(
            self._profile_json
        )
        topic_registry = LifecycleEventTopicRegistry.model_validate_json(
            self._topic_registry_json
        )
        request = snapshot_durable_lifecycle_replay_request(request)
        blockers, authorization_receipt_ref = (
            evaluate_durable_lifecycle_replay_authorization(
                request,
                adapter_profile=adapter_profile,
                adapter_topic_registry=topic_registry,
            )
        )
        if blockers:
            return denied_durable_lifecycle_replay_receipt(
                request,
                authorization_receipt_ref=authorization_receipt_ref,
                blockers=blockers,
            )

        try:
            jetstream = await self._ensure_jetstream(
                "replay_reader",
                adapter_profile,
            )
            policy_by_stream = {
                policy.stream: policy for policy in topic_registry.streams
            }
            stream_infos: list[tuple[LifecycleEventStream, str, Any]] = []
            config_blockers: list[str] = []
            for stream in request.streams:
                stream_name = lifecycle_event_broker_stream_name(
                    adapter_profile,
                    stream,
                )
                info = await jetstream.stream_info(stream_name)
                expected = self._stream_config(
                    policy_by_stream[stream],
                    profile=adapter_profile,
                    topic_registry=topic_registry,
                )
                stream_infos.append((stream, stream_name, info))
                config_blockers.extend(_stream_config_conflicts(info, expected))
            return await read_and_reduce_durable_lifecycle_events(
                jetstream,
                request,
                authorization_receipt_ref=authorization_receipt_ref,
                authorization_receipt_resolver=(
                    self._resolve_authorization_receipt
                ),
                stream_infos=tuple(stream_infos),
                stream_config_blockers=tuple(config_blockers),
            )
        except (APIError, NatsError, OSError, TimeoutError, ValueError) as exc:
            return failed_durable_lifecycle_replay_receipt(
                request,
                authorization_receipt_ref=authorization_receipt_ref,
                blockers=("durable_replay_broker_read_failed",),
                failure_class=_failure_class(exc),
            )

    async def close(self) -> None:
        for connection in self._connections.values():
            if not connection.is_closed:
                await connection.close()
        self._connections.clear()
        self._jetstreams.clear()

    def get_authorization_receipt(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel:
        receipt = self._resolve_authorization_receipt(receipt_ref)
        return AuthorizationEvidenceReceiptModel.model_validate_json(
            receipt.model_dump_json()
        )

    def _resolve_authorization_receipt(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel:
        try:
            return self._authorization_receipt_journal.get(receipt_ref)
        except (KeyError, ValueError):
            if self._authorization_receipt_resolver is None:
                raise
            return self._authorization_receipt_resolver.get(receipt_ref)

    async def _reset_connection(self, role: _ConnectionRole) -> None:
        connection = self._connections.pop(role, None)
        self._jetstreams.pop(role, None)
        if connection is not None and not connection.is_closed:
            await connection.close()

    async def _ensure_jetstream(
        self,
        role: _ConnectionRole,
        profile: LifecycleEventBrokerProfile,
    ) -> Any:
        existing = self._jetstreams.get(role)
        if existing is not None:
            return existing
        options = _connection_options(profile, role)
        connection = await self._connect_factory(
            servers=list(profile.servers),
            connect_timeout=profile.connect_timeout_seconds,
            allow_reconnect=False,
            name=f"{profile.profile_id}:{role}",
            **options,
        )
        jetstream = connection.jetstream(
            timeout=profile.operation_timeout_seconds
        )
        self._connections[role] = connection
        self._jetstreams[role] = jetstream
        return jetstream

    def _stream_config(
        self,
        policy: LifecycleEventStreamPolicy,
        *,
        profile: LifecycleEventBrokerProfile,
        topic_registry: LifecycleEventTopicRegistry,
    ) -> StreamConfig:
        retention = profile.retention
        return StreamConfig(
            name=lifecycle_event_broker_stream_name(profile, policy.stream),
            description=(
                "Chem Compute lifecycle events; JetStream is transport, not "
                "authoritative state."
            ),
            subjects=[lifecycle_event_subject_filter(profile, policy.stream)],
            retention=RetentionPolicy.LIMITS,
            max_consumers=32,
            max_msgs=retention.max_messages_per_stream,
            max_bytes=retention.max_bytes_per_stream,
            discard=DiscardPolicy.OLD,
            max_age=float(retention.max_age_seconds),
            max_msgs_per_subject=retention.max_messages_per_stream,
            max_msg_size=retention.max_message_bytes,
            storage=StorageType.FILE,
            num_replicas=retention.replicas,
            no_ack=False,
            duplicate_window=float(retention.duplicate_window_seconds),
            sealed=False,
            deny_delete=True,
            deny_purge=True,
            allow_rollup_hdrs=False,
            allow_direct=True,
            mirror_direct=False,
            compression=StoreCompression.NONE,
            allow_msg_ttl=False,
            allow_msg_schedules=False,
            allow_atomic=False,
            allow_batched=False,
            metadata={
                "chem_compute_contract": LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
                "chem_compute_profile": profile.profile_id,
                "chem_compute_topic_registry": topic_registry.registry_id,
                "authoritative_state": "false",
            },
        )


def _stream_config_conflicts(
    info: StreamInfo,
    expected: StreamConfig,
) -> list[str]:
    actual = info.config
    fields = {
        field: (
            _normalized_stream_config_value(field, getattr(actual, field)),
            _normalized_stream_config_value(field, getattr(expected, field)),
        )
        for field in _STREAM_CONFIG_COMPARE_FIELDS
    }
    stream_name = expected.name or "unknown"
    conflicts = [
        f"stream_config_mismatch:{stream_name}:{field}"
        for field, (actual_value, expected_value) in fields.items()
        if actual_value != expected_value
    ]
    actual_metadata = actual.metadata or {}
    expected_metadata = expected.metadata or {}
    if any(
        actual_metadata.get(key) != value
        for key, value in expected_metadata.items()
    ) or any(
        key not in expected_metadata and not key.startswith("_nats.")
        for key in actual_metadata
    ):
        conflicts.append(f"stream_config_mismatch:{stream_name}:metadata")
    return conflicts


_STREAM_CONFIG_COMPARE_FIELDS = (
    "name",
    "description",
    "subjects",
    "retention",
    "max_consumers",
    "max_msgs",
    "max_bytes",
    "discard",
    "discard_new_per_subject",
    "max_age",
    "max_msgs_per_subject",
    "max_msg_size",
    "storage",
    "num_replicas",
    "no_ack",
    "duplicate_window",
    "placement",
    "mirror",
    "sources",
    "sealed",
    "deny_delete",
    "deny_purge",
    "allow_rollup_hdrs",
    "first_seq",
    "republish",
    "subject_transform",
    "template_owner",
    "allow_direct",
    "mirror_direct",
    "compression",
    "allow_msg_ttl",
    "allow_msg_schedules",
    "allow_atomic",
    "allow_batched",
    "persist_mode",
    "consumer_limits",
    "subject_delete_marker_ttl",
)

_FALSE_DEFAULT_STREAM_FIELDS = {
    "discard_new_per_subject",
    "no_ack",
    "sealed",
    "deny_delete",
    "deny_purge",
    "allow_rollup_hdrs",
    "allow_direct",
    "mirror_direct",
    "allow_msg_ttl",
    "allow_msg_schedules",
    "allow_atomic",
    "allow_batched",
}


def _normalized_stream_config_value(field: str, value: object) -> object:
    if field in _FALSE_DEFAULT_STREAM_FIELDS:
        return bool(value)
    if field in {"subjects", "sources"}:
        items = cast(Iterable[object], value or ())
        return tuple(_serializable_config_value(item) for item in items)
    if field in {"first_seq", "subject_delete_marker_ttl"} and value in {None, 0}:
        return 0
    if field == "compression" and value is None:
        return StoreCompression.NONE.value
    if field == "consumer_limits" and value is None:
        return {}
    return _serializable_config_value(value)


def _serializable_config_value(value: object) -> object:
    dynamic_value = cast(Any, value)
    if hasattr(dynamic_value, "value"):
        return dynamic_value.value
    if hasattr(dynamic_value, "as_dict"):
        return dynamic_value.as_dict()
    return value


def _stream_config_sha256(config: StreamConfig) -> str:
    payload = json.dumps(
        config.as_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=str,
    ).encode("utf-8")
    return sha256(payload).hexdigest()


def _stream_registration_receipt(
    profile: LifecycleEventBrokerProfile,
    policy: LifecycleEventStreamPolicy,
    info: StreamInfo,
    *,
    created: bool,
) -> LifecycleEventStreamRegistrationReceipt:
    return LifecycleEventStreamRegistrationReceipt(
        stream=policy.stream,
        broker_stream_name=lifecycle_event_broker_stream_name(profile, policy.stream),
        subject_filter=lifecycle_event_subject_filter(profile, policy.stream),
        created=created,
        message_count=info.state.messages,
        storage_bytes=info.state.bytes,
    )


def _connection_options(
    profile: LifecycleEventBrokerProfile,
    role: _ConnectionRole,
) -> dict[str, object]:
    resolved = _resolved_local_role_credentials(profile)
    return {
        "user": resolved[f"{role}_user"],
        "password": resolved[f"{role}_password"],
    }


def _resolved_local_role_credentials(
    profile: LifecycleEventBrokerProfile,
) -> dict[str, str]:
    resolved: dict[str, str] = {}
    for key in (
        "provisioner_user",
        "provisioner_password",
        "publisher_user",
        "publisher_password",
        "replay_reader_user",
        "replay_reader_password",
    ):
        secret_ref = profile.credential_refs[key]
        value = os.environ.get(secret_ref.env_var)
        if not value:
            raise ValueError(f"missing broker credential environment reference: {key}")
        resolved[key] = value
    if len(set(resolved.values())) != len(resolved):
        raise ValueError("broker credential values must be pairwise distinct")
    return resolved


def _snapshot_broker_profile(
    profile: LifecycleEventBrokerProfile,
) -> LifecycleEventBrokerProfile:
    return LifecycleEventBrokerProfile.model_validate_json(profile.model_dump_json())


def _snapshot_topic_registry(
    registry: LifecycleEventTopicRegistry,
) -> LifecycleEventTopicRegistry:
    return LifecycleEventTopicRegistry.model_validate_json(registry.model_dump_json())


def _snapshot_registration_request(
    request: LifecycleEventBusRegistrationRequest,
) -> LifecycleEventBusRegistrationRequest:
    return LifecycleEventBusRegistrationRequest.model_validate_json(
        request.model_dump_json()
    )


def _snapshot_publish_request(
    request: LifecycleEventPublishRequest,
) -> LifecycleEventPublishRequest:
    return LifecycleEventPublishRequest.model_validate_json(request.model_dump_json())


def _publish_headers(
    request: LifecycleEventPublishRequest,
    admission: LifecycleEventPublishAdmission,
    *,
    stream_name: str,
    subject: str,
    expected_last_subject_sequence: int,
) -> dict[str, str]:
    sequence_anchor_ref = admission.authoritative_sequence_ref
    return {
        Header.MSG_ID.value: request.envelope.idempotency_key,
        Header.EXPECTED_STREAM.value: stream_name,
        Header.EXPECTED_LAST_SUBJECT_SEQUENCE.value: str(
            expected_last_subject_sequence
        ),
        "Chem-Compute-Contract": LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
        "Chem-Compute-Topic": request.envelope.topic.value,
        "Chem-Compute-Ordering-Key-SHA256": subject.rsplit(".", 1)[-1],
        "Chem-Compute-Authorization-Receipt": (
            admission.authorization_receipt_ref.ref_id
        ),
        "Chem-Compute-Sequence-Anchor-Ref": (
            f"{sequence_anchor_ref.ref_type}:{sequence_anchor_ref.ref_id}"
            if sequence_anchor_ref is not None
            else "none"
        ),
        "Chem-Compute-Sequence-Anchor-SHA256": (
            admission.sequence_anchor_sha256 or "none"
        ),
        "Chem-Compute-Sequence-History-Rebased": (
            "true" if admission.sequence_history_rebased else "false"
        ),
    }


_IDEMPOTENT_HEADER_KEYS = (
    Header.MSG_ID.value,
    Header.EXPECTED_STREAM.value,
    "Chem-Compute-Contract",
    "Chem-Compute-Topic",
    "Chem-Compute-Ordering-Key-SHA256",
    "Chem-Compute-Authorization-Receipt",
    "Chem-Compute-Sequence-Anchor-Ref",
    "Chem-Compute-Sequence-Anchor-SHA256",
    "Chem-Compute-Sequence-History-Rebased",
)


def _is_immediate_duplicate(
    request: LifecycleEventPublishRequest,
    readback: Any,
) -> bool:
    if readback.data is None:
        return False
    try:
        stored = LifecycleEventEnvelopeModel.model_validate_json(readback.data)
    except ValidationError:
        return False
    return (
        stored.event_id == request.envelope.event_id
        or stored.idempotency_key == request.envelope.idempotency_key
    )


def _has_only_duplicate_sequence_blockers(
    admission: LifecycleEventPublishAdmission,
) -> bool:
    blockers = set(admission.blockers)
    duplicate_blockers = {"duplicate_event_id", "duplicate_idempotency_key"}
    return bool(blockers & duplicate_blockers) and blockers.issubset(
        duplicate_blockers | {"out_of_order_event_sequence"}
    )


def _duplicate_readback_receipt(
    request: LifecycleEventPublishRequest,
    admission: LifecycleEventPublishAdmission,
    readback: Any,
    *,
    payload: bytes,
    stream_name: str,
    subject: str,
    expected_headers: dict[str, str],
    expected_broker_sequence: int | None = None,
    authorization_receipt_journal: AuthorizationReceiptJournal,
) -> LifecycleEventPublishReceipt:
    readback_sequence = readback.seq
    broker_sequence = (
        readback_sequence
        if expected_broker_sequence is None
        else expected_broker_sequence
    )
    stored_authorization_receipt = _trusted_duplicate_authorization_receipt(
        request,
        admission,
        readback,
        authorization_receipt_journal,
    )
    duplicate_headers = dict(expected_headers)
    if stored_authorization_receipt is not None:
        duplicate_headers["Chem-Compute-Authorization-Receipt"] = (
            stored_authorization_receipt.receipt_id
        )
    if (
        broker_sequence is None
        or stored_authorization_receipt is None
        or not _readback_matches(
        readback,
        payload=payload,
        subject=subject,
        broker_sequence=broker_sequence,
        expected_headers=duplicate_headers,
        header_keys=_IDEMPOTENT_HEADER_KEYS,
        )
    ):
        return _failed_publish_receipt(
            request,
            admission,
            stream_name=stream_name,
            subject=subject,
            broker_sequence=broker_sequence,
            status=LifecycleEventBusWriteStatus.CONFLICT,
            blockers=("duplicate_idempotency_key_content_conflict",),
            failure_class="duplicate_message_content_conflict",
        )
    return LifecycleEventPublishReceipt(
        profile_id=request.profile.profile_id,
        event_id=request.envelope.event_id,
        stream=request.envelope.stream,
        topic=request.envelope.topic,
        ordering_key=request.envelope.ordering_key,
        sequence_number=request.envelope.sequence_number,
        idempotency_key=request.envelope.idempotency_key,
        status=LifecycleEventBusWriteStatus.DUPLICATE,
        content_sha256=admission.content_sha256,
        message_bytes=admission.message_bytes,
        broker_stream_name=stream_name,
        broker_subject=subject,
        broker_sequence=broker_sequence,
        authorization_receipt_ref=stored_authorization_receipt.ref(),
        authoritative_sequence_ref=admission.authoritative_sequence_ref,
        sequence_anchor_sha256=admission.sequence_anchor_sha256,
        sequence_history_rebased=admission.sequence_history_rebased,
        readback_verified=True,
        duplicate=True,
        blockers=("duplicate_idempotency_key",),
    )


def _trusted_duplicate_authorization_receipt(
    request: LifecycleEventPublishRequest,
    admission: LifecycleEventPublishAdmission,
    readback: Any,
    journal: AuthorizationReceiptJournal,
) -> AuthorizationEvidenceReceiptModel | None:
    receipt_id = (readback.headers or {}).get(
        "Chem-Compute-Authorization-Receipt"
    )
    if not isinstance(receipt_id, str):
        return None
    if receipt_id == admission.authorization_receipt.receipt_id:
        receipt = admission.authorization_receipt
    else:
        try:
            receipt = journal.get(receipt_id)
        except (KeyError, ValueError):
            return None
    expected_refs = {
        request.profile.authorization_ref,
        request.envelope.event_id,
        f"event_content_sha256:{admission.content_sha256}",
        *request.envelope.authoritative_refs,
    }
    if request.authoritative_sequence_ref is not None:
        expected_refs.add(
            "authoritative_sequence_ref:"
            f"{request.authoritative_sequence_ref.ref_type}:"
            f"{request.authoritative_sequence_ref.ref_id}"
        )
    if admission.sequence_anchor_sha256 is not None:
        expected_refs.add(
            f"sequence_anchor_sha256:{admission.sequence_anchor_sha256}"
        )
    if (
        receipt.authorization_status != "approved"
        or receipt.gate_status.value != "pass"
        or receipt.blockers
        or receipt.action != "event_bus.publish"
        or receipt.target_environment != request.profile.target_environment
        or receipt.runner_profile_ref != request.profile.profile_id
        or receipt.requested_resources.get("message_count") != 1
        or receipt.requested_resources.get("message_bytes")
        != admission.message_bytes
        or not expected_refs.issubset(set(receipt.authoritative_refs))
    ):
        return None
    return receipt


async def _reconcile_publish_acknowledgement_loss(
    jetstream: Any,
    request: LifecycleEventPublishRequest,
    admission: LifecycleEventPublishAdmission,
    *,
    payload: bytes,
    stream_name: str,
    subject: str,
    expected_headers: dict[str, str],
    acknowledgement_error: BaseException,
) -> LifecycleEventPublishReceipt:
    try:
        readback = await jetstream.get_last_msg(stream_name, subject)
    except (APIError, NatsError, OSError, TimeoutError, ValueError):
        return _failed_publish_receipt(
            request,
            admission,
            stream_name=stream_name,
            subject=subject,
            status=LifecycleEventBusWriteStatus.OUTCOME_UNKNOWN,
            blockers=("publish_outcome_unknown",),
            failure_class=_failure_class(acknowledgement_error),
        )

    broker_sequence = readback.seq
    if broker_sequence is not None and _readback_matches(
        readback,
        payload=payload,
        subject=subject,
        broker_sequence=broker_sequence,
        expected_headers=expected_headers,
        header_keys=_IDEMPOTENT_HEADER_KEYS,
    ):
        return LifecycleEventPublishReceipt(
            profile_id=request.profile.profile_id,
            event_id=request.envelope.event_id,
            stream=request.envelope.stream,
            topic=request.envelope.topic,
            ordering_key=request.envelope.ordering_key,
            sequence_number=request.envelope.sequence_number,
            idempotency_key=request.envelope.idempotency_key,
            status=LifecycleEventBusWriteStatus.STORED,
            content_sha256=admission.content_sha256,
            message_bytes=admission.message_bytes,
            broker_stream_name=stream_name,
            broker_subject=subject,
            broker_sequence=broker_sequence,
            authorization_receipt_ref=admission.authorization_receipt_ref,
            authoritative_sequence_ref=admission.authoritative_sequence_ref,
            sequence_anchor_sha256=admission.sequence_anchor_sha256,
            sequence_history_rebased=admission.sequence_history_rebased,
            readback_verified=True,
            publish_acknowledgement_reconciled=True,
        )

    readback_headers = readback.headers or {}
    if readback_headers.get(Header.MSG_ID.value) == request.envelope.idempotency_key:
        return _failed_publish_receipt(
            request,
            admission,
            stream_name=stream_name,
            subject=subject,
            broker_sequence=broker_sequence,
            status=LifecycleEventBusWriteStatus.CONFLICT,
            blockers=("publish_acknowledgement_reconciliation_conflict",),
            failure_class="published_event_readback_mismatch",
        )
    return _failed_publish_receipt(
        request,
        admission,
        stream_name=stream_name,
        subject=subject,
        status=LifecycleEventBusWriteStatus.OUTCOME_UNKNOWN,
        blockers=("publish_outcome_unknown",),
        failure_class=_failure_class(acknowledgement_error),
    )


def _is_ambiguous_write_error(exc: BaseException) -> bool:
    return not isinstance(exc, APIError) and isinstance(
        exc,
        (NatsError, OSError, TimeoutError),
    )


def _denial_status(
    admission: LifecycleEventPublishAdmission,
) -> LifecycleEventBusWriteStatus:
    if "duplicate_event_id" in admission.blockers or (
        "duplicate_idempotency_key" in admission.blockers
    ):
        return LifecycleEventBusWriteStatus.DUPLICATE
    if "out_of_order_event_sequence" in admission.blockers:
        return LifecycleEventBusWriteStatus.OUT_OF_ORDER
    if "authoritative_sequence_ref_required" in admission.blockers:
        return LifecycleEventBusWriteStatus.OUT_OF_ORDER
    return LifecycleEventBusWriteStatus.DENIED


def _readback_matches(
    readback: Any,
    *,
    payload: bytes,
    subject: str,
    broker_sequence: int,
    expected_headers: dict[str, str],
    header_keys: Iterable[str] | None = None,
) -> bool:
    readback_headers = readback.headers or {}
    compared_header_keys = tuple(header_keys or expected_headers)
    return (
        readback.data == payload
        and readback.subject == subject
        and readback.seq == broker_sequence
        and all(
            readback_headers.get(key) == value
            for key, value in expected_headers.items()
            if key in compared_header_keys
        )
    )


def _failed_publish_receipt(
    request: LifecycleEventPublishRequest,
    admission: LifecycleEventPublishAdmission,
    *,
    stream_name: str,
    subject: str,
    failure_class: str,
    broker_sequence: int | None = None,
    status: LifecycleEventBusWriteStatus = LifecycleEventBusWriteStatus.FAILED,
    blockers: tuple[str, ...] = (),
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
        broker_stream_name=stream_name,
        broker_subject=subject,
        broker_sequence=broker_sequence,
        authorization_receipt_ref=admission.authorization_receipt_ref,
        authoritative_sequence_ref=admission.authoritative_sequence_ref,
        sequence_anchor_sha256=admission.sequence_anchor_sha256,
        sequence_history_rebased=admission.sequence_history_rebased,
        blockers=blockers,
        failure_class=failure_class,
    )


def _failure_class(exc: BaseException) -> str:
    if isinstance(exc, APIError):
        code = exc.err_code or exc.code or "unknown"
        return f"nats_api_error:{code}"
    if isinstance(exc, NatsError):
        return f"nats_client_error:{type(exc).__name__}"
    if isinstance(exc, TimeoutError):
        return "broker_timeout"
    if isinstance(exc, OSError):
        return "broker_io_error"
    return "broker_configuration_error"


__all__ = ["NatsJetStreamEventBus"]
