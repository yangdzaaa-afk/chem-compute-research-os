"""Summary counts and conditional diagnostics are never sampling acceptance."""

import json

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    EvidenceLevel,
    GateStatus,
    ParsedResult,
)
from chem_compute_md.task_families import MdQualificationBoundaryError
from chem_compute_md.trajectory_evidence import (
    TrajectoryEvidencePackage,
    build_sampling_qualification_gate,
    build_trajectory_evidence_package,
)
from pydantic import ValidationError


def gate(**overrides):
    return build_sampling_qualification_gate(
        **{
            "trajectory_id": "trajectory",
            "frame_count": 2000,
            "replicate_count": 5,
            "time_window_ps": [100.0, 2000.0],
            "evidence_level": EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
            "artifact_refs": ["artifact"],
            **overrides,
        }
    )


@pytest.mark.parametrize(
    "level", [EvidenceLevel.AUTHORIZED_REAL_COMPUTE, EvidenceLevel.REPRODUCED_REAL_COMPUTE]
)
@pytest.mark.parametrize("counts", [(2000, 5), (10**9, 1000), (2, 1)])
def test_no_summary_count_can_prove_real_sampling(level, counts):
    result = gate(evidence_level=level, frame_count=counts[0], replicate_count=counts[1])
    assert result.status == GateStatus.BLOCKED
    assert result.metrics["statistical_qualification"] == "not_evaluated"
    assert result.metrics["data_integrity_status"] == "pass"
    assert result.metrics["policy_id"] == "md.trajectory.sampling-qualification.v2"
    assert "sampling_scientific_qualification_not_evaluated" in result.blockers
    assert not any("minimum" in blocker for blocker in result.blockers)


@pytest.mark.parametrize("level", [EvidenceLevel.FIXTURE, EvidenceLevel.PARSER_REPLAY])
def test_small_valid_engineering_summary_does_not_misrepresent_scientific_acceptance(level):
    result = gate(evidence_level=level, frame_count=2, replicate_count=1)
    assert result.status == GateStatus.NOT_APPLICABLE
    assert result.metrics["data_integrity_status"] == "pass"
    assert result.metrics["statistical_qualification"] == "not_evaluated"
    assert result.blockers == []


@pytest.mark.parametrize("field", ["frame_count", "replicate_count"])
@pytest.mark.parametrize("value", [True, 0, -1, 2.5, "2000", float("nan")])
def test_counter_types_are_not_coerced_into_valid_observations(field, value):
    result = gate(**{field: value})
    assert result.status == GateStatus.BLOCKED
    assert f"{field}_invalid" in result.blockers
    assert result.metrics["data_integrity_status"] == "blocked"
    assert result.metrics[field] is None


@pytest.mark.parametrize(
    "window",
    [None, [], [0], [0, 1, 2], [0, float("nan")], [0, float("inf")], [False, 1], ["0", "1"]],
)
def test_invalid_time_metadata_cannot_pass(window):
    result = gate(time_window_ps=window)
    assert result.status == GateStatus.BLOCKED
    assert result.metrics["data_integrity_status"] == "blocked"
    json.dumps(result.model_dump(mode="json"), allow_nan=False)


def test_missing_artifact_identity_does_not_produce_valid_summary():
    result = gate(artifact_refs=[])
    assert "trajectory_artifact_refs_required" in result.blockers
    assert result.metrics["data_integrity_status"] == "blocked"


def package(
    level=EvidenceLevel.AUTHORIZED_REAL_COMPUTE, ceiling=ClaimEligibility.INTERNAL_REVIEW, **data
):
    artifact = ArtifactReceipt(
        artifact_id="artifact",
        uri="file:///isolated/trajectory.xtc",
        role=ArtifactRole.RAW_OUTPUT,
        sha256="a" * 64,
        byte_size=100,
        media_type="application/octet-stream",
    )
    return build_trajectory_evidence_package(
        evidence_package_id="evidence",
        trajectory_artifacts=[artifact],
        parsed_result=ParsedResult(
            task_id="trajectory",
            parser_id="test.trajectory.v1",
            artifact_refs=["artifact"],
            data={
                "trajectory_id": "trajectory",
                "frame_count": 2000,
                "replicate_count": 5,
                "time_window_ps": [100.0, 2000.0],
                **data,
            },
        ),
        evidence_level=level,
        claim_eligibility_ceiling=ceiling,
    )


@pytest.mark.parametrize(
    "level", [EvidenceLevel.AUTHORIZED_REAL_COMPUTE, EvidenceLevel.REPRODUCED_REAL_COMPUTE]
)
def test_real_evidence_builds_without_inventing_a_missing_enum_or_sampling_pass(level):
    result = package(level)
    assert result.sampling_qualification_gate.status == GateStatus.BLOCKED
    assert result.evidence_record.confidence == "real_compute"
    assert "sampling_scientific_qualification_not_evaluated" in result.limitations
    assert "sampling_scientific_qualification_not_evaluated" in result.evidence_record.limitations
    assert result.metadata["sampling_policy_id"] == "md.trajectory.sampling-qualification.v2"


def test_parser_metadata_keeps_invalid_counter_instead_of_truncating_it():
    result = package(frame_count=2000.9, time_window_ps=None)
    assert "frame_count_invalid" in result.sampling_qualification_gate.blockers
    assert "time_window_invalid_or_missing" in result.sampling_qualification_gate.blockers


@pytest.mark.parametrize(
    "ceiling", [ClaimEligibility.ACCEPTED_CLAIM, ClaimEligibility.EXTERNAL_RELEASE]
)
def test_caller_cannot_upgrade_unevaluated_sampling_by_changing_claim_ceiling(ceiling):
    with pytest.raises(MdQualificationBoundaryError, match="sampling qualification"):
        package(ceiling=ceiling)


def test_forged_pass_in_real_package_is_rejected_on_readback():
    data = package().model_dump(mode="json")
    data["sampling_qualification_gate"]["status"] = "pass"
    data["sampling_qualification_gate"]["blockers"] = []
    data["sampling_qualification_gate"]["metrics"] = {}
    with pytest.raises(ValidationError, match="sampling qualification"):
        TrajectoryEvidencePackage.model_validate(data)


def test_mismatching_record_cannot_hide_a_blocked_sampling_gate():
    data = package().model_dump(mode="json")
    data["evidence_record"]["gate_statuses"][0] = "pass"
    with pytest.raises(ValidationError, match="sampling qualification gate status"):
        TrajectoryEvidencePackage.model_validate(data)


def test_unverified_diagnostic_and_reference_fields_do_not_qualify_science():
    result = package(
        sampling_diagnostics={"qualification": "passed", "effective_sample_count": 10**9},
        sampling_evidence_ref="claimed:qualified",
    )
    assert result.sampling_qualification_gate.status == GateStatus.BLOCKED
    assert result.metadata["statistical_qualification"] == "not_evaluated"
