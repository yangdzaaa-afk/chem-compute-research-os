from __future__ import annotations

import pytest
from chem_compute_gaussian.toolkit import (
    gate_gaussian_result,
    parse_gaussian_file,
    write_gaussian_input,
)


@pytest.mark.parametrize(
    "kind", ["irc", "scan", "open_shell", "tddft", "nmr", "counterpoise", "oniom", "unknown"]
)
def test_single_point_cannot_pass_specialized_gate(kind):
    result = gate_gaussian_result(
        kind, {"log_text": "SCF Done: E(RHF) = -1.1\nNormal termination of Gaussian"}
    )
    assert result["status"] == "BLOCK"


def test_error_termination_blocks_even_with_normal_history():
    result = gate_gaussian_result(
        "single_point",
        {"log_text": "SCF Done: E(RHF) = -1.1\nNormal termination of Gaussian\nError termination"},
    )
    assert result["status"] == "BLOCK"


def test_large_log_exposes_final_energy_and_blocks_incomplete_evidence(tmp_path):
    log = tmp_path / "large.log"
    log.write_text(
        "SCF Done: E(RHF) = -1.0\n"
        + "padding\n" * 1000
        + "SCF Done: E(RHF) = -2.0\nNormal termination of Gaussian\n"
    )
    parsed = parse_gaussian_file({"path": str(log), "max_bytes": 512, "use_cclib": False})["parsed"]
    assert parsed["last_scf_energy_hartree"] == -2.0
    assert parsed["normal_termination"]
    assert parsed["truncated"]
    assert gate_gaussian_result("single_point", {"parsed": parsed})["status"] == "BLOCK"


def test_write_gaussian_input_terminates_geometry_with_blank_line(tmp_path) -> None:
    output_path = tmp_path / "h2_sp.gjf"

    write_gaussian_input(
        "sp",
        {
            "output_path": str(output_path),
            "route": "#p hf/sto-3g sp",
            "title": "Gaussian H2 smoke",
            "charge": 0,
            "multiplicity": 1,
            "coordinates": "H 0 0 0\nH 0 0 0.74",
            "checkpoint": "h2_sp.chk",
            "memory": "1GB",
            "nprocshared": 1,
        },
    )

    text = output_path.read_text(encoding="utf-8")
    assert text.endswith("H 0 0 0.74\n\n")
