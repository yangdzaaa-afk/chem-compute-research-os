from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.repair_contracts import (
    DurableRecoveryBranchModel,
    LifecycleEventState,
    RecoveryAdmissionEventPlan,
    RecoveryAdmissionEventRequest,
    RecoveryDisposition,
    RecoveryFailureClassification,
    RecoveryRetryPolicyModel,
    ReentryDecisionModel,
    ReentryDecisionRequest,
    RepairAdmissionRecordModel,
    RepairAdmissionRequest,
    RepairAttemptModel,
    RepairAttemptRecordRequest,
    RepairState,
    RepairVerificationEvidenceModel,
)
from chem_compute_ops.repair_ops import (
    admit_repair_branch,
    plan_recovery_admission_events,
    record_reentry_decision,
    record_repair_attempt,
)
from pydantic import ValidationError

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "ops" / "repair_admission_minimal.json"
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


def test_fixture_constructs_repair_admission_attempt_and_reentry_without_forbidden_outputs() -> (
    None
):
    payload = _fixture()

    admission = admit_repair_branch(RepairAdmissionRequest(**payload["repair_admission"]))
    attempt = record_repair_attempt(RepairAttemptRecordRequest(**payload["repair_attempt"]))
    reentry = record_reentry_decision(ReentryDecisionRequest(**payload["reentry_decision"]))
    rejection = record_reentry_decision(ReentryDecisionRequest(**payload["reentry_rejection"]))

    assert isinstance(admission, RepairAdmissionRecordModel)
    assert admission.repair_admission_id == "repair.admission.parser-failure.001"
    assert admission.source_failure_ref == "failure.event.vasp-parser.001"
    assert admission.repair_state == RepairState.REPAIR_ADMITTED
    assert admission.sandbox_ref == "sandbox.local.repair.parser-failure.001"
    assert admission.admitted_scope == [
        "packages/chem_compute_vasp/src/chem_compute_vasp/fixture_replay.py",
        "packages/chem_compute_vasp/tests/test_fixture_replay.py",
    ]
    assert admission.forbidden_scope == [
        "remote runner submission",
        "claim release",
        "capability promotion",
    ]
    assert admission.authorization_ticket_ref == "authorization.ticket.local-repair.001"
    assert admission.qualification_ceiling == "fixture_replay"

    assert isinstance(attempt, RepairAttemptModel)
    assert attempt.repair_attempt_id == "repair.attempt.parser-failure.001"
    assert attempt.repair_admission_ref == admission.repair_admission_id
    assert attempt.patch_artifact_receipt_ref == "artifact.receipt.repair-patch.001"
    assert attempt.validation_command == [
        "uv",
        "run",
        "pytest",
        "packages/chem_compute_vasp/tests/test_fixture_replay.py",
        "-q",
    ]
    assert attempt.repair_state == RepairState.REPRODUCING
    assert attempt.limitations == [
        "fixture-local validation only",
        "no runner execution",
        "no claim release",
    ]

    assert isinstance(reentry, ReentryDecisionModel)
    assert reentry.reentry_decision_id == "reentry.decision.parser-failure.001"
    assert reentry.repair_attempt_ref == attempt.repair_attempt_id
    assert reentry.decision == RepairState.APPROVED_FOR_REENTRY
    assert reentry.allowed_reentry_targets == ["capability.vasp.oszicar_fixture_replay"]
    assert reentry.post_reentry_monitoring_refs == ["gate.parser-quality.vasp-oszicar"]

    assert rejection.decision == RepairState.REJECTED
    assert rejection.allowed_reentry_targets == []

    for model_payload in [
        admission.model_dump(),
        attempt.model_dump(),
        reentry.model_dump(),
        rejection.model_dump(),
    ]:
        assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(model_payload)


def test_repair_contracts_reject_unknown_state_values() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError):
        RepairAdmissionRequest(
            **(payload["repair_admission"] | {"repair_state": "mainline_repaired"})
        )
    with pytest.raises(ValidationError):
        RepairAttemptRecordRequest(
            **(payload["repair_attempt"] | {"repair_state": "mainline_repaired"})
        )
    with pytest.raises(ValidationError):
        ReentryDecisionRequest(**(payload["reentry_decision"] | {"decision": "mainline_repaired"}))


def test_admission_rejects_empty_scope_and_forbidden_scope_overlap() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="admitted_scope"):
        RepairAdmissionRequest(**(payload["repair_admission"] | {"admitted_scope": []}))

    with pytest.raises(ValidationError, match="forbidden_scope"):
        RepairAdmissionRequest(
            **(
                payload["repair_admission"]
                | {
                    "forbidden_scope": [
                        "packages/chem_compute_vasp/src/chem_compute_vasp/fixture_replay.py"
                    ]
                }
            )
        )


