from __future__ import annotations

from chem_compute_core.repair_contracts import (
    RecoveryAdmissionEventPlan,
    RecoveryAdmissionEventRequest,
    ReentryDecisionModel,
    ReentryDecisionRequest,
    RepairAdmissionRecordModel,
    RepairAdmissionRequest,
    RepairAttemptModel,
    RepairAttemptRecordRequest,
    build_recovery_admission_event_plan,
    build_reentry_decision_record,
    build_repair_admission_record,
    build_repair_attempt_record,
)


def admit_repair_branch(request: RepairAdmissionRequest) -> RepairAdmissionRecordModel:
    return build_repair_admission_record(request)


def record_repair_attempt(request: RepairAttemptRecordRequest) -> RepairAttemptModel:
    return build_repair_attempt_record(request)


def record_reentry_decision(request: ReentryDecisionRequest) -> ReentryDecisionModel:
    return build_reentry_decision_record(request)


def plan_recovery_admission_events(
    request: RecoveryAdmissionEventRequest,
) -> RecoveryAdmissionEventPlan:
    return build_recovery_admission_event_plan(request)
