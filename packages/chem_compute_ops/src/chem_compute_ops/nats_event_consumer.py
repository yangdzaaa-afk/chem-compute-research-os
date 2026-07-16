from __future__ import annotations

import json
import os
import re
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from typing import Any, Final, Literal, Protocol, cast

import nats
from chem_compute_core.contracts import SecretRef
from nats.errors import Error as NatsError
from nats.errors import TimeoutError as NatsTimeoutError
from nats.js.api import (
    AckPolicy,
    ConsumerConfig,
    DeliverPolicy,
    ReplayPolicy,
)
from nats.js.errors import APIError, NotFoundError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chem_compute_core import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    DomainRef,
    LifecycleEventBrokerProfile,
    LifecycleEventEnvelopeModel,
    LifecycleEventStream,
    LifecycleEventTopicRegistry,
    SideEffectLevel,
    evaluate_authorization_ticket_for_side_effect,
    lifecycle_event_broker_stream_name,
    lifecycle_event_subject_filter,
)
from chem_compute_ops.nats_event_replay import _validated_durable_message

LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION: Final[
    Literal["chem_compute_ops.lifecycle_event_consumer.v1"]
] = "chem_compute_ops.lifecycle_event_consumer.v1"
_CONSUMER_START_ACTION = "event_bus.consumer.start"
_CONSUMER_ROLLBACK_ACTION = "event_bus.consumer.rollback_delete"
_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_SIDE_EFFECT_LEVEL_ORDER = {
    level: index for index, level in enumerate(SideEffectLevel)
}


class NatsLifecycleConsumerProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ops.lifecycle_event_consumer.v1"] = (
        LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION
    )
    profile_id: str = Field(min_length=1)
    broker_profile_id: str = Field(min_length=1)
    topic_registry_id: str = Field(min_length=1)
    stream: LifecycleEventStream
    durable_name: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    effect_handler_ref: str = Field(min_length=1)
    effect_receipt_store_ref: str = Field(min_length=1)
    consumer_user_ref: SecretRef
    consumer_password_ref: SecretRef
    target_environment: str = Field(min_length=1)
    local_only: bool
    shared_infrastructure_allowed: bool
    requested_side_effect_level: SideEffectLevel
    ack_wait_seconds: float = Field(gt=0, le=3600)
    max_deliver: int = Field(ge=2, le=100)
    max_ack_pending: int = Field(ge=1, le=1024)
    max_messages_per_session: int = Field(ge=1, le=100000)
    fetch_timeout_seconds: float = Field(gt=0, le=120)

    @model_validator(mode="after")
    def validate_profile_boundary(self) -> NatsLifecycleConsumerProfile:
        if not _IDENTIFIER_PATTERN.fullmatch(self.durable_name):
            raise ValueError("consumer durable name contains unsafe characters")
        if not self.local_only or self.target_environment != "local":
            raise ValueError("the current lifecycle consumer accepts local profiles only")
        if self.shared_infrastructure_allowed:
            raise ValueError("local lifecycle consumers cannot use shared infrastructure")
        if self.requested_side_effect_level != SideEffectLevel.P3:
            raise ValueError("local lifecycle consumers require P3 side-effect admission")
        refs = (self.consumer_user_ref, self.consumer_password_ref)
        if len({ref.secret_id for ref in refs}) != 2 or len(
            {ref.env_var for ref in refs}
        ) != 2:
            raise ValueError("consumer credentials require distinct secret references")
        return self


class LifecycleConsumerRunRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(min_length=1)
    broker_profile: LifecycleEventBrokerProfile
    topic_registry: LifecycleEventTopicRegistry
    consumer_profile: NatsLifecycleConsumerProfile
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    max_messages: int = Field(ge=1)


class LifecycleConsumerRollbackRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rollback_id: str = Field(min_length=1)
    broker_profile: LifecycleEventBrokerProfile
    topic_registry: LifecycleEventTopicRegistry
    consumer_profile: NatsLifecycleConsumerProfile
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    confirm_delete_created_consumer: bool = False


class LifecycleConsumerDeliveryContext(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    consumer_profile_id: str = Field(min_length=1)
    consumer_run_id: str = Field(min_length=1)
    broker_stream_name: str = Field(min_length=1)
    broker_sequence: int = Field(ge=1)
    delivery_attempt: int = Field(ge=1)
    event_content_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    publication_authorization_receipt_ref: DomainRef
    consumer_authorization_receipt_ref: DomainRef


class LifecycleConsumerEffectReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ops.lifecycle_event_consumer.v1"] = (
        LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION
    )
    receipt_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    consumer_profile_id: str = Field(min_length=1)
    consumer_run_id: str = Field(min_length=1)
    handler_id: str = Field(min_length=1)
    effect_receipt_store_ref: str = Field(min_length=1)
    event_id: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    event_content_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    broker_stream_name: str = Field(min_length=1)
    broker_sequence: int = Field(ge=1)
    delivery_attempt: int = Field(ge=1)
    publication_authorization_receipt_ref: DomainRef
    consumer_authorization_receipt_ref: DomainRef
    effect_refs: tuple[str, ...] = Field(min_length=1)
    completed_at: datetime
    effect_succeeded: Literal[True] = True
    acknowledgement_is_scientific_success: Literal[False] = False
    authoritative_state_mutated: Literal[False] = False
    claim_release_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_content_address(self) -> LifecycleConsumerEffectReceipt:
        expected = _effect_receipt_content_sha256(self)
        if self.content_sha256 != expected:
            raise ValueError("consumer effect receipt content hash mismatch")
        if self.receipt_id != f"lifecycle.consumer.effect.v1.{expected}":
            raise ValueError("consumer effect receipt ID mismatch")
        if len(self.effect_refs) != len(set(self.effect_refs)):
            raise ValueError("consumer effect refs must be unique")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=self.receipt_id,
            ref_type="lifecycle_consumer_effect_receipt",
        )


class LifecycleConsumerRunReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ops.lifecycle_event_consumer.v1"] = (
        LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION
    )
    run_id: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    broker_profile_id: str = Field(min_length=1)
    topic_registry_id: str = Field(min_length=1)
    stream: LifecycleEventStream
    durable_name: str = Field(min_length=1)
    status: Literal["denied", "conflict", "failed", "completed", "stopped"]
    authorization_receipt_ref: DomainRef
    consumer_config_sha256: str | None = Field(
        default=None,
        pattern="^[0-9a-f]{64}$",
    )
    connected: bool = False
    consumer_created: bool = False
    consumer_started: bool = False
    connection_closed: bool = False
    messages_fetched: int = Field(default=0, ge=0)
    messages_handled: int = Field(default=0, ge=0)
    messages_deduplicated: int = Field(default=0, ge=0)
    messages_acked: int = Field(default=0, ge=0)
    messages_naked: int = Field(default=0, ge=0)
    effect_receipt_refs: tuple[DomainRef, ...] = ()
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    acknowledgement_is_scientific_success: Literal[False] = False
    authoritative_state_mutated: Literal[False] = False
    recovery_dispatched: Literal[False] = False
    claim_release_performed: Literal[False] = False
    shared_infrastructure_touched: Literal[False] = False
    capability_promotion_performed: Literal[False] = False


class LifecycleConsumerRollbackReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ops.lifecycle_event_consumer.v1"] = (
        LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION
    )
    rollback_id: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    durable_name: str = Field(min_length=1)
    status: Literal["denied", "conflict", "failed", "rolled_back"]
    authorization_receipt_ref: DomainRef
    connected: bool = False
    connection_closed: bool = False
    consumer_deleted: bool = False
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    authoritative_state_mutated: Literal[False] = False
    claim_release_performed: Literal[False] = False
    shared_infrastructure_touched: Literal[False] = False
    capability_promotion_performed: Literal[False] = False


class LifecycleConsumerEffectHandler(Protocol):
    handler_id: str

    def handle(
        self,
        envelope: LifecycleEventEnvelopeModel,
        context: LifecycleConsumerDeliveryContext,
    ) -> Awaitable[LifecycleConsumerEffectReceipt]: ...


class LifecycleConsumerEffectReceiptStore(Protocol):
    store_id: str

    def get(
        self,
        idempotency_key: str,
    ) -> Awaitable[LifecycleConsumerEffectReceipt | None]: ...

    def put_if_absent(
        self,
        receipt: LifecycleConsumerEffectReceipt,
    ) -> Awaitable[LifecycleConsumerEffectReceipt]: ...


