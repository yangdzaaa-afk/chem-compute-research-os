from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import chem_compute_core as core
import chem_compute_ops as ops

NOW = datetime(2026, 7, 27, 11, 0, tzinfo=UTC)


def _public_key_values(private_key: Ed25519PrivateKey) -> tuple[str, str, str]:
    public_bytes = private_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    public_key_sha256 = sha256(public_bytes).hexdigest()
    return (
        base64.b64encode(public_bytes).decode("ascii"),
        public_key_sha256,
        f"ed25519.{public_key_sha256}",
    )


def _verifier_ref() -> core.DomainRef:
    return core.DomainRef(
        ref_id="production-isolation-verifier.fixture",
        ref_type="production_isolation_verifier",
    )


def _authority_ref(name: str = "fixture") -> core.DomainRef:
    return core.DomainRef(
        ref_id=f"staging-isolation.{name}",
        ref_type="staging_isolation_authority",
    )


def _enforcement_ref(name: str = "fixture") -> core.DomainRef:
    return core.DomainRef(
        ref_id=f"object-lock-compliance.{name}",
        ref_type="production_isolation_enforcement_profile",
    )


def _requirement(
    *,
    authority_ref: core.DomainRef | None = None,
    enforcement_ref: core.DomainRef | None = None,
) -> core.ProductionIsolationRequirementV1:
    return core.ProductionIsolationRequirementV1(
        verifier_ref=_verifier_ref(),
        authority_ref=authority_ref or _authority_ref(),
        enforcement_profile_ref=enforcement_ref or _enforcement_ref(),
        service_identity="uid:vasp-staging",
        caller_identity="ssh-key:mcp-caller",
        scheduler_identity="slurm-account:vasp-runner",
    )


def _binding(
    *,
    requirement: core.ProductionIsolationRequirementV1 | None = None,
    authorization_ref: str = "authorization.fixture",
) -> core.ProductionIsolationBindingV1:
    return core.ProductionIsolationBindingV1(
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
        manifest_sha256="a" * 64,
        namespace="sealed/vasp.fixture",
        staged_ref=core.DomainRef(
            ref_id="immutable-vasp-staging.fixture",
            ref_type="immutable_vasp_staging",
        ),
        staged_readback_receipt_id="trusted-submission-readback.fixture",
        authorization_ref=authorization_ref,
        runner_profile_ref="runner.vasp.fixture",
        requirement=requirement or _requirement(),
    )


def _trust_profile(
    private_key: Ed25519PrivateKey,
    *,
    authority_ref: core.DomainRef | None = None,
    enforcement_ref: core.DomainRef | None = None,
    max_validity_seconds: int = 300,
) -> ops.Ed25519ProductionIsolationTrustProfile:
    public_key_b64, public_key_sha256, key_id = _public_key_values(private_key)
    return ops.Ed25519ProductionIsolationTrustProfile(
        profile_ref=core.DomainRef(
            ref_id="production-isolation-trust.fixture",
            ref_type="production_isolation_trust_profile",
        ),
        authority_ref=authority_ref or _authority_ref(),
        enforcement_profile_ref=enforcement_ref or _enforcement_ref(),
        key_id=key_id,
        public_key_b64=public_key_b64,
        public_key_sha256=public_key_sha256,
        max_validity_seconds=max_validity_seconds,
    )


