from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from hashlib import sha256
from typing import Generic, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import to_jsonable_python

from chem_compute_core.contracts import DomainRef

_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
EvidenceT = TypeVar("EvidenceT", bound=BaseModel)


class EvidenceResolutionError(RuntimeError):
    """Base failure raised by a trusted evidence resolver boundary."""


class EvidenceNotFoundError(EvidenceResolutionError):
    """The requested evidence reference does not exist."""


class EvidenceInvalidError(EvidenceResolutionError):
    """The resolved object failed storage or schema integrity checks."""


class EvidenceUntrustedError(EvidenceResolutionError):
    """The resolver cannot establish the required issuer authority."""


def canonical_model_bytes(value: BaseModel) -> bytes:
    checked = type(value).model_validate(value.model_dump(mode="python"))
    return json.dumps(
        checked.model_dump(mode="json"),
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def canonical_model_sha256(value: BaseModel) -> str:
    return sha256(canonical_model_bytes(value)).hexdigest()


def _sha256_json(payload: object) -> str:
    return sha256(
        json.dumps(
            to_jsonable_python(payload),
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("evidence timestamps must be timezone aware")
    return value.astimezone(UTC)


def _require_ref(value: DomainRef, label: str) -> None:
    if not value.ref_id.strip() or not value.ref_type.strip():
        raise ValueError(f"{label} is required")


class ArtifactDigestBinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    role: str = Field(min_length=1)
    logical_path: str = Field(min_length=1)
    media_type: str = Field(min_length=1)
    byte_size: int = Field(ge=0)
    sha256: str

    @field_validator("sha256")
    @classmethod
    def validate_sha256(cls, value: str) -> str:
        if not _SHA256_PATTERN.fullmatch(value):
            raise ValueError("artifact sha256 must be lowercase hexadecimal")
        return value


class TypedStorageReadReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    receipt_ref: DomainRef
    content_sha256: str
    storage_profile_ref: DomainRef
    resolver_profile_ref: DomainRef
    object_ref: DomainRef
    object_type: str = Field(min_length=1)
    schema_id: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    object_sha256: str
    manifest_sha256: str
    issuer_authority_ref: DomainRef
    authority_snapshot_sha256: str
    read_at: datetime
    fresh_until: datetime

    @classmethod
    def issue(cls, **values: object) -> TypedStorageReadReceipt:
        payload = cls._payload(values)
        digest = _sha256_json(payload)
        return cls(
            **values,
            receipt_ref=DomainRef(ref_id=f"storage-read.{digest}", ref_type="storage_read_receipt"),
            content_sha256=digest,
        )

    @staticmethod
    def _payload(values: dict[str, object]) -> dict[str, object]:
        return {
            key: (
                _utc(value).isoformat().replace("+00:00", "Z")
                if isinstance(value, datetime)
                else value.model_dump(mode="json")
                if isinstance(value, BaseModel)
                else value
            )
            for key, value in values.items()
            if key not in {"receipt_ref", "content_sha256"}
        }

    @field_validator(
        "content_sha256", "object_sha256", "manifest_sha256", "authority_snapshot_sha256"
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        if not _SHA256_PATTERN.fullmatch(value):
            raise ValueError("storage read receipt hash must be lowercase hexadecimal")
        return value

    @model_validator(mode="after")
    def validate_receipt(self) -> TypedStorageReadReceipt:
        for value, label in (
            (self.storage_profile_ref, "storage profile"),
            (self.resolver_profile_ref, "resolver profile"),
            (self.object_ref, "object ref"),
            (self.issuer_authority_ref, "issuer authority"),
        ):
            _require_ref(value, label)
        if self.object_ref.ref_type != self.object_type:
            raise ValueError("storage read receipt object type mismatch")
        if _utc(self.read_at) > _utc(self.fresh_until):
            raise ValueError("storage read receipt freshness is invalid")
        expected = _sha256_json(self._payload(self.model_dump(mode="python")))
        if self.content_sha256 != expected:
            raise ValueError("storage read receipt content hash mismatch")
        if self.receipt_ref != DomainRef(
            ref_id=f"storage-read.{expected}", ref_type="storage_read_receipt"
        ):
            raise ValueError("storage read receipt ref mismatch")
        return self


class ResolvedEvidenceEnvelope(BaseModel, Generic[EvidenceT]):
    model_config = ConfigDict(frozen=True, extra="forbid")

    envelope_ref: DomainRef
    envelope_sha256: str
    object_ref: DomainRef
    object_type: str = Field(min_length=1)
    schema_id: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    content: EvidenceT
    content_sha256: str
    manifest_sha256: str
    storage_read_receipt: TypedStorageReadReceipt
    resolver_profile_ref: DomainRef
    issuer_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    authority_snapshot_sha256: str
    resolved_at: datetime
    fresh_until: datetime

    @classmethod
    def issue(cls, **values: object) -> ResolvedEvidenceEnvelope[EvidenceT]:
        content = values["content"]
        if not isinstance(content, BaseModel):
            raise TypeError("typed evidence content must be a BaseModel")
        checked_content = type(content).model_validate(content.model_dump(mode="python"))
        values = {
            **values,
            "content": checked_content,
            "content_sha256": canonical_model_sha256(checked_content),
        }
        payload = cls._payload(values)
        digest = _sha256_json(payload)
        return cls(
            **values,
            envelope_ref=DomainRef(
                ref_id=f"resolved-evidence.{digest}", ref_type="resolved_evidence"
            ),
            envelope_sha256=digest,
        )

    @staticmethod
    def _payload(values: dict[str, object]) -> dict[str, object]:
        return {
            key: (
                _utc(value).isoformat().replace("+00:00", "Z")
                if isinstance(value, datetime)
                else value.model_dump(mode="json")
                if isinstance(value, BaseModel)
                else value
            )
            for key, value in values.items()
            if key not in {"envelope_ref", "envelope_sha256"}
        }

    @field_validator(
        "envelope_sha256", "content_sha256", "manifest_sha256", "authority_snapshot_sha256"
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        if not _SHA256_PATTERN.fullmatch(value):
            raise ValueError("evidence envelope hash must be lowercase hexadecimal")
        return value

    @model_validator(mode="after")
    def validate_evidence_chain(self) -> ResolvedEvidenceEnvelope[EvidenceT]:
        content = type(self.content).model_validate(self.content.model_dump(mode="python"))
        read = TypedStorageReadReceipt.model_validate(
            self.storage_read_receipt.model_dump(mode="python")
        )
        for value, label in (
            (self.object_ref, "object ref"),
            (self.resolver_profile_ref, "resolver profile"),
            (self.issuer_authority_ref, "issuer authority"),
        ):
            _require_ref(value, label)
        if self.object_ref.ref_type != self.object_type or read.object_type != self.object_type:
            raise ValueError("evidence object type mismatch")
        if read.object_ref != self.object_ref:
            raise ValueError("evidence object ref mismatch")
        if read.schema_id != self.schema_id:
            raise ValueError("evidence schema mismatch")
        if read.schema_version != self.schema_version:
            raise ValueError("evidence schema version mismatch")
        if read.revision != self.revision:
            raise ValueError("evidence revision mismatch")
        if read.resolver_profile_ref != self.resolver_profile_ref:
            raise ValueError("evidence resolver profile mismatch")
        if read.issuer_authority_ref != self.issuer_authority_ref:
            raise ValueError("evidence issuer authority mismatch")
        if read.authority_snapshot_sha256 != self.authority_snapshot_sha256:
            raise ValueError("evidence authority snapshot mismatch")
        if read.object_sha256 != self.content_sha256:
            raise ValueError("storage read receipt content hash mismatch")
        if read.manifest_sha256 != self.manifest_sha256:
            raise ValueError("storage read receipt manifest hash mismatch")
        if canonical_model_sha256(content) != self.content_sha256:
            raise ValueError("typed evidence content hash mismatch")
        if _utc(self.resolved_at) < _utc(read.read_at) or _utc(self.resolved_at) > _utc(
            self.fresh_until
        ):
            raise ValueError("evidence freshness is invalid")
        if _utc(self.fresh_until) > _utc(read.fresh_until):
            raise ValueError("evidence freshness exceeds storage read receipt")
        expected = _sha256_json(self._payload(self.model_dump(mode="python")))
        if self.envelope_sha256 != expected:
            raise ValueError("evidence envelope content hash mismatch")
        if self.envelope_ref != DomainRef(
            ref_id=f"resolved-evidence.{expected}", ref_type="resolved_evidence"
        ):
            raise ValueError("evidence envelope ref mismatch")
        return self


@runtime_checkable
class StructureReviewEvidenceResolver(Protocol):
    def resolve(
        self,
        ref: DomainRef,
        expected_type: str,
        expected_version: str,
    ) -> ResolvedEvidenceEnvelope[BaseModel]: ...


__all__ = [
    "ArtifactDigestBinding",
    "EvidenceInvalidError",
    "EvidenceNotFoundError",
    "EvidenceResolutionError",
    "EvidenceUntrustedError",
    "ResolvedEvidenceEnvelope",
    "StructureReviewEvidenceResolver",
    "TypedStorageReadReceipt",
    "canonical_model_bytes",
    "canonical_model_sha256",
]
