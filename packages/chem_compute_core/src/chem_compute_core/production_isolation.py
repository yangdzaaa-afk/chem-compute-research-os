"""Authority-verifiable production-isolation contracts.

These models bind an immutable staging observation to a trusted authority and
verifier. They do not deploy storage, create credentials, or authorize compute.
"""

from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import PureWindowsPath
from typing import Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.contracts import DomainRef

PRODUCTION_ISOLATION_ATTESTATION_CONTRACT_VERSION = (
    "chem_compute_core.production_isolation_attestation.v1"
)
PRODUCTION_ISOLATION_VERIFICATION_CONTRACT_VERSION = (
    "chem_compute_core.production_isolation_verification.v1"
)
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_ED25519_KEY_ID_PATTERN = "^ed25519\\.[0-9a-f]{64}$"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProductionIsolationVerificationStatus(StrEnum):
    VERIFIED = "verified"
    REJECTED = "rejected"


class ProductionIsolationVerificationBlockerCode(StrEnum):
    AUTHORITY_UNTRUSTED = "authority_untrusted"
    AUTHORITY_KEY_UNTRUSTED = "authority_key_untrusted"
    ENFORCEMENT_PROFILE_UNTRUSTED = "enforcement_profile_untrusted"
    SIGNATURE_INVALID = "signature_invalid"
    BINDING_MISMATCH = "binding_mismatch"
    ATTESTATION_NOT_YET_VALID = "attestation_not_yet_valid"
    ATTESTATION_EXPIRED = "attestation_expired"
    VALIDITY_WINDOW_EXCEEDED = "validity_window_exceeded"


class ProductionIsolationRequirementV1(_FrozenModel):
    verifier_ref: DomainRef
    authority_ref: DomainRef
    enforcement_profile_ref: DomainRef
    service_identity: str = Field(min_length=1)
    caller_identity: str = Field(min_length=1)
    scheduler_identity: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_requirement(self) -> Self:
        if self.verifier_ref.ref_type != "production_isolation_verifier":
            raise ValueError("production-isolation verifier ref type mismatch")
        if self.authority_ref.ref_type != "staging_isolation_authority":
            raise ValueError("production-isolation authority ref type mismatch")
        if self.enforcement_profile_ref.ref_type != ("production_isolation_enforcement_profile"):
            raise ValueError("production-isolation enforcement profile ref type mismatch")
        identities = {
            self.service_identity,
            self.caller_identity,
            self.scheduler_identity,
        }
        if len(identities) != 3:
            raise ValueError("production-isolation identities must be distinct")
        return self


