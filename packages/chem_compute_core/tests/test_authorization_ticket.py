from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.authorization import (
    ApprovalDecisionCreate,
    ApprovalRequestCreate,
    ApprovalState,
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    build_approval_request,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
    record_approval_decision,
)
from chem_compute_core.contracts import ComputeAuthorization
from pydantic import ValidationError

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "core" / "authorization_ticket_minimal.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def _fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_fixture_constructs_authorization_ticket_chain_without_forbidden_outputs() -> None:
    payload = _fixture()

    approval_request = build_approval_request(ApprovalRequestCreate(**payload["approval_request"]))
    approval_decision = record_approval_decision(
        ApprovalDecisionCreate(**payload["approval_decision"])
    )
    authorization_ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(**payload["authorization_ticket"])
    )

    assert approval_request.approval_request_id == ("approval.request.vasp-preview.001")
    assert approval_request.side_effect_level == SideEffectLevel.P0
    assert approval_request.target_refs == [
        "task_graph.adsorption.demo",
        "task_node.vasp.input_preview",
    ]
    assert approval_decision.approval_request_ref == (approval_request.approval_request_id)
    assert approval_decision.decision == ApprovalState.GRANTED
    assert approval_decision.granted_scope == ["compile_input_preview"]
    assert authorization_ticket.approval_decision_ref == (approval_decision.approval_decision_id)
    assert authorization_ticket.side_effect_level == SideEffectLevel.P0
    assert authorization_ticket.allowed_actions == ["compile_input_preview"]
    assert authorization_ticket.target_environment == "local"
    assert authorization_ticket.stop_conditions == [
        "any remote command requested",
        "any artifact store write requested",
        "any claim release requested",
    ]

    model_payloads = [
        approval_request.model_dump(),
        approval_decision.model_dump(),
        authorization_ticket.model_dump(),
    ]
    for model_payload in model_payloads:
        assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(model_payload)


def test_authorization_models_reject_unknown_enum_values() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError):
        ApprovalRequestCreate(**(payload["approval_request"] | {"side_effect_level": "P9"}))
    with pytest.raises(ValidationError):
        ApprovalDecisionCreate(**(payload["approval_decision"] | {"decision": "narrowed"}))
    with pytest.raises(ValidationError):
        AuthorizationTicketIssueRequest(
            **(payload["authorization_ticket"] | {"side_effect_level": "P9"})
        )


def test_granted_scope_cannot_be_unbounded_all() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="granted_scope"):
        ApprovalDecisionCreate(**(payload["approval_decision"] | {"granted_scope": ["all"]}))


def test_p4_or_higher_ticket_requires_allowed_commands() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="allowed_commands"):
        AuthorizationTicketIssueRequest(
            **(
                payload["authorization_ticket"]
                | {"side_effect_level": "P4", "allowed_commands": []}
            )
        )


def test_authorization_ticket_builds_compute_authorization() -> None:
    payload = _fixture()
    ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            **(
                payload["authorization_ticket"]
                | {
                    "side_effect_level": "P4",
                    "runner_profile_refs": ["local.noop"],
                    "allowed_commands": ["vasp.input.materialize"],
                    "resource_limits": {
                        "plugins": ["vasp.default"],
                        "max_walltime_minutes": 7,
                        "max_nodes": 1,
                        "max_cpus": 8,
                        "max_gpus": 0,
                        "max_storage_gb": 2.5,
                    },
                }
            )
        )
    )

    authorization = build_compute_authorization_from_ticket(
        ticket,
        operator="assistant.fixture",
        purpose="Bridge authorization ticket into local no-op execution preview.",
    )

    assert isinstance(authorization, ComputeAuthorization)
    assert authorization.authorization_id == ticket.authorization_ticket_id
    assert authorization.operator == "assistant.fixture"
    assert authorization.allowed_plugins == ["vasp.default"]
    assert authorization.allowed_runner_profiles == ["local.noop"]
    assert authorization.allowed_commands == ["vasp.input.materialize"]
    assert authorization.max_walltime_minutes == 7
    assert authorization.max_nodes == 1
    assert authorization.max_cpus == 8
    assert authorization.max_gpus == 0
    assert authorization.max_storage_gb == 2.5
    assert authorization.expires_at == ticket.expires_at
    assert authorization.stop_conditions == ticket.stop_conditions
    assert "run_handle" not in authorization.model_dump()


def test_authorization_ticket_requires_expiration() -> None:
    payload = _fixture()

    ticket_payload = payload["authorization_ticket"] | {"expires_at": None}

    with pytest.raises(ValidationError, match="expires_at"):
        AuthorizationTicketIssueRequest(**ticket_payload)
