"""Recoverable monitor/submit saga for script→upload→submit→job→evidence.

Saga steps are idempotent by key. Compensation records failure without claiming
scientific success or claim release. Real scheduler mutation remains separately
authorized.
"""

from __future__ import annotations

import json
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.submission_gate import (
    SUBMISSION_GATE_CONTRACT_VERSION,
    SubmissionGateDecision,
    SubmissionGateStatus,
)

SUBMISSION_SAGA_CONTRACT_VERSION = "chem_compute_core.submission_saga.v2"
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


def _event_sha256(payload: dict[str, object]) -> str:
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