class ProductionIsolationBindingV1(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    namespace: str = Field(min_length=1)
    staged_ref: DomainRef
    staged_readback_receipt_id: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    requirement: ProductionIsolationRequirementV1

    @field_validator("manifest_sha256")
    @classmethod
    def normalize_manifest_sha256(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        normalized_namespace = self.namespace.replace("\\", "/")
        namespace_parts = normalized_namespace.split("/")
        if (
            not self.namespace.strip()
            or normalized_namespace.startswith("/")
            or PureWindowsPath(self.namespace).drive
            or any(part in {"", ".", ".."} for part in namespace_parts)
        ):
            raise ValueError("production-isolation namespace must be relative and bounded")
        return self


class ProductionIsolationAttestationClaimsV1(_FrozenModel):
    contract_version: str = PRODUCTION_ISOLATION_ATTESTATION_CONTRACT_VERSION
    binding: ProductionIsolationBindingV1
    authority_key_id: str = Field(pattern=_ED25519_KEY_ID_PATTERN)
    issued_at: datetime
    expires_at: datetime

    @model_validator(mode="after")
    def validate_claims(self) -> Self:
        if self.contract_version != PRODUCTION_ISOLATION_ATTESTATION_CONTRACT_VERSION:
            raise ValueError("production-isolation attestation contract version mismatch")
        _require_aware(self.issued_at, "production-isolation issued_at")
        _require_aware(self.expires_at, "production-isolation expires_at")
        if self.expires_at <= self.issued_at:
            raise ValueError("production-isolation attestation must expire after issue")
        return self


class ProductionIsolationAttestationV1(_FrozenModel):
    contract_version: str = PRODUCTION_ISOLATION_ATTESTATION_CONTRACT_VERSION
    attestation_id: str = Field(min_length=1)
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    claims: ProductionIsolationAttestationClaimsV1
    signature_b64: str = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        claims: ProductionIsolationAttestationClaimsV1,
        signature_b64: str,
    ) -> ProductionIsolationAttestationV1:
        checked_claims = ProductionIsolationAttestationClaimsV1.model_validate(
            claims.model_dump(mode="python")
        )
        payload_sha256 = production_isolation_attestation_payload_sha256(checked_claims)
        return cls(
            attestation_id=f"production-isolation-attestation.{payload_sha256}",
            payload_sha256=payload_sha256,
            claims=checked_claims,
            signature_b64=signature_b64,
        )

    @field_validator("payload_sha256")
    @classmethod
    def normalize_payload_sha256(cls, value: str) -> str:
        return value.lower()

    @field_validator("signature_b64")
    @classmethod
    def validate_signature(cls, value: str) -> str:
        signature = _decode_base64(value, "production-isolation Ed25519 signature")
        if len(signature) != 64:
            raise ValueError("production-isolation Ed25519 signature must contain 64 bytes")
        return value

    @model_validator(mode="after")
    def validate_attestation(self) -> Self:
        if self.contract_version != PRODUCTION_ISOLATION_ATTESTATION_CONTRACT_VERSION:
            raise ValueError("production-isolation attestation contract version mismatch")
        expected = production_isolation_attestation_payload_sha256(self.claims)
        if self.payload_sha256 != expected:
            raise ValueError("production-isolation attestation payload hash mismatch")
        if self.attestation_id != f"production-isolation-attestation.{expected}":
            raise ValueError("production-isolation attestation id mismatch")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=self.attestation_id,
            ref_type="production_isolation_attestation_v1",
        )


class ProductionIsolationVerificationRequestV1(_FrozenModel):
    request_id: str = Field(min_length=1)
    expected_binding: ProductionIsolationBindingV1
    attestation: ProductionIsolationAttestationV1
    verified_at: datetime

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        _require_aware(self.verified_at, "production-isolation verified_at")
        return self


class ProductionIsolationVerificationV1(_FrozenModel):
    contract_version: str = PRODUCTION_ISOLATION_VERIFICATION_CONTRACT_VERSION
    verification_id: str = Field(min_length=1)
    request_sha256: str = Field(pattern=_SHA256_PATTERN)
    request: ProductionIsolationVerificationRequestV1
    verifier_ref: DomainRef
    status: ProductionIsolationVerificationStatus
    blockers: tuple[ProductionIsolationVerificationBlockerCode, ...] = ()
    can_admit_submission: bool = False

    @classmethod
    def issue(
        cls,
        *,
        request: ProductionIsolationVerificationRequestV1,
        verifier_ref: DomainRef,
        status: ProductionIsolationVerificationStatus,
        blockers: tuple[ProductionIsolationVerificationBlockerCode, ...],
    ) -> ProductionIsolationVerificationV1:
        checked_request = ProductionIsolationVerificationRequestV1.model_validate(
            request.model_dump(mode="python")
        )
        normalized_blockers = tuple(dict.fromkeys(blockers))
        request_sha256 = production_isolation_verification_request_sha256(checked_request)
        digest = _verification_sha256(
            request_sha256=request_sha256,
            verifier_ref=verifier_ref,
            status=status,
            blockers=normalized_blockers,
        )
        return cls(
            verification_id=f"production-isolation-verification.{digest}",
            request_sha256=request_sha256,
            request=checked_request,
            verifier_ref=verifier_ref,
            status=status,
            blockers=normalized_blockers,
            can_admit_submission=status is ProductionIsolationVerificationStatus.VERIFIED,
        )

    @field_validator("request_sha256")
    @classmethod
    def normalize_request_sha256(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_verification(self) -> Self:
        if self.contract_version != PRODUCTION_ISOLATION_VERIFICATION_CONTRACT_VERSION:
            raise ValueError("production-isolation verification contract version mismatch")
        request_sha256 = production_isolation_verification_request_sha256(self.request)
        if self.request_sha256 != request_sha256:
            raise ValueError("production-isolation verification request hash mismatch")
        if self.verifier_ref != self.request.expected_binding.requirement.verifier_ref:
            raise ValueError("production-isolation verifier binding mismatch")
        digest = _verification_sha256(
            request_sha256=request_sha256,
            verifier_ref=self.verifier_ref,
            status=self.status,
            blockers=self.blockers,
        )
        if self.verification_id != f"production-isolation-verification.{digest}":
            raise ValueError("production-isolation verification id mismatch")
        if self.status is ProductionIsolationVerificationStatus.VERIFIED:
            if self.blockers or not self.can_admit_submission:
                raise ValueError("verified production isolation cannot contain blockers")
        elif not self.blockers or self.can_admit_submission:
            raise ValueError("rejected production isolation requires blockers")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=self.verification_id,
            ref_type="production_isolation_verification_v1",
        )


