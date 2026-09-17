from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import get_type_hints

import pytest
from chem_compute_core.contracts import SecretRef, SecretScope
from pydantic import ValidationError

import chem_compute_core as core
from chem_compute_core import (
    LIFECYCLE_EVENT_BUS_CONTRACT_VERSION,
    AuthorizationTicketModel,
    DomainRef,
    LifecycleEventBrokerProfile,
    LifecycleEventBus,
    LifecycleEventBusRegistrationReceipt,
    LifecycleEventBusRegistrationRequest,
    LifecycleEventEnvelopeModel,
    LifecycleEventPublishReceipt,
    LifecycleEventPublishRequest,
    LifecycleEventRetentionPolicy,
    LifecycleEventSequenceAnchor,
    LifecycleEventState,
    LifecycleEventStorage,
    LifecycleEventStream,
    LifecycleEventTopic,
    LifecycleObjectKind,
    SideEffectLevel,
    build_lifecycle_event_topic_registry,
    build_local_lifecycle_event_broker_profile,
    evaluate_lifecycle_event_bus_registration_admission,
    evaluate_lifecycle_event_publish_admission,
    lifecycle_event_stream_for_topic,
    lifecycle_event_wire_subject,
)


def test_event_bus_contract_registers_every_topic_with_bounded_retention() -> None:
    registry = build_lifecycle_event_topic_registry()
    profile = _profile()

    registered_topics = {
        topic for policy in registry.streams for topic in policy.topics
    }
    assert LIFECYCLE_EVENT_BUS_CONTRACT_VERSION == (
        "chem_compute_core.lifecycle_event_bus.v1"
    )
    assert registered_topics == set(LifecycleEventTopic)
    assert len(registered_topics) == sum(
        len(policy.topics) for policy in registry.streams
    )
    assert all(
        lifecycle_event_stream_for_topic(topic) == policy.stream
        for policy in registry.streams
        for topic in policy.topics
    )
    assert profile.retention.storage == LifecycleEventStorage.FILE
    assert profile.retention.max_age_seconds == 3600
    assert profile.retention.max_messages_per_stream == 64
    assert profile.retention.max_bytes_per_stream == 4 * 1024 * 1024
    assert profile.retention.duplicate_window_seconds == 300
    assert profile.retention.max_message_bytes == 128 * 1024
    assert profile.local_only is True
    assert profile.shared_infrastructure_allowed is False
    assert profile.requested_side_effect_level == SideEffectLevel.P3
    assert hasattr(LifecycleEventBus, "register")
    assert hasattr(LifecycleEventBus, "publish")
    assert get_type_hints(LifecycleEventBus.register)["return"] is (
        LifecycleEventBusRegistrationReceipt
    )
    assert get_type_hints(LifecycleEventBus.publish)["return"] is (
        LifecycleEventPublishReceipt
    )


