from __future__ import annotations

from collections.abc import Mapping

from chem_compute_core import (
    RECOVERY_RECONSTRUCTION_CONTRACT_VERSION,
    LifecycleEventEnvelopeCreate,
    LifecycleEventEnvelopeModel,
    LifecycleEventState,
    LifecycleEventStream,
    LifecycleEventTopic,
    LifecycleObjectKind,
    RecoveryDisposition,
    RecoveryFailureClassification,
    RecoveryRetryPolicyModel,
    build_lifecycle_event_envelope,
)
from chem_compute_ops import (
    DurableRecoveryReconstructionRequest,
    reconstruct_durable_recovery_state,
)


def test_reconstruction_blocks_silent_completion_without_classification_or_evidence() -> (
    None
):
    prior: list[LifecycleEventEnvelopeModel] = []
    events = [
        _event(
            prior,
            event_id="event.node.alpha.failed",
            object_ref="node.alpha",
            lifecycle_state=LifecycleEventState.FAILED,
            sequence_number=1,
        ),
        _event(
            prior,
            event_id="event.node.alpha.completed",
            object_ref="node.alpha",
            lifecycle_state=LifecycleEventState.COMPLETED,
            sequence_number=2,
            topic=LifecycleEventTopic.NODE_COLLECTED,
        ),
    ]

    reconstruction = reconstruct_durable_recovery_state(
        _request(events, retry_limits={"node.alpha": 1})
    )
    branch = reconstruction.branches["node.alpha"]

    assert reconstruction.contract_version == RECOVERY_RECONSTRUCTION_CONTRACT_VERSION
    assert branch.observed_state == LifecycleEventState.COMPLETED
    assert branch.failure_event_refs == ("event.node.alpha.failed",)
    assert branch.failure_classifications == ()
    assert branch.retry_count == 1
    assert branch.retry_limit == 1
    assert branch.completion_observed is True
    assert branch.completion_admissible is False
    assert branch.allowed_to_resume is False
    assert branch.disposition == RecoveryDisposition.RETRY_BLOCKED
    assert branch.mainline_state_replacement_allowed is False
    assert branch.historical_failure_preserved is True
    assert set(branch.blockers) >= {
        "missing_failure_classification:event.node.alpha.failed",
        "missing_failure_evidence_refs:event.node.alpha.failed",
        "missing_retry_attempt_ref:event.node.alpha.completed",
        "missing_recovery_proposal_ref:event.node.alpha.completed",
        "missing_retry_authorization_ref:event.node.alpha.completed",
        "missing_completion_evidence_refs:event.node.alpha.completed",
        "completion_not_admissible",
    }
    assert reconstruction.replay_reduction.object_markers["node.alpha"] == [
        "failed",
        "retried",
        "completion_observed",
    ]
    assert reconstruction.read_only is True
    assert reconstruction.side_effects_performed is False


