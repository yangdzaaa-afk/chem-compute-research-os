from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from chem_compute_core.contracts import SecretRef, SecretScope
from nats.js.api import Header, PubAck, RawStreamMsg, StreamConfig, StreamInfo, StreamState
from nats.js.errors import APIError, NotFoundError

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    LifecycleEventBus,
    LifecycleEventBusRegistrationRequest,
    LifecycleEventBusWriteStatus,
    LifecycleEventEnvelopeModel,
    LifecycleEventPublishRequest,
    LifecycleEventRetentionPolicy,
    LifecycleEventSequenceAnchor,
    LifecycleEventState,
    LifecycleEventStream,
    LifecycleEventTopic,
    LifecycleObjectKind,
    SideEffectLevel,
    build_lifecycle_event_topic_registry,
    build_local_lifecycle_event_broker_profile,
)
from chem_compute_ops import NatsJetStreamEventBus

_TICKET_EXPIRES_AT = datetime(2099, 1, 1, tzinfo=UTC)


def test_denied_registration_and_publish_never_connect_to_broker() -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    connect_calls: list[object] = []

    async def forbidden_connect(**kwargs: object) -> object:
        connect_calls.append(kwargs)
        raise AssertionError("denied requests must not connect")

    adapter = NatsJetStreamEventBus(
        profile,
        registry,
        connect_factory=forbidden_connect,
    )
    registration = asyncio.run(
        adapter.register(
            LifecycleEventBusRegistrationRequest(
                profile=profile,
                topic_registry=registry,
                authorization_ticket=None,
                operator="yangz / Codex",
                purpose="PROM-T0009 unauthorized registration test",
            )
        )
    )
    publication = asyncio.run(
        adapter.publish(
            LifecycleEventPublishRequest(
                profile=profile,
                envelope=_envelope(),
                authorization_ticket=None,
                operator="yangz / Codex",
                purpose="PROM-T0009 unauthorized publish test",
            )
        )
    )

    assert isinstance(adapter, LifecycleEventBus)
    assert registration.status == LifecycleEventBusWriteStatus.DENIED
    assert publication.status == LifecycleEventBusWriteStatus.DENIED
    assert "missing_authorization_ticket" in registration.blockers
    assert "missing_authorization_ticket" in publication.blockers
    assert connect_calls == []


def test_spoofed_profile_is_denied_before_broker_connection() -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    connect_calls: list[object] = []

    async def forbidden_connect(**kwargs: object) -> object:
        connect_calls.append(kwargs)
        raise AssertionError("spoofed profile must not connect")

    adapter = NatsJetStreamEventBus(
        profile,
        registry,
        connect_factory=forbidden_connect,
    )
    spoofed = profile.model_copy(update={"authorization_ref": "auth.spoofed"})
    receipt = asyncio.run(
        adapter.publish(
            LifecycleEventPublishRequest(
                profile=spoofed,
                envelope=_envelope(),
                authorization_ticket=_ticket(spoofed),
                operator="yangz / Codex",
                purpose="PROM-T0009 spoofed profile test",
            )
        )
    )

    assert receipt.status == LifecycleEventBusWriteStatus.DENIED
    assert "adapter_profile_mismatch" in receipt.blockers
    assert connect_calls == []


