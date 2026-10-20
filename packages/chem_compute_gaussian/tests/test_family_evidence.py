from __future__ import annotations

import pytest
from chem_compute_gaussian.toolkit import gate_gaussian_result, parse_gaussian_file

END = "\nSCF Done: E(UHF) = -1.2\nNormal termination of Gaussian\n"
EVIDENCE = {
    "irc": "Point Number 1 in FORWARD path direction.\nPoint Number 2 in FORWARD path direction.\nReaction path calculation complete.\nPoint Number 1 in REVERSE path direction.\nPoint Number 2 in REVERSE path direction.\nReaction path calculation complete.",
    "scan": "Summary of Optimized Potential Surface Scan\n Eigenvalues -- -1.2 -1.3 -1.4",
    "tddft": "Excited State 1: Singlet-A 3.20 eV 387.4 nm f=0.1",
    "nmr": "SCF GIAO Magnetic shielding tensor (ppm):\n 1 H Isotropic = 30.0 Anisotropy = 1.0\n XX= 30.0 YX= 0 ZX= 0\n XY= 0 YY= 30.0 ZY= 0\n XZ= 0 YZ= 0 ZZ= 30.0",
    "counterpoise": "Counterpoise corrected energy = -1.2\n BSSE energy = 0.001",
    "oniom": "ONIOM: gridpoint 1 method: low system: model energy: -2.0\nONIOM: gridpoint 2 method: high system: model energy: -3.0\nONIOM: gridpoint 3 method: low system: real energy: -5.0\nONIOM: extrapolated energy = -6.0",
    "open_shell": "Charge = 0 Multiplicity = 2\nS**2 before annihilation 0.760, after 0.750",
}


@pytest.mark.parametrize("kind", EVIDENCE)
def test_specialized_gate_requires_actual_family_data(kind, tmp_path):
    path = tmp_path / "family.log"
    path.write_text(EVIDENCE[kind] + END)
    parsed = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": False})[
        "parsed"
    ]
    result = gate_gaussian_result(kind, {"parsed": parsed, "spin_tolerance": 0.05})
    assert result["status"] == "PASS", result["blockers"]
    assert not result["can_promote_to_claim_evidence"]
    assert (
        gate_gaussian_result(kind, {"log_text": END, "spin_tolerance": 0.05})["status"] == "BLOCK"
    )


def test_hidden_middle_error_is_not_lost(tmp_path):
    path = tmp_path / "middle.log"
    path.write_text("padding\n" * 1000 + "Error termination\n" + "padding\n" * 1000 + END)
    parsed = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": False})[
        "parsed"
    ]
    assert parsed["error_termination"]
    assert not parsed["truncated"]
    assert gate_gaussian_result("single_point", {"parsed": parsed})["status"] == "BLOCK"


def test_spin_tolerance_is_explicit_and_scan_header_alone_does_not_pass():
    assert (
        "spin_tolerance_required"
        in gate_gaussian_result("open_shell", {"log_text": EVIDENCE["open_shell"] + END})[
            "blockers"
        ]
    )


def test_earlier_invalid_excitation_cannot_be_hidden_by_preview(tmp_path):
    path = tmp_path / "excited.log"
    path.write_text(
        "Excited State 1: A -1.0 eV 1 nm f=0.1\n" + (EVIDENCE["tddft"] + "\n") * 20 + END
    )
    parsed = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": False})[
        "parsed"
    ]
    assert gate_gaussian_result("tddft", {"parsed": parsed})["status"] == "BLOCK"


def test_nmr_requires_each_tensor_not_just_total_component_count(tmp_path):
    path = tmp_path / "nmr.log"
    path.write_text(EVIDENCE["nmr"] + "\n1 H Isotropic = 2\n" + " XX=1 YY=1 ZZ=1\n" * 3 + END)
    parsed = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": False})[
        "parsed"
    ]
    assert gate_gaussian_result("nmr", {"parsed": parsed})["status"] == "BLOCK"


def test_scan_ignores_unrelated_eigenvalues_and_reads_unrelaxed_table(tmp_path):
    path = tmp_path / "scan.log"
    path.write_text(
        "Eigenvalues -- -1 -2\nSummary of the potential surface scan:\n N R1 Energy\n 1 0.7 -1.1\n 2 0.8 -1.2\n"
        + END
    )
    parsed = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": False})[
        "parsed"
    ]
    assert parsed["family_evidence"]["scan_energy_count"] == 2
    assert gate_gaussian_result("scan", {"parsed": parsed})["status"] == "PASS"
    assert (
        gate_gaussian_result(
            "scan", {"log_text": "Summary of Optimized Potential Surface Scan" + END}
        )["status"]
        == "BLOCK"
    )
