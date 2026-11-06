"""Recoverable monitor/submit saga for script→upload→submit→job→evidence.

Saga steps are idempotent by key. Compensation records failure without claiming
scientific success or claim release. Real scheduler mutation remains separately
authorized.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.submission_gate import (
    SUBMISSION_GATE_CONTRACT_VERSION,
    SUBMISSION_GATE_V3_CONTRACT_VERSION,
    SubmissionGateDecision,
    SubmissionGateStatus,
    SubmissionGateV3,
)

SUBMISSION_SAGA_CONTRACT_VERSION = "chem_compute_core.submission_saga.v2"
SUBMISSION_SAGA_V3_CONTRACT_VERSION = "chem_compute_core.submission_saga.v3"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class SubmissionSagaStep(StrEnum):
    ADMIT = "admit"
    STAGE_SCRIPT = "stage_script"
    UPLOAD_INPUTS = "upload_inputs"
    SUBMIT = "submit"
    BIND_JOB = "bind_job"
    RECORD_EVIDENCE = "record_evidence"
    COMPENSATE = "compensate"


class SubmissionSagaState(StrEnum):
    PENDING = "pending"
    ADMITTED = "admitted"
    SCRIPT_STAGED = "script_staged"
    INPUTS_UPLOADED = "inputs_uploaded"
    SUBMITTED = "submitted"
    JOB_BOUND = "job_bound"
    EVIDENCE_RECORDED = "evidence_recorded"
    FAILED = "failed"
    COMPENSATED = "compensated"


_TRANSITIONS: dict[SubmissionSagaState, dict[SubmissionSagaStep, SubmissionSagaState]] = {
    SubmissionSagaState.PENDING: {
        SubmissionSagaStep.ADMIT: SubmissionSagaState.ADMITTED,
        SubmissionSagaStep.COMPENSATE: SubmissionSagaState.COMPENSATED,
    },
    SubmissionSagaState.ADMITTED: {
        SubmissionSagaStep.STAGE_SCRIPT: SubmissionSagaState.SCRIPT_STAGED,
        SubmissionSagaStep.COMPENSATE: SubmissionSagaState.COMPENSATED,
    },
    SubmissionSagaState.SCRIPT_STAGED: {
        SubmissionSagaStep.UPLOAD_INPUTS: SubmissionSagaState.INPUTS_UPLOADED,
        SubmissionSagaStep.COMPENSATE: SubmissionSagaState.COMPENSATED,
    },
    SubmissionSagaState.INPUTS_UPLOADED: {
        SubmissionSagaStep.SUBMIT: SubmissionSagaState.SUBMITTED,
        SubmissionSagaStep.COMPENSATE: SubmissionSagaState.COMPENSATED,
    },
    SubmissionSagaState.SUBMITTED: {
        SubmissionSagaStep.BIND_JOB: SubmissionSagaState.JOB_BOUND,
        SubmissionSagaStep.COMPENSATE: SubmissionSagaState.COMPENSATED,
    },
    SubmissionSagaState.JOB_BOUND: {
        SubmissionSagaStep.RECORD_EVIDENCE: SubmissionSagaState.EVIDENCE_RECORDED,
        SubmissionSagaStep.COMPENSATE: SubmissionSagaState.COMPENSATED,
    },
    SubmissionSagaState.EVIDENCE_RECORDED: {},
    SubmissionSagaState.FAILED: {
        SubmissionSagaStep.COMPENSATE: SubmissionSagaState.COMPENSATED,
    },
    SubmissionSagaState.COMPENSATED: {},
}


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SubmissionSagaAdvanceRequest(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    step: SubmissionSagaStep
    idempotency_key: str = Field(min_length=1)
    occurred_at: datetime
    authorization_ref: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    gate_decision_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    scheduler_job_id: str | None = None
    evidence_ref: str | None = None
    failure_reason: str | None = None

    @field_validator("payload_sha256", "gate_decision_sha256")
    @classmethod
    def normalize_sha(cls, value: str | None) -> str | None:
        return None if value is None else value.lower()


class SubmissionSagaEvent(_FrozenModel):
    contract_version: str = SUBMISSION_SAGA_CONTRACT_VERSION
    campaign_id: str
    task_key: str
    step: SubmissionSagaStep
    previous_state: SubmissionSagaState
    current_state: SubmissionSagaState
    idempotency_key: str
    occurred_at: datetime
    authorization_ref: str
    runner_profile_ref: str
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    event_sha256: str = Field(pattern=_SHA256_PATTERN)
    scheduler_job_id: str | None = None
    evidence_ref: str | None = None
    failure_reason: str | None = None


class SubmissionSagaProjection(_FrozenModel):
    campaign_id: str
    task_key: str
    state: SubmissionSagaState
    last_event_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    gate_decision_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    authorization_ref: str | None = None
    runner_profile_ref: str | None = None
    scheduler_job_id: str | None = None
    evidence_ref: str | None = None
    applied_idempotency_keys: tuple[str, ...] = ()
    applied_idempotency_request_sha256s: tuple[str, ...] = ()
    can_promote_to_success: bool = False
    can_release_claim: bool = False

    @model_validator(mode="after")
    def forbid_promotion_flags(self) -> Self:
        if self.can_promote_to_success or self.can_release_claim:
            raise ValueError("submission saga cannot promote science or release claims")
        if len(self.applied_idempotency_keys) != len(self.applied_idempotency_request_sha256s):
            raise ValueError("submission saga idempotency keys require request hashes")
        return self


class SubmissionSagaAdvanceResult(_FrozenModel):
    status: str
    event: SubmissionSagaEvent | None = None
    projection: SubmissionSagaProjection | None = None
    failure_class: str | None = None


def _event_sha256(payload: Mapping[str, object]) -> str:
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )
    ).hexdigest()


def _advance_request_sha256(request: SubmissionSagaAdvanceRequest) -> str:
    return sha256(
        json.dumps(
            request.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def empty_submission_saga(
    *,
    campaign_id: str,
    task_key: str,
) -> SubmissionSagaProjection:
    return SubmissionSagaProjection(
        campaign_id=campaign_id,
        task_key=task_key,
        state=SubmissionSagaState.PENDING,
    )


def advance_submission_saga(
    projection: SubmissionSagaProjection,
    request: SubmissionSagaAdvanceRequest,
    *,
    gate_decision: SubmissionGateDecision | None = None,
) -> SubmissionSagaAdvanceResult:
    projection = SubmissionSagaProjection.model_validate(projection.model_dump(mode="json"))
    request = SubmissionSagaAdvanceRequest.model_validate(request.model_dump(mode="json"))
    request_sha256 = _advance_request_sha256(request)

    if projection.campaign_id != request.campaign_id or projection.task_key != request.task_key:
        return SubmissionSagaAdvanceResult(
            status="failed",
            failure_class="saga_key_mismatch",
        )

    if request.idempotency_key in projection.applied_idempotency_keys:
        index = projection.applied_idempotency_keys.index(request.idempotency_key)
        if projection.applied_idempotency_request_sha256s[index] != request_sha256:
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="idempotency_key_conflict",
            )
        return SubmissionSagaAdvanceResult(
            status="idempotent_replay",
            projection=projection,
        )

    if request.step is SubmissionSagaStep.ADMIT:
        if gate_decision is None:
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="gate_decision_required",
            )
        if gate_decision.status is not SubmissionGateStatus.ADMITTED:
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="gate_not_admitted",
            )
        if (
            gate_decision.campaign_id != request.campaign_id
            or gate_decision.task_key != request.task_key
        ):
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="gate_key_mismatch",
            )
        if request.gate_decision_sha256 != gate_decision.decision_sha256:
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="gate_decision_hash_mismatch",
            )
        if gate_decision.authorization_ref != request.authorization_ref:
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="authorization_receipt_mismatch",
            )
        if gate_decision.runner_profile_ref != request.runner_profile_ref:
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="runner_profile_mismatch",
            )
        if gate_decision.contract_version != SUBMISSION_GATE_CONTRACT_VERSION:
            return SubmissionSagaAdvanceResult(
                status="failed",
                failure_class="gate_contract_mismatch",
            )

    if (
        projection.authorization_ref is not None
        and request.authorization_ref != projection.authorization_ref
    ):
        return SubmissionSagaAdvanceResult(
            status="failed",
            failure_class="authorization_receipt_mismatch",
        )
    if (
        projection.runner_profile_ref is not None
        and request.runner_profile_ref != projection.runner_profile_ref
    ):
        return SubmissionSagaAdvanceResult(
            status="failed",
            failure_class="runner_profile_mismatch",
        )

    allowed = _TRANSITIONS.get(projection.state, {})
    next_state = allowed.get(request.step)
    if next_state is None:
        return SubmissionSagaAdvanceResult(
            status="failed",
            failure_class="illegal_transition",
        )

    if request.step is SubmissionSagaStep.BIND_JOB and not request.scheduler_job_id:
        return SubmissionSagaAdvanceResult(
            status="failed",
            failure_class="scheduler_job_id_required",
        )
    if request.step is SubmissionSagaStep.RECORD_EVIDENCE and not request.evidence_ref:
        return SubmissionSagaAdvanceResult(
            status="failed",
            failure_class="evidence_ref_required",
        )
    if request.step is SubmissionSagaStep.COMPENSATE and not request.failure_reason:
        return SubmissionSagaAdvanceResult(
            status="failed",
            failure_class="failure_reason_required",
        )

    event_payload = {
        "authorization_ref": request.authorization_ref,
        "campaign_id": request.campaign_id,
        "contract_version": SUBMISSION_SAGA_CONTRACT_VERSION,
        "current_state": next_state.value,
        "evidence_ref": request.evidence_ref,
        "failure_reason": request.failure_reason,
        "idempotency_key": request.idempotency_key,
        "occurred_at": request.occurred_at.isoformat(),
        "payload_sha256": request.payload_sha256,
        "previous_state": projection.state.value,
        "runner_profile_ref": request.runner_profile_ref,
        "scheduler_job_id": request.scheduler_job_id,
        "step": request.step.value,
        "task_key": request.task_key,
    }
    event = SubmissionSagaEvent(
        campaign_id=request.campaign_id,
        task_key=request.task_key,
        step=request.step,
        previous_state=projection.state,
        current_state=next_state,
        idempotency_key=request.idempotency_key,
        occurred_at=request.occurred_at,
        authorization_ref=request.authorization_ref,
        runner_profile_ref=request.runner_profile_ref,
        payload_sha256=request.payload_sha256,
        event_sha256=_event_sha256(event_payload),
        scheduler_job_id=request.scheduler_job_id or projection.scheduler_job_id,
        evidence_ref=request.evidence_ref or projection.evidence_ref,
        failure_reason=request.failure_reason,
    )
    updated = projection.model_copy(
        update={
            "state": next_state,
            "last_event_sha256": event.event_sha256,
            "gate_decision_sha256": (
                request.gate_decision_sha256
                if request.step is SubmissionSagaStep.ADMIT
                else projection.gate_decision_sha256
            ),
            "authorization_ref": request.authorization_ref,
            "runner_profile_ref": request.runner_profile_ref,
            "scheduler_job_id": event.scheduler_job_id,
            "evidence_ref": event.evidence_ref,
            "applied_idempotency_keys": (
                *projection.applied_idempotency_keys,
                request.idempotency_key,
            ),
            "applied_idempotency_request_sha256s": (
                *projection.applied_idempotency_request_sha256s,
                request_sha256,
            ),
            "can_promote_to_success": False,
            "can_release_claim": False,
        }
    )
    return SubmissionSagaAdvanceResult(
        status="committed",
        event=event,
        projection=updated,
    )


class SubmissionSagaV3Step(StrEnum):
    LOCAL_READBACK = "local_readback"
    STAGE_INPUTS = "stage_inputs"
    STAGED_READBACK = "staged_readback"
    FINAL_ADMIT = "final_admit"
    SUBMIT_INTENT = "submit_intent"
    SUBMIT = "submit"
    SUBMIT_RESULT_UNKNOWN = "submit_result_unknown"
    BIND_JOB = "bind_job"
    RECORD_EVIDENCE = "record_evidence"
    JOB_START_VERIFY = "job_start_verify"
    COMPENSATE = "compensate"


class SubmissionSagaV3State(StrEnum):
    PENDING = "pending"
    LOCAL_READBACK_VERIFIED = "local_readback_verified"
    INPUTS_STAGED = "inputs_staged"
    STAGED_READBACK_VERIFIED = "staged_readback_verified"
    ADMITTED = "admitted"
    SUBMITTING = "submitting"
    SUBMISSION_RESULT_UNKNOWN = "submission_result_unknown"
    SUBMITTED = "submitted"
    JOB_BOUND = "job_bound"
    EVIDENCE_RECORDED = "evidence_recorded"
    JOB_START_VERIFIED = "job_start_verified"
    COMPENSATED = "compensated"
    FAILED_AFTER_SUBMIT = "failed_after_submit"


_TRANSITIONS_V3: dict[SubmissionSagaV3State, dict[SubmissionSagaV3Step, SubmissionSagaV3State]] = {
    SubmissionSagaV3State.PENDING: {
        SubmissionSagaV3Step.LOCAL_READBACK: SubmissionSagaV3State.LOCAL_READBACK_VERIFIED,
    },
    SubmissionSagaV3State.LOCAL_READBACK_VERIFIED: {
        SubmissionSagaV3Step.STAGE_INPUTS: SubmissionSagaV3State.INPUTS_STAGED,
    },
    SubmissionSagaV3State.INPUTS_STAGED: {
        SubmissionSagaV3Step.STAGED_READBACK: SubmissionSagaV3State.STAGED_READBACK_VERIFIED,
    },
    SubmissionSagaV3State.STAGED_READBACK_VERIFIED: {
        SubmissionSagaV3Step.FINAL_ADMIT: SubmissionSagaV3State.ADMITTED,
    },
    SubmissionSagaV3State.ADMITTED: {
        SubmissionSagaV3Step.SUBMIT_INTENT: SubmissionSagaV3State.SUBMITTING,
    },
    SubmissionSagaV3State.SUBMITTING: {
        SubmissionSagaV3Step.SUBMIT: SubmissionSagaV3State.SUBMITTED,
        SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN: (
            SubmissionSagaV3State.SUBMISSION_RESULT_UNKNOWN
        ),
    },
    SubmissionSagaV3State.SUBMISSION_RESULT_UNKNOWN: {},
    SubmissionSagaV3State.SUBMITTED: {
        SubmissionSagaV3Step.BIND_JOB: SubmissionSagaV3State.JOB_BOUND,
    },
    SubmissionSagaV3State.JOB_BOUND: {
        SubmissionSagaV3Step.RECORD_EVIDENCE: SubmissionSagaV3State.EVIDENCE_RECORDED,
    },
    SubmissionSagaV3State.EVIDENCE_RECORDED: {
        SubmissionSagaV3Step.JOB_START_VERIFY: SubmissionSagaV3State.JOB_START_VERIFIED,
    },
    SubmissionSagaV3State.JOB_START_VERIFIED: {},
    SubmissionSagaV3State.COMPENSATED: {},
    SubmissionSagaV3State.FAILED_AFTER_SUBMIT: {},
}


class SubmissionSagaV3AdvanceRequest(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    step: SubmissionSagaV3Step
    idempotency_key: str = Field(min_length=1)
    occurred_at: datetime
    authorization_ref: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    staged_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    gate_decision_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    scheduler_job_id: str | None = None
    evidence_ref: str | None = None
    failure_reason: str | None = None

    @field_validator("staged_manifest_sha256", "payload_sha256", "gate_decision_sha256")
    @classmethod
    def normalize_v3_sha(cls, value: str | None) -> str | None:
        return None if value is None else value.lower()


class SubmissionSagaV3Event(_FrozenModel):
    contract_version: str = SUBMISSION_SAGA_V3_CONTRACT_VERSION
    campaign_id: str
    task_key: str
    step: SubmissionSagaV3Step
    previous_state: SubmissionSagaV3State
    current_state: SubmissionSagaV3State
    idempotency_key: str
    occurred_at: datetime
    authorization_ref: str
    runner_profile_ref: str
    staged_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    event_sha256: str = Field(pattern=_SHA256_PATTERN)
    gate_decision_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    scheduler_job_id: str | None = None
    evidence_ref: str | None = None
    failure_reason: str | None = None
    submission_attempted: bool = False
    submission_performed: bool = False


class SubmissionSagaV3Projection(_FrozenModel):
    contract_version: str = SUBMISSION_SAGA_V3_CONTRACT_VERSION
    campaign_id: str
    task_key: str
    state: SubmissionSagaV3State
    last_event_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    gate_decision_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    staged_manifest_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    authorization_ref: str | None = None
    runner_profile_ref: str | None = None
    scheduler_job_id: str | None = None
    evidence_ref: str | None = None
    failure_reason: str | None = None
    submission_attempted: bool = False
    submission_performed: bool = False
    resubmission_permitted: bool = True
    applied_idempotency_keys: tuple[str, ...] = ()
    applied_idempotency_request_sha256s: tuple[str, ...] = ()
    can_promote_to_success: bool = False
    can_release_claim: bool = False

    @model_validator(mode="after")
    def validate_v3_projection(self) -> Self:
        if self.contract_version != SUBMISSION_SAGA_V3_CONTRACT_VERSION:
            raise ValueError("submission saga v3 contract version mismatch")
        if len(self.applied_idempotency_keys) != len(self.applied_idempotency_request_sha256s):
            raise ValueError("submission saga v3 idempotency bindings mismatch")
        if self.submission_performed and not self.submission_attempted:
            raise ValueError("a performed submission must record the submit attempt")
        if self.submission_attempted and self.resubmission_permitted:
            raise ValueError("an attempted submission cannot permit automatic resubmission")
        if self.submission_performed and self.resubmission_permitted:
            raise ValueError("a performed submission cannot permit resubmission")
        if self.state is SubmissionSagaV3State.SUBMISSION_RESULT_UNKNOWN and not (
            self.submission_attempted
            and not self.submission_performed
            and not self.resubmission_permitted
            and self.failure_reason
        ):
            raise ValueError("unknown submission state must retain a non-retryable failure")
        if self.state is SubmissionSagaV3State.SUBMITTING and (
            not self.submission_attempted
            or self.submission_performed
            or self.resubmission_permitted
            or self.scheduler_job_id is not None
        ):
            raise ValueError("submit intent must be non-retryable and cannot bind a scheduler job")
        if self.state is SubmissionSagaV3State.FAILED_AFTER_SUBMIT and not (
            self.submission_performed and self.scheduler_job_id
        ):
            raise ValueError("failed-after-submit state must retain the scheduler job")
        if self.can_promote_to_success or self.can_release_claim:
            raise ValueError("submission saga v3 cannot promote science or release claims")
        return self


class SubmissionSagaV3AdvanceResult(_FrozenModel):
    status: str
    event: SubmissionSagaV3Event | None = None
    projection: SubmissionSagaV3Projection | None = None
    failure_class: str | None = None


def empty_submission_saga_v3(
    *,
    campaign_id: str,
    task_key: str,
) -> SubmissionSagaV3Projection:
    return SubmissionSagaV3Projection(
        campaign_id=campaign_id,
        task_key=task_key,
        state=SubmissionSagaV3State.PENDING,
    )


def advance_submission_saga_v3(
    projection: SubmissionSagaV3Projection,
    request: SubmissionSagaV3AdvanceRequest,
    *,
    gate_decision: SubmissionGateV3 | None = None,
) -> SubmissionSagaV3AdvanceResult:
    projection = SubmissionSagaV3Projection.model_validate(projection.model_dump(mode="python"))
    request = SubmissionSagaV3AdvanceRequest.model_validate(request.model_dump(mode="python"))
    request_sha256 = _advance_v3_request_sha256(request)

    if projection.campaign_id != request.campaign_id or projection.task_key != request.task_key:
        return SubmissionSagaV3AdvanceResult(status="failed", failure_class="saga_key_mismatch")
    if request.idempotency_key in projection.applied_idempotency_keys:
        index = projection.applied_idempotency_keys.index(request.idempotency_key)
        if projection.applied_idempotency_request_sha256s[index] != request_sha256:
            return SubmissionSagaV3AdvanceResult(
                status="failed", failure_class="idempotency_key_conflict"
            )
        return SubmissionSagaV3AdvanceResult(status="idempotent_replay", projection=projection)
    if projection.authorization_ref is not None and (
        request.authorization_ref != projection.authorization_ref
    ):
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="authorization_receipt_mismatch"
        )
    if projection.runner_profile_ref is not None and (
        request.runner_profile_ref != projection.runner_profile_ref
    ):
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="runner_profile_mismatch"
        )
    if projection.staged_manifest_sha256 is not None and (
        request.staged_manifest_sha256 != projection.staged_manifest_sha256
    ):
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="staged_manifest_mismatch"
        )
    if projection.gate_decision_sha256 is not None and request.gate_decision_sha256 not in {
        None,
        projection.gate_decision_sha256,
    }:
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="gate_decision_hash_mismatch"
        )
    if projection.scheduler_job_id is not None and request.scheduler_job_id not in {
        None,
        projection.scheduler_job_id,
    }:
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="scheduler_job_id_mismatch"
        )

    if request.step is SubmissionSagaV3Step.COMPENSATE:
        if not request.failure_reason:
            return SubmissionSagaV3AdvanceResult(
                status="failed", failure_class="failure_reason_required"
            )
        next_state: SubmissionSagaV3State = (
            SubmissionSagaV3State.FAILED_AFTER_SUBMIT
            if projection.submission_performed
            else SubmissionSagaV3State.COMPENSATED
        )
    else:
        transition = _TRANSITIONS_V3.get(projection.state, {}).get(request.step)
        if transition is None:
            return SubmissionSagaV3AdvanceResult(
                status="failed", failure_class="illegal_transition"
            )
        next_state = transition

    if request.step is SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN and not (request.failure_reason):
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="failure_reason_required"
        )
    if request.step is SubmissionSagaV3Step.SUBMIT_INTENT and request.scheduler_job_id is not None:
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="scheduler_job_id_forbidden_at_submit_intent"
        )

    if request.step is SubmissionSagaV3Step.FINAL_ADMIT:
        failure = _validate_v3_gate(request, gate_decision)
        if failure is not None:
            return SubmissionSagaV3AdvanceResult(status="failed", failure_class=failure)
    if request.step is SubmissionSagaV3Step.SUBMIT and not request.scheduler_job_id:
        return SubmissionSagaV3AdvanceResult(
            status="failed", failure_class="scheduler_job_id_required_at_submit"
        )
    if request.step is SubmissionSagaV3Step.BIND_JOB:
        if not request.scheduler_job_id:
            return SubmissionSagaV3AdvanceResult(
                status="failed", failure_class="scheduler_job_id_required"
            )
        if projection.scheduler_job_id != request.scheduler_job_id:
            return SubmissionSagaV3AdvanceResult(
                status="failed", failure_class="scheduler_job_id_mismatch"
            )
    if (
        request.step
        in {
            SubmissionSagaV3Step.RECORD_EVIDENCE,
            SubmissionSagaV3Step.JOB_START_VERIFY,
        }
        and not request.evidence_ref
    ):
        return SubmissionSagaV3AdvanceResult(status="failed", failure_class="evidence_ref_required")

    submission_attempted = projection.submission_attempted or request.step in {
        SubmissionSagaV3Step.SUBMIT_INTENT,
        SubmissionSagaV3Step.SUBMIT,
        SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN,
    }
    submission_performed = (
        projection.submission_performed or request.step is SubmissionSagaV3Step.SUBMIT
    )
    scheduler_job_id = request.scheduler_job_id or projection.scheduler_job_id
    event_payload = {
        "authorization_ref": request.authorization_ref,
        "campaign_id": request.campaign_id,
        "contract_version": SUBMISSION_SAGA_V3_CONTRACT_VERSION,
        "current_state": next_state.value,
        "evidence_ref": request.evidence_ref,
        "failure_reason": request.failure_reason,
        "gate_decision_sha256": request.gate_decision_sha256,
        "idempotency_key": request.idempotency_key,
        "occurred_at": request.occurred_at.isoformat(),
        "payload_sha256": request.payload_sha256,
        "previous_state": projection.state.value,
        "runner_profile_ref": request.runner_profile_ref,
        "scheduler_job_id": scheduler_job_id,
        "staged_manifest_sha256": request.staged_manifest_sha256,
        "step": request.step.value,
        "submission_attempted": submission_attempted,
        "submission_performed": submission_performed,
        "task_key": request.task_key,
    }
    event = SubmissionSagaV3Event(
        campaign_id=request.campaign_id,
        task_key=request.task_key,
        step=request.step,
        previous_state=projection.state,
        current_state=next_state,
        idempotency_key=request.idempotency_key,
        occurred_at=request.occurred_at,
        authorization_ref=request.authorization_ref,
        runner_profile_ref=request.runner_profile_ref,
        staged_manifest_sha256=request.staged_manifest_sha256,
        payload_sha256=request.payload_sha256,
        event_sha256=_event_sha256(event_payload),
        gate_decision_sha256=(request.gate_decision_sha256 or projection.gate_decision_sha256),
        scheduler_job_id=scheduler_job_id,
        evidence_ref=request.evidence_ref,
        failure_reason=request.failure_reason,
        submission_attempted=submission_attempted,
        submission_performed=submission_performed,
    )
    updated = projection.model_copy(
        update={
            "state": next_state,
            "last_event_sha256": event.event_sha256,
            "gate_decision_sha256": event.gate_decision_sha256,
            "staged_manifest_sha256": request.staged_manifest_sha256,
            "authorization_ref": request.authorization_ref,
            "runner_profile_ref": request.runner_profile_ref,
            "scheduler_job_id": scheduler_job_id,
            "evidence_ref": request.evidence_ref or projection.evidence_ref,
            "failure_reason": request.failure_reason,
            "submission_attempted": submission_attempted,
            "submission_performed": submission_performed,
            "resubmission_permitted": not submission_attempted,
            "applied_idempotency_keys": (
                *projection.applied_idempotency_keys,
                request.idempotency_key,
            ),
            "applied_idempotency_request_sha256s": (
                *projection.applied_idempotency_request_sha256s,
                request_sha256,
            ),
            "can_promote_to_success": False,
            "can_release_claim": False,
        }
    )
    return SubmissionSagaV3AdvanceResult(status="committed", event=event, projection=updated)


def _validate_v3_gate(
    request: SubmissionSagaV3AdvanceRequest,
    gate_decision: SubmissionGateV3 | None,
) -> str | None:
    if gate_decision is None:
        return "gate_decision_required"
    gate = SubmissionGateV3.model_validate(gate_decision.model_dump(mode="python"))
    if gate.contract_version != SUBMISSION_GATE_V3_CONTRACT_VERSION:
        return "gate_contract_mismatch"
    if gate.status is not SubmissionGateStatus.ADMITTED:
        return "gate_not_admitted"
    if gate.request.campaign_id != request.campaign_id or gate.request.task_key != request.task_key:
        return "gate_key_mismatch"
    if request.gate_decision_sha256 != gate.decision_sha256:
        return "gate_decision_hash_mismatch"
    if gate.authorization_ref != request.authorization_ref:
        return "authorization_receipt_mismatch"
    if gate.runner_profile_ref != request.runner_profile_ref:
        return "runner_profile_mismatch"
    if gate.staged_manifest_sha256 != request.staged_manifest_sha256:
        return "staged_manifest_mismatch"
    return None


def _advance_v3_request_sha256(request: SubmissionSagaV3AdvanceRequest) -> str:
    return sha256(
        json.dumps(
            request.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()
