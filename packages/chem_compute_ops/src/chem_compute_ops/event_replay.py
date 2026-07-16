from __future__ import annotations

from typing import Literal

from chem_compute_core.lifecycle_events import (
    LifecycleEventEnvelopeModel,
    LifecycleEventModel,
    LifecycleEventState,
)
from pydantic import BaseModel, Field

from chem_compute_core import SideEffectLevel

_FORBIDDEN_OUTPUT_FIELDS = {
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


class EventReplayRequest(BaseModel):
    replay_id: str = Field(min_length=1)
    events: list[LifecycleEventModel] = Field(min_length=1)
    authoritative_state_refs: list[str] = Field(min_length=1)
    artifact_receipt_refs: list[str] = Field(min_length=1)
    requested_topics: list[str] = Field(default_factory=list)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P0


class EventReplayPlanModel(BaseModel):
    replay_id: str
    replay_mode: str = "projection_rebuild_only"
    ordered_event_ids: list[str]
    deduplicated_event_ids: list[str]
    blocked_event_ids: list[str]
    side_effects_replayed: bool = False
    consumer_actions: list[dict[str, str]]
    authoritative_state_refs: list[str]
    artifact_receipt_refs: list[str]
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUT_FIELDS))


class LifecycleReplayReductionRequest(BaseModel):
    replay_id: str = Field(min_length=1)
    events: list[LifecycleEventEnvelopeModel] = Field(min_length=1)
    authoritative_state_refs: list[str] = Field(min_length=1)
    artifact_receipt_refs: list[str] = Field(default_factory=list)
    expected_states: dict[str, LifecycleEventState] = Field(default_factory=dict)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P0


class LifecycleReplayReductionModel(BaseModel):
    replay_id: str
    replay_mode: str = "state_projection_rebuild_only"
    object_states: dict[str, LifecycleEventState]
    object_timelines: dict[str, list[str]]
    object_markers: dict[str, list[str]]
    deduplicated_event_ids: list[str]
    divergence_warnings: list[str]
    state_comparison_basis: Literal["caller_supplied_non_authoritative"] = (
        "caller_supplied_non_authoritative"
    )
    authoritative_divergence_checked: Literal[False] = False
    side_effects_replayed: bool = False
    authoritative_state_refs: list[str]
    artifact_receipt_refs: list[str]
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUT_FIELDS))


def build_event_replay_plan(request: EventReplayRequest) -> EventReplayPlanModel:
    if request.requested_side_effect_level != SideEffectLevel.P0:
        raise ValueError("event replay plans only support P0 projection rebuilds")

    requested_topics = set(request.requested_topics)
    seen_idempotency_keys: set[str] = set()
    ordered_event_ids: list[str] = []
    deduplicated_event_ids: list[str] = []
    blocked_event_ids: list[str] = []

    for event in request.events:
        if requested_topics and event.topic not in requested_topics:
            blocked_event_ids.append(event.event_id)
            continue
        if event.idempotency_key in seen_idempotency_keys:
            deduplicated_event_ids.append(event.event_id)
            continue
        seen_idempotency_keys.add(event.idempotency_key)
        ordered_event_ids.append(event.event_id)

    return EventReplayPlanModel(
        replay_id=request.replay_id,
        ordered_event_ids=ordered_event_ids,
        deduplicated_event_ids=deduplicated_event_ids,
        blocked_event_ids=blocked_event_ids,
        consumer_actions=[
            {
                "consumer": "projection_consumer",
                "topic": "projection.refresh_requested",
                "reason": "rebuild projection from authoritative refs",
            }
        ],
        authoritative_state_refs=list(request.authoritative_state_refs),
        artifact_receipt_refs=list(request.artifact_receipt_refs),
    )


