from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import chem_compute_core as core
import chem_compute_ops as ops

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _ref(ref_id: str, ref_type: str) -> core.DomainRef:
    return core.DomainRef(ref_id=ref_id, ref_type=ref_type)


def _binding(**overrides: object) -> core.RemoteCollectionSourceBindingV1:
    values: dict[str, object] = {
        "project_ref": _ref("project.fixture", "project"),
        "task_ref": _ref("task.fixture", "task"),
        "run_ref": _ref("run.fixture", "run"),
        "execution_attempt_ref": _ref("run.fixture", "execution_attempt"),
        "calculation_ref": _ref("calculation.fixture", "calculation"),
        "runner_profile_ref": "runner.vasp.fixture",
        "runner_identity": "runner-host.fixture",
        "target": "fixture-cluster",
        "resolved_remote_workdir": "/scratch/project/run",
        "collection_request_ref": _ref("collect.fixture", "collection_request"),
        "collection_package_ref": _ref("package.fixture", "collection_package"),
        "collection_result_sha256": "a" * 64,
        "manifest_sha256": "b" * 64,
        "artifacts": (
            core.RemoteCollectionArtifactV1(
                artifact_id="artifact.contcar",
                name="CONTCAR",
                role="raw_output",
                byte_size=12,
                sha256="c" * 64,
            ),
            core.RemoteCollectionArtifactV1(
                artifact_id="artifact.outcar",
                name="OUTCAR",
                role="raw_output",
                byte_size=24,
                sha256="d" * 64,
            ),
        ),
    }
    values.update(overrides)
    return core.RemoteCollectionSourceBindingV1(**values)


def _key_values(key: Ed25519PrivateKey) -> tuple[str, str, str]:
    public = key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    digest = sha256(public).hexdigest()
    return base64.b64encode(public).decode("ascii"), digest, f"ed25519.{digest}"


def _authority() -> core.DomainRef:
    return _ref("collection-source.fixture", "collection_source_authority")


def _attestation(
    key: Ed25519PrivateKey,
    *,
    binding: core.RemoteCollectionSourceBindingV1 | None = None,
    issued_at: datetime = NOW - timedelta(seconds=1),
    expires_at: datetime = NOW + timedelta(minutes=2),
    authority: core.DomainRef | None = None,
    revocation_ref: core.DomainRef | None = None,
    signature_override: str | None = None,
) -> core.RemoteCollectionSourceAttestationV1:
    _, _, key_id = _key_values(key)
    claims = core.RemoteCollectionSourceAttestationClaimsV1(
        binding=binding or _binding(),
        issuer_authority_ref=authority or _authority(),
        issuer_key_id=key_id,
        issued_at=issued_at,
        expires_at=expires_at,
        revocation_ref=revocation_ref,
    )
    signature = key.sign(core.remote_collection_attestation_payload_bytes(claims))
    return core.RemoteCollectionSourceAttestationV1.issue(
        claims=claims,
        signature_b64=signature_override or base64.b64encode(signature).decode("ascii"),
    )


def _verifier(
    key: Ed25519PrivateKey,
    *,
    revoked: bool = False,
    max_validity_seconds: int = 300,
) -> ops.Ed25519RemoteCollectionSourceVerifier:
    public_b64, public_sha256, key_id = _key_values(key)
    profile = ops.RemoteCollectionSourceTrustProfile(
        profile_ref=_ref("collection-source-profile.fixture", "collection_source_trust_profile"),
        authority_ref=_authority(),
        key_id=key_id,
        public_key_b64=public_b64,
        public_key_sha256=public_sha256,
        max_validity_seconds=max_validity_seconds,
        revoked=revoked,
    )
    return ops.Ed25519RemoteCollectionSourceVerifier(
        verifier_ref=_ref("collection-source-verifier.fixture", "collection_source_verifier"),
        trust_profiles=(profile,),
    )


