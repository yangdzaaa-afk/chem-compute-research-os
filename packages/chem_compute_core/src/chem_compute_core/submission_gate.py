"""Atomic pre-submit admission gate.

One decision binds resources, duplicates, parent, structure/restart hashes,
authorization, script/input hashes, and budget. Passing this gate does not
submit a scheduler job, qualify science, release claims, or promote capability.
"""

from __future__ import annotations

import json
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SUBMISSION_GATE_CONTRACT_VERSION = "chem_compute_core.submission_gate.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class SubmissionGateStatus(StrEnum):
    ADMITTED = "admitted"
    BLOCKED = "blocked"


class SubmissionGateBlockerCode(StrEnum):
    MISSING_AUTHORIZATION = "missing_authorization"
    AUTHORIZATION_PROFILE_MISMATCH = "authorization_profile_mismatch"
    DUPLICATE_ACTIVE_TASK = "duplicate_active_task"
    PARENT_NOT_READY = "parent_not_ready"
    RESOURCE_BUDGET_EXCEEDED = "resource_budget_exceeded"
    MISSING_STRUCTURE_HASH = "missing_structure_hash"
    RESTART_HASH_MISMATCH = "restart_hash_mismatch"
    SCRIPT_HASH_MISMATCH = "script_hash_mismatch"
    INPUT_HASH_MISMATCH = "input_hash_mismatch"
    FENCING_TOKEN_STALE = "fencing_token_stale"
    MISSING_FENCING_TOKEN = "missing_fencing_token"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SubmissionHashBinding(_FrozenModel):
    label: str = Field(min_length=1)
    sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("sha256")
    @classmethod
    def normalize_sha(cls, value: str) -> str:
        return value.lower()


class SubmissionGateRequest(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    requested_at: datetime
    authorization_ref: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    ticket_runner_profile_ref: str = Field(min_length=1)
    fencing_token: int | None = Field(default=None, ge=1)
    highest_fencing_token: int | None = Field(default=None, ge=1)
    parent_ready: bool
    active_duplicate: bool
    requested_cpus: int = Field(ge=1)
    budget_cpus: int = Field(ge=1)
    structure_hash: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    restart_hash: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    expected_restart_hash: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    script_hash: str = Field(pattern=_SHA256_PATTERN)
    expected_script_hash: str = Field(pattern=_SHA256_PATTERN)
    input_hashes: tuple[SubmissionHashBinding, ...] = ()
    expected_input_hashes: tuple[SubmissionHashBinding, ...] = ()
    purpose: str = Field(min_length=1)

    @field_validator(
        "structure_hash",
        "restart_hash",
        "expected_restart_hash",
        "script_hash",
        "expected_script_hash",
    )
    @classmethod
    def normalize_optional_sha(cls, value: str | None) -> str | None:
        return None if value is None else value.lower()

    @model_validator(mode="after")
    def validate_input_hash_labels(self) -> Self:
        labels = [item.label for item in self.input_hashes]
        if len(labels) != len(set(labels)):
            raise ValueError("input hash labels must be unique")
        expected_labels = [item.label for item in self.expected_input_hashes]
        if len(expected_labels) != len(set(expected_labels)):
            raise ValueError("expected input hash labels must be unique")
        return self


class SubmissionGateDecision(_FrozenModel):
    contract_version: str = SUBMISSION_GATE_CONTRACT_VERSION
    status: SubmissionGateStatus
    campaign_id: str
    task_key: str
    decision_sha256: str = Field(pattern=_SHA256_PATTERN)
    blockers: tuple[SubmissionGateBlockerCode, ...] = ()
    admitted_at: datetime | None = None
    authorization_ref: str
    runner_profile_ref: str
    request_sha256: str = Field(pattern=_SHA256_PATTERN)
    can_submit: bool = False
    can_promote_to_success: bool = False
    can_release_claim: bool = False

    @model_validator(mode="after")
    def validate_status_consistency(self) -> Self:
        if self.status is SubmissionGateStatus.ADMITTED:
            if self.blockers or not self.can_submit or self.admitted_at is None:
                raise ValueError("admitted decisions require empty blockers and admitted_at")
        else:
            if not self.blockers or self.can_submit or self.admitted_at is not None:
                raise ValueError("blocked decisions require blockers and no admission")
        if self.can_promote_to_success or self.can_release_claim:
            raise ValueError("submission gate cannot promote science or release claims")
        return self


def submission_gate_request_sha256(request: SubmissionGateRequest) -> str:
    payload = request.model_dump(mode="json")
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )
    ).hexdigest()