class ProductionIsolationVerifierPort(Protocol):
    def verify(
        self,
        request: ProductionIsolationVerificationRequestV1,
    ) -> ProductionIsolationVerificationV1: ...


def production_isolation_attestation_payload_bytes(
    claims: ProductionIsolationAttestationClaimsV1,
) -> bytes:
    checked = ProductionIsolationAttestationClaimsV1.model_validate(
        claims.model_dump(mode="python")
    )
    return _canonical_json_bytes(checked.model_dump(mode="json"))


def production_isolation_attestation_payload_sha256(
    claims: ProductionIsolationAttestationClaimsV1,
) -> str:
    return sha256(production_isolation_attestation_payload_bytes(claims)).hexdigest()


def production_isolation_verification_request_sha256(
    request: ProductionIsolationVerificationRequestV1,
) -> str:
    checked = ProductionIsolationVerificationRequestV1.model_validate(
        request.model_dump(mode="python")
    )
    return sha256(_canonical_json_bytes(checked.model_dump(mode="json"))).hexdigest()


def _verification_sha256(
    *,
    request_sha256: str,
    verifier_ref: DomainRef,
    status: ProductionIsolationVerificationStatus,
    blockers: tuple[ProductionIsolationVerificationBlockerCode, ...],
) -> str:
    return sha256(
        _canonical_json_bytes(
            {
                "blockers": [blocker.value for blocker in blockers],
                "contract_version": PRODUCTION_ISOLATION_VERIFICATION_CONTRACT_VERSION,
                "request_sha256": request_sha256,
                "status": status.value,
                "verifier_ref": verifier_ref.model_dump(mode="json"),
            }
        )
    ).hexdigest()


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
        raise ValueError(f"{label} is not valid base64") from exc


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


__all__ = [
    "PRODUCTION_ISOLATION_ATTESTATION_CONTRACT_VERSION",
    "PRODUCTION_ISOLATION_VERIFICATION_CONTRACT_VERSION",
    "ProductionIsolationAttestationClaimsV1",
    "ProductionIsolationAttestationV1",
    "ProductionIsolationBindingV1",
    "ProductionIsolationRequirementV1",
    "ProductionIsolationVerificationBlockerCode",
    "ProductionIsolationVerificationRequestV1",
    "ProductionIsolationVerificationStatus",
    "ProductionIsolationVerificationV1",
    "ProductionIsolationVerifierPort",
    "production_isolation_attestation_payload_bytes",
    "production_isolation_attestation_payload_sha256",
    "production_isolation_verification_request_sha256",
]
