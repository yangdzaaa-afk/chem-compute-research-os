from chem_compute_core.contracts import (
    ArtifactRole,
    Claim,
    ClaimEligibility,
    ClaimReleasePolicy,
    ClaimReleaseState,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateStatus,
)

from chem_compute_knowledge import build_dry_run_claim_evidence_projection


def _evidence() -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id="evidence.campaign.alpha.dry_run",
        level=EvidenceLevel.DRY_RUN,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[DomainRef(ref_id="artifact.noop.log", ref_type="artifact")],
        artifact_roles=[ArtifactRole.LOG],
        provenance_event_refs=[
            DomainRef(ref_id="prov.run.authorized", ref_type="provenance_event")
        ],
        summary="Dry-run campaign evidence for knowledge projection.",
        limitations=["No real compute was executed."],
    )


def _policy() -> ClaimReleasePolicy:
    return ClaimReleasePolicy.default(
        policy_id="policy.default",
        version="0.1",
    )


def _claim(state: ClaimReleaseState = ClaimReleaseState.DRAFT) -> Claim:
    evidence = _evidence()
    return Claim(
        claim_id="claim.alpha.draft",
        version="0.1",
        text="Candidate alpha dry-run remains an engineering-only draft claim.",
        state=state,
        evidence_refs=[evidence.ref()],
        release_policy_ref=_policy().ref(),
    )


def test_dry_run_projection_binds_hypothesis_evidence_and_draft_claim() -> None:
    evidence = _evidence()
    claim = _claim()
    projection = build_dry_run_claim_evidence_projection(
        hypothesis_ref=DomainRef(ref_id="hypothesis.alpha", ref_type="hypothesis"),
        evidence_record=evidence,
        claim=claim,
        policy=_policy(),
    )

    assert projection.projection_id == (
        "knowledge.dry_run_projection.hypothesis.alpha.claim.alpha.draft"
    )
    assert projection.claim_support_gate.status == GateStatus.PASS
    assert projection.claim_support_gate.blockers == []
    assert [node.node_id for node in projection.nodes] == [
        "hypothesis:hypothesis.alpha",
        "evidence:evidence.campaign.alpha.dry_run",
        "claim:claim.alpha.draft",
        "policy:policy.default",
        "gate:knowledge.claim_support.claim.alpha.draft",
    ]
    assert [
        (edge.source_node_id, edge.target_node_id, edge.edge_type) for edge in projection.edges
    ] == [
        (
            "hypothesis:hypothesis.alpha",
            "evidence:evidence.campaign.alpha.dry_run",
            "has_evidence",
        ),
        (
            "evidence:evidence.campaign.alpha.dry_run",
            "claim:claim.alpha.draft",
            "supports_draft_claim",
        ),
        ("claim:claim.alpha.draft", "policy:policy.default", "governed_by"),
        (
            "policy:policy.default",
            "gate:knowledge.claim_support.claim.alpha.draft",
            "evaluates_claim_support",
        ),
    ]
    assert projection.limitations == [
        "In-memory projection only; no persistent knowledge store was written.",
        "Dry-run evidence cannot support accepted or externally released scientific claims.",
    ]


def test_dry_run_projection_blocks_non_draft_claim_state() -> None:
    projection = build_dry_run_claim_evidence_projection(
        hypothesis_ref=DomainRef(ref_id="hypothesis.alpha", ref_type="hypothesis"),
        evidence_record=_evidence(),
        claim=_claim(ClaimReleaseState.INTERNAL_REVIEW),
        policy=_policy(),
    )

    assert projection.claim_support_gate.status == GateStatus.FAIL
    assert projection.claim_support_gate.blockers == [
        "projection_requires_draft_claim",
        "claim_state_exceeds_evidence_eligibility",
    ]
