from __future__ import annotations

from datetime import UTC, datetime

import pytest
from chem_compute_core.contracts import (
    ArtifactRole,
    CapabilityPromotion,
    CapabilityPromotionLevel,
    Claim,
    ClaimEligibility,
    ClaimReleaseDecision,
    ClaimReleasePolicy,
    ClaimReleaseState,
    DiffRecord,
    DomainRef,
    EvidenceLedger,
    EvidenceLevel,
    EvidenceRecord,
    GateStatus,
    ReferenceState,
    RepairAttempt,
    RepairAttemptStatus,
    RollbackPlan,
    ScientificRuleKernel,
    ValidationLevel,
)
from pydantic import ValidationError


def test_background_and_dry_run_evidence_cannot_support_released_scientific_claims() -> None:
    with pytest.raises(ValidationError):
        EvidenceRecord(
            evidence_id="evd.dry-run",
            level=EvidenceLevel.DRY_RUN,
            claim_eligibility=ClaimEligibility.EXTERNAL_RELEASE,
            artifact_refs=[DomainRef(ref_id="art.dry-run", ref_type="artifact")],
            summary="Dry-run output is useful for engineering checks only.",
            limitations=["No authorized real compute was executed."],
        )

    with pytest.raises(ValidationError):
        EvidenceRecord(
            evidence_id="evd.background",
            level=EvidenceLevel.LITERATURE_BACKGROUND,
            claim_eligibility=ClaimEligibility.ACCEPTED_CLAIM,
            artifact_refs=[DomainRef(ref_id="art.review", ref_type="artifact")],
            summary="Review article context.",
            limitations=["Background source cannot be promoted to primary evidence."],
        )


def test_claim_release_policy_enforces_evidence_eligibility_by_state() -> None:
    policy = ClaimReleasePolicy.default(policy_id="policy.claim-release.default", version="1.0.0")
    claim = Claim(
        claim_id="claim.si-relax-energy",
        version="1.0.0",
        text="The demo Si structure relaxed energy is below zero.",
        state=ClaimReleaseState.DRAFT,
        evidence_refs=[DomainRef(ref_id="evd.real-compute", ref_type="evidence_record")],
        release_policy_ref=policy.ref(),
    )
    real_compute = EvidenceRecord(
        evidence_id="evd.real-compute",
        level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        claim_eligibility=ClaimEligibility.EXTERNAL_RELEASE,
        artifact_refs=[DomainRef(ref_id="art.outcar", ref_type="artifact")],
        gate_refs=[DomainRef(ref_id="gate.convergence", ref_type="gate_result")],
        summary="Authorized real compute with passing convergence gate.",
        limitations=["Contract fixture only; not a real scientific result."],
    )
    background = EvidenceRecord(
        evidence_id="evd.background",
        level=EvidenceLevel.LITERATURE_BACKGROUND,
        claim_eligibility=ClaimEligibility.BACKGROUND_ONLY,
        artifact_refs=[DomainRef(ref_id="art.review", ref_type="artifact")],
        summary="Background literature context.",
        limitations=["Cannot support accepted scientific claim state."],
    )

    accepted = ClaimReleaseDecision(
        decision_id="decision.accept",
        claim_ref=claim.ref(),
        target_state=ClaimReleaseState.ACCEPTED,
        policy=policy,
        evidence_records=[real_compute],
        decided_by="codex-contract-test",
    )

    assert accepted.target_state == ClaimReleaseState.ACCEPTED
    with pytest.raises(ValidationError):
        ClaimReleaseDecision(
            decision_id="decision.reject-background-only",
            claim_ref=claim.ref(),
            target_state=ClaimReleaseState.ACCEPTED,
            policy=policy,
            evidence_records=[background],
            decided_by="codex-contract-test",
        )


def test_claim_release_policy_applies_policy_specific_evidence_level_ceilings() -> None:
    policy = ClaimReleasePolicy.default(
        policy_id="policy.reference-calibration.engineering-only.v1",
        version="1.0.0",
    ).model_copy(
        update={
            "engineering_only_levels": {
                EvidenceLevel.DRY_RUN,
                EvidenceLevel.FIXTURE,
                EvidenceLevel.PARSER_REPLAY,
                EvidenceLevel.REMOTE_RECEIPT,
                EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
            }
        }
    )
    calibration = EvidenceRecord(
        evidence_id="evidence.h2.calibration",
        level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        claim_eligibility=ClaimEligibility.EXTERNAL_RELEASE,
        artifact_refs=[DomainRef(ref_id="artifact.h2.log", ref_type="artifact")],
        summary="Authorized H2 calibration run.",
        limitations=["Policy limits this run to engineering validation."],
    )

    assert not policy.allows_state([calibration], ClaimReleaseState.INTERNAL_REVIEW)
    assert not policy.allows_state([calibration], ClaimReleaseState.ACCEPTED)
    assert not policy.allows_state([calibration], ClaimReleaseState.EXTERNAL_RELEASE)


