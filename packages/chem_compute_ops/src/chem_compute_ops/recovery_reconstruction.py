from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core import (
    RECOVERY_RECONSTRUCTION_CONTRACT_VERSION,
    DurableRecoveryBranchModel,
    LifecycleEventEnvelopeModel,
    LifecycleEventState,
    LifecycleEventTopic,
    LifecycleObjectKind,
    RecoveryDisposition,
    RecoveryFailureClassification,
    RecoveryRetryPolicyModel,
    RepairVerificationEvidenceModel,
    SideEffectLevel,
    canonical_lifecycle_event_bytes,
)
from chem_compute_ops.event_replay import (
    LifecycleReplayReductionModel,
    LifecycleReplayReductionRequest,
    reduce_lifecycle_event_stream,
)

_RECOVERY_STATES = {
    LifecycleEventState.SUBMITTED,
    LifecycleEventState.RUNNING,
    LifecycleEventState.COLLECTED,
    LifecycleEventState.COMPLETED,
}
_T = TypeVar("_T")


class DurableRecoveryReconstructionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reconstruction_id: str = Field(min_length=1)
    replay_id: str = Field(min_length=1)
    source_replay_receipt_ref: str = Field(min_length=1)
    source_event_set_sha256: str = Field(
        min_length=64,
        max_length=64,
        pattern=r"^[0-9a-f]{64}$",
    )
    events: tuple[LifecycleEventEnvelopeModel, ...] = Field(min_length=1)
    authoritative_state_refs: tuple[str, ...] = Field(min_length=1)
    artifact_receipt_refs: tuple[str, ...] = ()
    retry_policies: dict[str, RecoveryRetryPolicyModel] = Field(default_factory=dict)
    expected_states: dict[str, LifecycleEventState] = Field(default_factory=dict)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P0

    @field_validator("retry_policies")
    @classmethod
    def validate_retry_policies(
        cls,
        value: dict[str, RecoveryRetryPolicyModel],
    ) -> dict[str, RecoveryRetryPolicyModel]:
        for object_ref, policy in value.items():
            if not object_ref.strip():
                raise ValueError("retry policy object refs cannot be empty")
            if policy.object_ref != object_ref:
                raise ValueError("retry policy keys must match policy object refs")
        return value


class DurableRecoveryReconstructionModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal[
        "chem_compute_core.durable_recovery_reconstruction.v1"
    ] = RECOVERY_RECONSTRUCTION_CONTRACT_VERSION
    reconstruction_id: str = Field(min_length=1)
    replay_id: str = Field(min_length=1)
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
    replay_reduction: LifecycleReplayReductionModel
    branches: dict[str, DurableRecoveryBranchModel]
    authoritative_state_refs: tuple[str, ...]
    artifact_receipt_refs: tuple[str, ...]
    read_only: Literal[True] = True
    consumer_started: Literal[False] = False
    side_effects_performed: Literal[False] = False
    authoritative_state_mutated: Literal[False] = False

    @model_validator(mode="after")
    def validate_branch_keys(self) -> DurableRecoveryReconstructionModel:
        if any(object_ref != branch.object_ref for object_ref, branch in self.branches.items()):
            raise ValueError("recovery branch keys must match branch object refs")
        if any(
            branch.timeline_event_refs
            != tuple(self.replay_reduction.object_timelines[object_ref])
            for object_ref, branch in self.branches.items()
        ):
            raise ValueError("recovery branches must preserve replay timelines")
        if any(
            branch.source_replay_receipt_ref != self.source_replay_receipt_ref
            or branch.source_event_set_sha256 != self.source_event_set_sha256
            or branch.reconstruction_event_sha256
            != self.reconstruction_event_sha256
            for branch in self.branches.values()
        ):
            raise ValueError("recovery branches must preserve replay hash bindings")
        return self


