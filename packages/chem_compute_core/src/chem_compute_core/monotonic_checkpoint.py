from __future__ import annotations

import json
from enum import StrEnum
from hashlib import sha256
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

MONOTONIC_CHECKPOINT_CONTRACT_VERSION = "chem_compute_core.monotonic_checkpoint.v1"
_SHA256_PATTERN = r"^[0-9a-f]{64}$"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MonotonicCheckpointRecord(_FrozenModel):
    contract_version: str = MONOTONIC_CHECKPOINT_CONTRACT_VERSION
    authority_id: str = Field(min_length=1)
    sequence: int = Field(ge=1)
    previous_record_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    partition_key: str = Field(min_length=1)
    partition_sequence: int = Field(ge=1)
    partition_record_sha256: str = Field(pattern=_SHA256_PATTERN)
    previous_partition_record_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    record_sha256: str = Field(pattern=_SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_record(self) -> MonotonicCheckpointRecord:
        if self.contract_version != MONOTONIC_CHECKPOINT_CONTRACT_VERSION:
            raise ValueError("monotonic checkpoint contract version mismatch")
        if (self.sequence == 1) != (self.previous_record_sha256 is None):
            raise ValueError("monotonic checkpoint authority chain start is invalid")
        if (self.partition_sequence == 1) != (self.previous_partition_record_sha256 is None):
            raise ValueError("monotonic checkpoint partition chain start is invalid")
        expected = _record_sha256(self.model_dump(mode="json", exclude={"record_sha256"}))
        if self.record_sha256 != expected:
            raise ValueError("monotonic checkpoint record hash mismatch")
        return self

    @classmethod
    def issue(
        cls,
        *,
        authority_id: str,
        sequence: int,
        previous_record_sha256: str | None,
        partition_key: str,
        partition_sequence: int,
        partition_record_sha256: str,
        previous_partition_record_sha256: str | None,
    ) -> MonotonicCheckpointRecord:
        payload: dict[str, Any] = {
            "contract_version": MONOTONIC_CHECKPOINT_CONTRACT_VERSION,
            "authority_id": authority_id,
            "sequence": sequence,
            "previous_record_sha256": previous_record_sha256,
            "partition_key": partition_key,
            "partition_sequence": partition_sequence,
            "partition_record_sha256": partition_record_sha256.lower(),
            "previous_partition_record_sha256": previous_partition_record_sha256,
        }
        return cls.model_validate({**payload, "record_sha256": _record_sha256(payload)})


class MonotonicCheckpointAppendRequest(_FrozenModel):
    contract_version: str = MONOTONIC_CHECKPOINT_CONTRACT_VERSION
    authority_id: str = Field(min_length=1)
    expected_sequence: int = Field(ge=0)
    expected_record_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    partition_key: str = Field(min_length=1)
    expected_partition_sequence: int = Field(ge=0)
    expected_partition_record_sha256: str | None = Field(
        default=None, pattern=_SHA256_PATTERN
    )
    next_partition_record_sha256: str = Field(pattern=_SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_request(self) -> MonotonicCheckpointAppendRequest:
        if self.contract_version != MONOTONIC_CHECKPOINT_CONTRACT_VERSION:
            raise ValueError("monotonic checkpoint request version mismatch")
        if (self.expected_sequence == 0) != (self.expected_record_sha256 is None):
            raise ValueError("expected authority checkpoint is inconsistent")
        if (self.expected_partition_sequence == 0) != (
            self.expected_partition_record_sha256 is None
        ):
            raise ValueError("expected partition checkpoint is inconsistent")
        return self


class MonotonicCheckpointAppendStatus(StrEnum):
    APPENDED = "appended"
    CONFLICT = "conflict"
    IDEMPOTENT_REPLAY = "idempotent_replay"


class MonotonicCheckpointAppendReceipt(_FrozenModel):
    contract_version: str = MONOTONIC_CHECKPOINT_CONTRACT_VERSION
    status: MonotonicCheckpointAppendStatus
    latest: MonotonicCheckpointRecord | None = None
    blockers: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_receipt(self) -> MonotonicCheckpointAppendReceipt:
        if self.contract_version != MONOTONIC_CHECKPOINT_CONTRACT_VERSION:
            raise ValueError("monotonic checkpoint receipt version mismatch")
        if self.status is MonotonicCheckpointAppendStatus.CONFLICT:
            if not self.blockers:
                raise ValueError("conflicting checkpoint receipt requires blockers")
        elif self.latest is None or self.blockers:
            raise ValueError("successful checkpoint receipt requires latest record only")
        return self


@runtime_checkable
class MonotonicCheckpointStorePort(Protocol):
    def read_latest(self, authority_id: str) -> MonotonicCheckpointRecord | None: ...

    def read_latest_for_partition(
        self,
        authority_id: str,
        partition_key: str,
    ) -> MonotonicCheckpointRecord | None: ...

    def append(
        self,
        request: MonotonicCheckpointAppendRequest,
    ) -> MonotonicCheckpointAppendReceipt: ...


def _record_sha256(payload: dict[str, Any]) -> str:
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )
    ).hexdigest()


__all__ = [
    "MONOTONIC_CHECKPOINT_CONTRACT_VERSION",
    "MonotonicCheckpointAppendReceipt",
    "MonotonicCheckpointAppendRequest",
    "MonotonicCheckpointAppendStatus",
    "MonotonicCheckpointRecord",
    "MonotonicCheckpointStorePort",
]