def test_development_nats_profile_is_versioned_bounded_and_loopback_only() -> None:
    root = Path(__file__).resolve().parents[3]
    compose = yaml.safe_load((root / "docker-compose.yml").read_text(encoding="utf-8"))
    service = compose["services"]["nats"]
    config = (root / "deploy" / "nats" / "nats.conf").read_text(
        encoding="utf-8"
    )

    assert service["image"] == "${NATS_IMAGE:-nats:2.14.3-alpine}"
    assert service["ports"] == [
        "127.0.0.1:4222:4222",
        "127.0.0.1:8222:8222",
    ]
    assert service["healthcheck"]["test"][-1] == "http://127.0.0.1:8222/healthz"
    assert service["environment"] == {
        "NATS_PROVISIONER_USER": "${CHEM_COMPUTE_NATS_PROVISIONER_USER:?set CHEM_COMPUTE_NATS_PROVISIONER_USER}",
        "NATS_PROVISIONER_PASSWORD": "${CHEM_COMPUTE_NATS_PROVISIONER_PASSWORD:?set CHEM_COMPUTE_NATS_PROVISIONER_PASSWORD}",
        "NATS_PUBLISHER_USER": "${CHEM_COMPUTE_NATS_PUBLISHER_USER:?set CHEM_COMPUTE_NATS_PUBLISHER_USER}",
        "NATS_PUBLISHER_PASSWORD": "${CHEM_COMPUTE_NATS_PUBLISHER_PASSWORD:?set CHEM_COMPUTE_NATS_PUBLISHER_PASSWORD}",
    }
    assert "Development-only" in config
    assert "max_memory_store: 256MB" in config
    assert "max_file_store: 1GB" in config
    assert "authorization {" in config
    assert "user: $NATS_PROVISIONER_USER" in config
    assert "password: $NATS_PROVISIONER_PASSWORD" in config
    assert "user: $NATS_PUBLISHER_USER" in config
    assert "password: $NATS_PUBLISHER_PASSWORD" in config
    assert '"$JS.API.STREAM.CREATE.PROM_T0009_execution_stream"' in config
    assert '"$JS.API.STREAM.INFO.PROM_T0009_execution_stream"' in config
    assert '"$JS.API.DIRECT.GET.PROM_T0009_execution_stream"' in config
    assert '"$JS.API.STREAM.MSG.GET.PROM_T0009_execution_stream"' in config
    assert '"chem_compute.prom_t0009.>"' in config
    assert '"$JS.API.STREAM.CREATE.*"' not in config
    assert '"$JS.API.STREAM.INFO.*"' not in config
    assert '"chem_compute.>"' not in config
    assert '"$JS.API.CONSUMER.>"' not in config
    assert 'subscribe: ["_INBOX.>"]' in config


def test_adapter_registers_and_publishes_through_authenticated_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)

    registration = asyncio.run(adapter.register(_registration_request(profile)))
    publication = asyncio.run(adapter.publish(_publish_request(profile, _envelope())))

    assert registration.status == LifecycleEventBusWriteStatus.REGISTERED
    assert len(registration.streams) == len(LifecycleEventStream)
    assert all(receipt.created for receipt in registration.streams)
    assert publication.status == LifecycleEventBusWriteStatus.STORED
    assert publication.readback_verified is True
    assert publication.broker_sequence == 1
    assert jetstream.connect_options_by_role["provisioner"]["user"] == (
        "prom-t0009-provisioner"
    )
    assert jetstream.connect_options_by_role["publisher"]["user"] == (
        "prom-t0009-publisher"
    )


def test_registration_rejects_unchecked_security_sensitive_stream_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    first = asyncio.run(adapter.register(_registration_request(profile)))
    assert first.status == LifecycleEventBusWriteStatus.REGISTERED

    stream_name = first.streams[0].broker_stream_name
    for field, value in (
        ("allow_rollup_hdrs", True),
        ("template_owner", "foreign-template"),
    ):
        original = jetstream.configs[stream_name]
        jetstream.configs[stream_name] = replace(original, **{field: value})
        conflict = asyncio.run(adapter.register(_registration_request(profile)))
        assert conflict.status == LifecycleEventBusWriteStatus.CONFLICT
        assert any(field in blocker for blocker in conflict.blockers)
        jetstream.configs[stream_name] = original


def test_registration_failure_reports_streams_created_before_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(fail_add_at=2)
    adapter = _adapter(profile, registry, jetstream, monkeypatch)

    receipt = asyncio.run(adapter.register(_registration_request(profile)))

    assert receipt.status == LifecycleEventBusWriteStatus.FAILED
    assert receipt.failure_class == "nats_api_error:500"
    assert len(receipt.streams) == 1
    assert receipt.streams[0].created is True
    assert "partial_stream_registration" in receipt.blockers


