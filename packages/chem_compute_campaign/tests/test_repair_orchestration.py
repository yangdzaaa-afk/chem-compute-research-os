from __future__ import annotations

import pytest
from pydantic import ValidationError

from chem_compute_campaign import (
    CampaignRepairBranchOrchestration,
    CampaignRepairBranchRequest,
    orchestrate_campaign_repair_branch,
)
from chem_compute_core import (
    RECOVERY_RECONSTRUCTION_CONTRACT_VERSION,
    DurableRecoveryBranchModel,
    LifecycleEventState,
    RecoveryDisposition,
    RecoveryFailureClassification,
    RecoveryRetryPolicyModel,
    RepairState,
    RepairVerificationEvidenceModel,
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
    assert orchestration.mainline_history_preserved is True
    assert orchestration.reentry_mode == "resume_only"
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
    assert orchestration.mainline_state_replacement_allowed is False
    assert (
        orchestration.durable_recovery_contract_version
        == RECOVERY_RECONSTRUCTION_CONTRACT_VERSION
    )
    assert orchestration.mainline_history_preserved is True
    assert orchestration.reentry_mode == "resume_only"
    assert orchestration.recovery_event_plan.repair_verification_evidence is not None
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


def test_campaign_repair_branch_rejects_success_when_durable_recovery_is_blocked() -> (
    None
):
    with pytest.raises(ValidationError, match="durable recovery branch"):
        _repair_request(
            validation_result_ref="validation.result.parser-failure.passed",
            validation_passed=True,
            requested_reentry_targets=("task-node.vasp.parser",),
            durable_recovery_branch=_durable_recovery_branch(verified=False),
        )


def test_campaign_repair_branch_rejects_mismatched_durable_failure_ref() -> None:
    with pytest.raises(ValidationError, match="source failure"):
        _repair_request(
            validation_result_ref="validation.result.parser-failure.passed",
            validation_passed=True,
            requested_reentry_targets=("task-node.vasp.parser",),
            source_failure_ref="failure.event.other",
        )


def test_campaign_repair_branch_revalidates_model_copy_at_function_boundary() -> None:
    request = _repair_request(
        validation_result_ref="validation.result.parser-failure.passed",
        validation_passed=True,
        requested_reentry_targets=("task-node.vasp.parser",),
    )
    forged = request.model_copy(
        update={
            "failure_classification": RecoveryFailureClassification.PARSER_FAILURE
        }
    )

    with pytest.raises(ValidationError, match="failure classification"):
        orchestrate_campaign_repair_branch(forged)


def _repair_request(
    *,
    validation_result_ref: str,
    validation_passed: bool,
    requested_reentry_targets: tuple[str, ...],
    durable_recovery_branch: DurableRecoveryBranchModel | None = None,
    source_failure_ref: str = "failure.event.vasp-parser.001",
) -> CampaignRepairBranchRequest:
    return CampaignRepairBranchRequest(
        campaign_id="campaign.repair.parser",
        task_graph_ref="task-graph.repair.parser",
        failed_node_id="task-node.vasp.parser",
        recovery_event_id="recovery.event.parser-failure.001",
        source_failure_ref=source_failure_ref,
        failure_classification=RecoveryFailureClassification.PROGRAM_DEFECT_SUSPECTED,
        durable_recovery_branch=(
            durable_recovery_branch
            or _durable_recovery_branch(verified=validation_passed)
        ),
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


def _durable_recovery_branch(*, verified: bool) -> DurableRecoveryBranchModel:
    evidence = (
        RepairVerificationEvidenceModel(
            trigger_failure_ref="failure.event.vasp-parser.001",
            repair_admission_ref="repair.admission.recovery.event.parser-failure.001",
            repair_attempt_ref="repair.attempt.parser-failure.001",
            patch_artifact_receipt_ref="artifact.receipt.repair-patch.001",
            rollback_plan_ref="rollback.plan.parser-failure.001",
            reproduce_evidence_refs=("evidence.reproduce.parser-failure.001",),
            focused_validation_evidence_refs=(
                "evidence.focused-fix.parser-failure.001",
            ),
            contract_validation_evidence_refs=(
                "evidence.contract-regression.parser-failure.001",
            ),
            validation_commands=(
                "pytest",
                "packages/chem_compute_vasp/tests/test_output_fixture_parse.py",
                "-q",
            ),
            validation_result_ref="validation.result.parser-failure.passed",
            capability_restore_decision_ref=(
                "restore.decision.parser-failure.001"
            ),
            reentry_decision_ref="reentry.decision.parser-failure.001",
        )
        if verified
        else None
    )
    return DurableRecoveryBranchModel(
        source_replay_receipt_ref="durable.replay.receipt.parser-failure.001",
        source_event_set_sha256="a" * 64,
        reconstruction_event_sha256="b" * 64,
        object_ref="task-node.vasp.parser",
        timeline_event_refs=("failure.event.vasp-parser.001",),
        observed_state=LifecycleEventState.FAILED,
        failure_event_refs=("failure.event.vasp-parser.001",),
        failure_classifications=(
            RecoveryFailureClassification.PROGRAM_DEFECT_SUSPECTED,
        ),
        failure_evidence_refs=("evidence.failure.parser-failure.001",),
        retry_count=0,
        retry_limit=1,
        retry_limit_exceeded=False,
        retry_policy=RecoveryRetryPolicyModel(
            policy_ref="retry.policy.parser-failure.001",
            policy_version="v1",
            object_ref="task-node.vasp.parser",
            retry_limit=1,
        ),
        repair_admission_refs=(
            "repair.admission.recovery.event.parser-failure.001",
        ),
        repair_attempt_refs=("repair.attempt.parser-failure.001",),
        reentry_decision_refs=(
            ("reentry.decision.parser-failure.001",) if verified else ()
        ),
        repair_verification_evidence=evidence,
        allowed_to_resume=verified,
        disposition=(
            RecoveryDisposition.READY_TO_RESUME
            if verified
            else RecoveryDisposition.REPAIR_REQUIRED
        ),
        blockers=() if verified else ("repair_verification_incomplete",),
    )
