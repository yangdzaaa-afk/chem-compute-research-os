from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import chem_compute_core.authorization as authorization_module
import pytest
from chem_compute_core.authorization import (
    ApprovalDecisionCreate,
    ApprovalRequestCreate,
    ApprovalState,
    AuthorizationTicketIssueRequest,
    AuthorizationTicketModel,
    SideEffectLevel,
    build_approval_request,
    build_authorization_evidence_receipt,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
    record_approval_decision,
)
from chem_compute_core.contracts import ComputeAuthorization, DomainRef, GateStatus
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


def _p4_ticket(*, now: datetime, **updates: object) -> AuthorizationTicketModel:
    ticket_payload = _fixture()["authorization_ticket"] | {
        "side_effect_level": "P4",
        "allowed_actions": ["submit"],
        "runner_profile_refs": ["runner.slurm.clusterA"],
        "allowed_commands": ["vasp_std"],
        "resource_limits": {
            "max_walltime_minutes": 720,
            "max_nodes": 2,
            "max_cpus": 64,
            "max_gpus": 0,
            "max_storage_gb": 8.0,
        },
        "target_environment": "cluster:yzw",
        "stop_conditions": ["queue_reject", "operator_cancel"],
        "expires_at": (now + timedelta(hours=1)).isoformat(),
    }
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(**(ticket_payload | updates))
    )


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
    assert authorization.approval_decision_ref == ticket.approval_decision_ref
    assert authorization.side_effect_level == SideEffectLevel.P4.value
    assert "run_handle" not in authorization.model_dump()


def test_authorization_ticket_requires_expiration() -> None:
    payload = _fixture()

    ticket_payload = payload["authorization_ticket"] | {"expires_at": None}

    with pytest.raises(ValidationError, match="expires_at"):
        AuthorizationTicketIssueRequest(**ticket_payload)


def test_authorization_ticket_validator_allows_matching_side_effect_context() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    result = authorization_module.validate_authorization_ticket_for_side_effect(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={
            "max_walltime_minutes": 120,
            "max_nodes": 1,
            "max_cpus": 32,
            "max_gpus": 0,
            "max_storage_gb": 2.0,
        },
        now=now,
    )

    assert result.status == GateStatus.PASS
    assert result.blockers == []
    assert result.evidence_refs == [ticket.authorization_ticket_id]


def test_authorization_ticket_validator_blocks_missing_ticket() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)

    result = authorization_module.validate_authorization_ticket_for_side_effect(
        None,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 1},
        now=now,
    )

    assert result.status == GateStatus.FAIL
    assert "missing_authorization_ticket" in result.blockers
    assert result.evidence_refs == []


def test_authorization_ticket_validator_blocks_expired_ticket() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now, expires_at=(now - timedelta(minutes=1)).isoformat())

    result = authorization_module.validate_authorization_ticket_for_side_effect(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 1},
        now=now,
    )

    assert result.status == GateStatus.FAIL
    assert "authorization_ticket_expired" in result.blockers


def test_authorization_ticket_validator_blocks_wrong_scope() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    result = authorization_module.validate_authorization_ticket_for_side_effect(
        ticket,
        action="collect",
        target_environment="cluster:other",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        runner_profile_ref="runner.slurm.clusterB",
        command="gaussian",
        requested_resources={"max_walltime_minutes": 1},
        now=now,
    )

    assert result.status == GateStatus.FAIL
    assert "action_not_authorized" in result.blockers
    assert "target_environment_not_authorized" in result.blockers
    assert "runner_profile_not_authorized" in result.blockers
    assert "command_not_authorized" in result.blockers


def test_authorization_ticket_validator_blocks_unapproved_manual_takeover() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    result = authorization_module.validate_authorization_ticket_for_side_effect(
        ticket,
        action="manual_takeover",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Request manual takeover of one scheduler run.",
        runner_profile_ref="runner.slurm.clusterA",
        command="scancel 12345",
        requested_resources={"max_walltime_minutes": 0},
        now=now,
    )

    assert result.status == GateStatus.FAIL
    assert "action_not_authorized" in result.blockers


