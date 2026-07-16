from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_ops.nats_event_consumer import (
    LifecycleConsumerRollbackRequest,
    LifecycleConsumerRunRequest,
    NatsLifecycleConsumerProfile,
    NatsLifecycleEventConsumer,
    build_lifecycle_consumer_effect_receipt,
)
from nats.js.api import Header
from nats.js.errors import NotFoundError

import chem_compute_ops as ops
from chem_compute_core import (
    AuthorizationTicketModel,
    LifecycleEventEnvelopeModel,
    LifecycleEventPublishRequest,
    LifecycleEventRetentionPolicy,
    LifecycleEventState,
    LifecycleEventStream,
    LifecycleEventTopic,
    LifecycleObjectKind,
    SideEffectLevel,
    build_lifecycle_event_topic_registry,
    build_local_lifecycle_event_broker_profile,
    canonical_lifecycle_event_bytes,
    evaluate_lifecycle_event_publish_admission,
    lifecycle_event_broker_stream_name,
    lifecycle_event_wire_subject,
)

_EXPIRES_AT = datetime(2099, 1, 1, tzinfo=UTC)


def test_consumer_contract_is_exposed_from_ops_package() -> None:
    assert ops.NatsLifecycleEventConsumer is NatsLifecycleEventConsumer
    assert ops.NatsLifecycleConsumerProfile is NatsLifecycleConsumerProfile


def test_unauthorized_consumer_run_is_denied_before_broker_connection(
    monkeypatch,
) -> None:
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    handler = _Handler(consumer_profile)
    store = _EffectReceiptStore(consumer_profile.effect_receipt_store_ref)
    connect_calls: list[dict[str, object]] = []

    async def forbidden_connect(**kwargs: object) -> object:
        connect_calls.append(dict(kwargs))
        raise AssertionError("unauthorized consumer must not connect")

    consumer = NatsLifecycleEventConsumer(
        profile,
        build_lifecycle_event_topic_registry(),
        consumer_profile,
        handler=handler,
        effect_receipt_store=store,
        publication_authorization_receipt_resolver=_ReceiptResolver(),
        connect_factory=forbidden_connect,
    )

    receipt = asyncio.run(consumer.run(_run_request(profile, consumer_profile, None)))

    assert receipt.status == "denied"
    assert receipt.connected is False
    assert receipt.consumer_started is False
    assert "missing_authorization_ticket" in receipt.blockers
    assert connect_calls == []


def test_existing_consumer_configuration_drift_is_rejected(
    monkeypatch,
) -> None:
    profile, consumer_profile, adapter, jetstream, _handler, _store = _adapter(
        monkeypatch
    )
    request = _run_request(profile, consumer_profile, _start_ticket(consumer_profile))

    first = asyncio.run(adapter.run(request))
    assert first.status == "completed"
    assert first.consumer_created is True
    assert jetstream.config is not None
    fetch_calls_before_drift_check = jetstream.subscription.fetch_calls
    jetstream.config.max_deliver = consumer_profile.max_deliver + 1

    second_adapter = _new_adapter(
        profile,
        consumer_profile,
        jetstream,
        _Handler(consumer_profile),
        _EffectReceiptStore(consumer_profile.effect_receipt_store_ref),
        _ReceiptResolver(),
        monkeypatch,
    )
    second = asyncio.run(second_adapter.run(request))

    assert second.status == "conflict"
    assert second.messages_fetched == 0
    assert any("max_deliver" in blocker for blocker in second.blockers)
    assert jetstream.subscription.fetch_calls == fetch_calls_before_drift_check


