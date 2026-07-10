from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.repair_contracts import (
    RecoveryAdmissionEventPlan,
    RecoveryAdmissionEventRequest,
    ReentryDecisionModel,
    ReentryDecisionRequest,
    RepairAdmissionRecordModel,
    RepairAdmissionRequest,
    RepairAttemptModel,
    RepairAttemptRecordRequest,
    RepairState,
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
        failure_classification="parser_replay_failed",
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

    approved = plan_recovery_admission_events(
        request.model_copy(
            update={
                "recovery_event_id": "recovery.event.parser-failure.002",
                "validation_result_ref": "validation.result.parser-failure.passed",
                "validation_passed": True,
            }
        )
    )

    assert approved.reentry_decision.decision == RepairState.APPROVED_FOR_REENTRY
    assert approved.reentry_decision.allowed_reentry_targets == [
        "capability.vasp.oszicar_fixture_replay"
    ]
    assert approved.mainline_reentry_allowed is True
    assert approved.blocked_reentry_reason is None