def reconstruct_durable_recovery_state(
    request: DurableRecoveryReconstructionRequest,
) -> DurableRecoveryReconstructionModel:
    request = DurableRecoveryReconstructionRequest.model_validate_json(
        request.model_dump_json()
    )
    if request.requested_side_effect_level != SideEffectLevel.P0:
        raise ValueError("durable recovery reconstruction is read-only P0 work")

    replay_reduction = reduce_lifecycle_event_stream(
        LifecycleReplayReductionRequest(
            replay_id=request.replay_id,
            events=list(request.events),
            authoritative_state_refs=list(request.authoritative_state_refs),
            artifact_receipt_refs=list(request.artifact_receipt_refs),
            expected_states=dict(request.expected_states),
            requested_side_effect_level=request.requested_side_effect_level,
        )
    )
    events = _ordered_unique_events(request.events)
    reconstruction_event_sha256 = _reconstruction_event_sha256(events)
    node_paths: dict[str, list[LifecycleEventEnvelopeModel]] = {}
    for event in events:
        if event.object_kind == LifecycleObjectKind.NODE_EXECUTION:
            node_paths.setdefault(event.object_ref, []).append(event)

    repair_admissions = _linked_repair_events(
        events,
        topic=LifecycleEventTopic.REPAIR_ADMITTED,
    )
    repair_validations = _linked_repair_events(
        events,
        topic=LifecycleEventTopic.REPAIR_VALIDATION_COMPLETED,
    )
    branches = {
        object_ref: _reconstruct_branch(
            object_ref=object_ref,
            events=path,
            source_replay_receipt_ref=request.source_replay_receipt_ref,
            source_event_set_sha256=request.source_event_set_sha256,
            reconstruction_event_sha256=reconstruction_event_sha256,
            retry_policy=request.retry_policies.get(object_ref),
            repair_admission_events=repair_admissions.get(object_ref, []),
            repair_validation_events=repair_validations.get(object_ref, []),
        )
        for object_ref, path in node_paths.items()
        if any(
            event.lifecycle_state
            in {LifecycleEventState.FAILED, LifecycleEventState.CANCELLED}
            for event in path
        )
    }

    return DurableRecoveryReconstructionModel(
        reconstruction_id=request.reconstruction_id,
        replay_id=request.replay_id,
        source_replay_receipt_ref=request.source_replay_receipt_ref,
        source_event_set_sha256=request.source_event_set_sha256,
        reconstruction_event_sha256=reconstruction_event_sha256,
        replay_reduction=replay_reduction,
        branches=branches,
        authoritative_state_refs=tuple(request.authoritative_state_refs),
        artifact_receipt_refs=tuple(request.artifact_receipt_refs),
    )