def test_event_bus_admission_rejects_wrong_topic_duplicate_out_of_order_and_unauthorized() -> None:
    registry = build_lifecycle_event_topic_registry()
    profile = _profile()
    ticket = _ticket(profile)
    first = _envelope(sequence_number=1)

    allowed = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, first, ticket=ticket),
        adapter_profile=profile,
        topic_registry=registry,
    )
    assert allowed.allowed is True
    assert allowed.blockers == ()
    assert allowed.authorization_gate.status == "pass"
    assert allowed.authorization_receipt_ref.ref_type == "authorization_receipt"

    wrong_topic = first.model_copy(
        update={
            "event_id": "event.node.wrong-topic",
            "stream": LifecycleEventStream.EVIDENCE,
            "idempotency_key": "node.alpha:wrong-topic:2",
            "sequence_number": 2,
        }
    )
    wrong_topic_admission = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, wrong_topic, ticket=ticket),
        adapter_profile=profile,
        topic_registry=registry,
        prior_envelopes=(first,),
    )
    assert wrong_topic_admission.allowed is False
    assert "topic_stream_mismatch" in wrong_topic_admission.blockers

    duplicate = _envelope(
        event_id=first.event_id,
        topic=LifecycleEventTopic.NODE_RUNNING,
        lifecycle_state=LifecycleEventState.RUNNING,
        sequence_number=2,
        idempotency_key=first.idempotency_key,
    )
    duplicate_admission = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, duplicate, ticket=ticket),
        adapter_profile=profile,
        topic_registry=registry,
        prior_envelopes=(first,),
    )
    assert duplicate_admission.allowed is False
    assert "duplicate_idempotency_key" in duplicate_admission.blockers

    out_of_order = _envelope(
        event_id="event.node.running.out-of-order",
        topic=LifecycleEventTopic.NODE_RUNNING,
        lifecycle_state=LifecycleEventState.RUNNING,
        sequence_number=1,
        idempotency_key="event.node.running.out-of-order",
    )
    out_of_order_admission = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, out_of_order, ticket=ticket),
        adapter_profile=profile,
        topic_registry=registry,
        prior_envelopes=(first,),
    )
    assert out_of_order_admission.allowed is False
    assert "out_of_order_event_sequence" in out_of_order_admission.blockers

    unauthorized = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, first, ticket=None),
        adapter_profile=profile,
        topic_registry=registry,
    )
    assert unauthorized.allowed is False
    assert "missing_authorization_ticket" in unauthorized.blockers

    mismatched_identity = first.model_copy(
        update={"idempotency_key": "different-from-event-id"}
    )
    identity_admission = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, mismatched_identity, ticket=ticket),
        adapter_profile=profile,
        topic_registry=registry,
    )
    assert identity_admission.allowed is False
    assert "event_idempotency_key_mismatch" in identity_admission.blockers


def test_registration_admission_binds_profile_registry_and_storage_budget() -> None:
    registry = build_lifecycle_event_topic_registry()
    profile = _profile()
    request = LifecycleEventBusRegistrationRequest(
        profile=profile,
        topic_registry=registry,
        authorization_ticket=_ticket(profile),
        operator="yangz / Codex",
        purpose="PROM-T0009 local JetStream registration",
    )

    admission = evaluate_lifecycle_event_bus_registration_admission(
        request,
        adapter_profile=profile,
        adapter_topic_registry=registry,
    )
    assert admission.allowed is True
    assert admission.stream_count == len(LifecycleEventStream)
    assert admission.reserved_message_capacity == (
        len(LifecycleEventStream) * profile.retention.max_messages_per_stream
    )
    assert admission.reserved_storage_bytes == (
        len(LifecycleEventStream) * profile.retention.max_bytes_per_stream
    )

    spoofed_profile = profile.model_copy(
        update={"authorization_ref": "auth.spoofed"}
    )
    denied = evaluate_lifecycle_event_bus_registration_admission(
        request.model_copy(update={"profile": spoofed_profile}),
        adapter_profile=profile,
        adapter_topic_registry=registry,
    )
    assert denied.allowed is False
    assert "adapter_profile_mismatch" in denied.blockers

    low_level_ticket = _ticket(profile).model_copy(
        update={"side_effect_level": SideEffectLevel.P0}
    )
    low_level = evaluate_lifecycle_event_bus_registration_admission(
        request.model_copy(update={"authorization_ticket": low_level_ticket}),
        adapter_profile=profile,
        adapter_topic_registry=registry,
    )
    assert low_level.allowed is False
    assert "insufficient_side_effect_level" in low_level.blockers


def test_shared_event_semantic_validator_covers_replay_safe_fields() -> None:
    validator = getattr(core, "lifecycle_event_envelope_semantic_blockers", None)
    assert validator is not None, "shared lifecycle event semantic validator is missing"
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    envelope = _envelope(sequence_number=1).model_copy(
        update={
            "object_kind": LifecycleObjectKind.MISSION,
            "lifecycle_state": LifecycleEventState.COMPLETED,
            "ordering_key": "node.other",
            "idempotency_key": "event.other",
        }
    )

    blockers = validator(envelope, profile=profile, topic_registry=registry)

    assert {
        "topic_object_kind_mismatch",
        "topic_state_mismatch",
        "ordering_key_object_ref_mismatch",
        "event_idempotency_key_mismatch",
    }.issubset(set(blockers))


