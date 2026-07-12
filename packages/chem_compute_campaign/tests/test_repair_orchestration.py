from __future__ import annotations

import pytest
from chem_compute_core.repair_contracts import RepairState
from pydantic import ValidationError

from chem_compute_campaign import (
    CampaignRepairBranchOrchestration,
    CampaignRepairBranchRequest,
    orchestrate_campaign_repair_branch,
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def test_campaign_repair_branch_rejects_unverified_reentry() -> None:
    orchestration = orchestrate_campaign_repair_branch(
        _repair_request(
            validation_result_ref="validation.result.parser-failure.failed",
            validation_passed=False,
            requested_reentry_targets=("task-node.vasp.parser",),
        )
    )

    assert orchestration.recovery_event_plan.reentry_decision.decision == (
        RepairState.REJECTED
    )
    assert orchestration.mainline_reentry_allowed is False
    assert orchestration.mainline_state_replacement_allowed is False
    assert orchestration.blocked_reentry_reason == "repair validation did not pass"
    assert orchestration.recovery_event_plan.reentry_decision.allowed_reentry_targets == []
    assert orchestration.sandbox_execution_state == "sandbox_validation_failed"
    assert orchestration.verification_state == "failed"
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(orchestration.model_dump())


def test_campaign_repair_branch_allows_reentry_only_after_validation_passes() -> None:
    orchestration = orchestrate_campaign_repair_branch(
        _repair_request(
            validation_result_ref="validation.result.parser-failure.passed",
            validation_passed=True,
            requested_reentry_targets=("task-node.vasp.parser",),
        )
    )

    assert orchestration.recovery_event_plan.reentry_decision.decision == (
        RepairState.APPROVED_FOR_REENTRY
    )
    assert orchestration.mainline_reentry_allowed is True
    assert orchestration.mainline_state_replacement_allowed is True
    assert orchestration.blocked_reentry_reason is None
    assert orchestration.recovery_event_plan.reentry_decision.allowed_reentry_targets == [
        "task-node.vasp.parser"
    ]
    assert orchestration.sandbox_execution_state == "sandbox_validation_passed"
    assert orchestration.verification_state == "passed"


def test_campaign_repair_branch_model_rejects_manual_reentry_mismatch() -> None:
    rejected = orchestrate_campaign_repair_branch(
        _repair_request(
            validation_result_ref="validation.result.parser-failure.failed",
            validation_passed=False,
            requested_reentry_targets=("task-node.vasp.parser",),
        )
    )

    with pytest.raises(ValidationError, match="mainline_state_replacement_allowed"):
        CampaignRepairBranchOrchestration(
            **(
                rejected.model_dump()
                | {
                    "mainline_reentry_allowed": True,
                    "mainline_state_replacement_allowed": True,
                }
            )
        )


def _repair_request(
    *,
    validation_result_ref: str,
    validation_passed: bool,
    requested_reentry_targets: tuple[str, ...],
) -> CampaignRepairBranchRequest:
    return CampaignRepairBranchRequest(
        campaign_id="campaign.repair.parser",
        task_graph_ref="task-graph.repair.parser",
        failed_node_id="task-node.vasp.parser",
        recovery_event_id="recovery.event.parser-failure.001",
        source_failure_ref="failure.event.vasp-parser.001",
        failure_classification="parser_replay_failed",
        sandbox_ref="sandbox.local.repair.parser-failure.001",
        admitted_scope=(
            "packages/chem_compute_vasp/src/chem_compute_vasp/parse.py",
            "packages/chem_compute_vasp/tests/test_output_fixture_parse.py",
        ),
        forbidden_scope=("remote runner submission", "claim release"),
        authorization_ticket_ref="authorization.ticket.local-repair.001",
        repair_attempt_id="repair.attempt.parser-failure.001",
        patch_artifact_receipt_ref="artifact.receipt.repair-patch.001",
        validation_command=(
            "pytest",
            "packages/chem_compute_vasp/tests/test_output_fixture_parse.py",
            "-q",
        ),
        validation_result_ref=validation_result_ref,
        validation_passed=validation_passed,
        requested_reentry_targets=requested_reentry_targets,
        decided_by="codex",
        qualification_ceiling="fixture_replay",
    )
