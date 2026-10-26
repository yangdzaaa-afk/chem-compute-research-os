"""Tests for MD trajectory evidence package construction."""

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    EvidenceLevel,
    GateStatus,
    ParsedResult,
    Severity,
)
from chem_compute_md.trajectory_evidence import (
    SamplingQualificationGate,
    TrajectoryEvidencePackage,
    build_sampling_qualification_gate,
    build_trajectory_evidence_package,
)
from pydantic import ValidationError


def test_sampling_gate_minimal_fixture():
    """Test sampling gate with minimal fixture requirements."""
    gate = SamplingQualificationGate(
        gate_id="md.sampling_qualification.test-001",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Test sampling gate",
        evidence_refs=["artifact-001"],
        blockers=[],
        metrics={"frame_count": 10, "replicate_count": 1},
    )

    assert gate.gate_id == "md.sampling_qualification.test-001"
    assert gate.status == GateStatus.PASS
    assert gate.blockers == []


def test_sampling_gate_rejects_pass_with_blockers():
    """Test that sampling gate cannot pass with blockers."""
    with pytest.raises(
        ValidationError,
        match="cannot pass with blockers",
    ):
        SamplingQualificationGate(
            gate_id="md.sampling_qualification.test-002",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="Invalid gate",
            evidence_refs=["artifact-001"],
            blockers=["test_blocker"],
            metrics={},
        )


def test_build_sampling_gate_fixture_level():
    """Test building sampling gate for fixture evidence level."""
    gate = build_sampling_qualification_gate(
        trajectory_id="traj-001",
        frame_count=50,
        replicate_count=1,
        time_window_ps=[0.0, 100.0],
        evidence_level=EvidenceLevel.FIXTURE,
        artifact_refs=["artifact-001"],
    )

    assert gate.status == GateStatus.NOT_APPLICABLE
    assert gate.blockers == []
    assert gate.metrics["statistical_qualification"] == "not_evaluated"
    assert gate.metrics["frame_count"] == 50
    assert gate.metrics["evidence_level"] == "fixture"


def test_build_sampling_gate_invalid_frame_count():
    """A zero count is invalid metadata, not a universal sampling threshold."""
    gate = build_sampling_qualification_gate(
        trajectory_id="traj-002",
        frame_count=0,
        replicate_count=1,
        time_window_ps=[0.0, 10.0],
        evidence_level=EvidenceLevel.FIXTURE,
        artifact_refs=["artifact-002"],
    )

    assert gate.status == GateStatus.BLOCKED
    assert len(gate.blockers) > 0
    assert any("frame_count" in b for b in gate.blockers)


def test_build_sampling_gate_real_compute_requirements():
    """Real compute identity and counts do not establish sampling sufficiency."""
    gate = build_sampling_qualification_gate(
        trajectory_id="traj-003",
        frame_count=500,
        replicate_count=1,
        time_window_ps=[0.0, 1000.0],
        evidence_level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        artifact_refs=["artifact-003"],
    )

    assert gate.status == GateStatus.BLOCKED
    assert "sampling_scientific_qualification_not_evaluated" in gate.blockers

    # More frames and declared repeats still have no scientific assessment.
    gate_pass = build_sampling_qualification_gate(
        trajectory_id="traj-004",
        frame_count=2000,
        replicate_count=5,
        time_window_ps=[100.0, 2000.0],
        evidence_level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        artifact_refs=["artifact-004"],
    )

    assert gate_pass.status == GateStatus.BLOCKED
    assert gate_pass.metrics["data_integrity_status"] == "pass"
    assert "sampling_scientific_qualification_not_evaluated" in gate_pass.blockers


def test_build_sampling_gate_invalid_time_window():
    """Test sampling gate blocks invalid time windows."""
    # Missing time window
    gate = build_sampling_qualification_gate(
        trajectory_id="traj-005",
        frame_count=100,
        replicate_count=1,
        time_window_ps=[],
        evidence_level=EvidenceLevel.FIXTURE,
        artifact_refs=["artifact-005"],
    )

    assert gate.status == GateStatus.BLOCKED
    assert any("time_window" in b for b in gate.blockers)

    # End before start
    gate2 = build_sampling_qualification_gate(
        trajectory_id="traj-006",
        frame_count=100,
        replicate_count=1,
        time_window_ps=[100.0, 50.0],
        evidence_level=EvidenceLevel.FIXTURE,
        artifact_refs=["artifact-006"],
    )

    assert gate2.status == GateStatus.BLOCKED
    assert any("time_window" in b for b in gate2.blockers)