class _AuthorizationReceiptResolver(Protocol):
    def get(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel: ...


_ConnectFactory = Callable[..., Awaitable[Any]]


@dataclass(frozen=True)
class _ProcessResult:
    handled: int = 0
    deduplicated: int = 0
    acked: int = 0
    naked: int = 0
    effect_receipt_ref: DomainRef | None = None
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None


def build_lifecycle_consumer_effect_receipt(
    envelope: LifecycleEventEnvelopeModel,
    *,
    context: LifecycleConsumerDeliveryContext,
    handler_id: str,
    effect_receipt_store_ref: str,
    effect_refs: list[str] | tuple[str, ...],
    completed_at: datetime | None = None,
) -> LifecycleConsumerEffectReceipt:
    validated_envelope = LifecycleEventEnvelopeModel.model_validate_json(
        envelope.model_dump_json()
    )
    validated_context = LifecycleConsumerDeliveryContext.model_validate_json(
        context.model_dump_json()
    )
    timestamp = completed_at or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    else:
        timestamp = timestamp.astimezone(UTC)
    unaddressed = LifecycleConsumerEffectReceipt.model_construct(
        receipt_id="pending",
        content_sha256="0" * 64,
        consumer_profile_id=validated_context.consumer_profile_id,
        consumer_run_id=validated_context.consumer_run_id,
        handler_id=handler_id,
        effect_receipt_store_ref=effect_receipt_store_ref,
        event_id=validated_envelope.event_id,
        idempotency_key=validated_envelope.idempotency_key,
        event_content_sha256=validated_context.event_content_sha256,
        broker_stream_name=validated_context.broker_stream_name,
        broker_sequence=validated_context.broker_sequence,
        delivery_attempt=validated_context.delivery_attempt,
        publication_authorization_receipt_ref=(
            validated_context.publication_authorization_receipt_ref
        ),
        consumer_authorization_receipt_ref=(
            validated_context.consumer_authorization_receipt_ref
        ),
        effect_refs=tuple(effect_refs),
        completed_at=timestamp,
    )
    digest = _effect_receipt_content_sha256(unaddressed)
    return LifecycleConsumerEffectReceipt(
        receipt_id=f"lifecycle.consumer.effect.v1.{digest}",
        content_sha256=digest,
        consumer_profile_id=validated_context.consumer_profile_id,
        consumer_run_id=validated_context.consumer_run_id,
        handler_id=handler_id,
        effect_receipt_store_ref=effect_receipt_store_ref,
        event_id=validated_envelope.event_id,
        idempotency_key=validated_envelope.idempotency_key,
        event_content_sha256=validated_context.event_content_sha256,
        broker_stream_name=validated_context.broker_stream_name,
        broker_sequence=validated_context.broker_sequence,
        delivery_attempt=validated_context.delivery_attempt,
        publication_authorization_receipt_ref=(
            validated_context.publication_authorization_receipt_ref
        ),
        consumer_authorization_receipt_ref=(
            validated_context.consumer_authorization_receipt_ref
        ),
        effect_refs=tuple(effect_refs),
        completed_at=timestamp,
    )


class NatsLifecycleEventConsumer:
    contract_version = LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION

    def __init__(
        self,
        broker_profile: LifecycleEventBrokerProfile,
        topic_registry: LifecycleEventTopicRegistry,
        consumer_profile: NatsLifecycleConsumerProfile,
        *,
        handler: LifecycleConsumerEffectHandler,
        effect_receipt_store: LifecycleConsumerEffectReceiptStore,
        publication_authorization_receipt_resolver: _AuthorizationReceiptResolver,
        connect_factory: _ConnectFactory | None = None,
    ) -> None:
        validated_broker = _snapshot_broker_profile(broker_profile)
        validated_registry = _snapshot_topic_registry(topic_registry)
        validated_consumer = _snapshot_consumer_profile(consumer_profile)
        _validate_adapter_bindings(
            validated_broker,
            validated_registry,
            validated_consumer,
            handler=handler,
            effect_receipt_store=effect_receipt_store,
        )
        self._broker_profile_json = validated_broker.model_dump_json()
        self._topic_registry_json = validated_registry.model_dump_json()
        self._consumer_profile_json = validated_consumer.model_dump_json()
        self._handler = handler
        self._effect_receipt_store = effect_receipt_store
        self._authorization_receipt_resolver = (
            publication_authorization_receipt_resolver
        )
        self._connect_factory = connect_factory or nats.connect
        self._connection: Any | None = None
        self._jetstream: Any | None = None
        self._subscription: Any | None = None
        self._shutdown_requested = False
        self._created_consumer = False
        self._created_consumer_config_sha256: str | None = None

    async def run(
        self,
        request: LifecycleConsumerRunRequest,
    ) -> LifecycleConsumerRunReceipt:
        broker_profile = _snapshot_broker_profile_from_json(
            self._broker_profile_json
        )
        topic_registry = _snapshot_topic_registry_from_json(
            self._topic_registry_json
        )
        consumer_profile = _snapshot_consumer_profile_from_json(
            self._consumer_profile_json
        )
        request = LifecycleConsumerRunRequest.model_validate_json(
            request.model_dump_json()
        )
        authorization, blockers = _evaluate_run_admission(
            request,
            adapter_broker_profile=broker_profile,
            adapter_topic_registry=topic_registry,
            adapter_consumer_profile=consumer_profile,
        )
        if blockers:
            return _run_receipt(
                request,
                authorization_receipt_ref=authorization.receipt.ref(),
                status="denied",
                blockers=blockers,
            )

        expected_config = _consumer_config(
            broker_profile,
            topic_registry,
            consumer_profile,
        )
        config_sha256 = _consumer_config_sha256(expected_config)
        self._shutdown_requested = False
        connected = False
        created = False
        started = False
        fetched = 0
        handled = 0
        deduplicated = 0
        acked = 0
        naked = 0
        effect_receipt_refs: list[DomainRef] = []
        run_blockers: list[str] = []
        failure_class: str | None = None
        status: Literal["conflict", "failed", "completed", "stopped"] = (
            "completed"
        )
        try:
            jetstream = await self._ensure_runtime(
                broker_profile,
                consumer_profile,
            )
            connected = True
            stream_name = lifecycle_event_broker_stream_name(
                broker_profile,
                consumer_profile.stream,
            )
            try:
                info = await jetstream.consumer_info(
                    stream_name,
                    consumer_profile.durable_name,
                    timeout=broker_profile.operation_timeout_seconds,
                )
            except NotFoundError:
                try:
                    info = await jetstream.add_consumer(
                        stream_name,
                        config=expected_config,
                        timeout=broker_profile.operation_timeout_seconds,
                    )
                    created = True
                    self._created_consumer = True
                    self._created_consumer_config_sha256 = config_sha256
                except (APIError, NatsError, OSError, TimeoutError, ValueError):
                    info = await jetstream.consumer_info(
                        stream_name,
                        consumer_profile.durable_name,
                        timeout=broker_profile.operation_timeout_seconds,
                    )

            config_conflicts = _consumer_config_conflicts(
                info.config,
                expected_config,
            )
            if config_conflicts:
                status = "conflict"
                run_blockers.extend(config_conflicts)
            else:
                self._subscription = await jetstream.pull_subscribe_bind(
                    consumer=consumer_profile.durable_name,
                    stream=stream_name,
                )
                started = True
                policy = next(
                    policy
                    for policy in topic_registry.streams
                    if policy.stream == consumer_profile.stream
                )
                while fetched < request.max_messages and not self._shutdown_requested:
                    try:
                        messages = await self._subscription.fetch(
                            batch=1,
                            timeout=consumer_profile.fetch_timeout_seconds,
                        )
                    except NatsTimeoutError:
                        break
                    if not messages:
                        break
                    message = messages[0]
                    fetched += 1
                    result = await self._process_message(
                        message,
                        request=request,
                        broker_profile=broker_profile,
                        topic_registry=topic_registry,
                        consumer_profile=consumer_profile,
                        stream_name=stream_name,
                        policy=policy,
                        consumer_authorization_receipt_ref=(
                            authorization.receipt.ref()
                        ),
                    )
                    handled += result.handled
                    deduplicated += result.deduplicated
                    acked += result.acked
                    naked += result.naked
                    if result.effect_receipt_ref is not None:
                        effect_receipt_refs.append(result.effect_receipt_ref)
                    if result.failure_class is not None:
                        status = "failed"
                        failure_class = result.failure_class
                        run_blockers.extend(result.blockers)
                        break
                if status == "completed" and self._shutdown_requested:
                    status = "stopped"
        except (APIError, NatsError, OSError, TimeoutError, ValueError) as exc:
            status = "failed"
            failure_class = _failure_class(exc)
            run_blockers.append("consumer_runtime_failed")
        finally:
            connection_closed = await self._close_runtime()

        return _run_receipt(
            request,
            authorization_receipt_ref=authorization.receipt.ref(),
            status=status,
            consumer_config_sha256=config_sha256,
            connected=connected,
            consumer_created=created,
            consumer_started=started,
            connection_closed=connection_closed,
            messages_fetched=fetched,
            messages_handled=handled,
            messages_deduplicated=deduplicated,
            messages_acked=acked,
            messages_naked=naked,
            effect_receipt_refs=tuple(effect_receipt_refs),
            blockers=tuple(dict.fromkeys(run_blockers)),
            failure_class=failure_class,
        )

    async def rollback(
        self,
        request: LifecycleConsumerRollbackRequest,
    ) -> LifecycleConsumerRollbackReceipt:
        broker_profile = _snapshot_broker_profile_from_json(
            self._broker_profile_json
        )
        topic_registry = _snapshot_topic_registry_from_json(
            self._topic_registry_json
        )
        consumer_profile = _snapshot_consumer_profile_from_json(
            self._consumer_profile_json
        )
        request = LifecycleConsumerRollbackRequest.model_validate_json(
            request.model_dump_json()
        )
        authorization, blockers = _evaluate_rollback_admission(
            request,
            adapter_broker_profile=broker_profile,
            adapter_topic_registry=topic_registry,
            adapter_consumer_profile=consumer_profile,
            created_by_adapter=self._created_consumer,
            expected_created_config_sha256=(
                self._created_consumer_config_sha256
            ),
        )
        if blockers:
            return _rollback_receipt(
                request,
                authorization_receipt_ref=authorization.receipt.ref(),
                status="denied",
                blockers=blockers,
            )

        connected = False
        deleted = False
        rollback_blockers: list[str] = []
        failure_class: str | None = None
        status: Literal["conflict", "failed", "rolled_back"] = "rolled_back"
        try:
            jetstream = await self._ensure_runtime(
                broker_profile,
                consumer_profile,
            )
            connected = True
            stream_name = lifecycle_event_broker_stream_name(
                broker_profile,
                consumer_profile.stream,
            )
            info = await jetstream.consumer_info(
                stream_name,
                consumer_profile.durable_name,
                timeout=broker_profile.operation_timeout_seconds,
            )
            expected = _consumer_config(
                broker_profile,
                topic_registry,
                consumer_profile,
            )
            config_conflicts = _consumer_config_conflicts(info.config, expected)
            if config_conflicts or (
                _consumer_config_sha256(expected)
                != self._created_consumer_config_sha256
            ):
                status = "conflict"
                rollback_blockers.extend(
                    config_conflicts or ("created_consumer_config_mismatch",)
                )
            else:
                deleted = bool(
                    await jetstream.delete_consumer(
                        stream_name,
                        consumer_profile.durable_name,
                    )
                )
                if not deleted:
                    status = "failed"
                    rollback_blockers.append("consumer_delete_not_confirmed")
                    failure_class = "consumer_delete_not_confirmed"
                else:
                    self._created_consumer = False
                    self._created_consumer_config_sha256 = None
        except NotFoundError:
            status = "conflict"
            rollback_blockers.append("created_consumer_not_found")
        except (APIError, NatsError, OSError, TimeoutError, ValueError) as exc:
            status = "failed"
            rollback_blockers.append("consumer_rollback_failed")
            failure_class = _failure_class(exc)
        finally:
            connection_closed = await self._close_runtime()

        return _rollback_receipt(
            request,
            authorization_receipt_ref=authorization.receipt.ref(),
            status=status,
            connected=connected,
            connection_closed=connection_closed,
            consumer_deleted=deleted,
            blockers=tuple(dict.fromkeys(rollback_blockers)),
            failure_class=failure_class,
        )

    def request_shutdown(self) -> None:
        self._shutdown_requested = True

    async def close(self) -> None:
        self.request_shutdown()
        await self._close_runtime()

    async def _process_message(
        self,
        message: Any,
        *,
        request: LifecycleConsumerRunRequest,
        broker_profile: LifecycleEventBrokerProfile,
        topic_registry: LifecycleEventTopicRegistry,
        consumer_profile: NatsLifecycleConsumerProfile,
        stream_name: str,
        policy: Any,
        consumer_authorization_receipt_ref: DomainRef,
    ) -> _ProcessResult:
        try:
            broker_sequence = int(message.metadata.sequence.stream)
            delivery_attempt = int(message.metadata.num_delivered)
        except (AttributeError, TypeError, ValueError):
            return await _nak_failure(
                message,
                blocker="invalid_consumer_message_metadata",
                failure_class="invalid_consumer_message_metadata",
            )
        payload = bytes(message.data or b"")
        raw_message = SimpleNamespace(
            seq=broker_sequence,
            stream=stream_name,
            subject=message.subject,
            headers=message.headers,
        )
        envelope, reasons = _validated_durable_message(
            raw_message,
            payload=payload,
            stream=consumer_profile.stream,
            stream_name=stream_name,
            broker_sequence=broker_sequence,
            profile=broker_profile,
            policy=policy,
            topic_registry=topic_registry,
            expected_last_subject_sequence=None,
            subject_history_unknown=True,
            authorization_receipt_resolver=(
                self._authorization_receipt_resolver.get
            ),
        )
        if envelope is None or reasons:
            return await _nak_failure(
                message,
                blocker="invalid_durable_consumer_message",
                failure_class="invalid_durable_consumer_message",
                extra_blockers=reasons,
            )
        authorization_receipt_id = dict(message.headers or {}).get(
            "Chem-Compute-Authorization-Receipt"
        )
        if not authorization_receipt_id:
            return await _nak_failure(
                message,
                blocker="missing_publication_authorization_receipt",
                failure_class="invalid_durable_consumer_message",
            )
        context = LifecycleConsumerDeliveryContext(
            consumer_profile_id=consumer_profile.profile_id,
            consumer_run_id=request.run_id,
            broker_stream_name=stream_name,
            broker_sequence=broker_sequence,
            delivery_attempt=delivery_attempt,
            event_content_sha256=sha256(payload).hexdigest(),
            publication_authorization_receipt_ref=DomainRef(
                ref_id=authorization_receipt_id,
                ref_type="authorization_receipt",
            ),
            consumer_authorization_receipt_ref=(
                consumer_authorization_receipt_ref
            ),
        )
        try:
            existing = await self._effect_receipt_store.get(
                envelope.idempotency_key
            )
        except (KeyError, TypeError, ValidationError, ValueError) as exc:
            return await _nak_failure(
                message,
                blocker="effect_receipt_lookup_failed",
                failure_class=f"effect_receipt_store_error:{type(exc).__name__}",
            )
        if existing is not None:
            validated_existing, receipt_blockers = _validated_effect_receipt(
                existing,
                envelope=envelope,
                context=context,
                handler_id=consumer_profile.effect_handler_ref,
                effect_receipt_store_ref=(
                    consumer_profile.effect_receipt_store_ref
                ),
            )
            if validated_existing is None or receipt_blockers:
                return await _nak_failure(
                    message,
                    blocker="stored_effect_receipt_mismatch",
                    failure_class="stored_effect_receipt_mismatch",
                    extra_blockers=receipt_blockers,
                )
            try:
                await message.ack()
            except (NatsError, OSError, TimeoutError, ValueError) as exc:
                return _ProcessResult(
                    deduplicated=1,
                    effect_receipt_ref=validated_existing.ref(),
                    blockers=("duplicate_ack_failed",),
                    failure_class=_failure_class(exc),
                )
            return _ProcessResult(
                deduplicated=1,
                acked=1,
                effect_receipt_ref=validated_existing.ref(),
            )

        try:
            await message.in_progress()
            candidate = await self._handler.handle(envelope, context)
        except Exception as exc:
            return await _nak_failure(
                message,
                blocker="consumer_handler_failed",
                failure_class=f"consumer_handler_error:{type(exc).__name__}",
            )
        validated_candidate, receipt_blockers = _validated_effect_receipt(
            candidate,
            envelope=envelope,
            context=context,
            handler_id=consumer_profile.effect_handler_ref,
            effect_receipt_store_ref=consumer_profile.effect_receipt_store_ref,
        )
        if validated_candidate is None or receipt_blockers:
            return await _nak_failure(
                message,
                blocker="handler_effect_receipt_mismatch",
                failure_class="handler_effect_receipt_mismatch",
                extra_blockers=receipt_blockers,
            )
        try:
            stored = await self._effect_receipt_store.put_if_absent(
                validated_candidate
            )
            readback = await self._effect_receipt_store.get(
                envelope.idempotency_key
            )
            stored_validated, stored_blockers = _validated_effect_receipt(
                stored,
                envelope=envelope,
                context=context,
                handler_id=consumer_profile.effect_handler_ref,
                effect_receipt_store_ref=(
                    consumer_profile.effect_receipt_store_ref
                ),
            )
            readback_validated, readback_blockers = _validated_effect_receipt(
                readback,
                envelope=envelope,
                context=context,
                handler_id=consumer_profile.effect_handler_ref,
                effect_receipt_store_ref=(
                    consumer_profile.effect_receipt_store_ref
                ),
            )
            if (
                stored_validated is None
                or readback_validated is None
                or stored_blockers
                or readback_blockers
                or stored_validated != validated_candidate
                or readback_validated != validated_candidate
            ):
                raise ValueError("effect receipt store readback mismatch")
        except (KeyError, TypeError, ValidationError, ValueError) as exc:
            return await _nak_failure(
                message,
                blocker="effect_receipt_persistence_failed",
                failure_class=f"effect_receipt_store_error:{type(exc).__name__}",
            )
        try:
            await message.ack()
        except (NatsError, OSError, TimeoutError, ValueError) as exc:
            return _ProcessResult(
                handled=1,
                effect_receipt_ref=validated_candidate.ref(),
                blockers=("ack_failed_after_effect_receipt_persisted",),
                failure_class=_failure_class(exc),
            )
        return _ProcessResult(
            handled=1,
            acked=1,
            effect_receipt_ref=validated_candidate.ref(),
        )

    async def _ensure_runtime(
        self,
        broker_profile: LifecycleEventBrokerProfile,
        consumer_profile: NatsLifecycleConsumerProfile,
    ) -> Any:
        if self._jetstream is not None:
            return self._jetstream
        options = _consumer_connection_options(
            broker_profile,
            consumer_profile,
        )
        self._connection = await self._connect_factory(
            servers=list(broker_profile.servers),
            connect_timeout=broker_profile.connect_timeout_seconds,
            allow_reconnect=False,
            name=f"{consumer_profile.profile_id}:consumer",
            **options,
        )
        self._jetstream = self._connection.jetstream(
            timeout=broker_profile.operation_timeout_seconds
        )
        return self._jetstream

    async def _close_runtime(self) -> bool:
        subscription = self._subscription
        connection = self._connection
        self._subscription = None
        self._jetstream = None
        self._connection = None
        if subscription is not None:
            with suppress(NatsError, OSError, TimeoutError, ValueError):
                await subscription.unsubscribe()
        if connection is not None and not connection.is_closed:
            try:
                await connection.close()
            except (NatsError, OSError, TimeoutError, ValueError):
                return False
        return connection is None or bool(connection.is_closed)


async def _nak_failure(
    message: Any,
    *,
    blocker: str,
    failure_class: str,
    extra_blockers: tuple[str, ...] = (),
) -> _ProcessResult:
    try:
        await message.nak()
    except (NatsError, OSError, TimeoutError, ValueError) as exc:
        return _ProcessResult(
            blockers=tuple(dict.fromkeys((blocker, *extra_blockers, "nak_failed"))),
            failure_class=_failure_class(exc),
        )
    return _ProcessResult(
        naked=1,
        blockers=tuple(dict.fromkeys((blocker, *extra_blockers))),
        failure_class=failure_class,
    )


def _evaluate_run_admission(
    request: LifecycleConsumerRunRequest,
    *,
    adapter_broker_profile: LifecycleEventBrokerProfile,
    adapter_topic_registry: LifecycleEventTopicRegistry,
    adapter_consumer_profile: NatsLifecycleConsumerProfile,
) -> tuple[Any, tuple[str, ...]]:
    blockers = list(
        _binding_blockers(
            request.broker_profile,
            request.topic_registry,
            request.consumer_profile,
            adapter_broker_profile=adapter_broker_profile,
            adapter_topic_registry=adapter_topic_registry,
            adapter_consumer_profile=adapter_consumer_profile,
        )
    )
    if request.max_messages > adapter_consumer_profile.max_messages_per_session:
        blockers.append("consumer_message_budget_exceeded")
    if request.authorization_ticket is not None and (
        _SIDE_EFFECT_LEVEL_ORDER[request.authorization_ticket.side_effect_level]
        < _SIDE_EFFECT_LEVEL_ORDER[
            adapter_consumer_profile.requested_side_effect_level
        ]
    ):
        blockers.append("insufficient_side_effect_level")
    authorization = evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action=_CONSUMER_START_ACTION,
        target_environment=adapter_consumer_profile.target_environment,
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            adapter_consumer_profile.authorization_ref,
            adapter_broker_profile.authorization_ref,
            request.run_id,
            adapter_consumer_profile.profile_id,
            adapter_consumer_profile.effect_handler_ref,
            adapter_consumer_profile.effect_receipt_store_ref,
            f"stream:{adapter_consumer_profile.stream.value}",
        ],
        runner_profile_ref=adapter_consumer_profile.profile_id,
        requested_resources={
            "consumer_create_count": 1,
            "message_fetches": request.max_messages,
            "ack_wait_seconds": adapter_consumer_profile.ack_wait_seconds,
            "max_deliver": adapter_consumer_profile.max_deliver,
            "max_ack_pending": adapter_consumer_profile.max_ack_pending,
        },
    )
    blockers.extend(authorization.gate.blockers)
    return authorization, tuple(dict.fromkeys(blockers))