def test_message_is_acked_only_after_effect_receipt_store_readback(
    monkeypatch,
) -> None:
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    events: list[str] = []
    message, resolver = _message_and_resolver(profile, events=events)
    handler = _Handler(consumer_profile, events=events)
    store = _EffectReceiptStore(
        consumer_profile.effect_receipt_store_ref,
        events=events,
    )
    jetstream = _FakeJetStream(messages=[message])
    adapter = _new_adapter(
        profile,
        consumer_profile,
        jetstream,
        handler,
        store,
        resolver,
        monkeypatch,
    )

    receipt = asyncio.run(
        adapter.run(
            _run_request(
                profile,
                consumer_profile,
                _start_ticket(consumer_profile),
                max_messages=1,
            )
        )
    )

    assert receipt.status == "completed"
    assert receipt.messages_fetched == 1
    assert receipt.messages_handled == 1
    assert receipt.messages_acked == 1
    assert receipt.messages_naked == 0
    assert receipt.effect_receipt_refs
    assert message.acked is True
    assert message.naked is False
    assert events == ["store.get", "handler", "store.put", "store.get", "ack"]
    assert receipt.acknowledgement_is_scientific_success is False
    assert receipt.authoritative_state_mutated is False
    assert receipt.claim_release_performed is False


def test_replayed_message_with_durable_effect_receipt_skips_handler(
    monkeypatch,
) -> None:
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    first_message, resolver = _message_and_resolver(profile)
    store = _EffectReceiptStore(consumer_profile.effect_receipt_store_ref)
    first_handler = _Handler(consumer_profile)
    first_jetstream = _FakeJetStream(messages=[first_message])
    first_adapter = _new_adapter(
        profile,
        consumer_profile,
        first_jetstream,
        first_handler,
        store,
        resolver,
        monkeypatch,
    )
    request = _run_request(
        profile,
        consumer_profile,
        _start_ticket(consumer_profile),
        max_messages=1,
    )
    first = asyncio.run(first_adapter.run(request))
    assert first.status == "completed"
    assert len(first_handler.calls) == 1

    replay_message = _FakeMessage(
        data=first_message.data,
        subject=first_message.subject,
        headers=dict(first_message.headers),
        stream_sequence=first_message.metadata.sequence.stream,
    )
    replay_resolver = resolver
    replay_handler = _Handler(consumer_profile, fail_if_called=True)
    replay_jetstream = _FakeJetStream(
        messages=[replay_message],
        existing_config=first_jetstream.config,
    )
    replay_adapter = _new_adapter(
        profile,
        consumer_profile,
        replay_jetstream,
        replay_handler,
        store,
        replay_resolver,
        monkeypatch,
    )

    replay = asyncio.run(replay_adapter.run(request))

    assert replay.status == "completed", replay.model_dump_json(indent=2)
    assert replay.messages_deduplicated == 1
    assert replay.messages_handled == 0
    assert replay.messages_acked == 1
    assert replay_handler.calls == []
    assert replay_message.acked is True


def test_same_idempotency_key_with_conflicting_content_is_naked(
    monkeypatch,
) -> None:
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    first_message, first_resolver = _message_and_resolver(profile)
    store = _EffectReceiptStore(consumer_profile.effect_receipt_store_ref)
    first_jetstream = _FakeJetStream(messages=[first_message])
    first_adapter = _new_adapter(
        profile,
        consumer_profile,
        first_jetstream,
        _Handler(consumer_profile),
        store,
        first_resolver,
        monkeypatch,
    )
    request = _run_request(
        profile,
        consumer_profile,
        _start_ticket(consumer_profile),
        max_messages=1,
    )
    assert asyncio.run(first_adapter.run(request)).status == "completed"

    conflicting_message, conflicting_resolver = _message_and_resolver(profile)
    conflicting_adapter = _new_adapter(
        profile,
        consumer_profile,
        _FakeJetStream(
            messages=[conflicting_message],
            existing_config=first_jetstream.config,
        ),
        _Handler(consumer_profile, fail_if_called=True),
        store,
        conflicting_resolver,
        monkeypatch,
    )

    receipt = asyncio.run(conflicting_adapter.run(request))

    assert receipt.status == "failed"
    assert receipt.messages_acked == 0
    assert receipt.messages_naked == 1
    assert "stored_effect_receipt_mismatch" in receipt.blockers
    assert conflicting_message.naked is True


