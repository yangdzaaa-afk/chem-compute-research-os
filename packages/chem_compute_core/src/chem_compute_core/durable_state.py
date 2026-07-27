from __future__ import annotations

import json
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from typing import Any, Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

DURABLE_STATE_CONTRACT_VERSION = "chem_compute_core.durable_state.v1"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DurableStateKey(_FrozenModel):
    scope: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_key(self) -> Self:
        for value in (self.scope, self.entity_id):
            if value != value.strip() or any(character in value for character in "\r\n\0"):
                raise ValueError("durable state keys must be normalized")
        return self


class DurableStateRecord(_FrozenModel):
    contract_version: str = DURABLE_STATE_CONTRACT_VERSION
    key: DurableStateKey
    schema_ref: str = Field(min_length=1)
    revision: int = Field(ge=1)
    payload: dict[str, Any]
    payload_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    recorded_at: datetime

    @classmethod
    def issue(
        cls,
        *,
        key: DurableStateKey,
        schema_ref: str,
        revision: int,
        payload: dict[str, Any],
        recorded_at: datetime,
    ) -> DurableStateRecord:
        return cls(
            key=key,
            schema_ref=schema_ref,
            revision=revision,
            payload=payload,
            payload_sha256=durable_state_payload_sha256(payload),
            recorded_at=recorded_at,
        )

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        if self.contract_version != DURABLE_STATE_CONTRACT_VERSION:
            raise ValueError("durable state contract version mismatch")
        if self.schema_ref != self.schema_ref.strip():
            raise ValueError("durable state schema ref must be normalized")
        _require_aware(self.recorded_at, "recorded_at")
        if self.payload_sha256 != durable_state_payload_sha256(self.payload):
            raise ValueError("durable state payload hash mismatch")
        return self


class DurableStateWriteRequest(_FrozenModel):
    key: DurableStateKey
    schema_ref: str = Field(min_length=1)
    expected_revision: int = Field(ge=0)
    payload: dict[str, Any]
    recorded_at: datetime

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if self.schema_ref != self.schema_ref.strip():
            raise ValueError("durable state schema ref must be normalized")
        _require_aware(self.recorded_at, "recorded_at")
        durable_state_payload_sha256(self.payload)
        return self


class DurableStateWriteStatus(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    IDEMPOTENT_REPLAY = "idempotent_replay"
    CONFLICT = "conflict"


class DurableStateWriteReceipt(_FrozenModel):
    contract_version: str = DURABLE_STATE_CONTRACT_VERSION
    status: DurableStateWriteStatus
    current_revision: int = Field(ge=0)
    record: DurableStateRecord | None = None
    blockers: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_receipt(self) -> Self:
        if self.contract_version != DURABLE_STATE_CONTRACT_VERSION:
            raise ValueError("durable state receipt contract version mismatch")
        if self.status in {
            DurableStateWriteStatus.CREATED,
            DurableStateWriteStatus.UPDATED,
            DurableStateWriteStatus.IDEMPOTENT_REPLAY,
        }:
            if self.record is None or self.record.revision != self.current_revision:
                raise ValueError("successful durable state receipt requires its current record")
            if self.blockers:
                raise ValueError("successful durable state receipt cannot have blockers")
        elif not self.blockers:
            raise ValueError("conflicting durable state receipt requires blockers")
        if self.record is not None and self.record.revision != self.current_revision:
            raise ValueError("durable state receipt revision mismatch")
        return self


@runtime_checkable
class DurableStateStorePort(Protocol):
    def read(self, key: DurableStateKey) -> DurableStateRecord | None: ...

    def compare_and_set(
        self,
        request: DurableStateWriteRequest,
    ) -> DurableStateWriteReceipt: ...


def durable_state_payload_sha256(payload: dict[str, Any]) -> str:
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")
    value.astimezone(UTC)


__all__ = [
    "DURABLE_STATE_CONTRACT_VERSION",
    "DurableStateKey",
    "DurableStateRecord",
    "DurableStateStorePort",
    "DurableStateWriteReceipt",
    "DurableStateWriteRequest",
    "DurableStateWriteStatus",
    "durable_state_payload_sha256",
]