def test_authorization_ticket_validator_blocks_over_budget_request() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    result = authorization_module.validate_authorization_ticket_for_side_effect(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={
            "max_walltime_minutes": 721,
            "max_nodes": 3,
            "max_cpus": 65,
            "max_gpus": 1,
            "max_storage_gb": 9.0,
        },
        now=now,
    )

    assert result.status == GateStatus.FAIL
    assert "resource_budget_exceeded:max_walltime_minutes" in result.blockers
    assert "resource_budget_exceeded:max_nodes" in result.blockers
    assert "resource_budget_exceeded:max_cpus" in result.blockers
    assert "resource_budget_exceeded:max_gpus" in result.blockers
    assert "resource_budget_exceeded:max_storage_gb" in result.blockers


def test_authorization_ticket_validator_blocks_missing_side_effect_fields() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now, stop_conditions=[])

    result = authorization_module.validate_authorization_ticket_for_side_effect(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="",
        purpose="",
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 1},
        now=now,
    )

    assert result.status == GateStatus.FAIL
    assert "missing_operator" in result.blockers
    assert "missing_purpose" in result.blockers
    assert "missing_stop_conditions" in result.blockers


def test_authorization_evidence_receipt_records_approved_ticket_and_refs() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    receipt = build_authorization_evidence_receipt(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=[
            "task_graph.adsorption.demo",
            "task_node.vasp.submit",
        ],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 120},
        now=now,
    )

    assert receipt.authorization_ticket_ref == ticket.authorization_ticket_id
    assert receipt.approval_decision_ref == ticket.approval_decision_ref
    assert receipt.authorization_status == "approved"
    assert receipt.denied_reason is None
    assert receipt.authoritative_refs == [
        "task_graph.adsorption.demo",
        "task_node.vasp.submit",
    ]
    assert receipt.gate_id == "core.authorization.ticket_side_effect"
    assert receipt.gate_status == GateStatus.PASS
    assert receipt.evidence_refs == [ticket.authorization_ticket_id]
    assert receipt.schema_version == "chem_compute_core.authorization_receipt.v1"
    assert receipt.receipt_kind.value == "approval"
    assert receipt.receipt_id == f"authorization.receipt.v1.{receipt.content_sha256}"
    assert len(receipt.content_sha256) == 64
    assert receipt.ref() == DomainRef(
        ref_id=receipt.receipt_id,
        ref_type="authorization_receipt",
    )
    assert "remote_submit_receipt" not in receipt.model_dump()

    repeated = build_authorization_evidence_receipt(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=[
            "task_graph.adsorption.demo",
            "task_node.vasp.submit",
        ],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 120},
        now=now,
    )

    assert repeated.receipt_id == receipt.receipt_id
    assert repeated.content_sha256 == receipt.content_sha256


def test_authorization_evidence_receipt_records_refusal_reason_and_ticket_ref() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    receipt = build_authorization_evidence_receipt(
        ticket,
        action="submit",
        target_environment="cluster:other",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=["task_node.vasp.submit"],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 120},
        now=now,
    )

    assert receipt.authorization_ticket_ref == ticket.authorization_ticket_id
    assert receipt.authorization_status == "refused"
    assert receipt.receipt_kind.value == "wrong_scope"
    assert receipt.denied_reason == "target_environment_not_authorized"
    assert "target_environment_not_authorized" in receipt.blockers
    assert receipt.authoritative_refs == ["task_node.vasp.submit"]