def test_handler_failure_naks_message_without_effect_receipt(
    monkeypatch,
) -> None:
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    message, resolver = _message_and_resolver(profile)
    handler = _Handler(consumer_profile, failure=RuntimeError("injected failure"))
    store = _EffectReceiptStore(consumer_profile.effect_receipt_store_ref)
    adapter = _new_adapter(
        profile,
        consumer_profile,
        _FakeJetStream(messages=[message]),
        handler,
        store,
        resolver,
        monkeypatch,
    )

    receipt = asyncio.run(
        adapter.run(
            _run_request(
                profile,
                consumer_profile,
                _start_ticket(consumer_profile),
                max_messages=1,
            )
        )
    )

    assert receipt.status == "failed"
    assert receipt.messages_acked == 0
    assert receipt.messages_naked == 1
    assert receipt.failure_class == "consumer_handler_error:RuntimeError"
    assert message.acked is False
    assert message.naked is True
    assert store.receipts == {}


def test_effect_receipt_readback_mismatch_naks_before_ack(
    monkeypatch,
) -> None:
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    message, resolver = _message_and_resolver(profile)
    store = _CorruptingReadbackStore(consumer_profile.effect_receipt_store_ref)
    adapter = _new_adapter(
        profile,
        consumer_profile,
        _FakeJetStream(messages=[message]),
        _Handler(consumer_profile),
        store,
        resolver,
        monkeypatch,
    )

    receipt = asyncio.run(
        adapter.run(
            _run_request(
                profile,
                consumer_profile,
                _start_ticket(consumer_profile),
                max_messages=1,
            )
        )
    )

    assert receipt.status == "failed"
    assert receipt.messages_acked == 0
    assert receipt.messages_naked == 1
    assert "effect_receipt_persistence_failed" in receipt.blockers
    assert message.acked is False
    assert message.naked is True


def test_shutdown_stops_before_next_fetch_and_closes_connection(
    monkeypatch,
) -> None:
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    first_message, resolver = _message_and_resolver(profile)
    second_message, _ = _message_and_resolver(
        profile,
        event_id="event.node.submitted.2",
        sequence_number=2,
    )
    store = _EffectReceiptStore(consumer_profile.effect_receipt_store_ref)
    jetstream = _FakeJetStream(messages=[first_message, second_message])
    adapter: NatsLifecycleEventConsumer

    def stop_after_first() -> None:
        adapter.request_shutdown()

    handler = _Handler(consumer_profile, on_handle=stop_after_first)
    adapter = _new_adapter(
        profile,
        consumer_profile,
        jetstream,
        handler,
        store,
        resolver,
        monkeypatch,
    )

    receipt = asyncio.run(
        adapter.run(
            _run_request(
                profile,
                consumer_profile,
                _start_ticket(consumer_profile),
                max_messages=2,
            )
        )
    )

    assert receipt.status == "stopped"
    assert receipt.messages_fetched == 1
    assert jetstream.subscription.fetch_calls == 1
    assert jetstream.connection is not None
    assert jetstream.connection.is_closed is True
    assert jetstream.subscription.unsubscribed is True


def test_rollback_deletes_only_consumer_created_by_current_adapter_with_authorization(
    monkeypatch,
) -> None:
    profile, consumer_profile, adapter, jetstream, _handler, _store = _adapter(
        monkeypatch
    )
    run_receipt = asyncio.run(
        adapter.run(
            _run_request(profile, consumer_profile, _start_ticket(consumer_profile))
        )
    )
    assert run_receipt.consumer_created is True

    denied = asyncio.run(
        adapter.rollback(
            _rollback_request(profile, consumer_profile, authorization_ticket=None)
        )
    )
    assert denied.status == "denied"
    assert denied.consumer_deleted is False
    assert jetstream.delete_calls == 0

    rolled_back = asyncio.run(
        adapter.rollback(
            _rollback_request(
                profile,
                consumer_profile,
                authorization_ticket=_rollback_ticket(consumer_profile),
            )
        )
    )

    assert rolled_back.status == "rolled_back"
    assert rolled_back.consumer_deleted is True
    assert jetstream.delete_calls == 1
    assert jetstream.config is None