def _evaluate_rollback_admission(
    request: LifecycleConsumerRollbackRequest,
    *,
    adapter_broker_profile: LifecycleEventBrokerProfile,
    adapter_topic_registry: LifecycleEventTopicRegistry,
    adapter_consumer_profile: NatsLifecycleConsumerProfile,
    created_by_adapter: bool,
    expected_created_config_sha256: str | None,
) -> tuple[Any, tuple[str, ...]]:
    blockers = list(
        _binding_blockers(
            request.broker_profile,
            request.topic_registry,
            request.consumer_profile,
            adapter_broker_profile=adapter_broker_profile,
            adapter_topic_registry=adapter_topic_registry,
            adapter_consumer_profile=adapter_consumer_profile,
        )
    )
    if not request.confirm_delete_created_consumer:
        blockers.append("consumer_delete_confirmation_required")
    if not created_by_adapter or expected_created_config_sha256 is None:
        blockers.append("consumer_not_created_by_current_adapter")
    if request.authorization_ticket is not None and (
        _SIDE_EFFECT_LEVEL_ORDER[request.authorization_ticket.side_effect_level]
        < _SIDE_EFFECT_LEVEL_ORDER[
            adapter_consumer_profile.requested_side_effect_level
        ]
    ):
        blockers.append("insufficient_side_effect_level")
    authorization = evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action=_CONSUMER_ROLLBACK_ACTION,
        target_environment=adapter_consumer_profile.target_environment,
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            adapter_consumer_profile.authorization_ref,
            adapter_broker_profile.authorization_ref,
            request.rollback_id,
            adapter_consumer_profile.profile_id,
            f"consumer_config_sha256:{expected_created_config_sha256 or 'unknown'}",
        ],
        runner_profile_ref=adapter_consumer_profile.profile_id,
        requested_resources={"consumer_delete_count": 1},
    )
    blockers.extend(authorization.gate.blockers)
    return authorization, tuple(dict.fromkeys(blockers))