def _reconstruct_branch(
    *,
    object_ref: str,
    events: list[LifecycleEventEnvelopeModel],
    source_replay_receipt_ref: str,
    source_event_set_sha256: str,
    reconstruction_event_sha256: str,
    retry_policy: RecoveryRetryPolicyModel | None,
    repair_admission_events: list[LifecycleEventEnvelopeModel],
    repair_validation_events: list[LifecycleEventEnvelopeModel],
) -> DurableRecoveryBranchModel:
    blockers: list[str] = []
    failure_events = [
        event for event in events if event.lifecycle_state == LifecycleEventState.FAILED
    ]
    cancellation_events = [
        event
        for event in events
        if event.lifecycle_state == LifecycleEventState.CANCELLED
    ]
    failure_classifications: list[RecoveryFailureClassification] = []
    failure_evidence_refs: list[str] = []
    for event in failure_events:
        raw_classification = event.payload_summary.get("failure_classification")
        if not isinstance(raw_classification, str) or not raw_classification.strip():
            blockers.append(f"missing_failure_classification:{event.event_id}")
        else:
            try:
                failure_classifications.append(
                    RecoveryFailureClassification(raw_classification)
                )
            except ValueError:
                blockers.append(f"invalid_failure_classification:{event.event_id}")
        event_evidence_refs = _refs(event.payload_summary, "failure_evidence_refs")
        if not event_evidence_refs:
            blockers.append(f"missing_failure_evidence_refs:{event.event_id}")
        failure_evidence_refs.extend(event_evidence_refs)

    attempt_start_events = _retry_attempt_starts(events)
    retry_attempt_refs: list[str] = []
    recovery_proposal_refs: list[str] = []
    retry_authorization_refs: list[str] = []
    reentry_decision_refs: list[str] = []
    for event in attempt_start_events:
        retry_attempt_ref = _scalar_ref(event.payload_summary, "retry_attempt_ref")
        recovery_proposal_ref = _scalar_ref(
            event.payload_summary,
            "recovery_proposal_ref",
        )
        retry_authorization_ref = _scalar_ref(
            event.payload_summary,
            "retry_authorization_ref",
        )
        if retry_attempt_ref is None:
            blockers.append(f"missing_retry_attempt_ref:{event.event_id}")
        else:
            retry_attempt_refs.append(retry_attempt_ref)
        if recovery_proposal_ref is None:
            blockers.append(f"missing_recovery_proposal_ref:{event.event_id}")
        else:
            recovery_proposal_refs.append(recovery_proposal_ref)
        if retry_authorization_ref is None:
            blockers.append(f"missing_retry_authorization_ref:{event.event_id}")
        else:
            retry_authorization_refs.append(retry_authorization_ref)
        reentry_decision_ref = _scalar_ref(
            event.payload_summary,
            "reentry_decision_ref",
        )
        if reentry_decision_ref is not None:
            reentry_decision_refs.append(reentry_decision_ref)
    blockers.extend(_duplicate_ref_blockers("retry_attempt_ref", retry_attempt_refs))
    blockers.extend(
        _duplicate_ref_blockers("recovery_proposal_ref", recovery_proposal_refs)
    )
    blockers.extend(
        _duplicate_ref_blockers(
            "retry_authorization_ref",
            retry_authorization_refs,
        )
    )

    retry_count = len(attempt_start_events)
    if retry_policy is None:
        retry_limit = 0
        blockers.append(f"missing_retry_policy:{object_ref}")
    else:
        retry_limit = retry_policy.retry_limit
    retry_limit_exceeded = retry_count > retry_limit
    if retry_limit_exceeded:
        blockers.append(f"retry_limit_exceeded:{retry_count}>{retry_limit}")

    repair_admission_refs: list[str] = []
    repair_attempt_refs: list[str] = []
    for event in repair_admission_events:
        admission_ref = _scalar_ref(event.payload_summary, "repair_admission_ref")
        trigger_failure_ref = _scalar_ref(
            event.payload_summary,
            "trigger_failure_ref",
        )
        if admission_ref is None:
            blockers.append(f"missing_repair_admission_ref:{event.event_id}")
        else:
            repair_admission_refs.append(admission_ref)
        if trigger_failure_ref not in {failure.event_id for failure in failure_events}:
            blockers.append(f"repair_trigger_failure_mismatch:{event.event_id}")
        repair_attempt_refs.append(event.object_ref)

    verification = _repair_verification_evidence(
        events=repair_validation_events,
        failure_event_refs={event.event_id for event in failure_events},
        repair_admission_refs=set(repair_admission_refs),
        blockers=blockers,
    )
    if verification is not None:
        repair_attempt_refs.append(verification.repair_attempt_ref)
        reentry_decision_refs.append(verification.reentry_decision_ref)

    program_defect = (
        RecoveryFailureClassification.PROGRAM_DEFECT_SUSPECTED
        in failure_classifications
    )
    if program_defect:
        if not repair_admission_refs:
            blockers.append("missing_repair_admission")
        if verification is None:
            blockers.append("repair_verification_incomplete")
        elif any(
            reentry_ref != verification.reentry_decision_ref
            for reentry_ref in reentry_decision_refs
        ):
            blockers.append("repair_reentry_decision_mismatch")

    observed_state = events[-1].lifecycle_state
    completion_observed = observed_state == LifecycleEventState.COMPLETED
    completion_event = events[-1] if completion_observed else None
    completion_evidence_refs = (
        _refs(completion_event.payload_summary, "completion_evidence_refs")
        if completion_event is not None
        else ()
    )
    completion_reentry_decision_ref = (
        _scalar_ref(completion_event.payload_summary, "reentry_decision_ref")
        if completion_event is not None
        else None
    )
    if completion_reentry_decision_ref is not None:
        reentry_decision_refs.append(completion_reentry_decision_ref)
    if completion_event is not None and not completion_evidence_refs:
        blockers.append(f"missing_completion_evidence_refs:{completion_event.event_id}")
    if program_defect and verification is not None:
        for event in attempt_start_events:
            reentry_ref = _scalar_ref(
                event.payload_summary,
                "reentry_decision_ref",
            )
            if reentry_ref is None:
                blockers.append(f"missing_reentry_decision_ref:{event.event_id}")
            elif reentry_ref != verification.reentry_decision_ref:
                blockers.append(f"retry_reentry_decision_mismatch:{event.event_id}")
        if completion_event is not None:
            if completion_reentry_decision_ref is None:
                blockers.append(
                    f"missing_reentry_decision_ref:{completion_event.event_id}"
                )
            elif completion_reentry_decision_ref != verification.reentry_decision_ref:
                blockers.append(
                    "completion_reentry_decision_mismatch:"
                    f"{completion_event.event_id}"
                )

    blockers = _unique(blockers)
    allowed_to_resume = (
        not blockers
        and not retry_limit_exceeded
        and (
            verification is not None
            if program_defect
            else retry_count > 0
        )
    )
    completion_admissible = bool(
        completion_observed
        and completion_evidence_refs
        and allowed_to_resume
    )
    if completion_observed and not completion_admissible:
        blockers = _unique([*blockers, "completion_not_admissible"])
        allowed_to_resume = False

    return DurableRecoveryBranchModel(
        source_replay_receipt_ref=source_replay_receipt_ref,
        source_event_set_sha256=source_event_set_sha256,
        reconstruction_event_sha256=reconstruction_event_sha256,
        object_ref=object_ref,
        timeline_event_refs=tuple(event.event_id for event in events),
        observed_state=observed_state,
        failure_event_refs=tuple(event.event_id for event in failure_events),
        failure_classifications=tuple(_unique(failure_classifications)),
        failure_evidence_refs=tuple(_unique(failure_evidence_refs)),
        cancellation_event_refs=tuple(
            event.event_id for event in cancellation_events
        ),
        retry_attempt_refs=tuple(_unique(retry_attempt_refs)),
        recovery_proposal_refs=tuple(_unique(recovery_proposal_refs)),
        retry_authorization_refs=tuple(_unique(retry_authorization_refs)),
        repair_admission_refs=tuple(_unique(repair_admission_refs)),
        repair_attempt_refs=tuple(_unique(repair_attempt_refs)),
        reentry_decision_refs=tuple(_unique(reentry_decision_refs)),
        retry_count=retry_count,
        retry_limit=retry_limit,
        retry_limit_exceeded=retry_limit_exceeded,
        retry_policy=retry_policy,
        repair_verification_evidence=verification,
        completion_evidence_refs=completion_evidence_refs,
        completion_observed=completion_observed,
        allowed_to_resume=allowed_to_resume,
        completion_admissible=completion_admissible,
        disposition=_disposition(
            completion_admissible=completion_admissible,
            allowed_to_resume=allowed_to_resume,
            retry_limit_exceeded=retry_limit_exceeded,
            program_defect=program_defect,
            cancellation_observed=bool(cancellation_events),
            retry_count=retry_count,
        ),
        blockers=tuple(blockers),
    )