def test_reconstruction_enforces_retry_limit_and_cancelled_resume_evidence() -> None:
    prior: list[LifecycleEventEnvelopeModel] = []
    events = [
        _failure(
            prior,
            event_id="event.node.retry.failed.1",
            object_ref="node.retry",
            sequence_number=1,
            classification=RecoveryFailureClassification.SCHEDULER_FAILURE,
        ),
        _retry_event(
            prior,
            event_id="event.node.retry.submitted.1",
            object_ref="node.retry",
            sequence_number=2,
            attempt_ref="retry.node.retry.1",
        ),
        _failure(
            prior,
            event_id="event.node.retry.failed.2",
            object_ref="node.retry",
            sequence_number=3,
            classification=RecoveryFailureClassification.SCHEDULER_FAILURE,
        ),
        _retry_event(
            prior,
            event_id="event.node.retry.submitted.2",
            object_ref="node.retry",
            sequence_number=4,
            attempt_ref="retry.node.retry.2",
        ),
        _event(
            prior,
            event_id="event.node.retry.completed",
            object_ref="node.retry",
            lifecycle_state=LifecycleEventState.COMPLETED,
            sequence_number=5,
            topic=LifecycleEventTopic.NODE_COLLECTED,
            payload_summary={
                "retry_attempt_ref": "retry.node.retry.2",
                "completion_evidence_refs": ["evidence.node.retry.completed"],
            },
        ),
        _event(
            prior,
            event_id="event.node.cancel.cancelled",
            object_ref="node.cancel",
            lifecycle_state=LifecycleEventState.CANCELLED,
            sequence_number=1,
        ),
        _event(
            prior,
            event_id="event.node.cancel.running",
            object_ref="node.cancel",
            lifecycle_state=LifecycleEventState.RUNNING,
            sequence_number=2,
        ),
    ]

    reconstruction = reconstruct_durable_recovery_state(
        _request(
            events,
            retry_limits={
                "node.retry": 1,
                "node.cancel": 1,
            },
        )
    )

    retried = reconstruction.branches["node.retry"]
    assert retried.retry_count == 2
    assert retried.retry_limit_exceeded is True
    assert retried.completion_admissible is False
    assert retried.disposition == RecoveryDisposition.RETRY_EXHAUSTED
    assert "retry_limit_exceeded:2>1" in retried.blockers

    cancelled = reconstruction.branches["node.cancel"]
    assert cancelled.cancellation_event_refs == ("event.node.cancel.cancelled",)
    assert cancelled.retry_count == 1
    assert cancelled.allowed_to_resume is False
    assert cancelled.disposition == RecoveryDisposition.CANCELLED_BLOCKED
    assert set(cancelled.blockers) >= {
        "missing_retry_attempt_ref:event.node.cancel.running",
        "missing_recovery_proposal_ref:event.node.cancel.running",
        "missing_retry_authorization_ref:event.node.cancel.running",
    }


def test_reconstruction_allows_authorized_resume_after_cancellation() -> None:
    prior: list[LifecycleEventEnvelopeModel] = []
    events = [
        _event(
            prior,
            event_id="event.node.cancel-authorized.cancelled",
            object_ref="node.cancel-authorized",
            lifecycle_state=LifecycleEventState.CANCELLED,
            sequence_number=1,
        ),
        _retry_event(
            prior,
            event_id="event.node.cancel-authorized.resubmitted",
            object_ref="node.cancel-authorized",
            sequence_number=2,
            attempt_ref="retry.node.cancel-authorized.1",
        ),
    ]

    reconstruction = reconstruct_durable_recovery_state(
        _request(events, retry_limits={"node.cancel-authorized": 1})
    )
    branch = reconstruction.branches["node.cancel-authorized"]

    assert branch.allowed_to_resume is True
    assert branch.disposition == RecoveryDisposition.READY_TO_RESUME
    assert branch.blockers == ()


def test_reconstruction_blocks_reused_retry_and_authorization_refs() -> None:
    prior: list[LifecycleEventEnvelopeModel] = []
    events = [
        _failure(
            prior,
            event_id="event.node.reused.failed.1",
            object_ref="node.reused",
            sequence_number=1,
            classification=RecoveryFailureClassification.SCHEDULER_FAILURE,
        ),
        _retry_event(
            prior,
            event_id="event.node.reused.submitted.1",
            object_ref="node.reused",
            sequence_number=2,
            attempt_ref="retry.node.reused.same",
        ),
        _failure(
            prior,
            event_id="event.node.reused.failed.2",
            object_ref="node.reused",
            sequence_number=3,
            classification=RecoveryFailureClassification.SCHEDULER_FAILURE,
        ),
        _retry_event(
            prior,
            event_id="event.node.reused.submitted.2",
            object_ref="node.reused",
            sequence_number=4,
            attempt_ref="retry.node.reused.same",
        ),
    ]

    reconstruction = reconstruct_durable_recovery_state(
        _request(events, retry_limits={"node.reused": 2})
    )
    branch = reconstruction.branches["node.reused"]

    assert branch.allowed_to_resume is False
    assert set(branch.blockers) >= {
        "duplicate_retry_attempt_ref:retry.node.reused.same",
        "duplicate_recovery_proposal_ref:recovery.proposal.retry.node.reused.same",
        (
            "duplicate_retry_authorization_ref:"
            "authorization.receipt.retry.node.reused.same"
        ),
    }