def test_registration_timeout_after_create_reconciles_and_completes_registration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(raise_after_add_at=1)
    adapter = _adapter(profile, registry, jetstream, monkeypatch)

    receipt = asyncio.run(adapter.register(_registration_request(profile)))

    assert receipt.status == LifecycleEventBusWriteStatus.REGISTERED
    assert len(receipt.streams) == len(LifecycleEventStream)
    assert all(stream.created for stream in receipt.streams)
    assert receipt.blockers == ()


def test_registration_timeout_and_failed_reconciliation_reports_unknown_outcome(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(
        raise_after_add_at=1,
        fail_stream_info_after_add=True,
    )
    adapter = _adapter(profile, registry, jetstream, monkeypatch)

    receipt = asyncio.run(adapter.register(_registration_request(profile)))

    assert receipt.status == LifecycleEventBusWriteStatus.OUTCOME_UNKNOWN
    assert receipt.streams == ()
    assert "stream_creation_outcome_unknown" in receipt.blockers
    assert any(
        blocker.startswith("attempted_stream_config_sha256:")
        for blocker in receipt.blockers
    )
    assert len(jetstream.configs) == 1


def test_post_ack_readback_failure_reports_stored_unverified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(fail_readback=True)
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, _envelope())))

    assert receipt.status == LifecycleEventBusWriteStatus.STORED_UNVERIFIED
    assert receipt.broker_sequence == 1
    assert receipt.readback_verified is False
    assert "publish_acknowledged_readback_unverified" in receipt.blockers


def test_duplicate_ack_reads_original_and_rejects_payload_misbinding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )

    first = _envelope()
    second = _envelope(
        event_id="event.node.running.2",
        topic=LifecycleEventTopic.NODE_RUNNING,
        lifecycle_state=LifecycleEventState.RUNNING,
        sequence_number=2,
        idempotency_key="event.node.running.2",
    )
    conflicting = _envelope(
        event_id=first.event_id,
        topic=LifecycleEventTopic.NODE_COLLECTED,
        lifecycle_state=LifecycleEventState.COLLECTED,
        sequence_number=3,
        idempotency_key=first.idempotency_key,
    )
    assert (
        asyncio.run(adapter.publish(_publish_request(profile, first))).status
        == LifecycleEventBusWriteStatus.STORED
    )
    assert (
        asyncio.run(adapter.publish(_publish_request(profile, second))).status
        == LifecycleEventBusWriteStatus.STORED
    )

    receipt = asyncio.run(
        adapter.publish(_publish_request(profile, conflicting))
    )

    assert receipt.status == LifecycleEventBusWriteStatus.CONFLICT
    assert receipt.broker_sequence == 1
    assert receipt.readback_verified is False
    assert "duplicate_idempotency_key_content_conflict" in receipt.blockers


def test_last_message_duplicate_is_read_back_and_conflicting_payload_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )
    first = _envelope()
    assert (
        asyncio.run(adapter.publish(_publish_request(profile, first))).status
        == LifecycleEventBusWriteStatus.STORED
    )
    conflicting = first.model_copy(
        update={"payload_summary": {"mode": "different"}}
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, conflicting)))

    assert receipt.status == LifecycleEventBusWriteStatus.CONFLICT
    assert receipt.broker_sequence == 1
    assert "duplicate_idempotency_key_content_conflict" in receipt.blockers


def test_last_message_identical_duplicate_returns_verified_original(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    event = _envelope()
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )
    assert (
        asyncio.run(adapter.publish(_publish_request(profile, event))).status
        == LifecycleEventBusWriteStatus.STORED
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, event)))

    assert receipt.status == LifecycleEventBusWriteStatus.DUPLICATE
    assert receipt.broker_sequence == 1
    assert receipt.readback_verified is True
    assert receipt.duplicate is True


def test_last_message_duplicate_rejects_format_valid_forged_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    event = _envelope()
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )
    assert (
        asyncio.run(adapter.publish(_publish_request(profile, event))).status
        == LifecycleEventBusWriteStatus.STORED
    )
    stored = next(messages[0] for messages in jetstream.messages.values() if messages)
    assert stored.headers is not None
    stored.headers["Chem-Compute-Authorization-Receipt"] = (
        "authorization.receipt.v1." + "f" * 64
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, event)))

    assert receipt.status == LifecycleEventBusWriteStatus.CONFLICT
    assert "duplicate_idempotency_key_content_conflict" in receipt.blockers


