from __future__ import annotations

import pytest

from chem_compute_core import (
    LifecycleEventEnvelopeCreate,
    LifecycleEventEnvelopeModel,
    LifecycleEventRequest,
    LifecycleEventState,
    LifecycleEventStream,
    LifecycleEventTopic,
    LifecycleObjectKind,
    SideEffectLevel,
    build_lifecycle_event,
    build_lifecycle_event_envelope,
)
from chem_compute_ops import (
    EventReplayRequest,
    LifecycleReplayReductionRequest,
    build_event_replay_plan,
    reduce_lifecycle_event_stream,
)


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


def _envelope(
    prior: list[LifecycleEventEnvelopeModel],
    *,
    event_id: str,
    object_ref: str,
    lifecycle_state: LifecycleEventState,
    sequence_number: int,
    topic: LifecycleEventTopic = LifecycleEventTopic.NODE_RUNNING,
    stream: LifecycleEventStream = LifecycleEventStream.EXECUTION,
    object_kind: LifecycleObjectKind = LifecycleObjectKind.NODE_EXECUTION,
) -> LifecycleEventEnvelopeModel:
    envelope = build_lifecycle_event_envelope(
        LifecycleEventEnvelopeCreate(
            event_id=event_id,
            stream=stream,
            topic=topic,
            object_kind=object_kind,
            object_ref=object_ref,
            lifecycle_state=lifecycle_state,
            ordering_key=object_ref,
            sequence_number=sequence_number,
            idempotency_key=f"{object_ref}:{event_id}",
            authoritative_refs=["mission.alpha", "task_graph.alpha"],
            artifact_receipt_refs=["artifact.run.alpha.log"],
        ),
        prior_envelopes=prior,
    )
    prior.append(envelope)
    return envelope


def test_lifecycle_replay_reducer_reconstructs_success_failure_retry_cancel_reentry_and_divergence() -> None:
    prior: list[LifecycleEventEnvelopeModel] = []
    events = [
        _envelope(
            prior,
            event_id="event.mission.created",
            object_ref="mission.alpha",
            lifecycle_state=LifecycleEventState.CREATED,
            sequence_number=1,
            topic=LifecycleEventTopic.MISSION_CREATED,
            stream=LifecycleEventStream.MISSION,
            object_kind=LifecycleObjectKind.MISSION,
        ),
        _envelope(
            prior,
            event_id="event.task_graph.validated",
            object_ref="task_graph.alpha",
            lifecycle_state=LifecycleEventState.PREPARED,
            sequence_number=1,
            topic=LifecycleEventTopic.TASK_GRAPH_VALIDATED,
            stream=LifecycleEventStream.PLANNING,
            object_kind=LifecycleObjectKind.TASK_GRAPH,
        ),
        _envelope(
            prior,
            event_id="event.node.success.submitted",
            object_ref="node.success",
            lifecycle_state=LifecycleEventState.SUBMITTED,
            sequence_number=1,
            topic=LifecycleEventTopic.NODE_SUBMITTED,
        ),
        _envelope(
            prior,
            event_id="event.node.success.completed",
            object_ref="node.success",
            lifecycle_state=LifecycleEventState.COMPLETED,
            sequence_number=2,
            topic=LifecycleEventTopic.NODE_COLLECTED,
        ),
        _envelope(
            prior,
            event_id="event.node.failed.failed",
            object_ref="node.failed",
            lifecycle_state=LifecycleEventState.FAILED,
            sequence_number=1,
        ),
        _envelope(
            prior,
            event_id="event.node.retry.failed",
            object_ref="node.retry",
            lifecycle_state=LifecycleEventState.FAILED,
            sequence_number=1,
        ),
        _envelope(
            prior,
            event_id="event.node.retry.resubmitted",
            object_ref="node.retry",
            lifecycle_state=LifecycleEventState.SUBMITTED,
            sequence_number=2,
            topic=LifecycleEventTopic.NODE_SUBMITTED,
        ),
        _envelope(
            prior,
            event_id="event.node.retry.completed",
            object_ref="node.retry",
            lifecycle_state=LifecycleEventState.COMPLETED,
            sequence_number=3,
            topic=LifecycleEventTopic.NODE_COLLECTED,
        ),
        _envelope(
            prior,
            event_id="event.node.cancel.cancelled",
            object_ref="node.cancel",
            lifecycle_state=LifecycleEventState.CANCELLED,
            sequence_number=1,
        ),
        _envelope(
            prior,
            event_id="event.node.reenter.cancelled",
            object_ref="node.reenter",
            lifecycle_state=LifecycleEventState.CANCELLED,
            sequence_number=1,
        ),
        _envelope(
            prior,
            event_id="event.node.reenter.running",
            object_ref="node.reenter",
            lifecycle_state=LifecycleEventState.RUNNING,
            sequence_number=2,
        ),
        _envelope(
            prior,
            event_id="event.node.diverged.failed",
            object_ref="node.diverged",
            lifecycle_state=LifecycleEventState.FAILED,
            sequence_number=1,
        ),
    ]

    reduction = reduce_lifecycle_event_stream(
        LifecycleReplayReductionRequest(
            replay_id="replay.lifecycle.alpha",
            events=events,
            authoritative_state_refs=["mission.alpha", "task_graph.alpha"],
            artifact_receipt_refs=["artifact.run.alpha.log"],
            expected_states={"node.diverged": LifecycleEventState.COMPLETED},
        )
    )

    assert reduction.replay_mode == "state_projection_rebuild_only"
    assert reduction.side_effects_replayed is False
    assert reduction.object_states["mission.alpha"] == LifecycleEventState.CREATED
    assert reduction.object_states["task_graph.alpha"] == LifecycleEventState.PREPARED
    assert reduction.object_states["node.success"] == LifecycleEventState.COMPLETED
    assert reduction.object_states["node.failed"] == LifecycleEventState.FAILED
    assert reduction.object_states["node.retry"] == LifecycleEventState.COMPLETED
    assert reduction.object_states["node.cancel"] == LifecycleEventState.CANCELLED
    assert reduction.object_states["node.reenter"] == LifecycleEventState.RUNNING
    assert reduction.object_markers["node.success"] == ["successful"]
    assert reduction.object_markers["node.failed"] == ["failed"]
    assert reduction.object_markers["node.retry"] == [
        "failed",
        "retried",
        "completion_observed",
    ]
    assert reduction.object_markers["node.cancel"] == ["cancelled"]
    assert reduction.object_markers["node.reenter"] == ["cancelled", "reentered"]
    assert reduction.object_timelines["node.retry"] == [
        "event.node.retry.failed",
        "event.node.retry.resubmitted",
        "event.node.retry.completed",
    ]
    assert reduction.divergence_warnings == [
        "caller-supplied state comparison for node.diverged: "
        "expected completed, got failed"
    ]
    assert reduction.state_comparison_basis == "caller_supplied_non_authoritative"
    assert reduction.authoritative_divergence_checked is False
