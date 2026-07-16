from __future__ import annotations

from enum import StrEnum
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.lifecycle_events import LifecycleEventState

RECOVERY_RECONSTRUCTION_CONTRACT_VERSION: Final[
    Literal["chem_compute_core.durable_recovery_reconstruction.v1"]
] = (
    "chem_compute_core.durable_recovery_reconstruction.v1"
)

LOCAL_REPAIR_QUALIFICATION_CEILINGS = {
    "dry_run",
    "fixture_replay",
    "parser_replay",
    "local_preview",
}


class QualificationBoundaryError(ValueError):
    pass


class ForbiddenSideEffectError(RuntimeError):
    pass


class RepairState(StrEnum):
    REPAIR_ADMITTED = "repair_admitted"
    REPRODUCING = "reproducing"
    APPROVED_FOR_REENTRY = "approved_for_reentry"
    REJECTED = "rejected"


class RecoveryFailureClassification(StrEnum):
    INPUT_FAILURE = "input_failure"
    SOURCE_FAILURE = "source_failure"
    STRUCTURE_PREPARATION_FAILURE = "structure_preparation_failure"
    GATE_BLOCKED = "gate_blocked"
    REMOTE_UNREACHABLE = "remote_unreachable"
    SCHEDULER_FAILURE = "scheduler_failure"
    PARSER_FAILURE = "parser_failure"
    ANALYSIS_FAILURE = "analysis_failure"
    RESULT_QUALIFICATION_FAILURE = "result_qualification_failure"
    CAPABILITY_MISMATCH = "capability_mismatch"
    PROGRAM_DEFECT_SUSPECTED = "program_defect_suspected"
    TIMEOUT = "timeout"


class RecoveryDisposition(StrEnum):
    FAILED_BLOCKED = "failed_blocked"
    CANCELLED_BLOCKED = "cancelled_blocked"
    RETRY_BLOCKED = "retry_blocked"
    RETRY_EXHAUSTED = "retry_exhausted"
    REPAIR_REQUIRED = "repair_required"
    READY_TO_RESUME = "ready_to_resume"
    COMPLETED_VERIFIED = "completed_verified"


class RecoveryRetryPolicyModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_ref: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    object_ref: str = Field(min_length=1)
    retry_limit: int = Field(ge=0)
    requires_fresh_authorization: Literal[True] = True


class RepairVerificationEvidenceModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    trigger_failure_ref: str = Field(min_length=1)
    repair_admission_ref: str = Field(min_length=1)
    repair_attempt_ref: str = Field(min_length=1)
    patch_artifact_receipt_ref: str = Field(min_length=1)
    rollback_plan_ref: str = Field(min_length=1)
    reproduce_evidence_refs: tuple[str, ...] = Field(min_length=1)
    focused_validation_evidence_refs: tuple[str, ...] = Field(min_length=1)
    contract_validation_evidence_refs: tuple[str, ...] = Field(min_length=1)
    validation_commands: tuple[str, ...] = Field(min_length=1)
    validation_result_ref: str = Field(min_length=1)
    capability_restore_decision_ref: str = Field(min_length=1)
    reentry_decision_ref: str = Field(min_length=1)
    validation_passed: Literal[True] = True
    allowed_to_resume: Literal[True] = True

    @model_validator(mode="after")
    def validate_evidence_refs(self) -> RepairVerificationEvidenceModel:
        for field_name in (
            "reproduce_evidence_refs",
            "focused_validation_evidence_refs",
            "contract_validation_evidence_refs",
        ):
            _validate_unique_non_empty_values(field_name, getattr(self, field_name))
        _validate_unique_non_empty_values("validation_commands", self.validation_commands)
        return self


class DurableRecoveryBranchModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal[
        "chem_compute_core.durable_recovery_reconstruction.v1"
    ] = RECOVERY_RECONSTRUCTION_CONTRACT_VERSION
    source_replay_receipt_ref: str = Field(min_length=1)
    source_event_set_sha256: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    reconstruction_event_sha256: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    object_ref: str = Field(min_length=1)
    timeline_event_refs: tuple[str, ...] = Field(min_length=1)
    observed_state: LifecycleEventState
    failure_event_refs: tuple[str, ...] = ()
    failure_classifications: tuple[RecoveryFailureClassification, ...] = ()
    failure_evidence_refs: tuple[str, ...] = ()
    cancellation_event_refs: tuple[str, ...] = ()
    retry_attempt_refs: tuple[str, ...] = ()
    recovery_proposal_refs: tuple[str, ...] = ()
    retry_authorization_refs: tuple[str, ...] = ()
    repair_admission_refs: tuple[str, ...] = ()
    repair_attempt_refs: tuple[str, ...] = ()
    reentry_decision_refs: tuple[str, ...] = ()
    retry_count: int = Field(ge=0)
    retry_limit: int = Field(ge=0)
    retry_limit_exceeded: bool
    retry_policy: RecoveryRetryPolicyModel | None = None
    repair_verification_evidence: RepairVerificationEvidenceModel | None = None
    completion_evidence_refs: tuple[str, ...] = ()
    completion_observed: bool = False
    allowed_to_resume: bool = False
    completion_admissible: bool = False
    disposition: RecoveryDisposition
    blockers: tuple[str, ...] = ()
    historical_failure_preserved: Literal[True] = True
    mainline_state_replacement_allowed: Literal[False] = False
    read_only: Literal[True] = True
    side_effects_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_recovery_boundary(self) -> DurableRecoveryBranchModel:
        if not self.failure_event_refs and not self.cancellation_event_refs:
            raise ValueError("recovery branches require a failure or cancellation event")
        if self.retry_count < len(self.retry_attempt_refs):
            raise ValueError("retry_count cannot be lower than identified retry attempts")
        if self.retry_limit_exceeded != (self.retry_count > self.retry_limit):
            raise ValueError("retry_limit_exceeded must match retry_count and retry_limit")
        if self.retry_policy is not None:
            if self.retry_policy.object_ref != self.object_ref:
                raise ValueError("retry policy object ref must match recovery branch")
            if self.retry_policy.retry_limit != self.retry_limit:
                raise ValueError("retry policy limit must match recovery branch")
        if self.allowed_to_resume and self.retry_policy is None:
            raise ValueError("allowed recovery requires a versioned retry policy")
        if self.completion_observed != (
            self.observed_state == LifecycleEventState.COMPLETED
        ):
            raise ValueError("completion_observed must match the observed lifecycle state")
        if self.allowed_to_resume and self.blockers:
            raise ValueError("blocked recovery branches cannot be allowed to resume")
        if self.allowed_to_resume:
            if self.failure_event_refs and not self.failure_classifications:
                raise ValueError("allowed recovery requires failure classifications")
            if self.failure_event_refs and not self.failure_evidence_refs:
                raise ValueError("allowed recovery requires failure evidence refs")
            if self.retry_count:
                if len(self.retry_attempt_refs) != self.retry_count:
                    raise ValueError(
                        "allowed recovery requires one retry attempt ref per retry"
                    )
                if len(self.recovery_proposal_refs) != self.retry_count:
                    raise ValueError(
                        "allowed recovery requires one recovery proposal ref per retry"
                    )
                if len(self.retry_authorization_refs) != self.retry_count:
                    raise ValueError(
                        "allowed recovery requires one retry authorization refs entry "
                        "per retry"
                    )
            elif self.repair_verification_evidence is None:
                raise ValueError(
                    "allowed recovery requires a retry attempt or repair verification"
                )
            if self.disposition not in {
                RecoveryDisposition.READY_TO_RESUME,
                RecoveryDisposition.COMPLETED_VERIFIED,
            }:
                raise ValueError(
                    "allowed recovery requires a resumable or verified disposition"
                )
        elif self.disposition in {
            RecoveryDisposition.READY_TO_RESUME,
            RecoveryDisposition.COMPLETED_VERIFIED,
        }:
            raise ValueError("blocked recovery cannot use a resumable disposition")
        if self.completion_admissible:
            if not self.completion_observed or not self.allowed_to_resume:
                raise ValueError(
                    "completion admission requires observed completion and allowed resume"
                )
            if not self.completion_evidence_refs:
                raise ValueError("completion admission requires completion evidence refs")
            if self.disposition != RecoveryDisposition.COMPLETED_VERIFIED:
                raise ValueError(
                    "admissible completion must use completed_verified disposition"
                )
        if (
            RecoveryFailureClassification.PROGRAM_DEFECT_SUSPECTED
            in self.failure_classifications
            and self.allowed_to_resume
            and self.repair_verification_evidence is None
        ):
            raise ValueError("program defect reentry requires repair verification evidence")
        if self.repair_verification_evidence is not None:
            if (
                self.repair_verification_evidence.trigger_failure_ref
                not in self.failure_event_refs
            ):
                raise ValueError(
                    "repair verification must cite a reconstructed failure event"
                )
            if (
                self.repair_verification_evidence.repair_admission_ref
                not in self.repair_admission_refs
            ):
                raise ValueError(
                    "repair verification must cite a reconstructed admission"
                )
            if (
                self.repair_verification_evidence.repair_attempt_ref
                not in self.repair_attempt_refs
            ):
                raise ValueError(
                    "repair verification must cite a reconstructed repair attempt"
                )
            if (
                self.repair_verification_evidence.reentry_decision_ref
                not in self.reentry_decision_refs
            ):
                raise ValueError(
                    "repair verification must cite a reconstructed reentry decision"
                )
        for field_name in (
            "timeline_event_refs",
            "failure_event_refs",
            "failure_evidence_refs",
            "cancellation_event_refs",
            "retry_attempt_refs",
            "recovery_proposal_refs",
            "retry_authorization_refs",
            "repair_admission_refs",
            "repair_attempt_refs",
            "reentry_decision_refs",
            "completion_evidence_refs",
            "blockers",
        ):
            _validate_unique_non_empty_values(field_name, getattr(self, field_name))
        return self