def test_authorization_evidence_receipt_ids_do_not_collide_across_refusal_reasons() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    wrong_scope = build_authorization_evidence_receipt(
        ticket,
        action="submit",
        target_environment="cluster:other",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=["task_node.vasp.submit"],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 120},
        now=now,
    )
    over_budget = build_authorization_evidence_receipt(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=["task_node.vasp.submit"],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 721},
        now=now,
    )

    assert wrong_scope.receipt_id != over_budget.receipt_id
    assert wrong_scope.content_sha256 != over_budget.content_sha256


def test_authorization_evidence_receipt_classifies_expired_ticket() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now, expires_at=(now - timedelta(minutes=1)).isoformat())

    receipt = build_authorization_evidence_receipt(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=["task_node.vasp.submit"],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 120},
        now=now,
    )

    assert receipt.authorization_status == "refused"
    assert receipt.receipt_kind.value == "expired"
    assert receipt.denied_reason == "authorization_ticket_expired"


def test_authorization_evidence_receipt_classifies_over_budget_request() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    receipt = build_authorization_evidence_receipt(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=["task_node.vasp.submit"],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 721},
        now=now,
    )

    assert receipt.authorization_status == "refused"
    assert receipt.receipt_kind.value == "over_budget"
    assert receipt.denied_reason == "resource_budget_exceeded:max_walltime_minutes"


def test_authorization_evidence_receipt_classifies_manual_takeover_decision() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)

    receipt = build_authorization_evidence_receipt(
        ticket,
        action="manual_takeover",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Request manual takeover of one scheduler run.",
        authoritative_refs=["run.scheduler.12345"],
        runner_profile_ref="runner.slurm.clusterA",
        command="scancel 12345",
        requested_resources={"max_walltime_minutes": 0},
        now=now,
    )

    assert receipt.authorization_status == "refused"
    assert receipt.receipt_kind.value == "manual_takeover"
    assert "action_not_authorized" in receipt.blockers


def test_authorization_evidence_receipt_classifies_missing_ticket_refusal() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)

    receipt = build_authorization_evidence_receipt(
        None,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=["task_node.vasp.submit"],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 120},
        now=now,
    )

    assert receipt.authorization_status == "refused"
    assert receipt.receipt_kind.value == "refusal"
    assert receipt.denied_reason == "missing_authorization_ticket"


def test_authorization_evaluation_returns_gate_and_matching_receipt() -> None:
    now = datetime(2026, 7, 10, tzinfo=UTC)
    ticket = _p4_ticket(now=now)
    evaluator = getattr(
        authorization_module,
        "evaluate_authorization_ticket_for_side_effect",
        None,
    )

    assert evaluator is not None
    evaluation = evaluator(
        ticket,
        action="submit",
        target_environment="cluster:yzw",
        operator="assistant.fixture",
        purpose="Submit one bounded VASP smoke job.",
        authoritative_refs=["task_node.vasp.submit"],
        runner_profile_ref="runner.slurm.clusterA",
        command="vasp_std",
        requested_resources={"max_walltime_minutes": 120},
        now=now,
    )

    assert evaluation.gate.status == GateStatus.PASS
    assert evaluation.receipt.gate_status == evaluation.gate.status
    assert evaluation.receipt.ref().ref_type == "authorization_receipt"


def test_authorization_receipt_contracts_are_exported_from_core_package() -> None:
    import chem_compute_core as core

    assert core.AUTHORIZATION_RECEIPT_SCHEMA_VERSION == (
        "chem_compute_core.authorization_receipt.v1"
    )
    assert core.AuthorizationReceiptKind is authorization_module.AuthorizationReceiptKind
    assert core.AuthorizationReceiptJournal is authorization_module.AuthorizationReceiptJournal
    assert core.AuthorizationDecisionEvaluationModel is (
        authorization_module.AuthorizationDecisionEvaluationModel
    )
    assert core.evaluate_authorization_ticket_for_side_effect is (
        authorization_module.evaluate_authorization_ticket_for_side_effect
    )
    assert core.build_compute_authorization_evidence_receipt is (
        authorization_module.build_compute_authorization_evidence_receipt
    )
