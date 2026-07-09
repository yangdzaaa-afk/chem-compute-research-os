from __future__ import annotations

from chem_compute_core.lifecycle_events import LifecycleEventModel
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