def test_concurrent_identical_duplicate_ack_is_read_back_before_duplicate_receipt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(concurrent_duplicate=True)
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, _envelope())))

    assert receipt.status == LifecycleEventBusWriteStatus.DUPLICATE
    assert receipt.broker_sequence == 1
    assert receipt.readback_verified is True
    assert receipt.duplicate is True


def test_concurrent_sequence_contenders_preserve_wrong_last_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )
    assert (
        asyncio.run(adapter.publish(_publish_request(profile, _envelope()))).status
        == LifecycleEventBusWriteStatus.STORED
    )
    second = _envelope(
        event_id="event.node.running.2",
        topic=LifecycleEventTopic.NODE_RUNNING,
        lifecycle_state=LifecycleEventState.RUNNING,
        sequence_number=2,
    )
    assert (
        asyncio.run(adapter.publish(_publish_request(profile, second))).status
        == LifecycleEventBusWriteStatus.STORED
    )
    contenders = tuple(
        _envelope(
            event_id=f"event.node.running.3.{index}",
            topic=LifecycleEventTopic.NODE_RUNNING,
            lifecycle_state=LifecycleEventState.RUNNING,
            sequence_number=3,
        )
        for index in (1, 2)
    )
    jetstream.synchronize_next_get_last_calls(2)

    async def publish_both() -> tuple[Any, Any]:
        first, second_receipt = await asyncio.gather(
            *(adapter.publish(_publish_request(profile, item)) for item in contenders)
        )
        return first, second_receipt

    receipts = asyncio.run(publish_both())
    statuses = [receipt.status for receipt in receipts]

    assert statuses.count(LifecycleEventBusWriteStatus.STORED) == 1
    assert statuses.count(LifecycleEventBusWriteStatus.OUT_OF_ORDER) == 1
    assert LifecycleEventBusWriteStatus.OUTCOME_UNKNOWN not in statuses


def test_unrelated_expected_api_error_is_not_classified_as_out_of_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(
        publish_api_error=APIError(
            code=400,
            err_code=10060,
            description="expected stream does not match",
        )
    )
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, _envelope())))

    assert receipt.status == LifecycleEventBusWriteStatus.FAILED
    assert receipt.failure_class == "nats_api_error:10060"


def test_duplicate_ack_rejects_authorization_header_misbinding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(
        concurrent_duplicate=True,
        tamper_duplicate_authorization_header=True,
    )
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, _envelope())))

    assert receipt.status == LifecycleEventBusWriteStatus.CONFLICT
    assert "duplicate_idempotency_key_content_conflict" in receipt.blockers


def test_retention_gap_requires_authoritative_anchor_before_sequence_rebase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream()
    anchor = LifecycleEventSequenceAnchor(
        object_ref="node.alpha",
        ordering_key="node.alpha",
        last_sequence_number=3,
        last_event_id="event.node.running.3",
        authoritative_state_ref=DomainRef(
            ref_id="state.node.alpha.sequence.3",
            ref_type="authoritative_state",
        ),
        authorization_ref=profile.authorization_ref,
    )
    adapter = _adapter(
        profile,
        registry,
        jetstream,
        monkeypatch,
        sequence_anchors=(anchor,),
    )
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )
    late = _envelope(
        event_id="event.node.collected.4",
        topic=LifecycleEventTopic.NODE_COLLECTED,
        lifecycle_state=LifecycleEventState.COLLECTED,
        sequence_number=4,
        idempotency_key="event.node.collected.4",
    )

    denied = asyncio.run(adapter.publish(_publish_request(profile, late)))
    assert denied.status == LifecycleEventBusWriteStatus.OUT_OF_ORDER
    assert "authoritative_sequence_ref_required" in denied.blockers

    stored = asyncio.run(
        adapter.publish(
            _publish_request(
                profile,
                late,
                authoritative_sequence_ref=anchor.ref(),
            )
        )
    )
    assert stored.status == LifecycleEventBusWriteStatus.STORED
    assert stored.sequence_history_rebased is True
    assert stored.authoritative_sequence_ref == anchor.ref()
    assert stored.sequence_anchor_sha256 == anchor.content_sha256()
    stored_message = next(
        messages[0]
        for messages in jetstream.messages.values()
        if messages
    )
    assert stored_message.headers is not None
    assert stored_message.headers["Chem-Compute-Sequence-Anchor-Ref"] == (
        f"{anchor.ref().ref_type}:{anchor.ref().ref_id}"
    )
    assert stored_message.headers["Chem-Compute-Sequence-Anchor-SHA256"] == (
        anchor.content_sha256()
    )
    assert stored_message.headers["Chem-Compute-Sequence-History-Rebased"] == "true"


