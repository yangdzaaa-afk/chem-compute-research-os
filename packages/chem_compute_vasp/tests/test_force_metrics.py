from pathlib import Path

import pytest
from chem_compute_vasp.force_metrics import parse_force_metrics
from chem_compute_vasp.text_output import stream_outcar_summary


def block(*forces):
    return (
        "TOTAL-FORCE (eV/Angst)\n---\n"
        + "\n".join(f"0 0 0 {x} {y} {z}" for x, y, z in forces)
        + "\n\n"
    )


def test_final_complete_block_preserves_historical_peak_and_mask():
    mask = [[False] * 3, [True, False, True]]
    text = block((1, 0, 0), (0.4, 0, 0)) + block((0.8, 0, 0), (0.03, 0.9, 0.04))
    result = parse_force_metrics(text, mask)
    assert result["active_max_force_ev_per_ang"] == pytest.approx(0.05)
    assert result["historical_max_force_ev_per_ang"] == 1
    assert result["active_max_force_atom_1based"] == 2
    assert result["complete_force_blocks"] == 2
    assert [row["step"] for row in result["force_history"]] == [1, 2]
    assert [row["max_force_ev_per_ang"] for row in result["force_history"]] == pytest.approx(
        [1, (0.03**2 + 0.9**2 + 0.04**2) ** 0.5]
    )
    assert result["force_history"][1]["active_max_force_ev_per_ang"] == pytest.approx(0.05)
    truncated = text + "TOTAL-FORCE (eV/Angst)\n---\n0 0 0 9 0 0\n"
    assert parse_force_metrics(truncated, mask) == {**result, "latest_force_block_complete": False}


def test_nions_rejects_short_force_table():
    result = parse_force_metrics("NIONS = 2\n" + block((0.04, 0, 0)))
    assert result["max_force_ev_per_ang"] is None
    assert not result["latest_force_block_complete"]


def test_indexed_replay_rows_and_native_six_column_rows_have_same_force():
    native = block((0.01, -0.02, 0.03), (0.01, 0, 0.02))
    indexed = "TOTAL-FORCE\n---\n1 0 0 0 .01 -.02 .03\n2 0 0 0 .01 0 .02\n---\n"
    assert parse_force_metrics(indexed) == parse_force_metrics(native)


def test_bad_poscar_keeps_readonly_force_and_reports_missing_mask(tmp_path):
    (tmp_path / "POSCAR").write_text("damaged")
    (tmp_path / "OUTCAR").write_text(block((0.04, 0, 0)))
    result = stream_outcar_summary(tmp_path / "OUTCAR")
    assert result["max_force_ev_per_ang"] == 0.04
    assert result["active_max_force_ev_per_ang"] is None
    assert result["force_mask_warning"]


def test_stream_reads_poscar_constraints_across_chunks(tmp_path: Path):
    (tmp_path / "POSCAR").write_text(
        "H\n1\n10 0 0\n0 10 0\n0 0 10\nH\n2\nSelective dynamics\nCartesian\n"
        "0 0 0 F F F\n1 0 0 T T T\n"
    )
    path = tmp_path / "OUTCAR"
    path.write_text("padding\n" * 40 + block((0.8, 0, 0), (0.04, 0, 0)))
    result = stream_outcar_summary(path, buffer_bytes=128)
    assert result["max_force_ev_per_ang"] == 0.8
    assert result["active_max_force_ev_per_ang"] == 0.04
    assert result["force_history_schema_version"] == "chem.compute.vasp.outcar-force-history.v1"
    assert [row["step"] for row in result["force_history"]] == [1]


def test_missing_mask_is_not_an_active_force_measurement():
    assert parse_force_metrics(block((0.04, 0, 0)))["active_max_force_ev_per_ang"] is None