def test_rollback_refuses_consumer_created_by_another_adapter(
    monkeypatch,
) -> None:
    profile, consumer_profile, creator, jetstream, _handler, _store = _adapter(
        monkeypatch
    )
    request = _run_request(profile, consumer_profile, _start_ticket(consumer_profile))
    created = asyncio.run(creator.run(request))
    assert created.consumer_created is True
    connect_count_before = len(jetstream.connect_options)

    other_adapter = _new_adapter(
        profile,
        consumer_profile,
        jetstream,
        _Handler(consumer_profile),
        _EffectReceiptStore(consumer_profile.effect_receipt_store_ref),
        _ReceiptResolver(),
        monkeypatch,
    )
    refused = asyncio.run(
        other_adapter.rollback(
            _rollback_request(
                profile,
                consumer_profile,
                authorization_ticket=_rollback_ticket(consumer_profile),
            )
        )
    )

    assert refused.status == "denied"
    assert "consumer_not_created_by_current_adapter" in refused.blockers
    assert refused.consumer_deleted is False
    assert jetstream.delete_calls == 0
    assert len(jetstream.connect_options) == connect_count_before


def _adapter(monkeypatch):
    profile = _broker_profile()
    consumer_profile = _consumer_profile(profile)
    handler = _Handler(consumer_profile)
    store = _EffectReceiptStore(consumer_profile.effect_receipt_store_ref)
    jetstream = _FakeJetStream()
    adapter = _new_adapter(
        profile,
        consumer_profile,
        jetstream,
        handler,
        store,
        _ReceiptResolver(),
        monkeypatch,
    )
    return profile, consumer_profile, adapter, jetstream, handler, store


def _new_adapter(
    profile,
    consumer_profile,
    jetstream,
    handler,
    store,
    resolver,
    monkeypatch,
):
    _set_credentials(profile, consumer_profile, monkeypatch)

    async def connect_factory(**kwargs: object) -> _FakeConnection:
        jetstream.connect_options.append(dict(kwargs))
        connection = _FakeConnection(jetstream)
        jetstream.connection = connection
        return connection

    return NatsLifecycleEventConsumer(
        profile,
        build_lifecycle_event_topic_registry(),
        consumer_profile,
        handler=handler,
        effect_receipt_store=store,
        publication_authorization_receipt_resolver=resolver,
        connect_factory=connect_factory,
    )


def _broker_profile():
    refs = {}
    for role in ("provisioner", "publisher", "replay_reader"):
        for kind in ("user", "password"):
            key = f"{role}_{kind}"
            refs[key] = SecretRef(
                secret_id=f"secret.prom-t0012.{key}",
                env_var=f"CHEM_COMPUTE_PROM_T0012_{key.upper()}",
                scope=SecretScope.LOCAL_DEV,
            )
    return build_local_lifecycle_event_broker_profile(
        profile_id="event-bus.local.prom-t0012",
        servers=("nats://127.0.0.1:14512",),
        stream_name_prefix="PROM_T0012",
        subject_prefix="chem_compute.prom_t0012",
        authorization_ref="auth.prom-t0012-local-consumer-v1-20260716",
        retention=LifecycleEventRetentionPolicy(
            max_age_seconds=3600,
            max_messages_per_stream=64,
            max_bytes_per_stream=4 * 1024 * 1024,
            duplicate_window_seconds=300,
            max_message_bytes=128 * 1024,
        ),
        credential_refs=refs,
    )


