"""Ed25519 verifier for Core production-isolation attestations."""

from __future__ import annotations

import base64
import binascii
from hashlib import sha256
from typing import Self

from chem_compute_core.contracts import DomainRef
from chem_compute_core.production_isolation import (
    ProductionIsolationVerificationBlockerCode,
    ProductionIsolationVerificationRequestV1,
    ProductionIsolationVerificationStatus,
    ProductionIsolationVerificationV1,
    production_isolation_attestation_payload_bytes,
)
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_SHA256_PATTERN = "^[0-9a-f]{64}$"
_ED25519_KEY_ID_PATTERN = "^ed25519\\.[0-9a-f]{64}$"


class Ed25519ProductionIsolationTrustProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    profile_ref: DomainRef
    authority_ref: DomainRef
    enforcement_profile_ref: DomainRef
    key_id: str = Field(pattern=_ED25519_KEY_ID_PATTERN)
    public_key_b64: str = Field(min_length=1)
    public_key_sha256: str = Field(pattern=_SHA256_PATTERN)
    max_validity_seconds: int = Field(default=300, ge=1)

    @field_validator("public_key_sha256")
    @classmethod
    def normalize_public_key_sha256(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_profile(self) -> Self:
        if self.profile_ref.ref_type != "production_isolation_trust_profile":
            raise ValueError("production-isolation trust profile ref type mismatch")
        if self.authority_ref.ref_type != "staging_isolation_authority":
            raise ValueError("production-isolation authority ref type mismatch")
        if self.enforcement_profile_ref.ref_type != ("production_isolation_enforcement_profile"):
            raise ValueError("production-isolation enforcement profile ref type mismatch")
        public_key = _decode_base64(self.public_key_b64, "Ed25519 public key")
        if len(public_key) != 32:
            raise ValueError("Ed25519 public key must contain 32 bytes")
        public_key_sha256 = sha256(public_key).hexdigest()
        if self.public_key_sha256 != public_key_sha256:
            raise ValueError("production-isolation public-key hash mismatch")
        if self.key_id != f"ed25519.{public_key_sha256}":
            raise ValueError("production-isolation key id mismatch")
        return self


class Ed25519ProductionIsolationVerifier:
    def __init__(
        self,
        *,
        verifier_ref: DomainRef,
        trust_profiles: tuple[Ed25519ProductionIsolationTrustProfile, ...],
    ) -> None:
        if verifier_ref.ref_type != "production_isolation_verifier":
            raise ValueError("production-isolation verifier ref type mismatch")
        if not trust_profiles:
            raise ValueError("at least one production-isolation trust profile is required")
        checked_profiles = tuple(
            Ed25519ProductionIsolationTrustProfile.model_validate(profile.model_dump(mode="python"))
            for profile in trust_profiles
        )
        profile_keys = {
            (
                profile.authority_ref.ref_type,
                profile.authority_ref.ref_id,
                profile.key_id,
                profile.enforcement_profile_ref.ref_type,
                profile.enforcement_profile_ref.ref_id,
            )
            for profile in checked_profiles
        }
        if len(profile_keys) != len(checked_profiles):
            raise ValueError("production-isolation trust profiles must be unique")
        self._verifier_ref = verifier_ref
        self._trust_profiles = checked_profiles

    def verify(
        self,
        request: ProductionIsolationVerificationRequestV1,
    ) -> ProductionIsolationVerificationV1:
        checked = ProductionIsolationVerificationRequestV1.model_validate(
            request.model_dump(mode="python")
        )
        blockers: list[ProductionIsolationVerificationBlockerCode] = []
        claims = checked.attestation.claims
        signed_binding = claims.binding
        expected_binding = checked.expected_binding
        requirement = signed_binding.requirement

        if (
            signed_binding != expected_binding
            or expected_binding.requirement.verifier_ref != self._verifier_ref
        ):
            blockers.append(ProductionIsolationVerificationBlockerCode.BINDING_MISMATCH)

        authority_profiles = tuple(
            profile
            for profile in self._trust_profiles
            if profile.authority_ref == requirement.authority_ref
        )
        profile: Ed25519ProductionIsolationTrustProfile | None = None
        if not authority_profiles:
            blockers.append(ProductionIsolationVerificationBlockerCode.AUTHORITY_UNTRUSTED)
        else:
            key_profiles = tuple(
                candidate
                for candidate in authority_profiles
                if candidate.key_id == claims.authority_key_id
            )
            if not key_profiles:
                blockers.append(ProductionIsolationVerificationBlockerCode.AUTHORITY_KEY_UNTRUSTED)
            else:
                enforcement_profiles = tuple(
                    candidate
                    for candidate in key_profiles
                    if candidate.enforcement_profile_ref == requirement.enforcement_profile_ref
                )
                if not enforcement_profiles:
                    blockers.append(
                        ProductionIsolationVerificationBlockerCode.ENFORCEMENT_PROFILE_UNTRUSTED
                    )
                else:
                    profile = enforcement_profiles[0]

        if claims.issued_at > checked.verified_at:
            blockers.append(ProductionIsolationVerificationBlockerCode.ATTESTATION_NOT_YET_VALID)
        if claims.expires_at < checked.verified_at:
            blockers.append(ProductionIsolationVerificationBlockerCode.ATTESTATION_EXPIRED)
        if profile is not None:
            validity_seconds = (claims.expires_at - claims.issued_at).total_seconds()
            if validity_seconds > profile.max_validity_seconds:
                blockers.append(ProductionIsolationVerificationBlockerCode.VALIDITY_WINDOW_EXCEEDED)
            if not _signature_is_valid(profile, checked):
                blockers.append(ProductionIsolationVerificationBlockerCode.SIGNATURE_INVALID)

        normalized_blockers = tuple(dict.fromkeys(blockers))
        status = (
            ProductionIsolationVerificationStatus.VERIFIED
            if not normalized_blockers
            else ProductionIsolationVerificationStatus.REJECTED
        )
        return ProductionIsolationVerificationV1.issue(
            request=checked,
            verifier_ref=self._verifier_ref,
            status=status,
            blockers=normalized_blockers,
        )


def _signature_is_valid(
    profile: Ed25519ProductionIsolationTrustProfile,
    request: ProductionIsolationVerificationRequestV1,
) -> bool:
    try:
        public_key = Ed25519PublicKey.from_public_bytes(
            _decode_base64(profile.public_key_b64, "Ed25519 public key")
        )
        signature = _decode_base64(
            request.attestation.signature_b64,
            "production-isolation Ed25519 signature",
        )
        public_key.verify(
            signature,
            production_isolation_attestation_payload_bytes(request.attestation.claims),
        )
    except (InvalidSignature, ValueError):
        return False
    return True


def _decode_base64(value: str, label: str) -> bytes:
    try:
        return base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ValueError(f"{label} is not valid base64") from exc


__all__ = [
    "Ed25519ProductionIsolationTrustProfile",
    "Ed25519ProductionIsolationVerifier",
]
