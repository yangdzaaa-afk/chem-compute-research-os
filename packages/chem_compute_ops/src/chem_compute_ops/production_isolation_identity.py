"""Dedicated DPAPI-protected Ed25519 identity for production staging."""

from __future__ import annotations

import base64
import binascii
import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, Protocol, Self

from chem_compute_core.contracts import DomainRef
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

PRODUCTION_ISOLATION_IDENTITY_VERSION = "chem_compute_ops.production_isolation_signing_identity.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_KEY_ID_PATTERN = "^ed25519\\.[0-9a-f]{64}$"


class PrivateKeyProtector(Protocol):
    def protect(self, plaintext: bytes) -> bytes: ...

    def unprotect(self, protected: bytes) -> bytes: ...


class _ProductionIsolationIdentityRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = PRODUCTION_ISOLATION_IDENTITY_VERSION
    key_id: str = Field(pattern=_KEY_ID_PATTERN)
    authority_ref: DomainRef
    public_key_b64: str = Field(min_length=1)
    public_key_sha256: str = Field(pattern=_SHA256_PATTERN)
    protected_private_key_b64: str = Field(min_length=1)
    protection_scope: Literal["windows-dpapi-current-user"] = "windows-dpapi-current-user"
    created_at: datetime
    record_sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("public_key_sha256", "record_sha256")
    @classmethod
    def normalize_digest(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        if self.contract_version != PRODUCTION_ISOLATION_IDENTITY_VERSION:
            raise ValueError("production-isolation identity version mismatch")
        if self.authority_ref.ref_type != "staging_isolation_authority":
            raise ValueError("production-isolation identity authority type mismatch")
        _require_aware(self.created_at)
        public_key = _decode_base64(self.public_key_b64, "public key")
        if len(public_key) != 32:
            raise ValueError("production-isolation public key must contain 32 bytes")
        digest = sha256(public_key).hexdigest()
        if self.public_key_sha256 != digest or self.key_id != f"ed25519.{digest}":
            raise ValueError("production-isolation identity public-key binding mismatch")
        _decode_base64(self.protected_private_key_b64, "protected private key")
        expected = _record_sha256(self.model_dump(mode="json", exclude={"record_sha256"}))
        if self.record_sha256 != expected:
            raise ValueError("production-isolation identity record hash mismatch")
        return self


class Ed25519ProductionIsolationSigningIdentity:
    def __init__(
        self,
        record: _ProductionIsolationIdentityRecord,
        private_key: Ed25519PrivateKey,
    ) -> None:
        public_key = private_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        if sha256(public_key).hexdigest() != record.public_key_sha256:
            raise ValueError("production-isolation protected key binding mismatch")
        self._record = record
        self._private_key = private_key

    @classmethod
    def create(
        cls,
        path: Path,
        *,
        authority_ref: DomainRef,
        protector: PrivateKeyProtector,
        clock: Callable[[], datetime] | None = None,
    ) -> Ed25519ProductionIsolationSigningIdentity:
        target = path.resolve(strict=False)
        if target.exists():
            raise FileExistsError(f"production-isolation identity already exists: {target}")
        if authority_ref.ref_type != "staging_isolation_authority":
            raise ValueError("production-isolation identity authority type mismatch")
        private_key = Ed25519PrivateKey.generate()
        private_bytes = private_key.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        public_bytes = private_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        public_digest = sha256(public_bytes).hexdigest()
        values: dict[str, Any] = {
            "key_id": f"ed25519.{public_digest}",
            "authority_ref": authority_ref,
            "public_key_b64": base64.b64encode(public_bytes).decode("ascii"),
            "public_key_sha256": public_digest,
            "protected_private_key_b64": base64.b64encode(protector.protect(private_bytes)).decode(
                "ascii"
            ),
            "created_at": _utc((clock or (lambda: datetime.now(UTC)))()),
        }
        unchecked = _ProductionIsolationIdentityRecord.model_construct(
            **values,
            record_sha256="0" * 64,
        )
        record_payload = unchecked.model_dump(mode="json", exclude={"record_sha256"})
        record = _ProductionIsolationIdentityRecord(
            **values,
            record_sha256=_record_sha256(record_payload),
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        data = _canonical_json_bytes(record.model_dump(mode="json")) + b"\n"
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return cls(record, private_key)

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        expected_authority_ref: DomainRef,
        protector: PrivateKeyProtector,
    ) -> Ed25519ProductionIsolationSigningIdentity:
        try:
            record = _ProductionIsolationIdentityRecord.model_validate_json(path.read_bytes())
            if record.authority_ref != expected_authority_ref:
                raise ValueError("production-isolation identity authority mismatch")
            protected = _decode_base64(
                record.protected_private_key_b64,
                "protected private key",
            )
            private_key = Ed25519PrivateKey.from_private_bytes(protector.unprotect(protected))
        except (OSError, ValidationError, ValueError) as exc:
            raise ValueError("production-isolation signing identity could not be loaded") from exc
        return cls(record, private_key)

    @property
    def key_id(self) -> str:
        return self._record.key_id

    @property
    def authority_ref(self) -> DomainRef:
        return self._record.authority_ref

    @property
    def public_key_b64(self) -> str:
        return self._record.public_key_b64

    @property
    def public_key_sha256(self) -> str:
        return self._record.public_key_sha256

    @property
    def identity_record_sha256(self) -> str:
        return self._record.record_sha256

    def sign(self, payload: bytes) -> str:
        if not payload:
            raise ValueError("production-isolation signed payload must not be empty")
        return base64.b64encode(self._private_key.sign(payload)).decode("ascii")

    def verify(self, payload: bytes, signature_b64: str) -> bool:
        try:
            signature = _decode_base64(signature_b64, "signature")
            public_key = Ed25519PublicKey.from_public_bytes(
                _decode_base64(self._record.public_key_b64, "public key")
            )
            public_key.verify(signature, payload)
        except (InvalidSignature, ValueError):
            return False
        return True


def _record_sha256(value: object) -> str:
    return sha256(_canonical_json_bytes(value)).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def _decode_base64(value: str, label: str) -> bytes:
    try:
        return base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ValueError(f"production-isolation {label} is not valid base64") from exc


def _utc(value: datetime) -> datetime:
    _require_aware(value)
    return value.astimezone(UTC)


def _require_aware(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("production-isolation identity timestamp must be timezone-aware")


__all__ = [
    "PRODUCTION_ISOLATION_IDENTITY_VERSION",
    "Ed25519ProductionIsolationSigningIdentity",
    "PrivateKeyProtector",
]