def _consumer_profile(profile) -> NatsLifecycleConsumerProfile:
    return NatsLifecycleConsumerProfile(
        profile_id="consumer.local.prom-t0012.execution",
        broker_profile_id=profile.profile_id,
        topic_registry_id="chem_compute.lifecycle_topics.v1",
        stream=LifecycleEventStream.EXECUTION,
        durable_name="PROM_T0012_EXECUTION",
        authorization_ref="auth.prom-t0012-local-consumer-v1-20260716",
        effect_handler_ref="handler.prom-t0012.projection-audit.v1",
        effect_receipt_store_ref="store.prom-t0012.external-receipts.v1",
        consumer_user_ref=SecretRef(
            secret_id="secret.prom-t0012.consumer-user",
            env_var="CHEM_COMPUTE_PROM_T0012_CONSUMER_USER",
            scope=SecretScope.LOCAL_DEV,
        ),
        consumer_password_ref=SecretRef(
            secret_id="secret.prom-t0012.consumer-password",
            env_var="CHEM_COMPUTE_PROM_T0012_CONSUMER_PASSWORD",
            scope=SecretScope.LOCAL_DEV,
        ),
        target_environment="local",
        local_only=True,
        shared_infrastructure_allowed=False,
        requested_side_effect_level=SideEffectLevel.P3,
        ack_wait_seconds=30,
        max_deliver=4,
        max_ack_pending=1,
        max_messages_per_session=8,
        fetch_timeout_seconds=1,
    )


def _set_credentials(profile, consumer_profile, monkeypatch) -> None:
    values: list[str] = []
    for index, ref in enumerate(profile.credential_refs.values(), start=1):
        value = f"broker-credential-{index}"
        monkeypatch.setenv(ref.env_var, value)
        values.append(value)
    monkeypatch.setenv(consumer_profile.consumer_user_ref.env_var, "consumer-user")
    monkeypatch.setenv(
        consumer_profile.consumer_password_ref.env_var,
        "consumer-password",
    )


def _start_ticket(consumer_profile) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0012.consumer-start",
        approval_decision_ref="approval.prom-t0012.consumer-start",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["event_bus.consumer.start"],
        runner_profile_refs=[consumer_profile.profile_id],
        resource_limits={
            "consumer_create_count": 1,
            "message_fetches": consumer_profile.max_messages_per_session,
            "ack_wait_seconds": consumer_profile.ack_wait_seconds,
            "max_deliver": consumer_profile.max_deliver,
            "max_ack_pending": consumer_profile.max_ack_pending,
        },
        target_environment="local",
        stop_conditions=["stop on authorization, receipt, or broker drift"],
        expires_at=_EXPIRES_AT,
    )


def _rollback_ticket(consumer_profile) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0012.consumer-rollback",
        approval_decision_ref="approval.prom-t0012.consumer-rollback",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["event_bus.consumer.rollback_delete"],
        runner_profile_refs=[consumer_profile.profile_id],
        resource_limits={"consumer_delete_count": 1},
        target_environment="local",
        stop_conditions=["delete only the exact consumer created by this adapter"],
        expires_at=_EXPIRES_AT,
    )


def _run_request(
    profile,
    consumer_profile,
    authorization_ticket,
    *,
    max_messages: int = 1,
) -> LifecycleConsumerRunRequest:
    return LifecycleConsumerRunRequest(
        run_id="run.prom-t0012.consumer.unit",
        broker_profile=profile,
        topic_registry=build_lifecycle_event_topic_registry(),
        consumer_profile=consumer_profile,
        authorization_ticket=authorization_ticket,
        operator="yangz / Codex",
        purpose="PROM-T0012 authorized consumer unit validation",
        max_messages=max_messages,
    )


def _rollback_request(
    profile,
    consumer_profile,
    *,
    authorization_ticket,
) -> LifecycleConsumerRollbackRequest:
    return LifecycleConsumerRollbackRequest(
        rollback_id="rollback.prom-t0012.consumer.unit",
        broker_profile=profile,
        topic_registry=build_lifecycle_event_topic_registry(),
        consumer_profile=consumer_profile,
        authorization_ticket=authorization_ticket,
        operator="yangz / Codex",
        purpose="PROM-T0012 remove only the unit-created durable consumer",
        confirm_delete_created_consumer=True,
    )


