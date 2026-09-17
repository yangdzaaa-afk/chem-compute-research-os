from __future__ import annotations

from chem_compute_gaussian.toolkit import write_gaussian_input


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
