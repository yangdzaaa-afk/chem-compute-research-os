from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.contracts import ClaimEligibility
from chem_compute_core.models_state import TaskGraphState
from chem_compute_core.state_center import (
    ParticipantStatus,
    StateExplanationModel,
    StateTransitionRequest,
    StateTransitionState,
    build_state_explanation,
    record_state_transition,
)
from pydantic import ValidationError

from chem_compute_core import SideEffectLevel

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "core" / "state_transition_minimal.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "accepted_claim",
    "capability_promoted",
    "final_domain_input",
    "final_success",
    "remote_submit_receipt",
    "run_handle",
    "scientific_conclusion",
}


def _fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_fixture_records_state_transition_and_explanation_without_forbidden_outputs() -> None:
    payload = _fixture()
    request = StateTransitionRequest(**payload["transition_request"])

    transition = record_state_transition(request)
    explanation = build_state_explanation(transition)

    assert transition.state_family == "task_graph"
    assert transition.previous_state == TaskGraphState.DRAFTED
    assert transition.current_state == TaskGraphState.VALIDATED
    assert transition.transition_state == StateTransitionState.UPDATED
    assert (
        transition.authoritative_ref
        == "task-graph.research-decision.rq.mission.adsorption.co2.ni111"
    )
    assert transition.actor == "assistant.fixture"
    assert transition.blockers == []
    assert transition.next_actions == ["await_taskcenter_admission"]
    assert transition.participant_status == {"taskcenter": ParticipantStatus.PARTICIPATING}
    assert transition.qualification_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert transition.requested_side_effect_level == SideEffectLevel.P0

    assert isinstance(explanation, StateExplanationModel)
    assert explanation.authoritative_ref == transition.authoritative_ref
    assert explanation.current_state == transition.current_state
    assert explanation.previous_state == transition.previous_state
    assert explanation.blockers == transition.blockers
    assert explanation.next_actions == transition.next_actions
    assert explanation.qualification_ceiling == transition.qualification_ceiling
    assert explanation.participant_status == transition.participant_status

    dumped = transition.model_dump()
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(dumped)
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(explanation.model_dump())


def test_state_transition_requires_authoritative_ref_and_next_actions_for_blocked_state() -> None:
    payload = _fixture()["transition_request"]
    blocked_payload = payload | {
        "authoritative_ref": "",
        "current_state": "blocked",
        "next_actions": [],
    }

    with pytest.raises(ValidationError):
        StateTransitionRequest(**blocked_payload)


def test_state_transition_rejects_invalid_participant_status_and_final_success_state() -> None:
    payload = _fixture()["transition_request"]

    with pytest.raises(ValidationError):
        StateTransitionRequest(
            **(
                payload
                | {
                    "participant_status": {"taskcenter": "active"},
                }
            )
        )

    with pytest.raises(ValueError, match="final_success"):
        record_state_transition(
            StateTransitionRequest(
                **(
                    payload
                    | {
                        "current_state": "final_success",
                    }
                )
            )
        )
