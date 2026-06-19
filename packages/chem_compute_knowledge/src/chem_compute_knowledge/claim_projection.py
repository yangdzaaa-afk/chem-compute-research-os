from __future__ import annotations

import re
from dataclasses import dataclass, field

from chem_compute_core.contracts import (
    Claim,
    ClaimReleasePolicy,
    ClaimReleaseState,
    DomainRef,
    EvidenceRecord,
    GateResult,
    GateStatus,
    Severity,
)


@dataclass(frozen=True)
class KnowledgeProjectionNode:
    node_id: str
    node_type: str
    ref: DomainRef
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class KnowledgeProjectionEdge:
    source_node_id: str
    target_node_id: str
    edge_type: str
    evidence_ref: DomainRef | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DryRunClaimEvidenceProjection:
    projection_id: str
    hypothesis_ref: DomainRef
    evidence_record: EvidenceRecord
    claim: Claim
    policy: ClaimReleasePolicy
    claim_support_gate: GateResult
    nodes: list[KnowledgeProjectionNode]
    edges: list[KnowledgeProjectionEdge]
    limitations: list[str]


def build_dry_run_claim_evidence_projection(
    *,
    hypothesis_ref: DomainRef,
    evidence_record: EvidenceRecord,
    claim: Claim,
    policy: ClaimReleasePolicy,
) -> DryRunClaimEvidenceProjection:
    claim_support_gate = _build_claim_support_gate(
        evidence_record=evidence_record,
        claim=claim,
        policy=policy,
    )
    evidence_node_id = f"evidence:{evidence_record.evidence_id}"
    claim_node_id = f"claim:{claim.claim_id}"
    policy_node_id = f"policy:{policy.policy_id}"
    gate_node_id = f"gate:{claim_support_gate.gate_id}"
    nodes = [
        KnowledgeProjectionNode(
            node_id=f"hypothesis:{hypothesis_ref.ref_id}",
            node_type="hypothesis",
            ref=hypothesis_ref,
        ),
        KnowledgeProjectionNode(
            node_id=evidence_node_id,
            node_type="evidence_record",
            ref=evidence_record.ref(),
            metadata={
                "level": evidence_record.level.value,
                "claim_eligibility": evidence_record.claim_eligibility.value,
            },
        ),
        KnowledgeProjectionNode(
            node_id=claim_node_id,
            node_type="claim",
            ref=claim.ref(),
            metadata={"state": claim.state.value},
        ),
        KnowledgeProjectionNode(
            node_id=policy_node_id,
            node_type="claim_release_policy",
            ref=policy.ref(),
            metadata={"version": policy.version},
        ),
        KnowledgeProjectionNode(
            node_id=gate_node_id,
            node_type="gate_result",
            ref=DomainRef(ref_id=claim_support_gate.gate_id, ref_type="gate_result"),
            metadata={"status": claim_support_gate.status.value},
        ),
    ]
    edges = [
        KnowledgeProjectionEdge(
            source_node_id=f"hypothesis:{hypothesis_ref.ref_id}",
            target_node_id=evidence_node_id,
            edge_type="has_evidence",
            evidence_ref=evidence_record.ref(),
        ),
        KnowledgeProjectionEdge(
            source_node_id=evidence_node_id,
            target_node_id=claim_node_id,
            edge_type="supports_draft_claim",
            evidence_ref=evidence_record.ref(),
        ),
        KnowledgeProjectionEdge(
            source_node_id=claim_node_id,
            target_node_id=policy_node_id,
            edge_type="governed_by",
        ),
        KnowledgeProjectionEdge(
            source_node_id=policy_node_id,
            target_node_id=gate_node_id,
            edge_type="evaluates_claim_support",
        ),
    ]
    return DryRunClaimEvidenceProjection(
        projection_id=(
            f"knowledge.dry_run_projection.{_slug(hypothesis_ref.ref_id)}."
            f"{_slug(claim.claim_id)}"
        ),
        hypothesis_ref=hypothesis_ref,
        evidence_record=evidence_record,
        claim=claim,
        policy=policy,
        claim_support_gate=claim_support_gate,
        nodes=nodes,
        edges=edges,
        limitations=[
            "In-memory projection only; no persistent knowledge store was written.",
            "Dry-run evidence cannot support accepted or externally released scientific claims.",
        ],
    )


def _build_claim_support_gate(
    *,
    evidence_record: EvidenceRecord,
    claim: Claim,
    policy: ClaimReleasePolicy,
) -> GateResult:
    blockers: list[str] = []
    recommendations: list[str] = []
    if evidence_record.ref() not in claim.evidence_refs:
        blockers.append("claim_missing_evidence_ref")
        recommendations.append("Bind the claim to the supplied evidence record before projection.")
    if claim.release_policy_ref != policy.ref():
        blockers.append("claim_policy_ref_mismatch")
        recommendations.append("Use the same claim release policy referenced by the claim.")
    if claim.state != ClaimReleaseState.DRAFT:
        blockers.append("projection_requires_draft_claim")
        recommendations.append("Keep dry-run knowledge projections in draft claim state.")
    if not policy.allows_state([evidence_record], claim.state):
        blockers.append("claim_state_exceeds_evidence_eligibility")
        recommendations.append("Collect stronger evidence before requesting claim promotion.")

    return GateResult(
        gate_id=f"knowledge.claim_support.{claim.claim_id}",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "Knowledge dry-run claim evidence projection passed."
            if not blockers
            else "Knowledge dry-run claim evidence projection blocked."
        ),
        evidence_refs=[evidence_record.evidence_id],
        blockers=blockers,
        recommendations=recommendations,
    )


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", ".", value).strip(".").lower()
    return slug or "unknown"