def test_adapter_revalidates_profile_and_request_snapshots_before_side_effect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    with pytest.raises(ValueError, match="local broker profiles require"):
        NatsJetStreamEventBus(
            profile.model_copy(update={"credential_refs": {}}),
            registry,
        )

    jetstream = _FakeJetStream()
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    invalid_envelope = _envelope().model_copy(
        update={
            "requested_side_effect_level": SideEffectLevel.P6,
            "side_effects_replayable": True,
            "replay_metadata": {"replay_policy": "replay_side_effects"},
        }
    )
    invalid_request = _publish_request(profile, _envelope()).model_copy(
        update={"envelope": invalid_envelope}
    )
    with pytest.raises(
        ValueError,
        match=r"side_effects_replayable|P0|replay metadata",
    ):
        asyncio.run(adapter.publish(invalid_request))


def test_runtime_role_principals_must_be_distinct_before_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    connect_calls: list[dict[str, object]] = []

    async def forbidden_connect(**kwargs: object) -> object:
        connect_calls.append(kwargs)
        raise AssertionError("shared runtime principals must fail before connect")

    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_USER",
        "prom-t0009-shared",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_PASSWORD",
        "prom-t0009-provisioner-password",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_USER",
        "prom-t0009-shared",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_PASSWORD",
        "prom-t0009-publisher-password",
    )
    adapter = NatsJetStreamEventBus(
        profile,
        registry,
        connect_factory=forbidden_connect,
    )

    receipt = asyncio.run(adapter.register(_registration_request(profile)))

    assert receipt.status == LifecycleEventBusWriteStatus.FAILED
    assert receipt.failure_class == "broker_configuration_error"
    assert connect_calls == []


def test_runtime_role_credential_values_must_be_pairwise_distinct_before_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    connect_calls: list[dict[str, object]] = []

    async def forbidden_connect(**kwargs: object) -> object:
        connect_calls.append(kwargs)
        raise AssertionError("cross-role credential reuse must fail before connect")

    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_USER",
        "prom-t0009-cross-role-value",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_PASSWORD",
        "prom-t0009-provisioner-password",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_USER",
        "prom-t0009-publisher-user",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_PASSWORD",
        "prom-t0009-cross-role-value",
    )
    adapter = NatsJetStreamEventBus(
        profile,
        registry,
        connect_factory=forbidden_connect,
    )

    receipt = asyncio.run(adapter.register(_registration_request(profile)))

    assert receipt.status == LifecycleEventBusWriteStatus.FAILED
    assert receipt.failure_class == "broker_configuration_error"
    assert connect_calls == []


def test_async_mutation_cannot_diverge_authorized_hash_from_stored_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    event = _envelope().model_copy(
        update={"payload_summary": {"mode": "original"}}
    )

    def mutate_original() -> None:
        event.payload_summary["mode"] = "mutated"

    jetstream = _FakeJetStream(on_get_last=mutate_original)
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )
    receipt = asyncio.run(adapter.publish(_publish_request(profile, event)))
    stored = next(messages[0] for messages in jetstream.messages.values() if messages)

    assert receipt.status == LifecycleEventBusWriteStatus.STORED
    assert hashlib.sha256(stored.data or b"").hexdigest() == receipt.content_sha256
    assert json.loads((stored.data or b"{}").decode())["payload_summary"] == {
        "mode": "original"
    }