def test_publish_admission_rejects_semantic_mismatch_and_sequence_gaps() -> None:
    registry = build_lifecycle_event_topic_registry()
    profile = _profile()
    ticket = _ticket(profile)
    first = _envelope(sequence_number=1)

    wrong_object_kind = first.model_copy(
        update={
            "event_id": "event.node.wrong-object-kind",
            "object_kind": LifecycleObjectKind.ARTIFACT,
            "idempotency_key": "wrong-object-kind:2",
            "sequence_number": 2,
        }
    )
    wrong_state = first.model_copy(
        update={
            "event_id": "event.node.wrong-state",
            "lifecycle_state": LifecycleEventState.CLOSED,
            "idempotency_key": "wrong-state:2",
            "sequence_number": 2,
        }
    )
    wrong_ordering_key = first.model_copy(
        update={
            "event_id": "event.node.wrong-ordering-key",
            "ordering_key": "unrelated.key",
            "idempotency_key": "wrong-ordering-key:2",
            "sequence_number": 2,
        }
    )
    sequence_gap = _envelope(
        event_id="event.node.running.gap",
        topic=LifecycleEventTopic.NODE_RUNNING,
        lifecycle_state=LifecycleEventState.RUNNING,
        sequence_number=3,
        idempotency_key="event.node.running.gap",
    )

    expected = [
        (wrong_object_kind, "topic_object_kind_mismatch"),
        (wrong_state, "topic_state_mismatch"),
        (wrong_ordering_key, "ordering_key_object_ref_mismatch"),
        (sequence_gap, "out_of_order_event_sequence"),
    ]
    for envelope, blocker in expected:
        admission = evaluate_lifecycle_event_publish_admission(
            _publish_request(profile, envelope, ticket=ticket),
            adapter_profile=profile,
            topic_registry=registry,
            prior_envelopes=(first,),
        )
        assert admission.allowed is False
        assert blocker in admission.blockers

    low_level = evaluate_lifecycle_event_publish_admission(
        _publish_request(
            profile,
            first,
            ticket=ticket.model_copy(update={"side_effect_level": SideEffectLevel.P0}),
        ),
        adapter_profile=profile,
        topic_registry=registry,
    )
    assert low_level.allowed is False
    assert "insufficient_side_effect_level" in low_level.blockers


def test_local_profile_and_retention_reject_unsafe_or_unbounded_settings() -> None:
    with pytest.raises(ValidationError, match="loopback"):
        build_local_lifecycle_event_broker_profile(
            profile_id="event-bus.local.prom-t0009",
            servers=("nats://10.0.0.4:4222",),
            stream_name_prefix="PROM_T0009",
            subject_prefix="chem_compute.prom_t0009",
            authorization_ref="auth.prom-t0009-local-jetstream-20260715",
            retention=_retention(),
        )

    with pytest.raises(ValidationError, match="embedded credentials"):
        build_local_lifecycle_event_broker_profile(
            profile_id="event-bus.local.prom-t0009",
            servers=("nats://user:password@127.0.0.1:14222",),
            stream_name_prefix="PROM_T0009",
            subject_prefix="chem_compute.prom_t0009",
            authorization_ref="auth.prom-t0009-local-jetstream-20260715",
            retention=_retention(),
        )

    with pytest.raises(ValidationError, match="duplicate window"):
        LifecycleEventRetentionPolicy(
            max_age_seconds=60,
            max_messages_per_stream=64,
            max_bytes_per_stream=1024,
            duplicate_window_seconds=61,
            max_message_bytes=512,
        )