def _request(
    attestation: core.RemoteCollectionSourceAttestationV1,
    *,
    expected_binding: core.RemoteCollectionSourceBindingV1 | None = None,
    verified_at: datetime = NOW,
) -> core.RemoteCollectionSourceVerificationRequestV1:
    return core.RemoteCollectionSourceVerificationRequestV1(
        request_id="collection-source-verification.fixture",
        expected_binding=expected_binding or attestation.claims.binding,
        attestation=attestation,
        verified_at=verified_at,
    )


def test_ed25519_remote_collection_source_verifier_accepts_exact_signed_binding() -> None:
    key = Ed25519PrivateKey.generate()
    result = _verifier(key).verify(_request(_attestation(key)))

    assert result.status is core.RemoteCollectionSourceVerificationStatus.VERIFIED
    assert result.blockers == ()
    assert result.source_issuance_authenticated is True


@pytest.mark.parametrize(
    ("attack", "expected"),
    [
        ("signature", core.RemoteCollectionSourceVerificationBlockerCode.SIGNATURE_INVALID),
        ("binding", core.RemoteCollectionSourceVerificationBlockerCode.BINDING_MISMATCH),
        ("expired", core.RemoteCollectionSourceVerificationBlockerCode.ATTESTATION_EXPIRED),
        (
            "future",
            core.RemoteCollectionSourceVerificationBlockerCode.ATTESTATION_NOT_YET_VALID,
        ),
        (
            "long-validity",
            core.RemoteCollectionSourceVerificationBlockerCode.VALIDITY_WINDOW_EXCEEDED,
        ),
        (
            "revoked",
            core.RemoteCollectionSourceVerificationBlockerCode.AUTHORITY_KEY_REVOKED,
        ),
        (
            "attestation-revoked",
            core.RemoteCollectionSourceVerificationBlockerCode.ATTESTATION_REVOKED,
        ),
        (
            "unknown-authority",
            core.RemoteCollectionSourceVerificationBlockerCode.AUTHORITY_UNTRUSTED,
        ),
        (
            "unknown-key",
            core.RemoteCollectionSourceVerificationBlockerCode.AUTHORITY_KEY_UNTRUSTED,
        ),
    ],
)
def test_ed25519_remote_collection_source_verifier_rejects_adversarial_proof(
    attack: str,
    expected: core.RemoteCollectionSourceVerificationBlockerCode,
) -> None:
    trusted_key = Ed25519PrivateKey.generate()
    signed_key = trusted_key
    binding = _binding()
    expected_binding = binding
    issued_at = NOW - timedelta(seconds=1)
    expires_at = NOW + timedelta(minutes=2)
    authority = _authority()
    revocation_ref = None
    verifier = _verifier(trusted_key)
    signature_override: str | None = None

    if attack == "signature":
        signature_override = base64.b64encode(b"x" * 64).decode("ascii")
    elif attack == "binding":
        expected_binding = _binding(runner_identity="other-runner.fixture")
    elif attack == "expired":
        issued_at = NOW - timedelta(minutes=3)
        expires_at = NOW - timedelta(seconds=1)
    elif attack == "future":
        issued_at = NOW + timedelta(seconds=1)
        expires_at = NOW + timedelta(minutes=2)
    elif attack == "long-validity":
        expires_at = NOW + timedelta(minutes=10)
    elif attack == "revoked":
        verifier = _verifier(trusted_key, revoked=True)
    elif attack == "attestation-revoked":
        revocation_ref = _ref("source-revocation.fixture", "source_revocation")
    elif attack == "unknown-authority":
        authority = _ref("collection-source.other", "collection_source_authority")
    elif attack == "unknown-key":
        signed_key = Ed25519PrivateKey.generate()
        signature_override = None

    result = verifier.verify(
        _request(
            _attestation(
                signed_key,
                binding=binding,
                issued_at=issued_at,
                expires_at=expires_at,
                authority=authority,
                revocation_ref=revocation_ref,
                signature_override=signature_override,
            ),
            expected_binding=expected_binding,
        )
    )

    assert result.status is core.RemoteCollectionSourceVerificationStatus.REJECTED
    assert expected in result.blockers
    assert result.source_issuance_authenticated is False
