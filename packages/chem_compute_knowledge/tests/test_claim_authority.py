from __future__ import annotations

from datetime import UTC, datetime

from chem_compute_core.contracts import ClaimEligibility, EvidenceLevel
from chem_compute_knowledge.claim_authority import (
    ClaimEvidenceBinding,
    ClaimQualificationRequest,
    ClaimQualificationResult,
    ClaimQualificationTier,
    ClaimReleaseDecisionKind,
    ClaimReleaseRequest,
    decide_claim_release,
    evaluate_claim_qualification,
)

NOW = datetime(2026, 7, 21, 17, 0, tzinfo=UTC)
SHA = "e" * 64


def _evidence(**overrides: object) -> ClaimEvidenceBinding:
    payload = {
        "evidence_package_ref": "evidence.package.claim",
        "evidence_package_sha256": SHA,
        "evidence_level": EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        "scientific_gates_passed": True,
        "endpoint_inclusive": True,
        "endpoint_energy_hash": "a" * 64,
        "image_energy_hash": "b" * 64,
    }
    payload.update(overrides)
    return ClaimEvidenceBinding(**payload)


def test_claim_tiers_require_endpoint_and_real_evidence() -> None:
    screening = evaluate_claim_qualification(
        ClaimQualificationRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            requested_tier=ClaimQualificationTier.SCREENING,
            evidence=_evidence(
                evidence_level=EvidenceLevel.FIXTURE,
                endpoint_inclusive=False,
                endpoint_energy_hash=None,
                image_energy_hash=None,
            ),
            method_profile_ref="vasp.neb.scientific.v1",
            method_profile_sha256=SHA,
            reviewer_state="draft",
            requested_at=NOW,
        )
    )
    assert screening.achieved_tier is ClaimQualificationTier.SCREENING
    assert screening.can_release_claim is False

    blocked = evaluate_claim_qualification(
        ClaimQualificationRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            requested_tier=ClaimQualificationTier.CLAIM_READY,
            evidence=_evidence(endpoint_inclusive=False),
            method_profile_ref="vasp.neb.scientific.v1",
            method_profile_sha256=SHA,
            reviewer_state="approved",
            requested_at=NOW,
        )
    )
    assert blocked.achieved_tier is None
    assert "endpoint_inclusive_profile_required" in blocked.blockers


def test_claim_release_requires_durable_package_and_claim_ready() -> None:
    ready = evaluate_claim_qualification(
        ClaimQualificationRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            requested_tier=ClaimQualificationTier.CLAIM_READY,
            evidence=_evidence(),
            method_profile_ref="vasp.neb.scientific.v1",
            method_profile_sha256=SHA,
            reviewer_state="approved",
            requested_at=NOW,
        )
    )
    assert ready.can_release_claim is True
    assert ready.claim_eligibility is ClaimEligibility.ACCEPTED_CLAIM

    released = decide_claim_release(
        ClaimReleaseRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            qualification=ready,
            requested_decision=ClaimReleaseDecisionKind.RELEASE,
            wording="NEB barrier is claim-ready under profile v1",
            reviewer_state="approved",
            target_audience="external",
            durable_evidence_package_ref="evidence.package.claim",
            durable_evidence_package_sha256=SHA,
            requested_at=NOW,
        )
    )
    assert released.claim_release_performed is False
    assert released.decision is ClaimReleaseDecisionKind.HOLD
    assert "core_release_policy_blocked" in released.blockers
    assert released.scientific_success is False

    tampered = decide_claim_release(
        ClaimReleaseRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            qualification=ready,
            requested_decision=ClaimReleaseDecisionKind.RELEASE,
            wording="forged",
            reviewer_state="approved",
            target_audience="external",
            durable_evidence_package_ref="evidence.package.claim",
            durable_evidence_package_sha256="f" * 64,
            requested_at=NOW,
        )
    )
    assert tampered.claim_release_performed is False
    assert "durable_evidence_package_hash_mismatch" in tampered.blockers


def test_fabricated_qualification_cannot_release_claim() -> None:
    fabricated = ClaimQualificationResult(
        campaign_id="campaign.a",
        task_key="task.1",
        achieved_tier=ClaimQualificationTier.CLAIM_READY,
        claim_eligibility=ClaimEligibility.ACCEPTED_CLAIM,
        evidence_package_ref="evidence.package.claim",
        evidence_package_sha256=SHA,
        blockers=(),
        decision_sha256="f" * 64,
        can_release_claim=True,
        fabricated_by_mcp=False,
    )

    result = decide_claim_release(
        ClaimReleaseRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            qualification=fabricated,
            requested_decision=ClaimReleaseDecisionKind.RELEASE,
            wording="forged release",
            reviewer_state="approved",
            target_audience="external",
            durable_evidence_package_ref="evidence.package.claim",
            durable_evidence_package_sha256=SHA,
            requested_at=NOW,
        )
    )

    assert result.claim_release_performed is False
    assert result.decision is ClaimReleaseDecisionKind.HOLD
    assert "core_release_policy_blocked" in result.blockers