def _binding_blockers(
    request_broker_profile: LifecycleEventBrokerProfile,
    request_topic_registry: LifecycleEventTopicRegistry,
    request_consumer_profile: NatsLifecycleConsumerProfile,
    *,
    adapter_broker_profile: LifecycleEventBrokerProfile,
    adapter_topic_registry: LifecycleEventTopicRegistry,
    adapter_consumer_profile: NatsLifecycleConsumerProfile,
) -> tuple[str, ...]:
    blockers: list[str] = []
    if request_broker_profile != adapter_broker_profile:
        blockers.append("adapter_broker_profile_mismatch")
    if request_topic_registry != adapter_topic_registry:
        blockers.append("adapter_topic_registry_mismatch")
    if request_consumer_profile != adapter_consumer_profile:
        blockers.append("adapter_consumer_profile_mismatch")
    return tuple(blockers)


def _validate_adapter_bindings(
    broker_profile: LifecycleEventBrokerProfile,
    topic_registry: LifecycleEventTopicRegistry,
    consumer_profile: NatsLifecycleConsumerProfile,
    *,
    handler: LifecycleConsumerEffectHandler,
    effect_receipt_store: LifecycleConsumerEffectReceiptStore,
) -> None:
    if not broker_profile.local_only or broker_profile.shared_infrastructure_allowed:
        raise ValueError("the current lifecycle consumer accepts local brokers only")
    if consumer_profile.broker_profile_id != broker_profile.profile_id:
        raise ValueError("consumer profile broker binding mismatch")
    if consumer_profile.topic_registry_id != topic_registry.registry_id:
        raise ValueError("consumer profile topic-registry binding mismatch")
    if handler.handler_id != consumer_profile.effect_handler_ref:
        raise ValueError("consumer effect handler binding mismatch")
    if effect_receipt_store.store_id != consumer_profile.effect_receipt_store_ref:
        raise ValueError("consumer effect-receipt store binding mismatch")
    broker_refs = tuple(broker_profile.credential_refs.values())
    all_refs = (
        *broker_refs,
        consumer_profile.consumer_user_ref,
        consumer_profile.consumer_password_ref,
    )
    if len({ref.secret_id for ref in all_refs}) != len(all_refs) or len(
        {ref.env_var for ref in all_refs}
    ) != len(all_refs):
        raise ValueError("consumer and broker roles require distinct secret references")


