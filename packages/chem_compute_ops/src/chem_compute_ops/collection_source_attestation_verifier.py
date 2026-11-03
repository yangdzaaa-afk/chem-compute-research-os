"""Ed25519 verification for remote collection source attestations."""

from __future__ import annotations

import base64
import binascii
from datetime import UTC
from hashlib import sha256
from typing import Self

from chem_compute_core.collection_source_attestation import (
    RemoteCollectionSourceAttestationClaimsV1,
    RemoteCollectionSourceAttestationV1,
    RemoteCollectionSourceVerificationBlockerCode,
    RemoteCollectionSourceVerificationRequestV1,
    RemoteCollectionSourceVerificationStatus,
    RemoteCollectionSourceVerificationV1,
    remote_collection_attestation_payload_bytes,
)
from chem_compute_core.contracts import DomainRef
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, model_validator

_SHA256_PATTERN = "^[0-9a-f]{64}$"
_ED25519_KEY_ID_PATTERN = "^ed25519\\.[0-9a-f]{64}$"


class RemoteCollectionSourceTrustProfile(BaseModel):
    """Allowlist entry for a deployed collection-source issuer key."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    profile_ref: DomainRef
    authority_ref: DomainRef
    key_id: str = Field(pattern=_ED25519_KEY_ID_PATTERN)
    public_key_b64: str = Field(min_length=1)
    public_key_sha256: str = Field(pattern=_SHA256_PATTERN)
    max_validity_seconds: int = Field(default=300, ge=1)
    revoked: bool = False

    @model_validator(mode="after")
    def validate_profile(self) -> Self:
        if self.profile_ref.ref_type != "collection_source_trust_profile":
            raise ValueError("collection source trust profile ref type mismatch")
        if self.authority_ref.ref_type != "collection_source_authority":
            raise ValueError("collection source authority ref type mismatch")
        public_key = _decode_base64(self.public_key_b64, "Ed25519 public key")
        if len(public_key) != 32:
            raise ValueError("Ed25519 public key must contain 32 bytes")
        digest = sha256(public_key).hexdigest()
        if self.public_key_sha256.lower() != digest:
            raise ValueError("collection source public-key hash mismatch")
        if self.key_id != f"ed25519.{digest}":
            raise ValueError("collection source key id mismatch")
        return self


class Ed25519RemoteCollectionSourceVerifier:
    def __init__(
        self,
        *,
        verifier_ref: DomainRef,
        trust_profiles: tuple[RemoteCollectionSourceTrustProfile, ...],
    ) -> None:
        if verifier_ref.ref_type != "collection_source_verifier":
            raise ValueError("collection source verifier ref type mismatch")
        if not trust_profiles:
            raise ValueError("at least one collection source trust profile is required")
        checked = tuple(
            RemoteCollectionSourceTrustProfile.model_validate(profile.model_dump(mode="python"))
            for profile in trust_profiles
        )
        keys = {
            (profile.authority_ref.ref_type, profile.authority_ref.ref_id, profile.key_id)
            for profile in checked
        }
        if len(keys) != len(checked):
            raise ValueError("collection source trust profiles must be unique")
        self._verifier_ref = verifier_ref
        self._trust_profiles = checked

    def verify(
        self,
        request: RemoteCollectionSourceVerificationRequestV1,
    ) -> RemoteCollectionSourceVerificationV1:
        checked = RemoteCollectionSourceVerificationRequestV1.model_validate(
            request.model_dump(mode="python")
        )
        claims = checked.attestation.claims
        blockers: list[RemoteCollectionSourceVerificationBlockerCode] = []
        profile = self._profile_for(claims)
        if profile is None:
            authority_exists = any(
                candidate.authority_ref == claims.issuer_authority_ref
                for candidate in self._trust_profiles
            )
            blockers.append(
                RemoteCollectionSourceVerificationBlockerCode.AUTHORITY_UNTRUSTED
                if not authority_exists
                else RemoteCollectionSourceVerificationBlockerCode.AUTHORITY_KEY_UNTRUSTED
            )
        elif profile.revoked:
            blockers.append(RemoteCollectionSourceVerificationBlockerCode.AUTHORITY_KEY_REVOKED)
        if claims.revocation_ref is not None:
            blockers.append(RemoteCollectionSourceVerificationBlockerCode.ATTESTATION_REVOKED)

        if claims.binding != checked.expected_binding:
            blockers.append(RemoteCollectionSourceVerificationBlockerCode.BINDING_MISMATCH)
        verified_at = checked.verified_at.astimezone(UTC)
        issued_at = claims.issued_at.astimezone(UTC)
        expires_at = claims.expires_at.astimezone(UTC)
        if issued_at > verified_at:
            blockers.append(RemoteCollectionSourceVerificationBlockerCode.ATTESTATION_NOT_YET_VALID)
        if expires_at < verified_at:
            blockers.append(RemoteCollectionSourceVerificationBlockerCode.ATTESTATION_EXPIRED)
        if profile is not None:
            if (expires_at - issued_at).total_seconds() > profile.max_validity_seconds:
                blockers.append(
                    RemoteCollectionSourceVerificationBlockerCode.VALIDITY_WINDOW_EXCEEDED
                )
            if not profile.revoked and not _signature_is_valid(profile, checked.attestation):
                blockers.append(RemoteCollectionSourceVerificationBlockerCode.SIGNATURE_INVALID)

        normalized = tuple(dict.fromkeys(blockers))
        status = (
            RemoteCollectionSourceVerificationStatus.VERIFIED
            if not normalized
            else RemoteCollectionSourceVerificationStatus.REJECTED
        )
        return RemoteCollectionSourceVerificationV1.issue(
            request=checked,
            verifier_ref=self._verifier_ref,
            status=status,
            blockers=normalized,
        )

    def _profile_for(
        self,
        claims: RemoteCollectionSourceAttestationClaimsV1,
    ) -> RemoteCollectionSourceTrustProfile | None:
        for profile in self._trust_profiles:
            if (
                profile.authority_ref == claims.issuer_authority_ref
                and profile.key_id == claims.issuer_key_id
            ):
                return profile
        return None


def _signature_is_valid(
    profile: RemoteCollectionSourceTrustProfile,
    attestation: RemoteCollectionSourceAttestationV1,
) -> bool:
    try:
        public_key = Ed25519PublicKey.from_public_bytes(
            _decode_base64(profile.public_key_b64, "Ed25519 public key")
        )
        signature = _decode_base64(attestation.signature_b64, "remote collection signature")
        public_key.verify(
            signature, remote_collection_attestation_payload_bytes(attestation.claims)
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
    "Ed25519RemoteCollectionSourceVerifier",
    "RemoteCollectionSourceTrustProfile",
]