def test_admission_rejects_final_or_accepted_qualification_ceiling() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="qualification_ceiling"):
        RepairAdmissionRequest(
            **(payload["repair_admission"] | {"qualification_ceiling": "accepted_claim"})
        )


def test_reentry_approval_requires_explicit_target_refs() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="allowed_reentry_targets"):
        ReentryDecisionRequest(**(payload["reentry_decision"] | {"allowed_reentry_targets": []}))


def test_recovery_admission_events_require_validation_before_mainline_reentry() -> None:
    request = RecoveryAdmissionEventRequest(
        recovery_event_id="recovery.event.parser-failure.001",
        source_failure_ref="failure.event.vasp-parser.001",
        failure_classification=RecoveryFailureClassification.PROGRAM_DEFECT_SUSPECTED,
        durable_recovery_branch=_durable_recovery_branch(verified=False),
        sandbox_ref="sandbox.local.repair.parser-failure.001",
        admitted_scope=[
            "packages/chem_compute_vasp/src/chem_compute_vasp/fixture_replay.py",
            "packages/chem_compute_vasp/tests/test_fixture_replay.py",
        ],
        forbidden_scope=["claim release", "capability promotion"],
        authorization_ticket_ref="authorization.ticket.local-repair.001",
        repair_attempt_id="repair.attempt.parser-failure.001",
        patch_artifact_receipt_ref="artifact.receipt.repair-patch.001",
        validation_command=[
            "uv",
            "run",
            "pytest",
            "packages/chem_compute_vasp/tests/test_fixture_replay.py",
            "-q",
        ],
        validation_result_ref="validation.result.parser-failure.failed",
        validation_passed=False,
        requested_reentry_targets=["capability.vasp.oszicar_fixture_replay"],
        decided_by="codex",
        qualification_ceiling="fixture_replay",
    )

    rejected = plan_recovery_admission_events(request)

    assert isinstance(rejected, RecoveryAdmissionEventPlan)
    assert rejected.reentry_decision.decision == RepairState.REJECTED
    assert rejected.reentry_decision.allowed_reentry_targets == []
    assert rejected.mainline_reentry_allowed is False
    assert rejected.blocked_reentry_reason == "repair validation did not pass"
    assert rejected.emitted_event_topics == [
        "repair.admitted",
        "repair.validation_completed",
    ]
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(rejected.model_dump())

    verification = RepairVerificationEvidenceModel(
        trigger_failure_ref=request.source_failure_ref,
        repair_admission_ref="repair.admission.parser-failure.002",
        repair_attempt_ref=request.repair_attempt_id,
        patch_artifact_receipt_ref="artifact.receipt.repair-patch.001",
        rollback_plan_ref="rollback.plan.parser-failure.002",
        reproduce_evidence_refs=("evidence.reproduce.parser-failure.002",),
        focused_validation_evidence_refs=("evidence.focused.parser-failure.002",),
        contract_validation_evidence_refs=("evidence.contract.parser-failure.002",),
        validation_commands=tuple(request.validation_command),
        validation_result_ref="validation.result.parser-failure.passed",
        capability_restore_decision_ref="restore.decision.parser-failure.002",
        reentry_decision_ref="reentry.decision.parser-failure.002",
    )
    approved_request = RecoveryAdmissionEventRequest(
        **(
            request.model_dump()
            | {
                "recovery_event_id": "recovery.event.parser-failure.002",
                "validation_result_ref": verification.validation_result_ref,
                "validation_passed": True,
                "repair_verification_evidence": verification,
                "durable_recovery_branch": _durable_recovery_branch(
                    verified=True,
                    verification=verification,
                ),
            }
        )
    )
    approved = plan_recovery_admission_events(approved_request)

    assert approved.reentry_decision.decision == RepairState.APPROVED_FOR_REENTRY
    assert approved.reentry_decision.allowed_reentry_targets == [
        "capability.vasp.oszicar_fixture_replay"
    ]
    assert approved.mainline_reentry_allowed is True
    assert approved.blocked_reentry_reason is None
    assert approved.repair_verification_evidence == verification
    assert approved.repair_admission.repair_admission_id == (
        verification.repair_admission_ref
    )
    assert approved.reentry_decision.reentry_decision_id == (
        verification.reentry_decision_ref
    )

    forged = approved_request.model_copy(
        update={"source_failure_ref": "failure.event.other"}
    )
    with pytest.raises(ValidationError, match="source failure"):
        plan_recovery_admission_events(forged)


