from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactReceipt, ArtifactRole, GateStatus
from chem_compute_gaussian.parse import parse_gaussian_log_fixture
from chem_compute_gaussian.toolkit import (
    gate_gaussian_result,
    parse_gaussian_file,
    parse_gaussian_text,
    parse_with_cclib_bridge,
)

OLD = (
    " Entering Gaussian System, Link 0=g16\n"
    " #p HF/STO-3G Opt Freq NMR\n-----\n"
    " SCF Done: E(RHF) = -1.1 A.U.\n"
    " Optimization completed.\n"
    " Frequencies -- -10.0 20.0 30.0\n"
    " Zero-point correction= 0.012\n"
    " SCF GIAO Magnetic shielding tensor (ppm):\n"
    " 1 H Isotropic = 12.0 Anisotropy = 1.0\n"
    " XX=12 YX=0 ZX=0 XY=0 YY=12 ZY=0 XZ=0 YZ=0 ZZ=12\n"
    " Normal termination of Gaussian 16\n"
)
NEW = " #p MP2/cc-pVDZ Freq\n-----\n Charge = 0 Multiplicity = 1\n"
BOUNDARIES = [
    " Entering Gaussian System, Link 0=g16\n",
    " Link1:  Proceeding to internal job step number  2.\n",
    " --Link1--\n",
    "",
]
ARCHIVE = (
    Path(__file__).resolve().parents[2]
    / "chem_compute_core/tests/fixtures/reference_state_calibration/h2_thermo_41472.log"
)


def fixture_parse(text):
    artifact = ArtifactReceipt(
        artifact_id="artifact.segment",
        uri="fixture://segments.log",
        sha256="d" * 64,
        byte_size=len(text.encode()),
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.segment",
    )
    return parse_gaussian_log_fixture(task_id="task.segment", artifact=artifact, text=text)


@pytest.mark.parametrize("boundary", BOUNDARIES)
@pytest.mark.parametrize("buffer", [128, 257, 4000000])
def test_new_incomplete_segment_cannot_borrow_old_results(tmp_path, boundary, buffer):
    text = OLD + boundary + NEW
    path = tmp_path / "segments.log"
    path.write_text(text)
    parsed = parse_gaussian_file({"path": str(path), "max_bytes": buffer, "use_cclib": False})[
        "parsed"
    ]
    direct = parse_gaussian_text(text, source=str(path))
    fixture = fixture_parse(text)
    for result in (parsed, direct, fixture.parsed_result.data):
        assert result["normal_termination"] is False
        assert result["error_termination"] is False
        assert result["last_scf_energy_hartree"] is None
        assert result["frequency_count"] == 0
        assert result["frequencies_cm1"] == []
        assert result["imaginary_frequency_count"] == 0
        assert result["optimization_completed"] is False
        assert result["thermochemistry_available"] is False
        assert result["route_metadata"]["method"] == "MP2"
        assert result["log_scope"]["segment_count"] == 2
        assert result["log_scope"]["history"][0]["optimization_completed"] is True
        assert result["log_scope"]["history"][0]["normal_termination"] is True
        assert len(result["route_history"]) == 2
    assert fixture.parser_quality_gate.status == GateStatus.BLOCKED
    gate = gate_gaussian_result("thermochemistry", {"parsed": parsed})
    assert gate["status"] == "BLOCK"


def test_old_failure_does_not_contaminate_new_success():
    text = OLD.replace(
        "Normal termination of Gaussian 16", "Error termination via Lnk1e in l9999.exe"
    )
    text += (
        BOUNDARIES[0]
        + NEW
        + "SCF Done: E(RMP2) = -2.0 A.U.\nFrequencies -- 10 20\nNormal termination of Gaussian 16\n"
    )
    result = parse_gaussian_text(text)
    assert result["error_termination"] is False
    assert result["failure_class"] == "none"
    assert result["imaginary_frequency_count"] == 0
    assert result["last_scf_energy_hartree"] == -2.0
    assert result["frequency_count"] == 2
    assert result["log_scope"]["history"][0]["error_termination"] is True