def test_wire_subject_preserves_stream_ordering_without_leaking_ordering_key() -> None:
    profile = _profile()
    submitted = _envelope(sequence_number=1)
    running = _envelope(
        event_id="event.node.running.2",
        topic=LifecycleEventTopic.NODE_RUNNING,
        lifecycle_state=LifecycleEventState.RUNNING,
        sequence_number=2,
        idempotency_key="event.node.running.2",
    )

    submitted_subject = lifecycle_event_wire_subject(profile, submitted)
    running_subject = lifecycle_event_wire_subject(profile, running)

    assert submitted_subject == running_subject
    assert submitted_subject.startswith("chem_compute.prom_t0009.execution_stream.")
    assert "node.alpha" not in submitted_subject


def test_publish_authorization_receipt_binds_exact_same_size_event_content() -> None:
    profile = _profile()
    registry = build_lifecycle_event_topic_registry()
    base = _envelope(sequence_number=1)
    alpha = base.model_copy(update={"payload_summary": {"mode": "alpha"}})
    bravo = base.model_copy(update={"payload_summary": {"mode": "bravo"}})

    alpha_admission = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, alpha, ticket=_ticket(profile)),
        adapter_profile=profile,
        topic_registry=registry,
    )
    bravo_admission = evaluate_lifecycle_event_publish_admission(
        _publish_request(profile, bravo, ticket=_ticket(profile)),
        adapter_profile=profile,
        topic_registry=registry,
    )

    assert alpha_admission.allowed and bravo_admission.allowed
    assert alpha_admission.message_bytes == bravo_admission.message_bytes
    assert alpha_admission.content_sha256 != bravo_admission.content_sha256
    assert (
        alpha_admission.authorization_receipt_ref
        != bravo_admission.authorization_receipt_ref
    )


def test_event_envelope_rejects_replay_side_effect_and_reserved_metadata_spoofing() -> None:
    envelope = _envelope(sequence_number=1)

    with pytest.raises(ValidationError, match="side_effects_replayable"):
        LifecycleEventEnvelopeModel.model_validate(
            envelope.model_dump() | {"side_effects_replayable": True}
        )

    with pytest.raises(ValidationError, match="P0"):
        LifecycleEventEnvelopeModel.model_validate(
            envelope.model_dump()
            | {"requested_side_effect_level": SideEffectLevel.P3}
        )

    with pytest.raises(ValidationError, match="replay metadata"):
        LifecycleEventEnvelopeModel.model_validate(
            envelope.model_dump()
            | {"replay_metadata": {"replay_policy": "replay_side_effects"}}
        )


def test_publish_requires_authoritative_sequence_anchor_after_retention_gap() -> None:
    registry = build_lifecycle_event_topic_registry()
    profile = _profile()
    ticket = _ticket(profile)
    late = _envelope(
        event_id="event.node.collected.4",
        topic=LifecycleEventTopic.NODE_COLLECTED,
        lifecycle_state=LifecycleEventState.COLLECTED,
        sequence_number=4,
        idempotency_key="event.node.collected.4",
    )
    request = _publish_request(profile, late, ticket=ticket)

    denied = evaluate_lifecycle_event_publish_admission(
        request,
        adapter_profile=profile,
        topic_registry=registry,
        sequence_history_complete=False,
        require_authoritative_sequence_anchor=True,
    )
    assert denied.allowed is False
    assert "authoritative_sequence_ref_required" in denied.blockers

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
    allowed = evaluate_lifecycle_event_publish_admission(
        request.model_copy(update={"authoritative_sequence_ref": anchor.ref()}),
        adapter_profile=profile,
        topic_registry=registry,
        sequence_history_complete=False,
        require_authoritative_sequence_anchor=True,
        resolved_sequence_anchor=anchor,
    )
    assert allowed.allowed is True
    assert allowed.sequence_history_rebased is True
    assert allowed.authoritative_sequence_ref == anchor.ref()
    assert allowed.sequence_anchor_sha256 == anchor.content_sha256()

    forged = evaluate_lifecycle_event_publish_admission(
        request.model_copy(
            update={
                "authoritative_sequence_ref": DomainRef(
                    ref_id="made-up",
                    ref_type="garbage",
                )
            }
        ),
        adapter_profile=profile,
        topic_registry=registry,
        sequence_history_complete=False,
        require_authoritative_sequence_anchor=True,
        resolved_sequence_anchor=anchor,
    )
    assert forged.allowed is False
    assert "authoritative_sequence_ref_invalid" in forged.blockers


