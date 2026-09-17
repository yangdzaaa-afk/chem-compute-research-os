from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

import chem_compute_core as core

NOW = datetime(2026, 7, 27, 10, 0, tzinfo=UTC)


def _requirement() -> core.ProductionIsolationRequirementV1:
    return core.ProductionIsolationRequirementV1(
        verifier_ref=core.DomainRef(
            ref_id="production-isolation-verifier.fixture",
            ref_type="production_isolation_verifier",
        ),
        authority_ref=core.DomainRef(
            ref_id="staging-isolation.fixture",
            ref_type="staging_isolation_authority",
        ),
        enforcement_profile_ref=core.DomainRef(
            ref_id="object-lock-compliance.fixture",
            ref_type="production_isolation_enforcement_profile",
        ),
        service_identity="uid:vasp-staging",
        caller_identity="ssh-key:mcp-caller",
        scheduler_identity="slurm-account:vasp-runner",
    )


def _binding() -> core.ProductionIsolationBindingV1:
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
        authorization_ref="authorization.fixture",
        runner_profile_ref="runner.vasp.fixture",
        requirement=_requirement(),
    )


def _attestation() -> core.ProductionIsolationAttestationV1:
    claims = core.ProductionIsolationAttestationClaimsV1(
        binding=_binding(),
        authority_key_id="ed25519." + "b" * 64,
        issued_at=NOW - timedelta(seconds=1),
        expires_at=NOW + timedelta(minutes=5),
    )
    return core.ProductionIsolationAttestationV1.issue(
        claims=claims,
        signature_b64=base64.b64encode(b"s" * 64).decode("ascii"),
    )


def test_production_isolation_attestation_binds_canonical_claims() -> None:
    attestation = _attestation()

    assert attestation.payload_sha256 == core.production_isolation_attestation_payload_sha256(
        attestation.claims
    )
    assert attestation.attestation_id == (
        f"production-isolation-attestation.{attestation.payload_sha256}"
    )
    assert attestation.ref().ref_type == "production_isolation_attestation_v1"

    tampered = attestation.model_dump(mode="python")
    tampered["claims"]["binding"]["namespace"] = "sealed/other-task"
    with pytest.raises(ValidationError, match="payload hash mismatch"):
        core.ProductionIsolationAttestationV1.model_validate(tampered)


def test_production_isolation_verification_is_exactly_verifier_bound() -> None:
    attestation = _attestation()
    request = core.ProductionIsolationVerificationRequestV1(
        request_id="production-isolation-verification.fixture",
        expected_binding=_binding(),
        attestation=attestation,
        verified_at=NOW,
    )
    verification = core.ProductionIsolationVerificationV1.issue(
        request=request,
        verifier_ref=_requirement().verifier_ref,
        status=core.ProductionIsolationVerificationStatus.VERIFIED,
        blockers=(),
    )

    assert verification.can_admit_submission is True
    assert verification.ref().ref_type == "production_isolation_verification_v1"

    wrong_verifier = verification.model_dump(mode="python")
    wrong_verifier["verifier_ref"] = {
        "ref_id": "production-isolation-verifier.other",
        "ref_type": "production_isolation_verifier",
    }
    with pytest.raises(ValidationError, match="verifier binding mismatch"):
        core.ProductionIsolationVerificationV1.model_validate(wrong_verifier)
