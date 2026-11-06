"""MD trajectory evidence with explicit limits on sampling qualification.

This module constructs engineering evidence packages that bind:
- Trajectory artifact references
- Sampling statistical qualification
- Analysis output references
- Validation gate results
- Evidence level ceilings
- Claim eligibility boundaries

Evidence packages enforce that trajectory analysis claims cannot exceed
the underlying artifact evidence, statistical sampling, and authorized
compute boundaries.
"""

from __future__ import annotations

import math
from typing import Any, cast

from chem_compute_core.contracts import (
    AnalysisResult,
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    ParsedResult,
    Severity,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_md.task_families import MdQualificationBoundaryError

SAMPLING_POLICY_ID = "md.trajectory.sampling-qualification.v2"
_SAMPLING_NOT_EVALUATED = "sampling_scientific_qualification_not_evaluated"
_REAL_TRAJECTORY_LEVELS = frozenset(
    {EvidenceLevel.AUTHORIZED_REAL_COMPUTE, EvidenceLevel.REPRODUCED_REAL_COMPUTE}
)
_SCIENTIFIC_CLAIM_CEILINGS = frozenset(
    {ClaimEligibility.ACCEPTED_CLAIM, ClaimEligibility.EXTERNAL_RELEASE}
)


def _finite_sampling_time(value: object) -> bool:
    if type(value) not in {int, float} or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


class SamplingQualificationGate(BaseModel):
    """Statistical sampling qualification gate for trajectory evidence.

    Distinguishes valid engineering summaries from unevaluated scientific sampling.
    """

    gate_id: str
    status: GateStatus
    severity: Severity
    message: str
    evidence_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_sampling_boundary(self) -> SamplingQualificationGate:
        """Enforce that sampling qualification cannot be silently bypassed."""
        if self.status == GateStatus.PASS and self.blockers:
            raise MdQualificationBoundaryError(
                "Sampling qualification gate cannot pass with blockers present"
            )
        return self


class TrajectoryEvidencePackage(BaseModel):
    """MD trajectory evidence for engineering validation and internal review.

    Binds trajectory artifacts, sampling qualification, analysis outputs,
    validation gates, and evidence ceilings into a durable evidence record.
    """

    evidence_package_id: str
    trajectory_artifact_refs: list[str] = Field(min_length=1)
    parsed_result_refs: list[str] = Field(default_factory=list)
    analysis_result_refs: list[str] = Field(default_factory=list)
    sampling_qualification_gate: SamplingQualificationGate
    evidence_record: EvidenceRecord

    # Evidence boundaries
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility

    # Rejected claims that cannot be supported by this evidence
    rejected_claims: list[str] = Field(
        default_factory=lambda: [
            "final_diffusion_coefficient",
            "transport_property_publication",
            "equilibrium_structure_conclusion",
            "scientific_mechanism_claim",
        ]
    )

    # Limitations that bound evidence use
    limitations: list[str] = Field(default_factory=list)

    # Metadata for traceability
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_evidence_integrity(self) -> TrajectoryEvidencePackage:
        """Enforce evidence package integrity constraints."""
        # Evidence record must reference the same artifacts
        if not all(
            ref in self.evidence_record.artifact_refs
            for ref in [
                DomainRef(ref_id=r, ref_type="artifact") for r in self.trajectory_artifact_refs
            ]
        ):
            raise MdQualificationBoundaryError(
                "Evidence record must reference all trajectory artifacts"
            )

        # Sampling gate must be in evidence record
        sampling_gate_ref = DomainRef(
            ref_id=self.sampling_qualification_gate.gate_id,
            ref_type="gate_result",
        )
        if sampling_gate_ref not in self.evidence_record.gate_refs:
            raise MdQualificationBoundaryError(
                "Evidence record must reference sampling qualification gate"
            )

        if (
            self.evidence_level in _REAL_TRAJECTORY_LEVELS
            and self.sampling_qualification_gate.status == GateStatus.PASS
        ) or self.claim_eligibility_ceiling in _SCIENTIFIC_CLAIM_CEILINGS:
            raise MdQualificationBoundaryError(
                "Scientific sampling qualification is not implemented by summary evidence"
            )
        sampling_index = self.evidence_record.gate_refs.index(sampling_gate_ref)
        if (
            sampling_index >= len(self.evidence_record.gate_statuses)
            or self.evidence_record.gate_statuses[sampling_index]
            != self.sampling_qualification_gate.status
        ):
            raise MdQualificationBoundaryError(
                "Evidence record must match sampling qualification gate status"
            )

        # Evidence level must match record
        if self.evidence_level != self.evidence_record.level:
            raise MdQualificationBoundaryError(
                "Evidence package level must match evidence record level"
            )

        # Claim eligibility must match record
        if self.claim_eligibility_ceiling != self.evidence_record.claim_eligibility:
            raise MdQualificationBoundaryError(
                "Claim eligibility ceiling must match evidence record"
            )

        return self


def build_sampling_qualification_gate(
    *,
    trajectory_id: str,
    frame_count: int,
    replicate_count: int,
    time_window_ps: list[float],
    evidence_level: EvidenceLevel,
    artifact_refs: list[str],
) -> SamplingQualificationGate:
    """Check summary integrity without claiming statistical sampling sufficiency.

    Counts, time bounds and artifact identifiers do not establish equilibration,
    correlation, independent replicates or observable-specific uncertainty. No
    scientific acceptance evaluator is implemented by this summary builder.
    """
    blockers: list[str] = []
    valid_counts = {}
    for name, value in (("frame_count", frame_count), ("replicate_count", replicate_count)):
        valid_counts[name] = type(value) is int and value > 0
        if not valid_counts[name]:
            blockers.append(f"{name}_invalid")
    valid_window = (
        isinstance(time_window_ps, (list, tuple))
        and len(time_window_ps) == 2
        and all(_finite_sampling_time(value) for value in time_window_ps)
    )
    if not valid_window:
        blockers.append("time_window_invalid_or_missing")
    elif time_window_ps[1] <= time_window_ps[0]:
        valid_window = False
        blockers.append("time_window_end_not_after_start")
    if not artifact_refs or any(
        not isinstance(ref, str) or not ref.strip() for ref in artifact_refs
    ):
        blockers.append("trajectory_artifact_refs_required")
    data_status = "blocked" if blockers else "pass"
    real_evidence = evidence_level in _REAL_TRAJECTORY_LEVELS
    if real_evidence:
        blockers.append(_SAMPLING_NOT_EVALUATED)
    status = GateStatus.BLOCKED if blockers else GateStatus.NOT_APPLICABLE
    return SamplingQualificationGate(
        gate_id=f"md.sampling_qualification.{trajectory_id}",
        status=status,
        severity=Severity.HIGH if blockers else Severity.INFO,
        message=(
            f"Trajectory {trajectory_id}: summary data invalid; statistical sampling not evaluated"
            if data_status == "blocked"
            else f"Trajectory {trajectory_id}: summary data valid; statistical sampling not evaluated"
        ),
        evidence_refs=artifact_refs,
        blockers=blockers,
        recommendations=[
            "Evaluate actual observable data with a versioned, evidence-bound sampling method: "
            "equilibration, time correlation, uncertainty and replicate consistency; "
            "more frames or declared replicates alone do not qualify sampling."
        ]
        if real_evidence
        else [],
        metrics={
            "policy_id": SAMPLING_POLICY_ID,
            "data_integrity_status": data_status,
            "statistical_qualification": "not_evaluated",
            "frame_count": frame_count if valid_counts["frame_count"] else None,
            "replicate_count": replicate_count if valid_counts["replicate_count"] else None,
            "time_window_ps": list(time_window_ps) if valid_window else None,
            "evidence_level": evidence_level.value,
        },
    )


def build_trajectory_evidence_package(
    *,
    evidence_package_id: str,
    trajectory_artifacts: list[ArtifactReceipt],
    parsed_result: ParsedResult,
    analysis_result: AnalysisResult | None = None,
    evidence_level: EvidenceLevel,
    claim_eligibility_ceiling: ClaimEligibility,
    limitations: list[str] | None = None,
) -> TrajectoryEvidencePackage:
    """Build MD evidence without granting unevaluated sampling acceptance.

    Args:
        evidence_package_id: Unique evidence package identifier
        trajectory_artifacts: Trajectory artifact receipts
        parsed_result: Parsed trajectory metrics result
        analysis_result: Optional analysis result (e.g., diffusion analysis)
        evidence_level: Evidence level for this package
        claim_eligibility_ceiling: Maximum claim eligibility
        limitations: Additional limitations beyond defaults

    Returns:
        Complete trajectory evidence package

    Raises:
        MdQualificationBoundaryError: If evidence integrity constraints violated
    """
    if claim_eligibility_ceiling in _SCIENTIFIC_CLAIM_CEILINGS:
        raise MdQualificationBoundaryError(
            "Scientific sampling qualification is not implemented by summary evidence"
        )
    # Preserve types until validation; coercion could hide malformed parser output.
    data = parsed_result.data
    trajectory_id = data.get("trajectory_id", "unknown")
    frame_count = data.get("frame_count", 0)
    replicate_count = data.get("replicate_count", 0)
    time_window_ps = data.get("time_window_ps")

    # Build sampling qualification gate
    artifact_refs = [a.artifact_id for a in trajectory_artifacts]
    sampling_gate = build_sampling_qualification_gate(
        trajectory_id=trajectory_id,
        frame_count=frame_count,
        replicate_count=replicate_count,
        # Malformed parser windows are validated, not coerced, by the gate builder.
        time_window_ps=cast("list[float]", time_window_ps),
        evidence_level=evidence_level,
        artifact_refs=artifact_refs,
    )

    # Collect all gate results
    gate_results: list[SamplingQualificationGate | GateResult] = [sampling_gate]
    gate_refs = [DomainRef(ref_id=sampling_gate.gate_id, ref_type="gate_result")]
    gate_statuses = [sampling_gate.status]
    sampling_limitations = list(dict.fromkeys([*(limitations or []), _SAMPLING_NOT_EVALUATED]))

    if analysis_result:
        gate_results.extend(analysis_result.gate_results)
        gate_refs.extend(
            [
                DomainRef(ref_id=g.gate_id, ref_type="gate_result")
                for g in analysis_result.gate_results
            ]
        )
        gate_statuses.extend([g.status for g in analysis_result.gate_results])

    # Build evidence record
    evidence_record = EvidenceRecord(
        evidence_id=evidence_package_id,
        level=evidence_level,
        claim_eligibility=claim_eligibility_ceiling,
        artifact_refs=[
            DomainRef(ref_id=a.artifact_id, ref_type="artifact") for a in trajectory_artifacts
        ],
        artifact_roles=cast("list[ArtifactRole]", [a.role for a in trajectory_artifacts]),
        gate_refs=gate_refs,
        gate_statuses=gate_statuses,
        provenance_event_refs=[],  # Will be populated by orchestrator
        extraction_method="chem_compute_md.build_trajectory_evidence_package",
        confidence=(
            "fixture_replay"
            if evidence_level == EvidenceLevel.FIXTURE
            else "parser_replay"
            if evidence_level == EvidenceLevel.PARSER_REPLAY
            else "real_compute"
            if evidence_level in _REAL_TRAJECTORY_LEVELS
            else "engineering_validation"
        ),
        summary=f"MD trajectory evidence package for {trajectory_id}",
        limitations=sampling_limitations,
        metadata={
            "trajectory_id": trajectory_id,
            "frame_count": sampling_gate.metrics["frame_count"],
            "replicate_count": sampling_gate.metrics["replicate_count"],
            "time_window_ps": sampling_gate.metrics["time_window_ps"],
            "sampling_gate_status": sampling_gate.status.value,
            "sampling_policy_id": SAMPLING_POLICY_ID,
            "statistical_qualification": "not_evaluated",
        },
    )

    # Build evidence package
    return TrajectoryEvidencePackage(
        evidence_package_id=evidence_package_id,
        trajectory_artifact_refs=artifact_refs,
        parsed_result_refs=[parsed_result.task_id],
        analysis_result_refs=[analysis_result.task_id] if analysis_result else [],
        sampling_qualification_gate=sampling_gate,
        evidence_record=evidence_record,
        evidence_level=evidence_level,
        claim_eligibility_ceiling=claim_eligibility_ceiling,
        limitations=sampling_limitations,
        metadata={
            "trajectory_id": trajectory_id,
            "parser_id": parsed_result.parser_id,
            "analyzer_id": analysis_result.analyzer_id if analysis_result else None,
            "sampling_policy_id": SAMPLING_POLICY_ID,
            "statistical_qualification": "not_evaluated",
        },
    )


__all__ = [
    "SamplingQualificationGate",
    "TrajectoryEvidencePackage",
    "build_sampling_qualification_gate",
    "build_trajectory_evidence_package",
]