def _repair_verification_evidence(
    *,
    events: list[LifecycleEventEnvelopeModel],
    failure_event_refs: set[str],
    repair_admission_refs: set[str],
    blockers: list[str],
) -> RepairVerificationEvidenceModel | None:
    verified: RepairVerificationEvidenceModel | None = None
    for event in events:
        payload = event.payload_summary
        scalar_fields = {
            field_name: _scalar_ref(payload, field_name)
            for field_name in (
                "trigger_failure_ref",
                "repair_admission_ref",
                "repair_attempt_ref",
                "patch_artifact_receipt_ref",
                "rollback_plan_ref",
                "validation_result_ref",
                "capability_restore_decision_ref",
                "reentry_decision_ref",
            )
        }
        tuple_fields = {
            field_name: _refs(payload, field_name)
            for field_name in (
                "reproduce_evidence_refs",
                "focused_validation_evidence_refs",
                "contract_validation_evidence_refs",
                "validation_commands",
            )
        }
        for field_name, value in scalar_fields.items():
            if value is None:
                blockers.append(f"missing_{field_name}:{event.event_id}")
        for field_name, refs in tuple_fields.items():
            if not refs:
                blockers.append(f"missing_{field_name}:{event.event_id}")
        if payload.get("validation_passed") is not True:
            blockers.append(f"repair_validation_not_passed:{event.event_id}")
        if payload.get("allowed_to_resume") is not True:
            blockers.append(f"repair_resume_not_allowed:{event.event_id}")

        trigger_failure_ref = scalar_fields["trigger_failure_ref"]
        repair_admission_ref = scalar_fields["repair_admission_ref"]
        repair_attempt_ref = scalar_fields["repair_attempt_ref"]
        if trigger_failure_ref is not None and trigger_failure_ref not in failure_event_refs:
            blockers.append(f"repair_trigger_failure_mismatch:{event.event_id}")
        if repair_admission_ref is not None and repair_admission_ref not in repair_admission_refs:
            blockers.append(f"repair_admission_mismatch:{event.event_id}")
        if repair_attempt_ref is not None and repair_attempt_ref != event.object_ref:
            blockers.append(f"repair_attempt_mismatch:{event.event_id}")

        patch_artifact_receipt_ref = scalar_fields["patch_artifact_receipt_ref"]
        rollback_plan_ref = scalar_fields["rollback_plan_ref"]
        validation_result_ref = scalar_fields["validation_result_ref"]
        capability_restore_decision_ref = scalar_fields[
            "capability_restore_decision_ref"
        ]
        reentry_decision_ref = scalar_fields["reentry_decision_ref"]
        if (
            trigger_failure_ref is not None
            and repair_admission_ref is not None
            and repair_attempt_ref is not None
            and patch_artifact_receipt_ref is not None
            and rollback_plan_ref is not None
            and validation_result_ref is not None
            and capability_restore_decision_ref is not None
            and reentry_decision_ref is not None
            and all(tuple_fields.values())
            and payload.get("validation_passed") is True
            and payload.get("allowed_to_resume") is True
            and trigger_failure_ref in failure_event_refs
            and repair_admission_ref in repair_admission_refs
            and repair_attempt_ref == event.object_ref
        ):
            verified = RepairVerificationEvidenceModel(
                trigger_failure_ref=trigger_failure_ref,
                repair_admission_ref=repair_admission_ref,
                repair_attempt_ref=repair_attempt_ref,
                patch_artifact_receipt_ref=patch_artifact_receipt_ref,
                rollback_plan_ref=rollback_plan_ref,
                reproduce_evidence_refs=tuple_fields["reproduce_evidence_refs"],
                focused_validation_evidence_refs=tuple_fields[
                    "focused_validation_evidence_refs"
                ],
                contract_validation_evidence_refs=tuple_fields[
                    "contract_validation_evidence_refs"
                ],
                validation_commands=tuple_fields["validation_commands"],
                validation_result_ref=validation_result_ref,
                capability_restore_decision_ref=capability_restore_decision_ref,
                reentry_decision_ref=reentry_decision_ref,
            )
    return verified