def _consumer_config(
    broker_profile: LifecycleEventBrokerProfile,
    topic_registry: LifecycleEventTopicRegistry,
    consumer_profile: NatsLifecycleConsumerProfile,
) -> ConsumerConfig:
    return ConsumerConfig(
        name=consumer_profile.durable_name,
        durable_name=consumer_profile.durable_name,
        description=(
            "Chem Compute lifecycle consumer; ACK confirms a persisted effect "
            "receipt only, never scientific completion."
        ),
        deliver_policy=DeliverPolicy.ALL,
        ack_policy=AckPolicy.EXPLICIT,
        ack_wait=consumer_profile.ack_wait_seconds,
        max_deliver=consumer_profile.max_deliver,
        filter_subject=lifecycle_event_subject_filter(
            broker_profile,
            consumer_profile.stream,
        ),
        replay_policy=ReplayPolicy.INSTANT,
        max_waiting=1,
        max_ack_pending=consumer_profile.max_ack_pending,
        flow_control=False,
        headers_only=False,
        num_replicas=broker_profile.retention.replicas,
        mem_storage=False,
        metadata={
            "chem_compute_contract": LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION,
            "chem_compute_broker_profile": broker_profile.profile_id,
            "chem_compute_topic_registry": topic_registry.registry_id,
            "chem_compute_consumer_profile": consumer_profile.profile_id,
            "chem_compute_effect_handler": consumer_profile.effect_handler_ref,
            "chem_compute_effect_receipt_store": (
                consumer_profile.effect_receipt_store_ref
            ),
            "authoritative_state": "false",
            "ack_semantics": "persisted_effect_receipt_only",
        },
    )


