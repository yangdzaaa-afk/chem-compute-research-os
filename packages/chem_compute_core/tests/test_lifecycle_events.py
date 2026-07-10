from __future__ import annotations

import pytest
from pydantic import ValidationError

from chem_compute_core import (
    LifecycleEventRequest,
    LifecycleEventState,
    LifecycleObjectKind,
    LifecycleStateEventAuditFinding,
    LifecycleStateEventAuditStatus,
    SideEffectLevel,
    StoragePlacementRequest,
    StoragePlane,
    audit_lifecycle_state_event_contracts,
    build_lifecycle_event,
    build_storage_placement_plan,
)

FORBIDDEN_OUTPUT_FIELDS = {
    "accepted_claim",
    "artifact_store_write",
    "capability_promoted",
    "claim_release",
    "database_write",
    "final_success",
    "object_store_write",
    "queue_publish",
    "runner_dispatch",
    "scientific_conclusion",
}


def test_lifecycle_event_preserves_authoritative_refs_without_side_effects() -> None:
    event = build_lifecycle_event(
        LifecycleEventRequest(
            event_id="event.node.submitted.001",
            stream="execution_stream",
            topic="node.submitted",
            object_kind=LifecycleObjectKind.NODE_EXECUTION,
            object_ref="node.task.alpha",
            lifecycle_state=LifecycleEventState.SUBMITTED,
            idempotency_key="node.task.alpha:submit:auth.ticket.alpha",
            authoritative_refs=["task_graph.alpha", "run.alpha"],
            artifact_receipt_refs=["artifact.run.alpha.log"],
            requested_side_effect_level=SideEffectLevel.P0,
            payload_summary={"runner_profile": "local.noop"},
        )
    )

    assert event.stream == "execution_stream"
    assert event.topic == "node.submitted"
    assert event.lifecycle_state == LifecycleEventState.SUBMITTED
    assert event.authoritative_refs == ["task_graph.alpha", "run.alpha"]
    assert event.artifact_receipt_refs == ["artifact.run.alpha.log"]
    assert event.replay_policy == "projection_rebuild_only"
    assert event.side_effects_replayable is False
    assert event.durability_note == (
        "Metadata event only; persist through the future authoritative store before "
        "projection refresh."
    )
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(event.model_dump())


def test_storage_placement_plan_keeps_authority_out_of_projection_and_vector_layers() -> None:
    plan = build_storage_placement_plan(
        StoragePlacementRequest(
            object_kind=LifecycleObjectKind.ARTIFACT,
            object_ref="artifact.run.alpha.log",
            payload_roles=["raw_output", "log"],
            authoritative_refs=["run.alpha", "artifact_receipt.alpha.log"],
        )
    )

    assert plan.metadata_plane == StoragePlane.POSTGRESQL
    assert plan.blob_plane == StoragePlane.S3
    assert plan.vector_plane is None
    assert plan.rebuild_base_refs == ["run.alpha", "artifact_receipt.alpha.log"]
    assert plan.forbidden_authority_planes == [
        StoragePlane.QDRANT,
        StoragePlane.REDIS_CACHE,
        StoragePlane.UI_STORE,
    ]
    assert plan.write_performed is False
    assert plan.next_actions == [
        "Persist metadata before refreshing projections.",
        "Register artifact receipts before binding evidence.",
    ]


def test_lifecycle_event_rejects_missing_refs_and_side_effectful_replay() -> None:
    with pytest.raises(ValidationError):
        LifecycleEventRequest(
            event_id="event.invalid",
            stream="execution_stream",
            topic="node.submitted",
            object_kind=LifecycleObjectKind.NODE_EXECUTION,
            object_ref="node.task.alpha",
            lifecycle_state=LifecycleEventState.SUBMITTED,
            idempotency_key="node.task.alpha:submit",
            authoritative_refs=[],
        )

    with pytest.raises(ValueError, match="P0"):
        build_lifecycle_event(
            LifecycleEventRequest(
                event_id="event.node.submitted.002",
                stream="execution_stream",
                topic="node.submitted",
                object_kind=LifecycleObjectKind.NODE_EXECUTION,
                object_ref="node.task.alpha",
                lifecycle_state=LifecycleEventState.SUBMITTED,
                idempotency_key="node.task.alpha:submit:auth.ticket.alpha",
                authoritative_refs=["task_graph.alpha"],
                requested_side_effect_level=SideEffectLevel.P3,
            )
        )


def test_lifecycle_state_event_audit_identifies_gaps_and_illegal_transitions() -> None:
    findings = audit_lifecycle_state_event_contracts()

    assert all(isinstance(finding, LifecycleStateEventAuditFinding) for finding in findings)
    by_area = {finding.coverage_area: finding for finding in findings}

    topic_policy = by_area["event_topic_policy"]
    assert topic_policy.status == LifecycleStateEventAuditStatus.PARTIAL
    assert "mission.created" in topic_policy.implemented_refs
    assert "consumer_mapping_registry" in topic_policy.missing_refs

    transition_rules = by_area["state_transition_rules"]
    assert transition_rules.status == LifecycleStateEventAuditStatus.PARTIAL
    assert "node_execution:submitted->completed" in transition_rules.forbidden_transitions
    assert "task_graph:validated->closed" in transition_rules.forbidden_transitions
    assert "formal transitions require ProvenanceEvent refs" in transition_rules.notes

    replay_boundary = by_area["replay_authority_boundary"]
    assert replay_boundary.status == LifecycleStateEventAuditStatus.IMPLEMENTED
    assert "LifecycleEventModel.replay_policy" in replay_boundary.implemented_refs
    assert "EventReplayPlanModel.side_effects_replayed" in replay_boundary.implemented_refs