def _retry_attempt_starts(
    events: list[LifecycleEventEnvelopeModel],
) -> list[LifecycleEventEnvelopeModel]:
    awaiting_recovery = False
    starts: list[LifecycleEventEnvelopeModel] = []
    for event in events:
        if event.lifecycle_state in {
            LifecycleEventState.FAILED,
            LifecycleEventState.CANCELLED,
        }:
            awaiting_recovery = True
        elif awaiting_recovery and event.lifecycle_state in _RECOVERY_STATES:
            starts.append(event)
            awaiting_recovery = False
    return starts


def _linked_repair_events(
    events: list[LifecycleEventEnvelopeModel],
    *,
    topic: LifecycleEventTopic,
) -> dict[str, list[LifecycleEventEnvelopeModel]]:
    linked: dict[str, list[LifecycleEventEnvelopeModel]] = {}
    for event in events:
        if event.topic != topic:
            continue
        mainline_object_ref = _scalar_ref(
            event.payload_summary,
            "mainline_object_ref",
        )
        if mainline_object_ref is not None:
            linked.setdefault(mainline_object_ref, []).append(event)
    return linked


def _ordered_unique_events(
    events: tuple[LifecycleEventEnvelopeModel, ...],
) -> list[LifecycleEventEnvelopeModel]:
    seen_idempotency_keys: set[str] = set()
    ordered: list[LifecycleEventEnvelopeModel] = []
    for event in sorted(
        events,
        key=lambda item: (item.ordering_key, item.sequence_number, item.event_id),
    ):
        if event.idempotency_key not in seen_idempotency_keys:
            seen_idempotency_keys.add(event.idempotency_key)
            ordered.append(event)
    return ordered