def test_evidence_ledger_rule_kernel_and_reference_state_are_first_class_refs() -> None:
    policy = ClaimReleasePolicy.default(policy_id="policy.claim-release.default", version="1.0.0")
    rule_kernel = ScientificRuleKernel(
        kernel_id="rule-kernel.default",
        version="1.0.0",
        rule_refs=[DomainRef(ref_id="rule.no-background-release", ref_type="scientific_rule")],
        gate_ids=["claim_support_gate"],
        claim_release_policy_ref=policy.ref(),
    )
    evidence = EvidenceRecord(
        evidence_id="evd.primary-lit",
        level=EvidenceLevel.PRIMARY_LITERATURE,
        claim_eligibility=ClaimEligibility.ACCEPTED_CLAIM,
        artifact_refs=[DomainRef(ref_id="art.paper", ref_type="artifact")],
        summary="Primary literature method paper.",
        limitations=["No compute result attached."],
    )
    ledger = EvidenceLedger(
        ledger_id="ledger.claims",
        records=[evidence],
        rule_kernel_ref=rule_kernel.ref(),
    )
    reference_state = ReferenceState(
        reference_state_id="ref-state.default",
        rule_kernel_ref=rule_kernel.ref(),
        evidence_ledger_ref=ledger.ref(),
        claim_release_policy_ref=policy.ref(),
        captured_at=datetime.now(UTC),
    )

    assert ledger.ref() == DomainRef(ref_id="ledger.claims", ref_type="evidence_ledger")
    assert reference_state.rule_kernel_ref == rule_kernel.ref()


def test_repair_attempt_requires_diff_rollback_and_validation_for_promotion() -> None:
    diff = DiffRecord(
        diff_id="diff.parser-fix",
        summary="Parser recovery fixture fix.",
        changed_files=["packages/chem_compute_vasp/src/chem_compute_vasp/parser.py"],
        base_ref=DomainRef(ref_id="commit.before", ref_type="git_commit"),
        target_ref=DomainRef(ref_id="commit.after", ref_type="git_commit"),
    )
    rollback = RollbackPlan(
        rollback_id="rollback.parser-fix",
        steps=["Revert the parser patch commit."],
        stop_conditions=["Fixture replay regression appears."],
    )
    promotion = CapabilityPromotion(
        promotion_id="promotion.parser-fix",
        capability_id="vasp.parser.outcar",
        from_level=CapabilityPromotionLevel.CANDIDATE,
        to_level=CapabilityPromotionLevel.INTERNAL,
        required_validation_level=ValidationLevel.FIXTURE_REPLAY,
        evidence_refs=[DomainRef(ref_id="evd.fixture-replay", ref_type="evidence_record")],
        rollback_plan_ref=rollback.ref(),
    )
    repair = RepairAttempt(
        repair_id="repair.parser-fix",
        status=RepairAttemptStatus.VERIFIED,
        scope="parser",
        diff=diff,
        rollback_plan=rollback,
        post_repair_validation_level=ValidationLevel.FIXTURE_REPLAY,
        validation_commands=["uv run pytest packages/chem_compute_vasp -q"],
        validation_evidence_refs=[
            DomainRef(ref_id="evd.fixture-replay", ref_type="evidence_record")
        ],
        promotion=promotion,
    )

    assert repair.status == RepairAttemptStatus.VERIFIED
    with pytest.raises(ValidationError):
        RepairAttempt(
            repair_id="repair.invalid",
            status=RepairAttemptStatus.VERIFIED,
            scope="parser",
            diff=diff,
            post_repair_validation_level=ValidationLevel.NONE,
            validation_commands=[],
            validation_evidence_refs=[],
        )


def test_evidence_record_can_reference_artifact_roles_and_gate_statuses() -> None:
    evidence = EvidenceRecord(
        evidence_id="evd.parser-replay",
        level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[DomainRef(ref_id="art.fixture-log", ref_type="artifact")],
        artifact_roles=[ArtifactRole.RAW_OUTPUT],
        gate_statuses=[GateStatus.PASS],
        summary="Parser replay evidence validates parser behavior, not a scientific result.",
        limitations=["Fixture replay cannot support claim release."],
    )

    assert evidence.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