def test_sequence_anchor_requires_authoritative_state_reference() -> None:
    with pytest.raises(ValidationError, match="authoritative state reference"):
        LifecycleEventSequenceAnchor(
            object_ref="node.alpha",
            ordering_key="node.alpha",
            last_sequence_number=3,
            last_event_id="event.node.running.3",
            authoritative_state_ref=DomainRef(
                ref_id="made-up-state",
                ref_type="garbage",
            ),
            authorization_ref="auth.prom-t0009-local-jetstream-20260715",
        )


def test_local_profile_requires_separate_environment_backed_roles() -> None:
    with pytest.raises(ValidationError, match="local broker profiles require"):
        build_local_lifecycle_event_broker_profile(
            profile_id="event-bus.local.prom-t0009",
            servers=("nats://127.0.0.1:14222",),
            stream_name_prefix="PROM_T0009",
            subject_prefix="chem_compute.prom_t0009",
            authorization_ref="auth.prom-t0009-local-jetstream-20260715",
            retention=_retention(),
            credential_refs={},
        )
    with pytest.raises(ValidationError, match="local broker profiles require"):
        build_local_lifecycle_event_broker_profile(
            profile_id="event-bus.local.prom-t0009",
            servers=("nats://127.0.0.1:14222",),
            stream_name_prefix="PROM_T0009",
            subject_prefix="chem_compute.prom_t0009",
            authorization_ref="auth.prom-t0009-local-jetstream-20260715",
            retention=_retention(),
            credential_refs={
                "user": SecretRef(
                    secret_id="secret.prom-t0009.nats-user",
                    env_var="CHEM_COMPUTE_PROM_T0009_NATS_USER",
                    scope=SecretScope.LOCAL_DEV,
                ),
                "password": SecretRef(
                    secret_id="secret.prom-t0009.nats-password",
                    env_var="CHEM_COMPUTE_PROM_T0009_NATS_PASSWORD",
                    scope=SecretScope.LOCAL_DEV,
                ),
            },
        )
    shared_ref = SecretRef(
        secret_id="secret.prom-t0009.nats-shared",
        env_var="CHEM_COMPUTE_PROM_T0009_NATS_SHARED",
        scope=SecretScope.LOCAL_DEV,
    )
    with pytest.raises(ValidationError, match="distinct secret references"):
        build_local_lifecycle_event_broker_profile(
            profile_id="event-bus.local.prom-t0009",
            servers=("nats://127.0.0.1:14222",),
            stream_name_prefix="PROM_T0009",
            subject_prefix="chem_compute.prom_t0009",
            authorization_ref="auth.prom-t0009-local-jetstream-20260715",
            retention=_retention(),
            credential_refs={
                "provisioner_user": shared_ref,
                "provisioner_password": shared_ref,
                "publisher_user": shared_ref,
                "publisher_password": shared_ref,
                "replay_reader_user": shared_ref,
                "replay_reader_password": shared_ref,
            },
        )