def _verification_request(
    *,
    signing_key: Ed25519PrivateKey,
    authority_key_id: str,
    signed_binding: core.ProductionIsolationBindingV1 | None = None,
    expected_binding: core.ProductionIsolationBindingV1 | None = None,
    issued_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> core.ProductionIsolationVerificationRequestV1:
    binding = signed_binding or _binding()
    claims = core.ProductionIsolationAttestationClaimsV1(
        binding=binding,
        authority_key_id=authority_key_id,
        issued_at=issued_at or NOW - timedelta(seconds=1),
        expires_at=expires_at or NOW + timedelta(minutes=2),
    )
    signature = signing_key.sign(core.production_isolation_attestation_payload_bytes(claims))
    attestation = core.ProductionIsolationAttestationV1.issue(
        claims=claims,
        signature_b64=base64.b64encode(signature).decode("ascii"),
    )
    return core.ProductionIsolationVerificationRequestV1(
        request_id="production-isolation-verification.fixture",
        expected_binding=expected_binding or binding,
        attestation=attestation,
        verified_at=NOW,
    )


def test_ed25519_production_isolation_verifier_accepts_exact_trusted_proof() -> None:
    private_key = Ed25519PrivateKey.generate()
    _, _, key_id = _public_key_values(private_key)
    verifier = ops.Ed25519ProductionIsolationVerifier(
        verifier_ref=_verifier_ref(),
        trust_profiles=(_trust_profile(private_key),),
    )

    decision = verifier.verify(
        _verification_request(signing_key=private_key, authority_key_id=key_id)
    )

    assert decision.status is core.ProductionIsolationVerificationStatus.VERIFIED
    assert decision.blockers == ()
    assert decision.can_admit_submission is True


@pytest.mark.parametrize(
    ("attack", "expected_blocker"),
    [
        ("signature", core.ProductionIsolationVerificationBlockerCode.SIGNATURE_INVALID),
        ("binding", core.ProductionIsolationVerificationBlockerCode.BINDING_MISMATCH),
        ("expired", core.ProductionIsolationVerificationBlockerCode.ATTESTATION_EXPIRED),
        (
            "future",
            core.ProductionIsolationVerificationBlockerCode.ATTESTATION_NOT_YET_VALID,
        ),
        (
            "long-validity",
            core.ProductionIsolationVerificationBlockerCode.VALIDITY_WINDOW_EXCEEDED,
        ),
        (
            "unknown-authority",
            core.ProductionIsolationVerificationBlockerCode.AUTHORITY_UNTRUSTED,
        ),
        (
            "unknown-key",
            core.ProductionIsolationVerificationBlockerCode.AUTHORITY_KEY_UNTRUSTED,
        ),
        (
            "wrong-enforcement",
            core.ProductionIsolationVerificationBlockerCode.ENFORCEMENT_PROFILE_UNTRUSTED,
        ),
    ],
)
def test_ed25519_production_isolation_verifier_rejects_adversarial_proof(
    attack: str,
    expected_blocker: core.ProductionIsolationVerificationBlockerCode,
) -> None:
    trusted_key = Ed25519PrivateKey.generate()
    signing_key = trusted_key
    _, _, trusted_key_id = _public_key_values(trusted_key)
    authority_key_id = trusted_key_id
    signed_binding = _binding()
    expected_binding = signed_binding
    issued_at = NOW - timedelta(seconds=1)
    expires_at = NOW + timedelta(minutes=2)

    if attack == "signature":
        signing_key = Ed25519PrivateKey.generate()
    elif attack == "binding":
        signed_binding = _binding(authorization_ref="authorization.other")
    elif attack == "expired":
        issued_at = NOW - timedelta(minutes=3)
        expires_at = NOW - timedelta(seconds=1)
    elif attack == "future":
        issued_at = NOW + timedelta(seconds=1)
        expires_at = NOW + timedelta(minutes=2)
    elif attack == "long-validity":
        issued_at = NOW - timedelta(seconds=1)
        expires_at = NOW + timedelta(minutes=10)
    elif attack == "unknown-authority":
        signed_binding = _binding(requirement=_requirement(authority_ref=_authority_ref("other")))
        expected_binding = signed_binding
    elif attack == "unknown-key":
        signing_key = Ed25519PrivateKey.generate()
        _, _, authority_key_id = _public_key_values(signing_key)
    elif attack == "wrong-enforcement":
        signed_binding = _binding(
            requirement=_requirement(enforcement_ref=_enforcement_ref("other"))
        )
        expected_binding = signed_binding

    verifier = ops.Ed25519ProductionIsolationVerifier(
        verifier_ref=_verifier_ref(),
        trust_profiles=(_trust_profile(trusted_key),),
    )
    decision = verifier.verify(
        _verification_request(
            signing_key=signing_key,
            authority_key_id=authority_key_id,
            signed_binding=signed_binding,
            expected_binding=expected_binding,
            issued_at=issued_at,
            expires_at=expires_at,
        )
    )

    assert decision.status is core.ProductionIsolationVerificationStatus.REJECTED
    assert expected_blocker in decision.blockers
    assert decision.can_admit_submission is False