def test_reconstruction_rejects_incomplete_program_repair_evidence() -> None:
    events = _program_repair_events(contract_evidence_refs=[])

    reconstruction = reconstruct_durable_recovery_state(
        _request(events, retry_limits={"node.repair": 1})
    )
    branch = reconstruction.branches["node.repair"]

    assert branch.repair_verification_evidence is None
    assert branch.allowed_to_resume is False
    assert branch.completion_admissible is False
    assert branch.disposition == RecoveryDisposition.REPAIR_REQUIRED
    assert set(branch.blockers) >= {
        "missing_contract_validation_evidence_refs:event.repair.validation",
        "repair_verification_incomplete",
        "completion_not_admissible",
    }


def test_reconstruction_admits_verified_repair_without_replacing_failure_history() -> (
    None
):
    events = _program_repair_events(
        contract_evidence_refs=["evidence.repair.contract-regression"]
    )

    reconstruction = reconstruct_durable_recovery_state(
        _request(events, retry_limits={"node.repair": 1})
    )
    branch = reconstruction.branches["node.repair"]
    evidence = branch.repair_verification_evidence

    assert branch.failure_classifications == (
        RecoveryFailureClassification.PROGRAM_DEFECT_SUSPECTED,
    )
    assert branch.failure_event_refs == ("event.node.repair.failed",)
    assert branch.retry_count == 1
    assert branch.retry_limit_exceeded is False
    assert branch.retry_policy is not None
    assert branch.retry_policy.policy_ref == "retry.policy.node.repair"
    assert branch.retry_policy.policy_version == "v1"
    assert branch.source_replay_receipt_ref == "durable.replay.receipt.test.001"
    assert branch.source_event_set_sha256 == "a" * 64
    assert len(branch.reconstruction_event_sha256) == 64
    assert branch.allowed_to_resume is True
    assert branch.completion_admissible is True
    assert branch.disposition == RecoveryDisposition.COMPLETED_VERIFIED
    assert branch.blockers == ()
    assert branch.historical_failure_preserved is True
    assert branch.mainline_state_replacement_allowed is False
    assert evidence is not None
    assert evidence.trigger_failure_ref == "event.node.repair.failed"
    assert evidence.repair_admission_ref == "repair.admission.node.repair.001"
    assert evidence.repair_attempt_ref == "repair.attempt.node.repair.001"
    assert evidence.patch_artifact_receipt_ref == "artifact.repair.patch.001"
    assert evidence.reproduce_evidence_refs == ("evidence.repair.reproduce",)
    assert evidence.focused_validation_evidence_refs == (
        "evidence.repair.focused-fix",
    )
    assert evidence.contract_validation_evidence_refs == (
        "evidence.repair.contract-regression",
    )
    assert evidence.capability_restore_decision_ref == "restore.decision.node.repair.001"
    assert evidence.reentry_decision_ref == "reentry.decision.node.repair.001"
    assert branch.completion_evidence_refs == ("evidence.node.repair.completed",)
    assert reconstruction.replay_reduction.object_markers["node.repair"] == [
        "failed",
        "retried",
        "completion_observed",
    ]


def test_reconstruction_binds_reentry_decision_to_resume_and_completion_events() -> (
    None
):
    events = _program_repair_events(
        contract_evidence_refs=["evidence.repair.contract-regression"],
        retry_reentry_decision_ref=None,
        completion_reentry_decision_ref="reentry.decision.other-repair",
    )

    reconstruction = reconstruct_durable_recovery_state(
        _request(events, retry_limits={"node.repair": 1})
    )
    branch = reconstruction.branches["node.repair"]

    assert branch.allowed_to_resume is False
    assert branch.completion_admissible is False
    assert branch.disposition == RecoveryDisposition.REPAIR_REQUIRED
    assert set(branch.blockers) >= {
        "missing_reentry_decision_ref:event.node.repair.resubmitted",
        "completion_reentry_decision_mismatch:event.node.repair.completed",
        "completion_not_admissible",
    }