def test_trajectory_evidence_package_minimal():
    """Test minimal trajectory evidence package."""
    artifact = ArtifactReceipt(
        artifact_id="artifact-traj-001",
        uri="file:///data/traj-001.dcd",
        role=ArtifactRole.RAW_OUTPUT,
        sha256="a" * 64,
        byte_size=1024,
        media_type="application/octet-stream",
    )

    parsed_result = ParsedResult(
        task_id="task-001",
        parser_id="md.trajectory_metrics.v1",
        data={
            "trajectory_id": "traj-001",
            "frame_count": 100,
            "replicate_count": 1,
            "time_window_ps": [0.0, 200.0],
            "analysis_target": "Li+",
        },
        artifact_refs=["artifact-traj-001"],
    )

    package = build_trajectory_evidence_package(
        evidence_package_id="evidence-pkg-001",
        trajectory_artifacts=[artifact],
        parsed_result=parsed_result,
        evidence_level=EvidenceLevel.FIXTURE,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        limitations=["fixture trajectory only"],
    )

    assert package.evidence_package_id == "evidence-pkg-001"
    assert package.trajectory_artifact_refs == ["artifact-traj-001"]
    assert package.parsed_result_refs == ["task-001"]
    assert package.evidence_level == EvidenceLevel.FIXTURE
    assert package.claim_eligibility_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert "fixture trajectory only" in package.limitations


def test_trajectory_evidence_package_enforces_artifact_refs():
    """Test that evidence package enforces artifact reference consistency."""
    artifact1 = ArtifactReceipt(
        artifact_id="artifact-001",
        uri="file:///data/traj.dcd",
        role=ArtifactRole.RAW_OUTPUT,
        sha256="a" * 64,
        byte_size=1024,
        media_type="application/octet-stream",
    )

    artifact2 = ArtifactReceipt(
        artifact_id="artifact-002",
        uri="file:///data/traj2.dcd",
        role=ArtifactRole.RAW_OUTPUT,
        sha256="b" * 64,
        byte_size=2048,
        media_type="application/octet-stream",
    )

    parsed_result = ParsedResult(
        task_id="task-002",
        parser_id="md.trajectory_metrics.v1",
        data={
            "trajectory_id": "traj-002",
            "frame_count": 150,
            "replicate_count": 2,
            "time_window_ps": [0.0, 300.0],
            "analysis_target": "water",
        },
        artifact_refs=["artifact-001", "artifact-002"],
    )

    # Should succeed with both artifacts
    package = build_trajectory_evidence_package(
        evidence_package_id="evidence-pkg-002",
        trajectory_artifacts=[artifact1, artifact2],
        parsed_result=parsed_result,
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
    )

    assert len(package.trajectory_artifact_refs) == 2
    assert "artifact-001" in package.trajectory_artifact_refs
    assert "artifact-002" in package.trajectory_artifact_refs


def test_trajectory_evidence_package_rejected_claims():
    """Test that evidence package lists rejected claims."""
    artifact = ArtifactReceipt(
        artifact_id="artifact-003",
        uri="file:///data/traj.dcd",
        role=ArtifactRole.RAW_OUTPUT,
        sha256="c" * 64,
        byte_size=4096,
        media_type="application/octet-stream",
    )

    parsed_result = ParsedResult(
        task_id="task-003",
        parser_id="md.trajectory_metrics.v1",
        data={
            "trajectory_id": "traj-003",
            "frame_count": 200,
            "replicate_count": 1,
            "time_window_ps": [0.0, 400.0],
            "analysis_target": "Na+",
        },
        artifact_refs=["artifact-003"],
    )

    package = build_trajectory_evidence_package(
        evidence_package_id="evidence-pkg-003",
        trajectory_artifacts=[artifact],
        parsed_result=parsed_result,
        evidence_level=EvidenceLevel.FIXTURE,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
    )

    # Default rejected claims should be present
    assert "final_diffusion_coefficient" in package.rejected_claims
    assert "transport_property_publication" in package.rejected_claims
    assert "scientific_mechanism_claim" in package.rejected_claims


def test_trajectory_evidence_package_round_trip():
    """Test round-trip serialization of evidence package."""
    artifact = ArtifactReceipt(
        artifact_id="artifact-004",
        uri="file:///data/traj.dcd",
        role=ArtifactRole.RAW_OUTPUT,
        sha256="d" * 64,
        byte_size=8192,
        media_type="application/octet-stream",
    )

    parsed_result = ParsedResult(
        task_id="task-004",
        parser_id="md.trajectory_metrics.v1",
        data={
            "trajectory_id": "traj-004",
            "frame_count": 500,
            "replicate_count": 1,
            "time_window_ps": [0.0, 1000.0],
            "analysis_target": "protein",
        },
        artifact_refs=["artifact-004"],
    )

    package = build_trajectory_evidence_package(
        evidence_package_id="evidence-pkg-004",
        trajectory_artifacts=[artifact],
        parsed_result=parsed_result,
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        limitations=["parser replay only"],
    )

    # Serialize and deserialize
    json_data = package.model_dump(mode="python")
    reconstructed = TrajectoryEvidencePackage.model_validate(json_data)

    assert reconstructed.evidence_package_id == package.evidence_package_id
    assert reconstructed.trajectory_artifact_refs == package.trajectory_artifact_refs
    assert reconstructed.evidence_level == package.evidence_level
    assert (
        reconstructed.sampling_qualification_gate.status
        == package.sampling_qualification_gate.status
    )