def test_publish_timeout_after_store_is_reconciled_by_idempotent_readback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(raise_after_publish=True)
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, _envelope())))

    assert receipt.status == LifecycleEventBusWriteStatus.STORED
    assert receipt.readback_verified is True
    assert receipt.publish_acknowledgement_reconciled is True


def test_publish_timeout_without_readback_reports_unknown_outcome(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    jetstream = _FakeJetStream(
        raise_after_publish=True,
        fail_reconciliation_readback=True,
    )
    adapter = _adapter(profile, registry, jetstream, monkeypatch)
    assert (
        asyncio.run(adapter.register(_registration_request(profile))).status
        == LifecycleEventBusWriteStatus.REGISTERED
    )

    receipt = asyncio.run(adapter.publish(_publish_request(profile, _envelope())))

    assert receipt.status == LifecycleEventBusWriteStatus.OUTCOME_UNKNOWN
    assert receipt.readback_verified is False
    assert receipt.publish_acknowledgement_reconciled is False
    assert "publish_outcome_unknown" in receipt.blockers


def _profile():
    return build_local_lifecycle_event_broker_profile(
        profile_id="event-bus.local.prom-t0009",
        servers=("nats://127.0.0.1:14222",),
        stream_name_prefix="PROM_T0009",
        subject_prefix="chem_compute.prom_t0009",
        authorization_ref="auth.prom-t0009-local-jetstream-20260715",
        retention=LifecycleEventRetentionPolicy(
            max_age_seconds=3600,
            max_messages_per_stream=64,
            max_bytes_per_stream=4 * 1024 * 1024,
            duplicate_window_seconds=300,
            max_message_bytes=128 * 1024,
        ),
        credential_refs={
            "provisioner_user": SecretRef(
                secret_id="secret.prom-t0009.nats-provisioner-user",
                env_var="CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_USER",
                scope=SecretScope.LOCAL_DEV,
            ),
            "provisioner_password": SecretRef(
                secret_id="secret.prom-t0009.nats-provisioner-password",
                env_var="CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_PASSWORD",
                scope=SecretScope.LOCAL_DEV,
            ),
            "publisher_user": SecretRef(
                secret_id="secret.prom-t0009.nats-publisher-user",
                env_var="CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_USER",
                scope=SecretScope.LOCAL_DEV,
            ),
            "publisher_password": SecretRef(
                secret_id="secret.prom-t0009.nats-publisher-password",
                env_var="CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_PASSWORD",
                scope=SecretScope.LOCAL_DEV,
            ),
        },
    )


def _ticket(profile) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0009.local-jetstream",
        approval_decision_ref="approval.prom-t0009.local-jetstream",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["event_bus.register", "event_bus.publish"],
        runner_profile_refs=[profile.profile_id],
        resource_limits={
            "stream_count": len(LifecycleEventStream),
            "retained_message_capacity": len(LifecycleEventStream) * 64,
            "storage_bytes": len(LifecycleEventStream) * 4 * 1024 * 1024,
            "message_count": 200,
            "message_bytes": 128 * 1024,
        },
        target_environment="local",
        stop_conditions=["loopback-only bounded JetStream validation"],
        expires_at=_TICKET_EXPIRES_AT,
    )


def _registration_request(
    profile: Any,
) -> LifecycleEventBusRegistrationRequest:
    return LifecycleEventBusRegistrationRequest(
        profile=profile,
        topic_registry=build_lifecycle_event_topic_registry(),
        authorization_ticket=_ticket(profile),
        operator="yangz / Codex",
        purpose="PROM-T0009 authenticated registration test",
    )


def _publish_request(
    profile: Any,
    envelope: LifecycleEventEnvelopeModel,
    *,
    authoritative_sequence_ref: DomainRef | None = None,
) -> LifecycleEventPublishRequest:
    return LifecycleEventPublishRequest(
        profile=profile,
        envelope=envelope,
        authorization_ticket=_ticket(profile),
        operator="yangz / Codex",
        purpose="PROM-T0009 authenticated publish test",
        authoritative_sequence_ref=authoritative_sequence_ref,
    )