def reduce_lifecycle_event_stream(
    request: LifecycleReplayReductionRequest,
) -> LifecycleReplayReductionModel:
    if request.requested_side_effect_level != SideEffectLevel.P0:
        raise ValueError("lifecycle replay reductions only support P0 projection rebuilds")

    seen_idempotency_keys: set[str] = set()
    object_states: dict[str, LifecycleEventState] = {}
    object_timelines: dict[str, list[str]] = {}
    object_event_paths: dict[str, list[LifecycleEventEnvelopeModel]] = {}
    deduplicated_event_ids: list[str] = []

    ordered_events = sorted(
        request.events,
        key=lambda event: (event.ordering_key, event.sequence_number, event.event_id),
    )
    for event in ordered_events:
        if event.idempotency_key in seen_idempotency_keys:
            deduplicated_event_ids.append(event.event_id)
            continue
        seen_idempotency_keys.add(event.idempotency_key)
        object_states[event.object_ref] = event.lifecycle_state
        object_timelines.setdefault(event.object_ref, []).append(event.event_id)
        object_event_paths.setdefault(event.object_ref, []).append(event)

    object_markers = {
        object_ref: markers
        for object_ref, events in object_event_paths.items()
        if (markers := _lifecycle_markers(events))
    }
    divergence_warnings = _state_divergence_warnings(
        actual_states=object_states,
        expected_states=request.expected_states,
    )

    return LifecycleReplayReductionModel(
        replay_id=request.replay_id,
        object_states=object_states,
        object_timelines=object_timelines,
        object_markers=object_markers,
        deduplicated_event_ids=deduplicated_event_ids,
        divergence_warnings=divergence_warnings,
        authoritative_state_refs=list(request.authoritative_state_refs),
        artifact_receipt_refs=list(request.artifact_receipt_refs),
    )


def _lifecycle_markers(events: list[LifecycleEventEnvelopeModel]) -> list[str]:
    states = [event.lifecycle_state for event in events]
    markers: list[str] = []
    if LifecycleEventState.FAILED in states:
        markers.append("failed")
    if any(
        event.lifecycle_state == LifecycleEventState.FAILED
        and event.payload_summary.get("failure_classification") == "timeout"
        for event in events
    ):
        markers.append("timeout")
    if _has_later_state(
        states,
        LifecycleEventState.FAILED,
        {
            LifecycleEventState.SUBMITTED,
            LifecycleEventState.RUNNING,
            LifecycleEventState.COLLECTED,
            LifecycleEventState.COMPLETED,
        },
    ):
        markers.append("retried")
    if LifecycleEventState.CANCELLED in states:
        markers.append("cancelled")
    if _has_later_state(
        states,
        LifecycleEventState.CANCELLED,
        {
            LifecycleEventState.SUBMITTED,
            LifecycleEventState.RUNNING,
            LifecycleEventState.COLLECTED,
            LifecycleEventState.COMPLETED,
        },
    ):
        markers.append("reentered")
    if states[-1] == LifecycleEventState.COMPLETED:
        markers.append(
            "completion_observed"
            if LifecycleEventState.FAILED in states
            or LifecycleEventState.CANCELLED in states
            else "successful"
        )
    return markers


def _has_later_state(
    states: list[LifecycleEventState],
    anchor: LifecycleEventState,
    later_states: set[LifecycleEventState],
) -> bool:
    return any(
        later_state in later_states
        for index, state in enumerate(states)
        if state == anchor
        for later_state in states[index + 1 :]
    )


def _state_divergence_warnings(
    *,
    actual_states: dict[str, LifecycleEventState],
    expected_states: dict[str, LifecycleEventState],
) -> list[str]:
    warnings: list[str] = []
    for object_ref, expected_state in expected_states.items():
        actual_state = actual_states.get(object_ref)
        if actual_state is None:
            warnings.append(
                "caller-supplied state comparison for "
                f"{object_ref}: expected {expected_state.value}, got missing"
            )
        elif actual_state != expected_state:
            warnings.append(
                "caller-supplied state comparison for "
                f"{object_ref}: expected {expected_state.value}, got {actual_state.value}"
            )
    return warnings
