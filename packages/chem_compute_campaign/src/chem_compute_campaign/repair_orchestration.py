from __future__ import annotations

from typing import Literal

from chem_compute_core.repair_contracts import (
    RECOVERY_RECONSTRUCTION_CONTRACT_VERSION,
    DurableRecoveryBranchModel,
    RecoveryAdmissionEventPlan,
    RecoveryAdmissionEventRequest,
    RecoveryFailureClassification,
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
    model_config = ConfigDict(frozen=True, extra="forbid")

    campaign_id: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    failed_node_id: str = Field(min_length=1)
    recovery_event_id: str = Field(min_length=1)
    source_failure_ref: str = Field(min_length=1)
    failure_classification: RecoveryFailureClassification
    durable_recovery_branch: DurableRecoveryBranchModel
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

    @model_validator(mode="after")
    def validate_durable_recovery_binding(self) -> CampaignRepairBranchRequest:
        branch = self.durable_recovery_branch
        if branch.object_ref != self.failed_node_id:
            raise ValueError("durable recovery branch does not match failed node")
        if self.source_failure_ref not in branch.failure_event_refs:
            raise ValueError("source failure is absent from durable recovery branch")
        if self.failure_classification not in branch.failure_classifications:
            raise ValueError(
                "failure classification is absent from durable recovery branch"
            )
        if self.validation_passed != branch.allowed_to_resume:
            raise ValueError(
                "validation result does not match durable recovery branch reentry"
            )
        evidence = branch.repair_verification_evidence
        if self.validation_passed:
            if evidence is None or branch.blockers:
                raise ValueError(
                    "durable recovery branch lacks complete repair verification"
                )
            if evidence.repair_attempt_ref != self.repair_attempt_id:
                raise ValueError("repair attempt does not match durable recovery branch")
            if evidence.patch_artifact_receipt_ref != self.patch_artifact_receipt_ref:
                raise ValueError("repair patch does not match durable recovery branch")
            if evidence.validation_commands != self.validation_command:
                raise ValueError(
                    "validation commands do not match durable recovery branch"
                )
            if evidence.validation_result_ref != self.validation_result_ref:
                raise ValueError(
                    "validation result does not match durable recovery branch"
                )
        return self


class CampaignRepairBranchOrchestration(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    campaign_id: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    failed_node_id: str = Field(min_length=1)
    durable_recovery_contract_version: Literal[
        "chem_compute_core.durable_recovery_reconstruction.v1"
    ] = RECOVERY_RECONSTRUCTION_CONTRACT_VERSION
    durable_recovery_branch: DurableRecoveryBranchModel
    recovery_event_plan: RecoveryAdmissionEventPlan
    sandbox_execution_state: SandboxExecutionState
    verification_state: VerificationState
    mainline_reentry_allowed: bool = False
    mainline_state_replacement_allowed: bool = False
    mainline_history_preserved: Literal[True] = True
    reentry_mode: Literal["resume_only"] = "resume_only"
    blocked_reentry_reason: str | None = None

    @model_validator(mode="after")
    def validate_mainline_reentry_boundary(
        self,
    ) -> CampaignRepairBranchOrchestration:
        plan_allows_reentry = self.recovery_event_plan.mainline_reentry_allowed
        if self.mainline_state_replacement_allowed:
            raise ValueError(
                "mainline_state_replacement_allowed must remain false; "
                "repair reentry cannot replace history"
            )

        expected_reentry = (
            plan_allows_reentry and self.durable_recovery_branch.allowed_to_resume
        )
        if self.mainline_reentry_allowed != expected_reentry:
            raise ValueError(
                "mainline_reentry_allowed must match durable recovery and repair plan"
            )
        if self.durable_recovery_branch.object_ref != self.failed_node_id:
            raise ValueError("durable recovery branch does not match failed node")
        if (
            self.recovery_event_plan.repair_verification_evidence
            != self.durable_recovery_branch.repair_verification_evidence
        ):
            raise ValueError("repair plan evidence does not match durable recovery")
        return self


def orchestrate_campaign_repair_branch(
    request: CampaignRepairBranchRequest,
) -> CampaignRepairBranchOrchestration:
    request = CampaignRepairBranchRequest.model_validate_json(
        request.model_dump_json()
    )
    recovery_event_plan = build_recovery_admission_event_plan(
        RecoveryAdmissionEventRequest(
            recovery_event_id=request.recovery_event_id,
            source_failure_ref=request.source_failure_ref,
            failure_classification=request.failure_classification,
            durable_recovery_branch=request.durable_recovery_branch,
            sandbox_ref=request.sandbox_ref,
            admitted_scope=list(request.admitted_scope),
            forbidden_scope=list(request.forbidden_scope),
            authorization_ticket_ref=request.authorization_ticket_ref,
            repair_attempt_id=request.repair_attempt_id,
            patch_artifact_receipt_ref=request.patch_artifact_receipt_ref,
            validation_command=list(request.validation_command),
            validation_result_ref=request.validation_result_ref,
            validation_passed=request.validation_passed,
            repair_verification_evidence=(
                request.durable_recovery_branch.repair_verification_evidence
            ),
            requested_reentry_targets=list(request.requested_reentry_targets),
            decided_by=request.decided_by,
            qualification_ceiling=request.qualification_ceiling,
        )
    )
    sandbox_execution_state = _sandbox_execution_state(request)
    verification_state = _verification_state(request)
    mainline_reentry_allowed = (
        recovery_event_plan.mainline_reentry_allowed
        and request.durable_recovery_branch.allowed_to_resume
    )

    return CampaignRepairBranchOrchestration(
        campaign_id=request.campaign_id,
        task_graph_ref=request.task_graph_ref,
        failed_node_id=request.failed_node_id,
        durable_recovery_branch=request.durable_recovery_branch,
        recovery_event_plan=recovery_event_plan,
        sandbox_execution_state=sandbox_execution_state,
        verification_state=verification_state,
        mainline_reentry_allowed=mainline_reentry_allowed,
        mainline_state_replacement_allowed=False,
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