def _envelope(
    *,
    event_id: str = "event.node.submitted.1",
    topic: LifecycleEventTopic = LifecycleEventTopic.NODE_SUBMITTED,
    lifecycle_state: LifecycleEventState = LifecycleEventState.SUBMITTED,
    sequence_number: int = 1,
    idempotency_key: str | None = None,
) -> LifecycleEventEnvelopeModel:
    return LifecycleEventEnvelopeModel(
        event_id=event_id,
        stream=LifecycleEventStream.EXECUTION,
        topic=topic,
        object_kind=LifecycleObjectKind.NODE_EXECUTION,
        object_ref="node.alpha",
        lifecycle_state=lifecycle_state,
        ordering_key="node.alpha",
        sequence_number=sequence_number,
        idempotency_key=idempotency_key or event_id,
        authoritative_refs=["task_graph.alpha", "authorization.ticket.alpha"],
        replay_metadata={"replay_policy": "projection_rebuild_only"},
    )


def _adapter(
    profile: Any,
    registry: Any,
    jetstream: _FakeJetStream,
    monkeypatch: pytest.MonkeyPatch,
    sequence_anchors: tuple[LifecycleEventSequenceAnchor, ...] = (),
) -> NatsJetStreamEventBus:
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_USER",
        "prom-t0009-provisioner",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PROVISIONER_PASSWORD",
        "prom-t0009-provisioner-password",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_USER",
        "prom-t0009-publisher",
    )
    monkeypatch.setenv(
        "CHEM_COMPUTE_PROM_T0009_NATS_PUBLISHER_PASSWORD",
        "prom-t0009-publisher-password",
    )

    async def connect_factory(**kwargs: object) -> _FakeConnection:
        role = str(kwargs["name"]).rsplit(":", 1)[-1]
        jetstream.connect_options_by_role[role] = kwargs
        return _FakeConnection(jetstream)

    return NatsJetStreamEventBus(
        profile,
        registry,
        connect_factory=connect_factory,
        sequence_anchor_resolver=_FakeSequenceAnchorResolver(sequence_anchors),
    )


class _FakeConnection:
    def __init__(self, jetstream: _FakeJetStream) -> None:
        self._jetstream = jetstream
        self.is_closed = False

    def jetstream(self, *, timeout: float) -> _FakeJetStream:
        del timeout
        return self._jetstream

    async def close(self) -> None:
        self.is_closed = True