def evaluate_submission_gate(request: SubmissionGateRequest) -> SubmissionGateDecision:
    request = SubmissionGateRequest.model_validate(request.model_dump(mode="json"))
    blockers: list[SubmissionGateBlockerCode] = []

    if not request.authorization_ref.strip():
        blockers.append(SubmissionGateBlockerCode.MISSING_AUTHORIZATION)
    if request.runner_profile_ref != request.ticket_runner_profile_ref:
        blockers.append(SubmissionGateBlockerCode.AUTHORIZATION_PROFILE_MISMATCH)
    if request.active_duplicate:
        blockers.append(SubmissionGateBlockerCode.DUPLICATE_ACTIVE_TASK)
    if not request.parent_ready:
        blockers.append(SubmissionGateBlockerCode.PARENT_NOT_READY)
    if request.requested_cpus > request.budget_cpus:
        blockers.append(SubmissionGateBlockerCode.RESOURCE_BUDGET_EXCEEDED)
    if not request.structure_hash:
        blockers.append(SubmissionGateBlockerCode.MISSING_STRUCTURE_HASH)
    if request.expected_restart_hash is not None and (
        request.restart_hash is None or request.restart_hash != request.expected_restart_hash
    ):
        blockers.append(SubmissionGateBlockerCode.RESTART_HASH_MISMATCH)
    if request.script_hash != request.expected_script_hash:
        blockers.append(SubmissionGateBlockerCode.SCRIPT_HASH_MISMATCH)

    expected_by_label = {item.label: item.sha256 for item in request.expected_input_hashes}
    actual_by_label = {item.label: item.sha256 for item in request.input_hashes}
    if expected_by_label != actual_by_label:
        blockers.append(SubmissionGateBlockerCode.INPUT_HASH_MISMATCH)

    if request.highest_fencing_token is not None:
        if request.fencing_token is None:
            blockers.append(SubmissionGateBlockerCode.MISSING_FENCING_TOKEN)
        elif request.fencing_token != request.highest_fencing_token:
            blockers.append(SubmissionGateBlockerCode.FENCING_TOKEN_STALE)

    request_sha = submission_gate_request_sha256(request)
    status = SubmissionGateStatus.ADMITTED if not blockers else SubmissionGateStatus.BLOCKED
    decision_payload = {
        "blockers": [code.value for code in blockers],
        "campaign_id": request.campaign_id,
        "contract_version": SUBMISSION_GATE_CONTRACT_VERSION,
        "request_sha256": request_sha,
        "status": status.value,
        "task_key": request.task_key,
    }
    decision_sha = sha256(
        json.dumps(
            decision_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
    ).hexdigest()
    return SubmissionGateDecision(
        status=status,
        campaign_id=request.campaign_id,
        task_key=request.task_key,
        decision_sha256=decision_sha,
        blockers=tuple(blockers),
        admitted_at=request.requested_at if status is SubmissionGateStatus.ADMITTED else None,
        authorization_ref=request.authorization_ref,
        runner_profile_ref=request.runner_profile_ref,
        request_sha256=request_sha,
        can_submit=status is SubmissionGateStatus.ADMITTED,
        can_promote_to_success=False,
        can_release_claim=False,
    )
