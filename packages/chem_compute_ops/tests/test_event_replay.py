from __future__ import annotations

import pytest

from chem_compute_core import (
    LifecycleEventRequest,
    LifecycleEventState,
    LifecycleObjectKind,
    SideEffectLevel,
    build_lifecycle_event,
)
from chem_compute_ops import EventReplayRequest, build_event_replay_plan


def _event(event_id: str, idempotency_key: str) -> object:
    return build_lifecycle_event(
        LifecycleEventRequest(
            event_id=event_id,
            stream="execution_stream",
            topic="node.submitted",
            object_kind=LifecycleObjectKind.NODE_EXECUTION,
            object_ref="node.task.alpha",
            lifecycle_state=LifecycleEventState.SUBMITTED,
            idempotency_key=idempotency_key,
            authoritative_refs=["task_graph.alpha", "run.alpha"],
            artifact_receipt_refs=["artifact.run.alpha.log"],
        )
    )


def test_replay_plan_deduplicates_events_and_rebuilds_projection_only() -> None:
    first = _event("event.node.submitted.001", "node.task.alpha:submit:auth.ticket.alpha")
    duplicate = _event("event.node.submitted.002", "node.task.alpha:submit:auth.ticket.alpha")
    collected = _event("event.node.collected.001", "node.task.alpha:collect:artifact.run.alpha")

    plan = build_event_replay_plan(
        EventReplayRequest(
            replay_id="replay.projection.alpha",
            events=[first, duplicate, collected],
            authoritative_state_refs=["mission.alpha", "task_graph.alpha"],
            artifact_receipt_refs=["artifact.run.alpha.log"],
            requested_topics=["node.submitted", "node.collected"],
        )
    )

    assert plan.replay_id == "replay.projection.alpha"
    assert plan.replay_mode == "projection_rebuild_only"
    assert plan.ordered_event_ids == ["event.node.submitted.001", "event.node.collected.001"]
    assert plan.deduplicated_event_ids == ["event.node.submitted.002"]
    assert plan.blocked_event_ids == []
    assert plan.side_effects_replayed is False
    assert plan.consumer_actions == [
        {
            "consumer": "projection_consumer",
            "topic": "projection.refresh_requested",
            "reason": "rebuild projection from authoritative refs",
        }
    ]
    assert plan.authoritative_state_refs == ["mission.alpha", "task_graph.alpha"]
    assert plan.artifact_receipt_refs == ["artifact.run.alpha.log"]
    assert "runner_dispatch" in plan.forbidden_outputs
    assert "queue_publish" in plan.forbidden_outputs


def test_replay_plan_rejects_side_effectful_replay_requests() -> None:
    with pytest.raises(ValueError, match="P0"):
        build_event_replay_plan(
            EventReplayRequest(
                replay_id="replay.side_effect.alpha",
                events=[
                    _event(
                        "event.node.submitted.001",
                        "node.task.alpha:submit:auth.ticket.alpha",
                    )
                ],
                authoritative_state_refs=["mission.alpha"],
                artifact_receipt_refs=["artifact.run.alpha.log"],
                requested_topics=["node.submitted"],
                requested_side_effect_level=SideEffectLevel.P3,
            )
        )
