from chem_compute_core.contracts import ArtifactReceipt, ArtifactRole, GateStatus
from chem_compute_core.stage_response import build_stage_response
from chem_compute_gaussian.parse import parse_gaussian_log_fixture


def test_malformed_gaussian_log_fixture_maps_parser_failure_to_stage_response() -> None:
    text = "This is malformed Gaussian output."
    artifact = ArtifactReceipt(
        artifact_id="artifact.gaussian.empty.fixture",
        uri="fixture://empty.log",
        sha256="f" * 64,
        byte_size=len(text.encode("utf-8")),
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.gaussian.empty.fixture",
    )
    parsed = parse_gaussian_log_fixture(
        task_id="task.gaussian.empty.fixture",
        artifact=artifact,
        text=text,
    )
    response = build_stage_response(
        source_mode="fixture",
        output_collected=True,
        output_parsed=parsed.parser_quality_gate.status is GateStatus.PASS,
        integrity_passed=True,
        output_size_bytes=artifact.byte_size,
        output_well_formed=False,
        scientific_qualification_passed=(
            parsed.qualification_result.status is GateStatus.PASS
        ),
        evidence_recorded=True,
        blockers=parsed.parser_quality_gate.blockers,
    )

    assert parsed.parser_quality_gate.status is GateStatus.BLOCKED
    assert response["stage"] == "evidence_recorded"
    assert response["output_parsed"] is False
    assert response["scientific_qualification_passed"] is False
    assert response["evidence_recorded"] is True
    assert response["claim_release_allowed"] is False
    assert "malformed_output" in response["blockers"]
