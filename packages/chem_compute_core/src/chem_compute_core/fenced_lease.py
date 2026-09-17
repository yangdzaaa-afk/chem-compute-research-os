"""Fenced campaign ownership lease contract.

Only the highest fencing token for a campaign/task aggregate may advance
ownership-sensitive state. This module records lease facts; it does not grant
scheduler submission, scientific qualification, claim release, or promotion.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FENCED_LEASE_CONTRACT_VERSION = "chem_compute_core.fenced_lease.v2"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class FencedLeaseState(StrEnum):
    ACQUIRED = "acquired"
    RENEWED = "renewed"
    RELEASED = "released"
    EXPIRED = "expired"
    FENCED_OUT = "fenced_out"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FencedLeaseKey(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)


class FencedLeaseGrant(_FrozenModel):
    key: FencedLeaseKey
    fencing_token: int = Field(ge=1)
    state: FencedLeaseState
    acquired_at: datetime
    expires_at: datetime
    lease_id: str = Field(pattern=_SHA256_PATTERN)
    previous_fencing_token: int | None = Field(default=None, ge=1)

    @field_validator("lease_id")
    @classmethod
    def normalize_lease_id(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_timeline(self) -> Self:
        if self.expires_at <= self.acquired_at:
            raise ValueError("lease expires_at must be later than acquired_at")
        if (
            self.previous_fencing_token is not None
            and self.previous_fencing_token >= self.fencing_token
        ):
            raise ValueError("fencing tokens must strictly increase")
        return self


class FencedLeaseAcquireRequest(_FrozenModel):
    key: FencedLeaseKey
    requested_at: datetime
    ttl_seconds: int = Field(ge=1, le=86_400)
    purpose: str = Field(min_length=1)


class FencedLeaseRenewRequest(_FrozenModel):
    key: FencedLeaseKey
    fencing_token: int = Field(ge=1)
    requested_at: datetime
    ttl_seconds: int = Field(ge=1, le=86_400)


class FencedLeaseReleaseRequest(_FrozenModel):
    key: FencedLeaseKey
    fencing_token: int = Field(ge=1)
    requested_at: datetime
    reason: str = Field(min_length=1)


class FencedLeaseDecision(_FrozenModel):
    status: str
    grant: FencedLeaseGrant | None = None
    failure_class: str | None = None
    observed_highest_token: int | None = Field(default=None, ge=1)


def fenced_lease_id(key: FencedLeaseKey, fencing_token: int, acquired_at: datetime) -> str:
    payload = {
        "acquired_at": acquired_at.isoformat(),
        "campaign_id": key.campaign_id,
        "contract_version": FENCED_LEASE_CONTRACT_VERSION,
        "fencing_token": fencing_token,
        "owner_id": key.owner_id,
        "task_key": key.task_key,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "utf-8"
    )
    return sha256(encoded).hexdigest()


def may_advance_with_token(*, candidate_token: int, highest_token: int | None) -> bool:
    """Return True only when the candidate is the current highest fencing token."""

    if candidate_token < 1:
        raise ValueError("fencing token must be >= 1")
    if highest_token is None:
        return True
    return candidate_token == highest_token


def next_fencing_token(highest_token: int | None) -> int:
    if highest_token is None:
        return 1
    if highest_token < 1:
        raise ValueError("highest fencing token must be >= 1")
    return highest_token + 1


def decide_acquire(
    request: FencedLeaseAcquireRequest,
    *,
    current: FencedLeaseGrant | None,
    highest_token: int | None,
) -> FencedLeaseDecision:
    request = FencedLeaseAcquireRequest.model_validate(request.model_dump(mode="json"))
    if current is not None and current.state in {
        FencedLeaseState.ACQUIRED,
        FencedLeaseState.RENEWED,
    }:
        if (
            current.expires_at > request.requested_at
            and current.key.owner_id != request.key.owner_id
        ):
            return FencedLeaseDecision(
                status="failed",
                failure_class="lease_held_by_other_owner",
                observed_highest_token=highest_token or current.fencing_token,
            )
        if (
            current.expires_at > request.requested_at
            and current.key.owner_id == request.key.owner_id
            and may_advance_with_token(
                candidate_token=current.fencing_token,
                highest_token=highest_token or current.fencing_token,
            )
        ):
            return FencedLeaseDecision(
                status="idempotent_replay",
                grant=current,
                observed_highest_token=highest_token or current.fencing_token,
            )
    token = next_fencing_token(highest_token)
    expires_at = request.requested_at + timedelta(seconds=request.ttl_seconds)
    grant = FencedLeaseGrant(
        key=request.key,
        fencing_token=token,
        state=FencedLeaseState.ACQUIRED,
        acquired_at=request.requested_at,
        expires_at=expires_at,
        lease_id=fenced_lease_id(request.key, token, request.requested_at),
        previous_fencing_token=highest_token,
    )
    return FencedLeaseDecision(
        status="acquired",
        grant=grant,
        observed_highest_token=token,
    )


def decide_renew(
    request: FencedLeaseRenewRequest,
    *,
    current: FencedLeaseGrant | None,
    highest_token: int | None,
) -> FencedLeaseDecision:
    request = FencedLeaseRenewRequest.model_validate(request.model_dump(mode="json"))
    if current is None:
        return FencedLeaseDecision(
            status="failed",
            failure_class="lease_missing",
            observed_highest_token=highest_token,
        )
    if current.key != request.key:
        return FencedLeaseDecision(
            status="failed",
            failure_class="lease_key_mismatch",
            observed_highest_token=highest_token,
        )
    if not may_advance_with_token(
        candidate_token=request.fencing_token,
        highest_token=highest_token or current.fencing_token,
    ):
        return FencedLeaseDecision(
            status="failed",
            failure_class="stale_fencing_token",
            observed_highest_token=highest_token or current.fencing_token,
        )
    if current.fencing_token != request.fencing_token:
        return FencedLeaseDecision(
            status="failed",
            failure_class="stale_fencing_token",
            observed_highest_token=highest_token or current.fencing_token,
        )
    if current.expires_at <= request.requested_at:
        return FencedLeaseDecision(
            status="failed",
            failure_class="lease_expired",
            observed_highest_token=highest_token or current.fencing_token,
        )
    expires_at = request.requested_at + timedelta(seconds=request.ttl_seconds)
    grant = current.model_copy(
        update={
            "state": FencedLeaseState.RENEWED,
            "expires_at": expires_at,
        }
    )
    return FencedLeaseDecision(
        status="renewed",
        grant=grant,
        observed_highest_token=highest_token or current.fencing_token,
    )


def decide_release(
    request: FencedLeaseReleaseRequest,
    *,
    current: FencedLeaseGrant | None,
    highest_token: int | None,
) -> FencedLeaseDecision:
    request = FencedLeaseReleaseRequest.model_validate(request.model_dump(mode="json"))
    if current is None:
        return FencedLeaseDecision(
            status="failed",
            failure_class="lease_missing",
            observed_highest_token=highest_token,
        )
    if current.key != request.key:
        return FencedLeaseDecision(
            status="failed",
            failure_class="lease_key_mismatch",
            observed_highest_token=highest_token or current.fencing_token,
        )
    if not may_advance_with_token(
        candidate_token=request.fencing_token,
        highest_token=highest_token or current.fencing_token,
    ):
        return FencedLeaseDecision(
            status="failed",
            failure_class="stale_fencing_token",
            observed_highest_token=highest_token or current.fencing_token,
        )
    if current.fencing_token != request.fencing_token:
        return FencedLeaseDecision(
            status="failed",
            failure_class="stale_fencing_token",
            observed_highest_token=highest_token or current.fencing_token,
        )
    grant = current.model_copy(update={"state": FencedLeaseState.RELEASED})
    return FencedLeaseDecision(
        status="released",
        grant=grant,
        observed_highest_token=highest_token or current.fencing_token,
    )