class _FakeJetStream:
    def __init__(
        self,
        *,
        fail_add_at: int | None = None,
        raise_after_add_at: int | None = None,
        fail_stream_info_after_add: bool = False,
        fail_readback: bool = False,
        concurrent_duplicate: bool = False,
        tamper_duplicate_authorization_header: bool = False,
        raise_after_publish: bool = False,
        fail_reconciliation_readback: bool = False,
        publish_api_error: APIError | None = None,
        on_get_last: Any | None = None,
    ) -> None:
        self.configs: dict[str, StreamConfig] = {}
        self.messages: dict[str, list[RawStreamMsg]] = {}
        self.message_ids: dict[tuple[str, str], int] = {}
        self.fail_add_at = fail_add_at
        self.raise_after_add_at = raise_after_add_at
        self.fail_stream_info_after_add = fail_stream_info_after_add
        self.fail_readback = fail_readback
        self.concurrent_duplicate = concurrent_duplicate
        self.tamper_duplicate_authorization_header = (
            tamper_duplicate_authorization_header
        )
        self.raise_after_publish = raise_after_publish
        self.fail_reconciliation_readback = fail_reconciliation_readback
        self.publish_api_error = publish_api_error
        self.on_get_last = on_get_last
        self.add_calls = 0
        self.connect_options_by_role: dict[str, dict[str, object]] = {}
        self._get_last_barrier_remaining = 0
        self._get_last_barrier: asyncio.Event | None = None

    def synchronize_next_get_last_calls(self, count: int) -> None:
        self._get_last_barrier_remaining = count
        self._get_last_barrier = asyncio.Event()

    async def stream_info(self, stream_name: str) -> StreamInfo:
        if stream_name not in self.configs:
            raise NotFoundError()
        if self.fail_stream_info_after_add and self.add_calls:
            raise TimeoutError("injected reconciliation stream-info timeout")
        messages = self.messages.get(stream_name, [])
        return StreamInfo(
            config=self.configs[stream_name],
            state=StreamState(
                messages=len(messages),
                bytes=sum(len(message.data or b"") for message in messages),
                first_seq=messages[0].seq if messages else 0,
                last_seq=messages[-1].seq if messages else 0,
                consumer_count=0,
            ),
        )

    async def add_stream(self, *, config: StreamConfig) -> StreamInfo:
        self.add_calls += 1
        if self.fail_add_at == self.add_calls:
            raise APIError(code=500, description="injected add failure")
        assert config.name is not None
        self.configs[config.name] = config
        self.messages[config.name] = []
        if self.raise_after_add_at == self.add_calls:
            raise TimeoutError("injected post-create timeout")
        return await self.stream_info(config.name)

    async def get_last_msg(
        self,
        stream_name: str,
        subject: str,
    ) -> RawStreamMsg:
        if self.on_get_last is not None:
            callback = self.on_get_last
            self.on_get_last = None
            callback()
        if self.fail_reconciliation_readback and self.messages.get(stream_name):
            raise TimeoutError("injected reconciliation readback timeout")
        matches = [
            message
            for message in self.messages.get(stream_name, [])
            if message.subject == subject
        ]
        if not matches:
            raise NotFoundError()
        if self._get_last_barrier_remaining:
            self._get_last_barrier_remaining -= 1
            assert self._get_last_barrier is not None
            if self._get_last_barrier_remaining == 0:
                self._get_last_barrier.set()
            await self._get_last_barrier.wait()
        return matches[-1]

    async def publish(
        self,
        subject: str,
        payload: bytes,
        *,
        timeout: float,
        stream: str,
        headers: dict[str, str],
    ) -> PubAck:
        del timeout
        if self.publish_api_error is not None:
            raise self.publish_api_error
        expected = int(headers[Header.EXPECTED_LAST_SUBJECT_SEQUENCE.value])
        matches = [
            message
            for message in self.messages.get(stream, [])
            if message.subject == subject
        ]
        actual = int(matches[-1].seq or 0) if matches else 0
        if actual != expected:
            raise APIError(code=400, description="wrong last sequence")

        message_id = headers[Header.MSG_ID.value]
        existing_sequence = self.message_ids.get((stream, message_id))
        if existing_sequence is not None:
            return PubAck(stream=stream, seq=existing_sequence, duplicate=True)

        sequence = len(self.messages[stream]) + 1
        stored_headers = dict(headers)
        if self.tamper_duplicate_authorization_header:
            stored_headers["Chem-Compute-Authorization-Receipt"] = (
                "authorization.receipt.v1.stale"
            )
        message = RawStreamMsg(
            subject=subject,
            seq=sequence,
            data=payload,
            headers=stored_headers,
            stream=stream,
        )
        self.messages[stream].append(message)
        self.message_ids[(stream, message_id)] = sequence
        if self.raise_after_publish:
            self.raise_after_publish = False
            raise TimeoutError("injected post-store acknowledgement timeout")
        if self.concurrent_duplicate:
            self.concurrent_duplicate = False
            return PubAck(stream=stream, seq=sequence, duplicate=True)
        return PubAck(stream=stream, seq=sequence, duplicate=False)

    async def get_msg(self, stream_name: str, *, seq: int) -> RawStreamMsg:
        if self.fail_readback:
            raise TimeoutError("injected readback timeout")
        for message in self.messages.get(stream_name, []):
            if message.seq == seq:
                return message
        raise NotFoundError()


class _FakeSequenceAnchorResolver:
    def __init__(self, anchors: tuple[LifecycleEventSequenceAnchor, ...]) -> None:
        self._anchors = {
            (anchor.ref().ref_type, anchor.ref().ref_id): anchor
            for anchor in anchors
        }

    def resolve(
        self,
        ref: DomainRef,
    ) -> LifecycleEventSequenceAnchor | None:
        return self._anchors.get((ref.ref_type, ref.ref_id))
