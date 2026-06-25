from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator

from chem_compute_core.authorization import SideEffectLevel
from chem_compute_core.contracts import ClaimEligibility


class ParticipantStatus(StrEnum):
    NOT_PARTICIPATING = "not_participating"
    SELECTED_PENDING = "selected_pending"
    PARTICIPATING = "participating"
    FAILED = "failed"
    DEGRADED = "degraded"
    SUPERSEDED = "superseded"


class StateTransitionState(StrEnum):
    UPDATED = "updated"
    BLOCKED = "blocked"


class StateTransitionRequest(BaseModel):
    transition_id: str = Field(min_length=1)
    authoritative_ref: str = Field(min_length=1)
    state_family: str = Field(min_length=1)
    previous_state: str = Field(min_length=1)
    current_state: str = Field(min_length=1)
    actor: str = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    participant_status: dict[str, ParticipantStatus] = Field(default_factory=dict)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P0
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_transition_boundary(self) -> StateTransitionRequest:
        if self.current_state == "blocked" and not self.next_actions:
            raise ValueError("blocked states require next_actions")
        if self.requested_side_effect_level != SideEffectLevel.P0:
            raise ValueError("state transition seeds only support P0 local records")
        return self


class StateTransitionRecordModel(StateTransitionRequest):
    entered_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    transition_state: StateTransitionState
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_OUTPUT_FIELDS)
    )


class StateExplanationModel(BaseModel):
    authoritative_ref: str
    state_family: str
    current_state: str
    previous_state: str
    entered_at: datetime
    actor: str
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    qualification_ceiling: ClaimEligibility
    participant_status: dict[str, ParticipantStatus] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_OUTPUT_FIELDS)
    )


_FORBIDDEN_OUTPUT_FIELDS = {
    "accepted_claim",
    "capability_promoted",
    "final_domain_input",
    "final_success",
    "remote_submit_receipt",
    "run_handle",
    "scientific_conclusion",
}

_FORBIDDEN_CURRENT_STATES = {
    "accepted_claim",
    "capability_promoted",
    "external_release",
    "final_domain_input",
    "final_success",
    "scientific_conclusion",
}


def record_state_transition(
    request: StateTransitionRequest,
) -> StateTransitionRecordModel:
    if request.current_state in _FORBIDDEN_CURRENT_STATES:
        raise ValueError(f"{request.current_state} is outside the local state seed boundary")

    return StateTransitionRecordModel(
        **request.model_dump(),
        transition_state=(
            StateTransitionState.BLOCKED
            if request.blockers or request.current_state == "blocked"
            else StateTransitionState.UPDATED
        ),
    )


def build_state_explanation(
    transition: StateTransitionRecordModel,
) -> StateExplanationModel:
    return StateExplanationModel(
        authoritative_ref=transition.authoritative_ref,
        state_family=transition.state_family,
        current_state=transition.current_state,
        previous_state=transition.previous_state,
        entered_at=transition.entered_at,
        actor=transition.actor,
        blockers=transition.blockers,
        warnings=transition.warnings,
        next_actions=transition.next_actions,
        evidence_refs=transition.evidence_refs,
        qualification_ceiling=transition.qualification_ceiling,
        participant_status=transition.participant_status,
        metadata=transition.metadata,
    )
