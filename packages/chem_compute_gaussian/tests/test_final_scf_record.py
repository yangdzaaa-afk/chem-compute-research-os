from hashlib import sha256

import pytest
from chem_compute_core.contracts import ArtifactReceipt, ArtifactRole, GateStatus
from chem_compute_gaussian.parse import parse_gaussian_log_fixture
from chem_compute_gaussian.toolkit import (
    GaussianLogScanner,
    gate_gaussian_result,
    parse_gaussian_file,
    parse_gaussian_text,
)

PREFIX = "#p HF/STO-3G SP\n-----\n SCF Done: E(RHF) = -1.1 A.U.\n"
NORMAL = " Normal termination of Gaussian 16\n"
INVALID = ["NaN", "Infinity", "*****", "", "-1.2junk", "-1.2D+03junk"]


def _scf(token):
    return f" SCF Done: E(RHF) = {token} A.U.\n"


def _fixture_parse(text):
    artifact = ArtifactReceipt(
        artifact_id="artifact.final-scf",
        uri="fixture://final-scf.log",
        sha256=sha256(text.encode()).hexdigest(),
        byte_size=len(text.encode()),
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.final-scf",
    )
    return parse_gaussian_log_fixture(task_id="task.final-scf", artifact=artifact, text=text)


@pytest.mark.parametrize("token", INVALID)
def test_invalid_final_scf_cannot_borrow_previous_energy_in_public_parser_or_daily_gate(token):
    text = PREFIX + _scf(token) + NORMAL
    parsed = parse_gaussian_text(text)
    fixture = _fixture_parse(text)

    for data in (parsed, fixture.parsed_result.data):
        assert data["normal_termination"] is True
        assert data["last_scf_energy_hartree"] is None
        gate = gate_gaussian_result("single_point", {"parsed": data})
        assert gate["status"] == "BLOCK"
        assert "scf_energy_missing" in gate["blockers"]
    assert fixture.parser_quality_gate.status == GateStatus.BLOCKED
    assert "scf_energy_missing" in fixture.parser_quality_gate.blockers


@pytest.mark.parametrize("token", INVALID)
def test_invalid_final_scf_clears_energy_from_previous_consume_buffer(token):
    scanner = GaussianLogScanner()
    scanner.consume(PREFIX)
    assert scanner.result()["last_scf_energy_hartree"] == -1.1
    scanner.consume(_scf(token) + NORMAL)

    parsed = scanner.result()
    assert parsed["last_scf_energy_hartree"] is None
    assert gate_gaussian_result("single_point", {"parsed": parsed})["status"] == "BLOCK"


@pytest.mark.parametrize("token", INVALID)
@pytest.mark.parametrize("buffer", [128, 257, 4_000_000])
def test_file_parser_does_not_fall_back_across_buffer_sizes(tmp_path, token, buffer):
    path = tmp_path / "final-scf.log"
    path.write_text(PREFIX + " padding\n" * 100 + _scf(token) + NORMAL)
    payload = parse_gaussian_file({"path": str(path), "max_bytes": buffer, "use_cclib": False})

    assert payload["parsed"]["source_unchanged"] is True
    assert payload["parsed"]["truncated"] is False
    assert payload["parsed"]["last_scf_energy_hartree"] is None
    assert gate_gaussian_result("single_point", payload)["status"] == "BLOCK"


@pytest.mark.parametrize("token", INVALID)
def test_later_valid_scf_restores_final_energy_after_invalid_record(token):
    text = PREFIX + _scf(token) + _scf("-2.5D+00") + NORMAL
    scanner = GaussianLogScanner()
    scanner.consume(PREFIX)
    scanner.consume(_scf(token))
    scanner.consume(_scf("-2.5D+00") + NORMAL)
    fixture = _fixture_parse(text)

    for parsed in (parse_gaussian_text(text), scanner.result(), fixture.parsed_result.data):
        assert parsed["last_scf_energy_hartree"] == -2.5
        assert gate_gaussian_result("single_point", {"parsed": parsed})["status"] == "PASS"
    assert fixture.parser_quality_gate.status == GateStatus.PASS


@pytest.mark.parametrize("token", ["0.0", "-1.234567D+02", "-1.234567d+02", "+1.2E-03"])
def test_normal_scf_formats_keep_finite_final_values(token):
    text = PREFIX + _scf(token) + NORMAL
    expected = float(token.replace("D", "E").replace("d", "e"))
    parsed = parse_gaussian_text(text)
    fixture = _fixture_parse(text)

    assert parsed["last_scf_energy_hartree"] == expected
    assert fixture.parsed_result.data["last_scf_energy_hartree"] == expected
    assert fixture.parser_quality_gate.status == GateStatus.PASS


@pytest.mark.parametrize("entry", ["text", "fixture", "consume"])
def test_numeric_overflow_keeps_existing_exception_contract(entry):
    text = PREFIX + _scf("-1.0D+999") + NORMAL
    with pytest.raises(ValueError, match="gaussian_nonfinite_number"):
        if entry == "text":
            parse_gaussian_text(text)
        elif entry == "fixture":
            _fixture_parse(text)
        else:
            scanner = GaussianLogScanner()
            scanner.consume(PREFIX)
            scanner.consume(_scf("-1.0D+999") + NORMAL)