def _request(
    events: list[LifecycleEventEnvelopeModel],
    *,
    retry_limits: dict[str, int],
) -> DurableRecoveryReconstructionRequest:
    return DurableRecoveryReconstructionRequest(
        reconstruction_id="recovery.reconstruction.test.001",
        replay_id="replay.recovery.test.001",
        source_replay_receipt_ref="durable.replay.receipt.test.001",
        source_event_set_sha256="a" * 64,
        events=tuple(events),
        authoritative_state_refs=("state.authority.test",),
        artifact_receipt_refs=("artifact.lifecycle.test",),
        retry_policies={
            object_ref: RecoveryRetryPolicyModel(
                policy_ref=f"retry.policy.{object_ref}",
                policy_version="v1",
                object_ref=object_ref,
                retry_limit=retry_limit,
            )
            for object_ref, retry_limit in retry_limits.items()
        },
    )


def _failure(
    prior: list[LifecycleEventEnvelopeModel],
    *,
    event_id: str,
    object_ref: str,
    sequence_number: int,
    classification: RecoveryFailureClassification,
) -> LifecycleEventEnvelopeModel:
    return _event(
        prior,
        event_id=event_id,
        object_ref=object_ref,
        lifecycle_state=LifecycleEventState.FAILED,
        sequence_number=sequence_number,
        payload_summary={
            "failure_classification": classification.value,
            "failure_evidence_refs": [f"evidence.{event_id}"],
        },
    )


def _retry_event(
    prior: list[LifecycleEventEnvelopeModel],
    *,
    event_id: str,
    object_ref: str,
    sequence_number: int,
    attempt_ref: str,
) -> LifecycleEventEnvelopeModel:
    return _event(
        prior,
        event_id=event_id,
        object_ref=object_ref,
        lifecycle_state=LifecycleEventState.SUBMITTED,
        sequence_number=sequence_number,
        topic=LifecycleEventTopic.NODE_SUBMITTED,
        payload_summary={
            "retry_attempt_ref": attempt_ref,
            "recovery_proposal_ref": f"recovery.proposal.{attempt_ref}",
            "retry_authorization_ref": f"authorization.receipt.{attempt_ref}",
        },
    )


