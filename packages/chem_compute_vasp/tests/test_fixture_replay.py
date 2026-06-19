from pathlib import Path

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    EvidenceLevel,
    GateStatus,
    ProvenanceEventKind,
)
from chem_compute_vasp.fixture_replay import replay_oszicar_fixture


def test_replay_oszicar_fixture_emits_parser_replay_contract() -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "oszicar_minimal_converged.txt"
    receipt = ArtifactReceipt(
        artifact_id="artifact.fixture.oszicar.minimal",
        uri=f"fixture://{fixture_path.name}",
        sha256="a" * 64,
        byte_size=fixture_path.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="fixture-run.oszicar",
    )

    replay = replay_oszicar_fixture(
        task_id="task.fixture.oszicar",
        artifact=receipt,
        text=fixture_path.read_text(encoding="utf-8"),
    )

    assert replay.parsed_result.task_id == "task.fixture.oszicar"
    assert replay.parsed_result.parser_id == "vasp.oszicar.fixture_replay.v1"
    assert replay.parsed_result.artifact_refs == ["artifact.fixture.oszicar.minimal"]
    assert replay.parsed_result.data["schema_version"] == "vasp.oszicar.replay.v1"
    assert replay.parsed_result.data["ionic_step_count"] == 2
    assert replay.parsed_result.data["latest_free_energy_ev"] == -11.234567
    assert replay.gate_result.status == GateStatus.PASS
    assert replay.provenance_event.kind == ProvenanceEventKind.RESULT_PARSED
    assert replay.evidence_record.level == EvidenceLevel.PARSER_REPLAY
    assert replay.evidence_record.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert replay.evidence_record.artifact_refs[0].ref_id == "artifact.fixture.oszicar.minimal"
    assert (
        replay.evidence_record.provenance_event_refs[0].ref_id == replay.provenance_event.event_id
    )
    assert "cannot support accepted scientific claims" in replay.evidence_record.limitations