def _message_and_resolver(
    profile,
    *,
    event_id: str = "event.node.submitted.1",
    sequence_number: int = 1,
    events: list[str] | None = None,
):
    registry = build_lifecycle_event_topic_registry()
    envelope = LifecycleEventEnvelopeModel(
        event_id=event_id,
        stream=LifecycleEventStream.EXECUTION,
        topic=LifecycleEventTopic.NODE_SUBMITTED,
        object_kind=LifecycleObjectKind.NODE_EXECUTION,
        object_ref="node.alpha",
        lifecycle_state=LifecycleEventState.SUBMITTED,
        ordering_key="node.alpha",
        sequence_number=sequence_number,
        idempotency_key=event_id,
        authoritative_refs=["task_graph.alpha", "authorization.ticket.alpha"],
        replay_metadata={"replay_policy": "projection_rebuild_only"},
        payload_summary={},
    )
    publish_ticket = AuthorizationTicketModel(
        authorization_ticket_id=f"ticket.publish.{event_id}",
        approval_decision_ref=f"approval.publish.{event_id}",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["event_bus.publish"],
        runner_profile_refs=[profile.profile_id],
        resource_limits={"message_count": 1, "message_bytes": 128 * 1024},
        target_environment="local",
        stop_conditions=["bounded publication fixture"],
        expires_at=_EXPIRES_AT,
    )
    publish_request = LifecycleEventPublishRequest(
        profile=profile,
        envelope=envelope,
        authorization_ticket=publish_ticket,
        operator="yangz / Codex",
        purpose="PROM-T0012 publication fixture",
    )
    admission = evaluate_lifecycle_event_publish_admission(
        publish_request,
        adapter_profile=profile,
        topic_registry=registry,
        sequence_history_complete=sequence_number == 1,
    )
    assert admission.allowed is True
    payload = canonical_lifecycle_event_bytes(envelope)
    stream_name = lifecycle_event_broker_stream_name(profile, envelope.stream)
    subject = lifecycle_event_wire_subject(profile, envelope)
    headers = {
        Header.MSG_ID.value: envelope.idempotency_key,
        Header.EXPECTED_STREAM.value: stream_name,
        Header.EXPECTED_LAST_SUBJECT_SEQUENCE.value: str(sequence_number - 1),
        "Chem-Compute-Contract": "chem_compute_core.lifecycle_event_bus.v1",
        "Chem-Compute-Topic": envelope.topic.value,
        "Chem-Compute-Ordering-Key-SHA256": subject.rsplit(".", 1)[-1],
        "Chem-Compute-Authorization-Receipt": admission.authorization_receipt.ref().ref_id,
        "Chem-Compute-Sequence-Anchor-Ref": "none",
        "Chem-Compute-Sequence-Anchor-SHA256": "none",
        "Chem-Compute-Sequence-History-Rebased": "false",
    }
    return (
        _FakeMessage(
            data=payload,
            subject=subject,
            headers=headers,
            stream_sequence=sequence_number,
            events=events,
        ),
        _ReceiptResolver(admission.authorization_receipt),
    )


class _Handler:
    def __init__(
        self,
        consumer_profile,
        *,
        events: list[str] | None = None,
        failure: BaseException | None = None,
        fail_if_called: bool = False,
        on_handle=None,
    ) -> None:
        self.handler_id = consumer_profile.effect_handler_ref
        self._profile = consumer_profile
        self._events = events
        self._failure = failure
        self._fail_if_called = fail_if_called
        self._on_handle = on_handle
        self.calls: list[str] = []

    async def handle(self, envelope, context):
        if self._fail_if_called:
            raise AssertionError("deduplicated replay must not invoke handler")
        self.calls.append(envelope.event_id)
        if self._events is not None:
            self._events.append("handler")
        if self._failure is not None:
            raise self._failure
        if self._on_handle is not None:
            self._on_handle()
        return build_lifecycle_consumer_effect_receipt(
            envelope,
            context=context,
            handler_id=self.handler_id,
            effect_receipt_store_ref=self._profile.effect_receipt_store_ref,
            effect_refs=[f"projection.audit:{envelope.event_id}"],
        )