def test_family_gate_does_not_borrow_earlier_nmr():
    assert gate_gaussian_result("nmr", {"parsed": parse_gaussian_text(OLD)})["status"] == "PASS"
    text = OLD + BOUNDARIES[0] + "#p HF/STO-3G NMR\n-----\nNormal termination of Gaussian 16\n"
    result = parse_gaussian_text(text)
    gate = gate_gaussian_result("nmr", {"parsed": result})
    assert gate["status"] == "BLOCK"


def test_real_optfreq_running_second_step_is_incomplete(tmp_path):
    text = ARCHIVE.read_text()
    marker = " Link1:  Proceeding to internal job step number  2."
    prefix = text[: text.index(marker)] + marker + "\n"
    path = tmp_path / "running.log"
    path.write_text(prefix)
    result = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": True})["parsed"]
    assert result["normal_termination"] is False
    assert result["last_scf_energy_hartree"] is None
    assert result["frequency_count"] == 0
    assert result.get("cclib", {}).get("geometry_xyz") is None
    assert result["log_scope"]["history"][0]["optimization_completed"] is True


def test_real_completed_optfreq_retains_frequency_results_and_opt_history():
    parsed = parse_gaussian_file({"path": str(ARCHIVE), "max_bytes": 128, "use_cclib": True})[
        "parsed"
    ]
    assert parsed["normal_termination"] is True
    assert parsed["frequency_count"] == 1
    assert parsed["frequencies_cm1"] == [5481.1263]
    assert parsed["last_scf_energy_hartree"] == -1.11750588511
    assert parsed["thermochemistry_available"] is True
    assert parsed["log_scope"]["segment_count"] == 2
    assert parsed["log_scope"]["history"][0]["optimization_completed"] is True
    assert parsed["cclib"]["geometry_xyz"].startswith("2\n")


def test_direct_bridge_cannot_show_previous_geometry(tmp_path):
    path = tmp_path / "appended.log"
    path.write_text(ARCHIVE.read_text() + BOUNDARIES[0] + NEW)
    result = parse_with_cclib_bridge(path)
    assert result.get("data", {}).get("geometry_xyz") is None


def test_fixture_still_retains_all_current_frequencies():
    text = (
        OLD
        + BOUNDARIES[0]
        + NEW
        + " Frequencies -- "
        + " ".join(str(n) for n in range(1, 31))
        + "\n"
    )
    result = fixture_parse(text).parsed_result.data
    assert result["frequencies_cm1"] == list(range(1, 31))
    assert result["frequency_count"] == 30
    assert parse_gaussian_text(text)["frequencies_cm1"] == list(range(19, 31))


def test_segment_history_is_bounded_and_reports_truncation():
    parsed = parse_gaussian_text(OLD * 70)
    assert parsed["log_scope"]["segment_count"] == 70
    assert len(parsed["log_scope"]["history"]) == 64
    assert parsed["log_scope"]["history_truncated"] is True
    assert parsed["log_scope"]["history"][0]["segment_index"] == 5


def test_bridge_rejects_bytes_different_from_selected_scope(tmp_path):
    path = tmp_path / "changed.log"
    path.write_bytes(ARCHIVE.read_bytes())
    result = parse_with_cclib_bridge(path, segment_start_line=1, source_sha256="0" * 64)
    assert result["status"] == "BLOCK"
    assert result["blockers"] == ["cclib_source_changed"]
    assert not result.get("data")


def test_text_and_stream_have_identical_current_scope_and_line_spans(tmp_path):
    text = OLD + BOUNDARIES[1] + NEW + " Frequencies -- 12 13\n"
    path = tmp_path / "mixed.log"
    path.write_text(text)
    direct = parse_gaussian_text(text, source=str(path))
    for limit in (128, 256, 4000000):
        streamed = parse_gaussian_file({"path": str(path), "use_cclib": False, "max_bytes": limit})[
            "parsed"
        ]
        for key, value in direct.items():
            assert streamed[key] == value, key
    scope = direct["log_scope"]
    assert scope["start_line"] == len(OLD.splitlines()) + 1
    assert scope["history"][0]["end_line"] == len(OLD.splitlines())
    assert scope["end_line"] == len(text.splitlines())
