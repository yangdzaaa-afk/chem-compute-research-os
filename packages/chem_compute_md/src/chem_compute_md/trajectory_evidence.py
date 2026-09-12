"""MD trajectory and sampling evidence package construction.

This module constructs production-ready evidence packages that bind:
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

from typing import Any

from chem_compute_core.contracts import (
    AnalysisResult,
    ArtifactReceipt,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateStatus,
    ParsedResult,
    Severity,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_md.task_families import MdQualificationBoundaryError

# Minimum sampling requirements for different evidence levels
MIN_FRAMES_ENGINEERING = 100
MIN_FRAMES_FIXTURE = 10
MIN_FRAMES_REAL = 1000
MIN_REPLICATES_REAL = 3


class SamplingQualificationGate(BaseModel):
    """Statistical sampling qualification gate for trajectory evidence.

    Validates that trajectory sampling meets minimum statistical requirements
    for the claimed evidence level and analysis type.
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
    """Production MD trajectory evidence package.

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
    """Build sampling qualification gate for trajectory evidence.

    Args:
        trajectory_id: Trajectory identifier
        frame_count: Number of trajectory frames
        replicate_count: Number of independent replicates
        time_window_ps: Sampling time window in picoseconds [start, end]
        evidence_level: Target evidence level
        artifact_refs: Trajectory artifact references

    Returns:
        Sampling qualification gate with pass/block status
    """
    blockers: list[str] = []

    # Check minimum frame requirements based on evidence level
    if evidence_level == EvidenceLevel.AUTHORIZED_REAL_COMPUTE:
        if frame_count < MIN_FRAMES_REAL:
            blockers.append(f"frame_count_{frame_count}_below_real_minimum_{MIN_FRAMES_REAL}")
        if replicate_count < MIN_REPLICATES_REAL:
            blockers.append(
                f"replicate_count_{replicate_count}_below_real_minimum_{MIN_REPLICATES_REAL}"
            )
    elif evidence_level == EvidenceLevel.PARSER_REPLAY:
        if frame_count < MIN_FRAMES_ENGINEERING:
            blockers.append(
                f"frame_count_{frame_count}_below_engineering_minimum_{MIN_FRAMES_ENGINEERING}"
            )
    else:  # FIXTURE or lower
        if frame_count < MIN_FRAMES_FIXTURE:
            blockers.append(f"frame_count_{frame_count}_below_fixture_minimum_{MIN_FRAMES_FIXTURE}")

    # Check time window
    if not time_window_ps or len(time_window_ps) != 2:
        blockers.append("time_window_invalid_or_missing")
    elif time_window_ps[1] <= time_window_ps[0]:
        blockers.append("time_window_end_not_after_start")

    # Determine status
    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    severity = Severity.INFO if status == GateStatus.PASS else Severity.HIGH

    message = (
        f"Trajectory {trajectory_id} sampling meets {evidence_level.value} requirements"
        if status == GateStatus.PASS
        else f"Trajectory {trajectory_id} sampling insufficient for {evidence_level.value}"
    )

    return SamplingQualificationGate(
        gate_id=f"md.sampling_qualification.{trajectory_id}",
        status=status,
        severity=severity,
        message=message,
        evidence_refs=artifact_refs,
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else [
                "increase trajectory length and frame count",
                "add independent replicates for statistical confidence",
                "verify sampling time window covers equilibrated region",
            ]
        ),
        metrics={
            "frame_count": frame_count,
            "replicate_count": replicate_count,
            "time_window_ps": time_window_ps,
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
    """Build production MD trajectory evidence package.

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
    # Extract sampling metrics from parsed result
    data = parsed_result.data
    trajectory_id = data.get("trajectory_id", "unknown")
    frame_count = int(data.get("frame_count", 0))
    replicate_count = int(data.get("replicate_count", 0))
    time_window_ps = list(data.get("time_window_ps", []))

    # Build sampling qualification gate
    artifact_refs = [a.artifact_id for a in trajectory_artifacts]
    sampling_gate = build_sampling_qualification_gate(
        trajectory_id=trajectory_id,
        frame_count=frame_count,
        replicate_count=replicate_count,
        time_window_ps=time_window_ps,
        evidence_level=evidence_level,
        artifact_refs=artifact_refs,
    )

    # Collect all gate results
    gate_results = [sampling_gate]
    gate_refs = [DomainRef(ref_id=sampling_gate.gate_id, ref_type="gate_result")]
    gate_statuses = [sampling_gate.status]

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
        artifact_roles=[a.role for a in trajectory_artifacts],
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
            if evidence_level == EvidenceLevel.REAL_COMPUTE
            else "engineering_validation"
        ),
        summary=f"MD trajectory evidence package for {trajectory_id}",
        limitations=limitations if limitations else ["trajectory_evidence_package_boundary"],
        metadata={
            "trajectory_id": trajectory_id,
            "frame_count": frame_count,
            "replicate_count": replicate_count,
            "time_window_ps": time_window_ps,
            "sampling_gate_status": sampling_gate.status.value,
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
        limitations=limitations or [],
        metadata={
            "trajectory_id": trajectory_id,
            "parser_id": parsed_result.parser_id,
            "analyzer_id": analysis_result.analyzer_id if analysis_result else None,
        },
    )


__all__ = [
    "SamplingQualificationGate",
    "TrajectoryEvidencePackage",
    "build_sampling_qualification_gate",
    "build_trajectory_evidence_package",
]