def _program_repair_events(
    *,
    contract_evidence_refs: list[str],
    retry_reentry_decision_ref: str | None = "reentry.decision.node.repair.001",
    completion_reentry_decision_ref: str | None = (
        "reentry.decision.node.repair.001"
    ),
) -> list[LifecycleEventEnvelopeModel]:
    prior: list[LifecycleEventEnvelopeModel] = []
    return [
        _failure(
            prior,
            event_id="event.node.repair.failed",
            object_ref="node.repair",
            sequence_number=1,
            classification=RecoveryFailureClassification.PROGRAM_DEFECT_SUSPECTED,
        ),
        _event(
            prior,
            event_id="event.repair.admitted",
            object_ref="repair.attempt.node.repair.001",
            lifecycle_state=LifecycleEventState.CREATED,
            sequence_number=1,
            stream=LifecycleEventStream.REPAIR,
            topic=LifecycleEventTopic.REPAIR_ADMITTED,
            object_kind=LifecycleObjectKind.REPAIR_ATTEMPT,
            payload_summary={
                "mainline_object_ref": "node.repair",
                "trigger_failure_ref": "event.node.repair.failed",
                "repair_admission_ref": "repair.admission.node.repair.001",
            },
        ),
        _event(
            prior,
            event_id="event.repair.validation",
            object_ref="repair.attempt.node.repair.001",
            lifecycle_state=LifecycleEventState.COMPLETED,
            sequence_number=2,
            stream=LifecycleEventStream.REPAIR,
            topic=LifecycleEventTopic.REPAIR_VALIDATION_COMPLETED,
            object_kind=LifecycleObjectKind.REPAIR_ATTEMPT,
            payload_summary={
                "mainline_object_ref": "node.repair",
                "trigger_failure_ref": "event.node.repair.failed",
                "repair_admission_ref": "repair.admission.node.repair.001",
                "repair_attempt_ref": "repair.attempt.node.repair.001",
                "patch_artifact_receipt_ref": "artifact.repair.patch.001",
                "rollback_plan_ref": "rollback.repair.node.001",
                "reproduce_evidence_refs": ["evidence.repair.reproduce"],
                "focused_validation_evidence_refs": [
                    "evidence.repair.focused-fix"
                ],
                "contract_validation_evidence_refs": contract_evidence_refs,
                "validation_commands": [
                    "python",
                    "tools/run_focused_tests.py",
                    "packages/chem_compute_ops/tests/test_recovery_reconstruction.py",
                    "-q",
                ],
                "validation_result_ref": "validation.result.repair.001",
                "capability_restore_decision_ref": (
                    "restore.decision.node.repair.001"
                ),
                "reentry_decision_ref": "reentry.decision.node.repair.001",
                "validation_passed": True,
                "allowed_to_resume": True,
            },
        ),
        _event(
            prior,
            event_id="event.node.repair.resubmitted",
            object_ref="node.repair",
            lifecycle_state=LifecycleEventState.SUBMITTED,
            sequence_number=2,
            topic=LifecycleEventTopic.NODE_SUBMITTED,
            payload_summary={
                "retry_attempt_ref": "retry.node.repair.1",
                "recovery_proposal_ref": "recovery.proposal.node.repair.1",
                "retry_authorization_ref": "authorization.receipt.node.repair.1",
                **(
                    {"reentry_decision_ref": retry_reentry_decision_ref}
                    if retry_reentry_decision_ref is not None
                    else {}
                ),
            },
        ),
        _event(
            prior,
            event_id="event.node.repair.completed",
            object_ref="node.repair",
            lifecycle_state=LifecycleEventState.COMPLETED,
            sequence_number=3,
            topic=LifecycleEventTopic.NODE_COLLECTED,
            payload_summary={
                "retry_attempt_ref": "retry.node.repair.1",
                "completion_evidence_refs": ["evidence.node.repair.completed"],
                **(
                    {"reentry_decision_ref": completion_reentry_decision_ref}
                    if completion_reentry_decision_ref is not None
                    else {}
                ),
            },
        ),
    ]


def _event(
    prior: list[LifecycleEventEnvelopeModel],
    *,
    event_id: str,
    object_ref: str,
    lifecycle_state: LifecycleEventState,
    sequence_number: int,
    stream: LifecycleEventStream = LifecycleEventStream.EXECUTION,
    topic: LifecycleEventTopic = LifecycleEventTopic.NODE_RUNNING,
    object_kind: LifecycleObjectKind = LifecycleObjectKind.NODE_EXECUTION,
    payload_summary: Mapping[str, object] | None = None,
) -> LifecycleEventEnvelopeModel:
    envelope = build_lifecycle_event_envelope(
        LifecycleEventEnvelopeCreate(
            event_id=event_id,
            stream=stream,
            topic=topic,
            object_kind=object_kind,
            object_ref=object_ref,
            lifecycle_state=lifecycle_state,
            ordering_key=object_ref,
            sequence_number=sequence_number,
            idempotency_key=f"{object_ref}:{event_id}",
            authoritative_refs=["state.authority.test", "task_graph.test"],
            artifact_receipt_refs=["artifact.lifecycle.test"],
            payload_summary=dict(payload_summary or {}),
        ),
        prior_envelopes=prior,
    )
    prior.append(envelope)
    return envelope
