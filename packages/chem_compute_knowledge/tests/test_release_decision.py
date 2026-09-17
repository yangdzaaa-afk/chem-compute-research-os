from __future__ import annotations

from chem_compute_core.contracts import ClaimEligibility, EvidenceLevel

from chem_compute_knowledge import (
    EvidenceRecordCreate,
    ReleaseDecisionKind,
    ReleaseDecisionRequest,
    build_evidence_record,
    decide_release_decision,
)


def test_release_decision_keeps_dry_run_publish_request_draft_only() -> None:
    decision = decide_release_decision(
        ReleaseDecisionRequest(
            release_decision_id="release.decision.dry-run.001",
            target_ref="claim.release.dry-run.001",
            evidence_records=[
                _evidence(
                    "evidence.release.dry-run.001",
                    EvidenceLevel.DRY_RUN,
                    ClaimEligibility.ENGINEERING_VALIDATION,
                )
            ],
            requested_decision=ReleaseDecisionKind.PUBLISHABLE,
        )
    )

    assert decision.decision == ReleaseDecisionKind.DRAFT
    assert decision.max_claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert decision.release_eligible is False
    assert decision.blockers == ["claim_state_exceeds_evidence_eligibility"]
    assert decision.claim_release_performed is False


def test_release_decision_allows_internal_but_not_publishable_for_model_prediction() -> None:
    decision = decide_release_decision(
        ReleaseDecisionRequest(
            release_decision_id="release.decision.model-prediction.001",
            target_ref="claim.release.model-prediction.001",
            evidence_records=[
                _evidence(
                    "evidence.release.model-prediction.001",
                    EvidenceLevel.MODEL_PREDICTION,
                    ClaimEligibility.INTERNAL_REVIEW,
                )
            ],
            requested_decision=ReleaseDecisionKind.PUBLISHABLE,
        )
    )

    assert decision.decision == ReleaseDecisionKind.INTERNAL
    assert decision.max_claim_eligibility == ClaimEligibility.INTERNAL_REVIEW
    assert decision.release_eligible is False
    assert decision.blockers == ["claim_state_exceeds_evidence_eligibility"]


def test_release_decision_marks_strong_evidence_publishable_without_releasing_claim() -> None:
    decision = decide_release_decision(
        ReleaseDecisionRequest(
            release_decision_id="release.decision.real-compute.001",
            target_ref="claim.release.real-compute.001",
            evidence_records=[
                _evidence(
                    "evidence.release.real-compute.001",
                    EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
                    ClaimEligibility.EXTERNAL_RELEASE,
                )
            ],
            requested_decision=ReleaseDecisionKind.PUBLISHABLE,
        )
    )

    assert decision.decision == ReleaseDecisionKind.PUBLISHABLE
    assert decision.release_eligible is True
    assert decision.blockers == []
    assert decision.claim_release_performed is False


def test_release_decision_routes_negative_and_rejected_inputs_away_from_publishable() -> None:
    negative_evidence = _evidence(
        "evidence.release.negative.001",
        EvidenceLevel.LITERATURE_BACKGROUND,
        ClaimEligibility.BACKGROUND_ONLY,
    )
    negative_decision = decide_release_decision(
        ReleaseDecisionRequest(
            release_decision_id="release.decision.negative.001",
            target_ref="claim.release.negative.001",
            evidence_records=[negative_evidence],
            negative_evidence_record_refs=[negative_evidence.evidence_record_id],
            requested_decision=ReleaseDecisionKind.PUBLISHABLE,
        )
    )

    assert negative_decision.decision == ReleaseDecisionKind.NEGATIVE
    assert negative_decision.release_eligible is False
    assert negative_decision.blockers == ["negative_evidence_requires_negative_result"]

    rejected_decision = decide_release_decision(
        ReleaseDecisionRequest(
            release_decision_id="release.decision.rejected.001",
            target_ref="claim.release.rejected.001",
            evidence_records=[negative_evidence],
            rejected_source_refs=[negative_evidence.source_ref],
            requested_decision=ReleaseDecisionKind.PUBLISHABLE,
        )
    )

    assert rejected_decision.decision == ReleaseDecisionKind.REJECTED
    assert rejected_decision.release_eligible is False
    assert rejected_decision.blockers == ["rejected_source_requires_rejected_decision"]


def _evidence(
    evidence_record_id: str,
    evidence_level: EvidenceLevel,
    claim_eligibility: ClaimEligibility,
):
    return build_evidence_record(
        EvidenceRecordCreate(
            evidence_record_id=evidence_record_id,
            source_ref=f"source.{evidence_record_id}",
            evidence_level=evidence_level,
            content_summary=f"{evidence_level.value} release decision evidence.",
            artifact_receipt_refs=[f"artifact.{evidence_record_id}"],
            provenance_event_refs=[f"provenance.{evidence_record_id}"],
            claim_eligibility=claim_eligibility,
        )
    )