class RepairAdmissionRequest(BaseModel):
    repair_admission_id: str = Field(min_length=1)
    source_failure_ref: str = Field(min_length=1)
    repair_state: RepairState = RepairState.REPAIR_ADMITTED
    sandbox_ref: str = Field(min_length=1)
    admitted_scope: list[str] = Field(min_length=1)
    forbidden_scope: list[str] = Field(default_factory=list)
    authorization_ticket_ref: str | None = None
    qualification_ceiling: str = "fixture_replay"

    @field_validator("qualification_ceiling")
    @classmethod
    def validate_qualification_ceiling(cls, qualification_ceiling: str) -> str:
        if qualification_ceiling not in LOCAL_REPAIR_QUALIFICATION_CEILINGS:
            raise ValueError("qualification_ceiling exceeds local repair boundary")
        return qualification_ceiling

    @model_validator(mode="after")
    def validate_admission_boundary(self) -> RepairAdmissionRequest:
        if self.repair_state != RepairState.REPAIR_ADMITTED:
            raise ValueError("repair admission records must use repair_admitted state")

        admitted = set(self.admitted_scope)
        forbidden = set(self.forbidden_scope)
        overlap = admitted & forbidden
        if overlap:
            raise ValueError(
                "forbidden_scope cannot overlap admitted_scope: " + ", ".join(sorted(overlap))
            )
        return self


class RepairAdmissionRecordModel(RepairAdmissionRequest):
    pass


class RepairAttemptRecordRequest(BaseModel):
    repair_attempt_id: str = Field(min_length=1)
    repair_admission_ref: str = Field(min_length=1)
    patch_artifact_receipt_ref: str | None = None
    validation_command: list[str] = Field(default_factory=list)
    validation_result_ref: str | None = None
    rollback_plan_ref: str | None = None
    reproduce_evidence_refs: list[str] = Field(default_factory=list)
    focused_validation_evidence_refs: list[str] = Field(default_factory=list)
    contract_validation_evidence_refs: list[str] = Field(default_factory=list)
    capability_restore_decision_ref: str | None = None
    repair_state: RepairState = RepairState.REPRODUCING
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_attempt_state(self) -> RepairAttemptRecordRequest:
        if self.repair_state != RepairState.REPRODUCING:
            raise ValueError("repair attempt records must use reproducing state")
        return self


