from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator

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
    failure_classification: str = Field(min_length=1)
    sandbox_ref: str = Field(min_length=1)
    admitted_scope: list[str] = Field(min_length=1)
    forbidden_scope: list[str] = Field(default_factory=list)
    authorization_ticket_ref: str | None = None
    repair_attempt_id: str = Field(min_length=1)
    patch_artifact_receipt_ref: str | None = None
    validation_command: list[str] = Field(default_factory=list)
    validation_result_ref: str | None = None
    validation_passed: bool = False
    requested_reentry_targets: list[str] = Field(default_factory=list)
    decided_by: str = Field(min_length=1)
    qualification_ceiling: str = "fixture_replay"

    @model_validator(mode="after")
    def validate_recovery_boundary(self) -> RecoveryAdmissionEventRequest:
        if self.validation_passed and not self.validation_result_ref:
            raise ValueError("passed repair validation requires validation_result_ref")
        return self


class RecoveryAdmissionEventPlan(BaseModel):
    recovery_event_id: str
    failure_classification: str
    repair_admission: RepairAdmissionRecordModel
    repair_attempt: RepairAttemptModel
    reentry_decision: ReentryDecisionModel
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
    admission = build_repair_admission_record(
        RepairAdmissionRequest(
            repair_admission_id=f"repair.admission.{request.recovery_event_id}",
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
            limitations=[
                "repair validation controls reentry",
                "no claim release",
                "no final success",
            ],
        )
    )

    mainline_reentry_allowed = request.validation_passed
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
            reentry_decision_id=f"reentry.decision.{request.recovery_event_id}",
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
        repair_admission=admission,
        repair_attempt=attempt,
        reentry_decision=reentry,
        emitted_event_topics=emitted_event_topics,
        mainline_reentry_allowed=mainline_reentry_allowed,
        blocked_reentry_reason=blocked_reentry_reason,
    )