class _EffectReceiptStore:
    def __init__(self, store_id: str, *, events: list[str] | None = None) -> None:
        self.store_id = store_id
        self.receipts: dict[str, Any] = {}
        self._events = events

    async def get(self, idempotency_key: str):
        if self._events is not None:
            self._events.append("store.get")
        receipt = self.receipts.get(idempotency_key)
        return receipt.model_copy(deep=True) if receipt is not None else None

    async def put_if_absent(self, receipt):
        if self._events is not None:
            self._events.append("store.put")
        existing = self.receipts.get(receipt.idempotency_key)
        if existing is not None and existing != receipt:
            raise ValueError("conflicting effect receipt")
        self.receipts[receipt.idempotency_key] = receipt.model_copy(deep=True)
        return self.receipts[receipt.idempotency_key].model_copy(deep=True)


class _CorruptingReadbackStore(_EffectReceiptStore):
    async def get(self, idempotency_key: str):
        receipt = await super().get(idempotency_key)
        if receipt is None:
            return None
        return receipt.model_copy(update={"event_content_sha256": "0" * 64})


class _ReceiptResolver:
    def __init__(self, *receipts) -> None:
        self._receipts = {receipt.receipt_id: receipt for receipt in receipts}

    def get(self, receipt_ref):
        receipt_id = getattr(receipt_ref, "ref_id", receipt_ref)
        return self._receipts[receipt_id].model_copy(deep=True)


class _FakeMessage:
    def __init__(
        self,
        *,
        data: bytes,
        subject: str,
        headers: dict[str, str],
        stream_sequence: int,
        events: list[str] | None = None,
    ) -> None:
        self.data = data
        self.subject = subject
        self.headers = headers
        self.metadata = SimpleNamespace(
            sequence=SimpleNamespace(stream=stream_sequence, consumer=stream_sequence),
            num_delivered=1,
        )
        self.acked = False
        self.naked = False
        self._events = events

    async def ack(self) -> None:
        if self._events is not None:
            self._events.append("ack")
        self.acked = True

    async def nak(self) -> None:
        if self._events is not None:
            self._events.append("nak")
        self.naked = True

    async def in_progress(self) -> None:
        return None


class _FakeSubscription:
    def __init__(self, messages: list[_FakeMessage] | None = None) -> None:
        self._messages = list(messages or [])
        self.fetch_calls = 0
        self.unsubscribed = False

    async def fetch(self, batch: int, timeout: float):
        del batch, timeout
        self.fetch_calls += 1
        if not self._messages:
            return []
        return [self._messages.pop(0)]

    async def unsubscribe(self) -> None:
        self.unsubscribed = True


class _FakeJetStream:
    def __init__(self, *, messages=None, existing_config=None) -> None:
        self.config = existing_config
        self.subscription = _FakeSubscription(messages)
        self.connect_options: list[dict[str, object]] = []
        self.connection: _FakeConnection | None = None
        self.delete_calls = 0

    async def consumer_info(self, stream: str, consumer: str, timeout=None):
        del timeout
        if self.config is None:
            raise NotFoundError()
        return SimpleNamespace(
            stream_name=stream,
            name=consumer,
            config=self.config,
            num_ack_pending=0,
            num_pending=len(self.subscription._messages),
        )

    async def add_consumer(self, stream: str, config, timeout=None):
        del timeout
        self.config = config
        return await self.consumer_info(stream, config.name)

    async def pull_subscribe_bind(self, *, consumer: str, stream: str):
        del consumer, stream
        return self.subscription

    async def delete_consumer(self, stream: str, consumer: str) -> bool:
        del stream, consumer
        if self.config is None:
            return False
        self.delete_calls += 1
        self.config = None
        return True


class _FakeConnection:
    def __init__(self, jetstream: _FakeJetStream) -> None:
        self._jetstream = jetstream
        self.is_closed = False

    def jetstream(self, *, timeout: float) -> _FakeJetStream:
        del timeout
        return self._jetstream

    async def close(self) -> None:
        self.is_closed = True