def _reconstruction_event_sha256(
    events: list[LifecycleEventEnvelopeModel],
) -> str:
    digest = sha256()
    digest.update(b"[")
    for index, event in enumerate(events):
        if index:
            digest.update(b",")
        digest.update(canonical_lifecycle_event_bytes(event))
    digest.update(b"]")
    return digest.hexdigest()


def _scalar_ref(payload: Mapping[str, Any], field_name: str) -> str | None:
    value = payload.get(field_name)
    if isinstance(value, str) and value.strip():
        return value
    return None


def _refs(payload: Mapping[str, Any], field_name: str) -> tuple[str, ...]:
    value = payload.get(field_name)
    if not isinstance(value, (list, tuple)):
        return ()
    refs = [item for item in value if isinstance(item, str) and item.strip()]
    if len(refs) != len(value):
        return ()
    return tuple(_unique(refs))


def _disposition(
    *,
    completion_admissible: bool,
    allowed_to_resume: bool,
    retry_limit_exceeded: bool,
    program_defect: bool,
    cancellation_observed: bool,
    retry_count: int,
) -> RecoveryDisposition:
    if completion_admissible:
        return RecoveryDisposition.COMPLETED_VERIFIED
    if retry_limit_exceeded:
        return RecoveryDisposition.RETRY_EXHAUSTED
    if allowed_to_resume:
        return RecoveryDisposition.READY_TO_RESUME
    if program_defect:
        return RecoveryDisposition.REPAIR_REQUIRED
    if cancellation_observed:
        return RecoveryDisposition.CANCELLED_BLOCKED
    if retry_count:
        return RecoveryDisposition.RETRY_BLOCKED
    return RecoveryDisposition.FAILED_BLOCKED


def _unique(values: list[_T]) -> list[_T]:
    return list(dict.fromkeys(values))


def _duplicate_ref_blockers(field_name: str, values: list[str]) -> list[str]:
    seen: set[str] = set()
    duplicates: list[str] = []
    for value in values:
        if value in seen and value not in duplicates:
            duplicates.append(value)
        seen.add(value)
    return [f"duplicate_{field_name}:{value}" for value in duplicates]