class RepairAttemptModel(RepairAttemptRecordRequest):
    pass


class ReentryDecisionRequest(BaseModel):
    reentry_decision_id: str = Field(min_length=1)
    repair_attempt_ref: str = Field(min_length=1)
    decision: RepairState
    decided_by: str = Field(min_length=1)
    decision_reason: str = Field(min_length=1)
    allowed_reentry_targets: list[str] = Field(default_factory=list)
    post_reentry_monitoring_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_reentry_decision_boundary(self) -> ReentryDecisionRequest:
        if self.decision not in {
            RepairState.APPROVED_FOR_REENTRY,
            RepairState.REJECTED,
        }:
            raise ValueError("decision must be approved_for_reentry or rejected")

        if self.decision == RepairState.APPROVED_FOR_REENTRY and not self.allowed_reentry_targets:
            raise ValueError("allowed_reentry_targets are required for approved reentry")
        return self


class ReentryDecisionModel(ReentryDecisionRequest):
    pass


class RecoveryAdmissionEventRequest(BaseModel):
    recovery_event_id: str = Field(min_length=1)
    source_failure_ref: str = Field(min_length=1)
    failure_classification: RecoveryFailureClassification
    durable_recovery_branch: DurableRecoveryBranchModel
    sandbox_ref: str = Field(min_length=1)
    admitted_scope: list[str] = Field(min_length=1)
    forbidden_scope: list[str] = Field(default_factory=list)
    authorization_ticket_ref: str | None = None
    repair_attempt_id: str = Field(min_length=1)
    patch_artifact_receipt_ref: str | None = None
    validation_command: list[str] = Field(default_factory=list)
    validation_result_ref: str | None = None
    validation_passed: bool = False
    repair_verification_evidence: RepairVerificationEvidenceModel | None = None
    requested_reentry_targets: list[str] = Field(default_factory=list)
    decided_by: str = Field(min_length=1)
    qualification_ceiling: str = "fixture_replay"

    @model_validator(mode="after")
    def validate_recovery_boundary(self) -> RecoveryAdmissionEventRequest:
        branch = self.durable_recovery_branch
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
        if self.validation_passed and not self.validation_result_ref:
            raise ValueError("passed repair validation requires validation_result_ref")
        if self.validation_passed and self.repair_verification_evidence is None:
            raise ValueError(
                "passed repair validation requires complete repair verification evidence"
            )
        evidence = self.repair_verification_evidence
        if evidence is not None:
            if not self.validation_passed:
                raise ValueError(
                    "repair verification evidence cannot accompany failed validation"
                )
            if evidence.trigger_failure_ref != self.source_failure_ref:
                raise ValueError("repair verification trigger failure does not match request")
            if evidence.repair_attempt_ref != self.repair_attempt_id:
                raise ValueError("repair verification attempt does not match request")
            if evidence.patch_artifact_receipt_ref != self.patch_artifact_receipt_ref:
                raise ValueError("repair verification patch does not match request")
            if evidence.validation_result_ref != self.validation_result_ref:
                raise ValueError("repair verification result does not match request")
            if evidence.validation_commands != tuple(self.validation_command):
                raise ValueError("repair verification commands do not match request")
            if evidence != branch.repair_verification_evidence:
                raise ValueError(
                    "repair verification evidence does not match durable recovery branch"
                )
        return self


class RecoveryAdmissionEventPlan(BaseModel):
    recovery_event_id: str
    failure_classification: RecoveryFailureClassification
    durable_recovery_branch: DurableRecoveryBranchModel
    repair_admission: RepairAdmissionRecordModel
    repair_attempt: RepairAttemptModel
    reentry_decision: ReentryDecisionModel
    repair_verification_evidence: RepairVerificationEvidenceModel | None = None
    emitted_event_topics: list[str]
    mainline_reentry_allowed: bool = False
    blocked_reentry_reason: str | None = None


def build_repair_admission_record(
    request: RepairAdmissionRequest,
) -> RepairAdmissionRecordModel:
    return RepairAdmissionRecordModel(**request.model_dump())


