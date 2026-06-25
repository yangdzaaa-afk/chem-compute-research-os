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