def test_recovery_admission_rejects_passed_validation_without_complete_evidence() -> (
    None
):
    with pytest.raises(ValidationError, match="complete repair verification evidence"):
        RecoveryAdmissionEventRequest(
            recovery_event_id="recovery.event.parser-failure.incomplete",
            source_failure_ref="failure.event.vasp-parser.incomplete",
            failure_classification=RecoveryFailureClassification.PARSER_FAILURE,
            durable_recovery_branch=_nonrepair_resume_branch(),
            sandbox_ref="sandbox.local.repair.parser-failure.incomplete",
            admitted_scope=["packages/chem_compute_vasp/src/chem_compute_vasp/parse.py"],
            repair_attempt_id="repair.attempt.parser-failure.incomplete",
            patch_artifact_receipt_ref="artifact.receipt.repair-patch.incomplete",
            validation_command=["pytest", "test_parser.py", "-q"],
            validation_result_ref="validation.result.parser-failure.incomplete",
            validation_passed=True,
            requested_reentry_targets=["task-node.vasp.parser"],
            decided_by="codex",
        )


def test_recovery_admission_requires_durable_recovery_branch() -> None:
    with pytest.raises(ValidationError, match="durable_recovery_branch"):
        RecoveryAdmissionEventRequest(
            recovery_event_id="recovery.event.missing-durable-branch",
            source_failure_ref="failure.event.missing-durable-branch",
            failure_classification=RecoveryFailureClassification.PARSER_FAILURE,
            sandbox_ref="sandbox.local.missing-durable-branch",
            admitted_scope=["packages/chem_compute_vasp/src/chem_compute_vasp/parse.py"],
            repair_attempt_id="repair.attempt.missing-durable-branch",
            validation_passed=False,
            decided_by="codex",
        )


def test_durable_recovery_branch_rejects_resume_without_complete_retry_refs() -> None:
    branch = _nonrepair_resume_branch()
    payload = branch.model_dump()
    payload["retry_authorization_refs"] = ()

    with pytest.raises(ValidationError, match="retry authorization refs"):
        DurableRecoveryBranchModel.model_validate(payload)


def _durable_recovery_branch(
    *,
    verified: bool,
    verification: RepairVerificationEvidenceModel | None = None,
) -> DurableRecoveryBranchModel:
    if verified and verification is None:
        raise ValueError("verified test branch requires verification evidence")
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
        failure_evidence_refs=("evidence.failure.vasp-parser.001",),
        retry_count=0,
        retry_limit=1,
        retry_limit_exceeded=False,
        retry_policy=_retry_policy(),
        repair_admission_refs=(
            (verification.repair_admission_ref,)
            if verification is not None
            else ("repair.admission.parser-failure.pending",)
        ),
        repair_attempt_refs=("repair.attempt.parser-failure.001",),
        reentry_decision_refs=(
            (verification.reentry_decision_ref,)
            if verification is not None
            else ()
        ),
        repair_verification_evidence=verification,
        allowed_to_resume=verified,
        disposition=(
            RecoveryDisposition.READY_TO_RESUME
            if verified
            else RecoveryDisposition.REPAIR_REQUIRED
        ),
        blockers=() if verified else ("repair_verification_incomplete",),
    )


def _nonrepair_resume_branch() -> DurableRecoveryBranchModel:
    return DurableRecoveryBranchModel(
        source_replay_receipt_ref="durable.replay.receipt.parser-retry.001",
        source_event_set_sha256="c" * 64,
        reconstruction_event_sha256="d" * 64,
        object_ref="task-node.vasp.parser",
        timeline_event_refs=(
            "failure.event.vasp-parser.incomplete",
            "event.node.vasp-parser.resubmitted",
        ),
        observed_state=LifecycleEventState.RUNNING,
        failure_event_refs=("failure.event.vasp-parser.incomplete",),
        failure_classifications=(RecoveryFailureClassification.PARSER_FAILURE,),
        failure_evidence_refs=("evidence.failure.vasp-parser.incomplete",),
        retry_attempt_refs=("retry.vasp-parser.001",),
        recovery_proposal_refs=("recovery.proposal.vasp-parser.001",),
        retry_authorization_refs=("authorization.receipt.vasp-parser.001",),
        retry_count=1,
        retry_limit=1,
        retry_limit_exceeded=False,
        retry_policy=_retry_policy(),
        allowed_to_resume=True,
        disposition=RecoveryDisposition.READY_TO_RESUME,
    )


def _retry_policy() -> RecoveryRetryPolicyModel:
    return RecoveryRetryPolicyModel(
        policy_ref="retry.policy.vasp-parser.001",
        policy_version="v1",
        object_ref="task-node.vasp.parser",
        retry_limit=1,
    )