def test_local_profile_requires_dedicated_replay_reader_role() -> None:
    credential_refs = _credential_refs()
    credential_refs.update(
        {
            "replay_reader_user": SecretRef(
                secret_id="secret.prom-t0009.nats-replay-reader-user",
                env_var="CHEM_COMPUTE_PROM_T0009_NATS_REPLAY_READER_USER",
                scope=SecretScope.LOCAL_DEV,
            ),
            "replay_reader_password": SecretRef(
                secret_id="secret.prom-t0009.nats-replay-reader-password",
                env_var="CHEM_COMPUTE_PROM_T0009_NATS_REPLAY_READER_PASSWORD",
                scope=SecretScope.LOCAL_DEV,
            ),
        }
    )

    profile = build_local_lifecycle_event_broker_profile(
        profile_id="event-bus.local.prom-t0009",
        servers=("nats://127.0.0.1:14222",),
        stream_name_prefix="PROM_T0009",
        subject_prefix="chem_compute.prom_t0009",
        authorization_ref="auth.prom-t0009-local-jetstream-20260715",
        retention=_retention(),
        credential_refs=credential_refs,
    )

    assert set(profile.credential_refs) == {
        "provisioner_user",
        "provisioner_password",
        "publisher_user",
        "publisher_password",
        "replay_reader_user",
        "replay_reader_password",
    }


def _profile() -> LifecycleEventBrokerProfile:
    return build_local_lifecycle_event_broker_profile(
        profile_id="event-bus.local.prom-t0009",
        servers=("nats://127.0.0.1:14222",),
        stream_name_prefix="PROM_T0009",
        subject_prefix="chem_compute.prom_t0009",
        authorization_ref="auth.prom-t0009-local-jetstream-20260715",
        retention=_retention(),
        credential_refs=_credential_refs(),
    )


def _retention() -> LifecycleEventRetentionPolicy:
    return LifecycleEventRetentionPolicy(
        max_age_seconds=3600,
        max_messages_per_stream=64,
        max_bytes_per_stream=4 * 1024 * 1024,
        duplicate_window_seconds=300,
        max_message_bytes=128 * 1024,
    )


def _credential_refs() -> dict[str, SecretRef]:
    return {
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
        "replay_reader_user": SecretRef(
            secret_id="secret.prom-t0009.nats-replay-reader-user",
            env_var="CHEM_COMPUTE_PROM_T0009_NATS_REPLAY_READER_USER",
            scope=SecretScope.LOCAL_DEV,
        ),
        "replay_reader_password": SecretRef(
            secret_id="secret.prom-t0009.nats-replay-reader-password",
            env_var="CHEM_COMPUTE_PROM_T0009_NATS_REPLAY_READER_PASSWORD",
            scope=SecretScope.LOCAL_DEV,
        ),
    }


def _ticket(profile: LifecycleEventBrokerProfile) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0009.local-jetstream",
        approval_decision_ref="approval.prom-t0009.local-jetstream",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["event_bus.register", "event_bus.publish"],
        runner_profile_refs=[profile.profile_id],
        resource_limits={
            "stream_count": len(LifecycleEventStream),
            "retained_message_capacity": (
                len(LifecycleEventStream)
                * profile.retention.max_messages_per_stream
            ),
            "storage_bytes": (
                len(LifecycleEventStream) * profile.retention.max_bytes_per_stream
            ),
            "message_count": 200,
            "message_bytes": profile.retention.max_message_bytes,
        },
        target_environment="local",
        stop_conditions=["loopback-only bounded JetStream validation"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _publish_request(
    profile: LifecycleEventBrokerProfile,
    envelope: LifecycleEventEnvelopeModel,
    *,
    ticket: AuthorizationTicketModel | None,
) -> LifecycleEventPublishRequest:
    return LifecycleEventPublishRequest(
        profile=profile,
        envelope=envelope,
        authorization_ticket=ticket,
        operator="yangz / Codex",
        purpose="PROM-T0009 local JetStream publish",
    )


def _envelope(
    *,
    event_id: str = "event.node.submitted.1",
    topic: LifecycleEventTopic = LifecycleEventTopic.NODE_SUBMITTED,
    lifecycle_state: LifecycleEventState = LifecycleEventState.SUBMITTED,
    sequence_number: int,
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