def build_repair_attempt_record(
    request: RepairAttemptRecordRequest,
) -> RepairAttemptModel:
    return RepairAttemptModel(**request.model_dump())


def build_reentry_decision_record(
    request: ReentryDecisionRequest,
) -> ReentryDecisionModel:
    return ReentryDecisionModel(**request.model_dump())


def build_recovery_admission_event_plan(
    request: RecoveryAdmissionEventRequest,
) -> RecoveryAdmissionEventPlan:
    request = RecoveryAdmissionEventRequest.model_validate_json(
        request.model_dump_json()
    )
    verification = request.repair_verification_evidence
    admission = build_repair_admission_record(
        RepairAdmissionRequest(
            repair_admission_id=(
                verification.repair_admission_ref
                if verification is not None
                else f"repair.admission.{request.recovery_event_id}"
            ),
            source_failure_ref=request.source_failure_ref,
            sandbox_ref=request.sandbox_ref,
            admitted_scope=list(request.admitted_scope),
            forbidden_scope=list(request.forbidden_scope),
            authorization_ticket_ref=request.authorization_ticket_ref,
            qualification_ceiling=request.qualification_ceiling,
        )
    )
    attempt = build_repair_attempt_record(
        RepairAttemptRecordRequest(
            repair_attempt_id=request.repair_attempt_id,
            repair_admission_ref=admission.repair_admission_id,
            patch_artifact_receipt_ref=request.patch_artifact_receipt_ref,
            validation_command=list(request.validation_command),
            validation_result_ref=request.validation_result_ref,
            rollback_plan_ref=(
                verification.rollback_plan_ref if verification is not None else None
            ),
            reproduce_evidence_refs=(
                list(verification.reproduce_evidence_refs)
                if verification is not None
                else []
            ),
            focused_validation_evidence_refs=(
                list(verification.focused_validation_evidence_refs)
                if verification is not None
                else []
            ),
            contract_validation_evidence_refs=(
                list(verification.contract_validation_evidence_refs)
                if verification is not None
                else []
            ),
            capability_restore_decision_ref=(
                verification.capability_restore_decision_ref
                if verification is not None
                else None
            ),
            limitations=[
                "repair validation controls reentry",
                "no claim release",
                "no final success",
            ],
        )
    )

    mainline_reentry_allowed = request.validation_passed and verification is not None
    blocked_reentry_reason = None
    if mainline_reentry_allowed:
        decision = RepairState.APPROVED_FOR_REENTRY
        allowed_reentry_targets = list(request.requested_reentry_targets)
        decision_reason = "repair validation passed"
    else:
        decision = RepairState.REJECTED
        allowed_reentry_targets = []
        decision_reason = "repair validation did not pass"
        blocked_reentry_reason = decision_reason

    reentry = build_reentry_decision_record(
        ReentryDecisionRequest(
            reentry_decision_id=(
                verification.reentry_decision_ref
                if verification is not None
                else f"reentry.decision.{request.recovery_event_id}"
            ),
            repair_attempt_ref=attempt.repair_attempt_id,
            decision=decision,
            decided_by=request.decided_by,
            decision_reason=decision_reason,
            allowed_reentry_targets=allowed_reentry_targets,
            post_reentry_monitoring_refs=[],
        )
    )
    emitted_event_topics = ["repair.admitted"]
    if request.validation_result_ref:
        emitted_event_topics.append("repair.validation_completed")

    return RecoveryAdmissionEventPlan(
        recovery_event_id=request.recovery_event_id,
        failure_classification=request.failure_classification,
        durable_recovery_branch=request.durable_recovery_branch,
        repair_admission=admission,
        repair_attempt=attempt,
        reentry_decision=reentry,
        repair_verification_evidence=verification,
        emitted_event_topics=emitted_event_topics,
        mainline_reentry_allowed=mainline_reentry_allowed,
        blocked_reentry_reason=blocked_reentry_reason,
    )


def _validate_unique_non_empty_values(
    field_name: str,
    values: tuple[str, ...],
) -> None:
    if any(not value.strip() for value in values):
        raise ValueError(f"{field_name} cannot contain empty values")
    if len(values) != len(set(values)):
        raise ValueError(f"{field_name} must contain unique values")
