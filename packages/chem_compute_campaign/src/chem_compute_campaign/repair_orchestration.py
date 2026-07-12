from __future__ import annotations

from typing import Literal

from chem_compute_core.repair_contracts import (
    RecoveryAdmissionEventPlan,
    RecoveryAdmissionEventRequest,
    RepairState,
    build_recovery_admission_event_plan,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

SandboxExecutionState = Literal[
    "sandbox_validation_pending",
    "sandbox_validation_failed",
    "sandbox_validation_passed",
]
VerificationState = Literal["pending", "failed", "passed"]


class CampaignRepairBranchRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    campaign_id: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    failed_node_id: str = Field(min_length=1)
    recovery_event_id: str = Field(min_length=1)
    source_failure_ref: str = Field(min_length=1)
    failure_classification: str = Field(min_length=1)
    sandbox_ref: str = Field(min_length=1)
    admitted_scope: tuple[str, ...] = Field(min_length=1)
    forbidden_scope: tuple[str, ...] = Field(default_factory=tuple)
    authorization_ticket_ref: str | None = None
    repair_attempt_id: str = Field(min_length=1)
    patch_artifact_receipt_ref: str | None = None
    validation_command: tuple[str, ...] = Field(default_factory=tuple)
    validation_result_ref: str | None = None
    validation_passed: bool = False
    requested_reentry_targets: tuple[str, ...] = Field(default_factory=tuple)
    decided_by: str = Field(min_length=1)
    qualification_ceiling: str = "fixture_replay"


class CampaignRepairBranchOrchestration(BaseModel):
    model_config = ConfigDict(frozen=True)

    campaign_id: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    failed_node_id: str = Field(min_length=1)
    recovery_event_plan: RecoveryAdmissionEventPlan
    sandbox_execution_state: SandboxExecutionState
    verification_state: VerificationState
    mainline_reentry_allowed: bool = False
    mainline_state_replacement_allowed: bool = False
    blocked_reentry_reason: str | None = None

    @model_validator(mode="after")
    def validate_mainline_reentry_boundary(
        self,
    ) -> CampaignRepairBranchOrchestration:
        approved_reentry = (
            self.recovery_event_plan.reentry_decision.decision
            == RepairState.APPROVED_FOR_REENTRY
        )
        plan_allows_reentry = self.recovery_event_plan.mainline_reentry_allowed
        expected_replacement = (
            plan_allows_reentry
            and approved_reentry
            and self.verification_state == "passed"
            and self.sandbox_execution_state == "sandbox_validation_passed"
        )
        if self.mainline_state_replacement_allowed != expected_replacement:
            raise ValueError(
                "mainline_state_replacement_allowed must match "
                "validation-gated reentry decision"
            )

        if self.mainline_reentry_allowed != plan_allows_reentry:
            raise ValueError(
                "mainline_reentry_allowed must match recovery_event_plan"
            )
        return self


def orchestrate_campaign_repair_branch(
    request: CampaignRepairBranchRequest,
) -> CampaignRepairBranchOrchestration:
    recovery_event_plan = build_recovery_admission_event_plan(
        RecoveryAdmissionEventRequest(
            recovery_event_id=request.recovery_event_id,
            source_failure_ref=request.source_failure_ref,
            failure_classification=request.failure_classification,
            sandbox_ref=request.sandbox_ref,
            admitted_scope=list(request.admitted_scope),
            forbidden_scope=list(request.forbidden_scope),
            authorization_ticket_ref=request.authorization_ticket_ref,
            repair_attempt_id=request.repair_attempt_id,
            patch_artifact_receipt_ref=request.patch_artifact_receipt_ref,
            validation_command=list(request.validation_command),
            validation_result_ref=request.validation_result_ref,
            validation_passed=request.validation_passed,
            requested_reentry_targets=list(request.requested_reentry_targets),
            decided_by=request.decided_by,
            qualification_ceiling=request.qualification_ceiling,
        )
    )
    sandbox_execution_state = _sandbox_execution_state(request)
    verification_state = _verification_state(request)

    mainline_state_replacement_allowed = (
        recovery_event_plan.mainline_reentry_allowed
        and recovery_event_plan.reentry_decision.decision
        == RepairState.APPROVED_FOR_REENTRY
        and verification_state == "passed"
        and sandbox_execution_state == "sandbox_validation_passed"
    )

    return CampaignRepairBranchOrchestration(
        campaign_id=request.campaign_id,
        task_graph_ref=request.task_graph_ref,
        failed_node_id=request.failed_node_id,
        recovery_event_plan=recovery_event_plan,
        sandbox_execution_state=sandbox_execution_state,
        verification_state=verification_state,
        mainline_reentry_allowed=recovery_event_plan.mainline_reentry_allowed,
        mainline_state_replacement_allowed=mainline_state_replacement_allowed,
        blocked_reentry_reason=recovery_event_plan.blocked_reentry_reason,
    )


def _sandbox_execution_state(
    request: CampaignRepairBranchRequest,
) -> SandboxExecutionState:
    if request.validation_passed:
        return "sandbox_validation_passed"
    if request.validation_result_ref:
        return "sandbox_validation_failed"
    return "sandbox_validation_pending"


def _verification_state(request: CampaignRepairBranchRequest) -> VerificationState:
    if request.validation_passed:
        return "passed"
    if request.validation_result_ref:
        return "failed"
    return "pending"