_CONSUMER_CONFIG_COMPARE_FIELDS = (
    "name",
    "durable_name",
    "description",
    "deliver_policy",
    "opt_start_seq",
    "opt_start_time",
    "ack_policy",
    "ack_wait",
    "max_deliver",
    "backoff",
    "filter_subject",
    "filter_subjects",
    "replay_policy",
    "rate_limit_bps",
    "sample_freq",
    "max_waiting",
    "max_ack_pending",
    "flow_control",
    "idle_heartbeat",
    "headers_only",
    "deliver_subject",
    "deliver_group",
    "inactive_threshold",
    "num_replicas",
    "mem_storage",
    "pause_until",
)


def _consumer_config_conflicts(
    actual: ConsumerConfig,
    expected: ConsumerConfig,
) -> tuple[str, ...]:
    consumer_name = expected.name or "unknown"
    conflicts = [
        f"consumer_config_mismatch:{consumer_name}:{field}"
        for field in _CONSUMER_CONFIG_COMPARE_FIELDS
        if _normalized_consumer_config_value(field, getattr(actual, field))
        != _normalized_consumer_config_value(field, getattr(expected, field))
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
        conflicts.append(f"consumer_config_mismatch:{consumer_name}:metadata")
    return tuple(conflicts)


def _normalized_consumer_config_value(field: str, value: object) -> object:
    if field in {"flow_control", "headers_only", "mem_storage"}:
        return bool(value)
    if field in {"filter_subjects", "backoff"}:
        return tuple(cast(list[object] | tuple[object, ...], value or ()))
    dynamic = cast(Any, value)
    if hasattr(dynamic, "value"):
        return dynamic.value
    return value


def _consumer_config_sha256(config: ConsumerConfig) -> str:
    return sha256(
        json.dumps(
            config.as_dict(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            default=str,
        ).encode("utf-8")
    ).hexdigest()


def _consumer_connection_options(
    broker_profile: LifecycleEventBrokerProfile,
    consumer_profile: NatsLifecycleConsumerProfile,
) -> dict[str, str]:
    refs = {
        **broker_profile.credential_refs,
        "consumer_user": consumer_profile.consumer_user_ref,
        "consumer_password": consumer_profile.consumer_password_ref,
    }
    resolved: dict[str, str] = {}
    for key, ref in refs.items():
        value = os.environ.get(ref.env_var)
        if not value:
            raise ValueError(
                f"missing broker credential environment reference: {key}"
            )
        resolved[key] = value
    if len(set(resolved.values())) != len(resolved):
        raise ValueError("broker and consumer credential values must be pairwise distinct")
    return {
        "user": resolved["consumer_user"],
        "password": resolved["consumer_password"],
    }


def _validated_effect_receipt(
    candidate: object,
    *,
    envelope: LifecycleEventEnvelopeModel,
    context: LifecycleConsumerDeliveryContext,
    handler_id: str,
    effect_receipt_store_ref: str,
) -> tuple[LifecycleConsumerEffectReceipt | None, tuple[str, ...]]:
    try:
        raw = cast(Any, candidate)
        receipt = LifecycleConsumerEffectReceipt.model_validate_json(
            raw.model_dump_json()
        )
    except (AttributeError, TypeError, ValidationError, ValueError):
        return None, ("invalid_effect_receipt",)
    blockers: list[str] = []
    stable_expected = {
        "consumer_profile_id": context.consumer_profile_id,
        "handler_id": handler_id,
        "effect_receipt_store_ref": effect_receipt_store_ref,
        "event_id": envelope.event_id,
        "idempotency_key": envelope.idempotency_key,
        "event_content_sha256": context.event_content_sha256,
        "broker_stream_name": context.broker_stream_name,
        "broker_sequence": context.broker_sequence,
        "publication_authorization_receipt_ref": (
            context.publication_authorization_receipt_ref
        ),
    }
    for field, expected in stable_expected.items():
        if getattr(receipt, field) != expected:
            blockers.append(f"effect_receipt_mismatch:{field}")
    if receipt.consumer_authorization_receipt_ref.ref_type != "authorization_receipt":
        blockers.append("effect_receipt_mismatch:consumer_authorization_receipt_ref")
    return receipt, tuple(blockers)


def _effect_receipt_content_sha256(
    receipt: LifecycleConsumerEffectReceipt,
) -> str:
    payload = receipt.model_dump(
        mode="json",
        exclude={"receipt_id", "content_sha256"},
    )
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _run_receipt(
    request: LifecycleConsumerRunRequest,
    *,
    authorization_receipt_ref: DomainRef,
    status: Literal["denied", "conflict", "failed", "completed", "stopped"],
    consumer_config_sha256: str | None = None,
    connected: bool = False,
    consumer_created: bool = False,
    consumer_started: bool = False,
    connection_closed: bool = False,
    messages_fetched: int = 0,
    messages_handled: int = 0,
    messages_deduplicated: int = 0,
    messages_acked: int = 0,
    messages_naked: int = 0,
    effect_receipt_refs: tuple[DomainRef, ...] = (),
    blockers: tuple[str, ...] = (),
    failure_class: str | None = None,
) -> LifecycleConsumerRunReceipt:
    profile = request.consumer_profile
    return LifecycleConsumerRunReceipt(
        run_id=request.run_id,
        profile_id=profile.profile_id,
        broker_profile_id=request.broker_profile.profile_id,
        topic_registry_id=request.topic_registry.registry_id,
        stream=profile.stream,
        durable_name=profile.durable_name,
        status=status,
        authorization_receipt_ref=authorization_receipt_ref,
        consumer_config_sha256=consumer_config_sha256,
        connected=connected,
        consumer_created=consumer_created,
        consumer_started=consumer_started,
        connection_closed=connection_closed,
        messages_fetched=messages_fetched,
        messages_handled=messages_handled,
        messages_deduplicated=messages_deduplicated,
        messages_acked=messages_acked,
        messages_naked=messages_naked,
        effect_receipt_refs=effect_receipt_refs,
        blockers=blockers,
        failure_class=failure_class,
    )


def _rollback_receipt(
    request: LifecycleConsumerRollbackRequest,
    *,
    authorization_receipt_ref: DomainRef,
    status: Literal["denied", "conflict", "failed", "rolled_back"],
    connected: bool = False,
    connection_closed: bool = False,
    consumer_deleted: bool = False,
    blockers: tuple[str, ...] = (),
    failure_class: str | None = None,
) -> LifecycleConsumerRollbackReceipt:
    return LifecycleConsumerRollbackReceipt(
        rollback_id=request.rollback_id,
        profile_id=request.consumer_profile.profile_id,
        durable_name=request.consumer_profile.durable_name,
        status=status,
        authorization_receipt_ref=authorization_receipt_ref,
        connected=connected,
        connection_closed=connection_closed,
        consumer_deleted=consumer_deleted,
        blockers=blockers,
        failure_class=failure_class,
    )


def _snapshot_broker_profile(
    profile: LifecycleEventBrokerProfile,
) -> LifecycleEventBrokerProfile:
    return LifecycleEventBrokerProfile.model_validate_json(profile.model_dump_json())


def _snapshot_broker_profile_from_json(value: str) -> LifecycleEventBrokerProfile:
    return LifecycleEventBrokerProfile.model_validate_json(value)


def _snapshot_topic_registry(
    registry: LifecycleEventTopicRegistry,
) -> LifecycleEventTopicRegistry:
    return LifecycleEventTopicRegistry.model_validate_json(registry.model_dump_json())


def _snapshot_topic_registry_from_json(value: str) -> LifecycleEventTopicRegistry:
    return LifecycleEventTopicRegistry.model_validate_json(value)


def _snapshot_consumer_profile(
    profile: NatsLifecycleConsumerProfile,
) -> NatsLifecycleConsumerProfile:
    return NatsLifecycleConsumerProfile.model_validate_json(profile.model_dump_json())


def _snapshot_consumer_profile_from_json(
    value: str,
) -> NatsLifecycleConsumerProfile:
    return NatsLifecycleConsumerProfile.model_validate_json(value)


def _failure_class(exc: BaseException) -> str:
    if isinstance(exc, APIError):
        code = exc.err_code or exc.code or "unknown"
        return f"nats_api_error:{code}"
    if isinstance(exc, NatsTimeoutError | TimeoutError):
        return "broker_timeout"
    if isinstance(exc, NatsError):
        return f"nats_client_error:{type(exc).__name__}"
    if isinstance(exc, OSError):
        return "broker_io_error"
    return "broker_configuration_error"


__all__ = [
    "LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION",
    "LifecycleConsumerDeliveryContext",
    "LifecycleConsumerEffectHandler",
    "LifecycleConsumerEffectReceipt",
    "LifecycleConsumerEffectReceiptStore",
    "LifecycleConsumerRollbackReceipt",
    "LifecycleConsumerRollbackRequest",
    "LifecycleConsumerRunReceipt",
    "LifecycleConsumerRunRequest",
    "NatsLifecycleConsumerProfile",
    "NatsLifecycleEventConsumer",
    "build_lifecycle_consumer_effect_receipt",
]
