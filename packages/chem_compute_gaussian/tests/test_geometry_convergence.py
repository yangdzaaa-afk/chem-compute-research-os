from pathlib import Path

import pytest
from chem_compute_gaussian.toolkit import parse_gaussian_file, parse_gaussian_text

HEADER = "         Item               Value     Threshold  Converged?\n"
ROWS = [
    " Maximum Force            0.000008     0.000450     YES\n",
    " RMS     Force            0.000008     0.000300     YES\n",
    " Maximum Displacement     0.000007     0.001800     YES\n",
    " RMS     Displacement     0.000009     0.001200     YES\n",
]
TABLE = HEADER + "".join(ROWS)
ARCHIVE = (
    Path(__file__).resolve().parents[2]
    / "chem_compute_core/tests/fixtures/reference_state_calibration/h2_thermo_41472.log"
)


@pytest.mark.parametrize("buffer", [128, 257, 4000000])
def test_tables_keep_values_flags_thresholds_and_line_locations_across_buffers(tmp_path, buffer):
    text = "#p HF/STO-3G Opt\n-----\n" + TABLE + HEADER + ROWS[0].replace("0.000450", "0.000100")
    path = tmp_path / "opt.log"
    path.write_text(text)
    direct = parse_gaussian_text(text)["geometry_convergence"]
    parsed = parse_gaussian_file({"path": str(path), "use_cclib": False, "max_bytes": buffer})[
        "parsed"
    ]["geometry_convergence"]
    assert parsed == direct
    assert parsed["table_count"] == 2
    assert parsed["latest"]["status"] == "incomplete"
    assert len(parsed["latest"]["rows"]) == 1
    assert parsed["latest"]["start_line"] == 8
    assert parsed["latest"]["rows"]["maximum_force"]["threshold"] == 0.0001
    assert parsed["latest"]["rows"]["maximum_force"]["ratio"] == pytest.approx(0.08)
    assert parsed["tables"][0]["status"] == "all_reported_yes"
    assert parsed["tables"][0]["rows"]["maximum_force"]["value"] == 0.000008
    assert parsed["tables"][0]["rows"]["maximum_force"]["reported_converged"] is True


@pytest.mark.parametrize(
    "bad",
    [
        "***** 0.00045 YES",
        "1D999 0.00045 YES",
        "-1 0.00045 YES",
        "1 0 YES",
        "1 NaN NO",
        "1 0.01 MAYBE",
        "1 0.01 YES extra",
    ],
)
def test_bad_latest_row_is_explicitly_invalid(bad):
    text = TABLE + HEADER + " Maximum Force " + bad + "\n" + "".join(ROWS[1:])
    latest = parse_gaussian_text(text)["geometry_convergence"]["latest"]
    assert latest["status"] == "invalid"
    assert latest["rows"]["maximum_force"]["ratio"] is None
    assert latest["issues"]


def test_duplicates_and_rounding_do_not_become_false_acceptance_rules():
    duplicate = parse_gaussian_text(TABLE + ROWS[0])["geometry_convergence"]["latest"]
    assert duplicate["status"] == "invalid"
    text = TABLE.replace("0.000008     0.000450     YES", "0.000450     0.000450     NO")
    text += " Optimization completed.\nNormal termination of Gaussian 16\n"
    parsed = parse_gaussian_text(text)
    assert parsed["geometry_convergence"]["latest"]["status"] == "some_reported_no"
    assert parsed["optimization_completed"] is True
    assert parsed["geometry_convergence"]["latest"]["rows"]["maximum_force"]["ratio"] == 1.0


def test_zero_printed_values_remain_zero_and_missing_table_unknown():
    parsed = parse_gaussian_text(TABLE.replace("0.000008", "0.000000"))["geometry_convergence"]
    assert parsed["latest"]["rows"]["maximum_force"]["ratio"] == 0.0
    missing = parse_gaussian_text("Optimization completed.\nNormal termination of Gaussian 16\n")[
        "geometry_convergence"
    ]
    assert missing["latest"] is None and missing["table_count"] == 0


def test_new_segment_has_no_old_table_but_history_retains_latest():
    text = (
        TABLE
        + "Optimization completed.\nNormal termination of Gaussian 16\nEntering Gaussian System, Link 0=g16\n#p HF/STO-3G SP\n-----\n"
    )
    result = parse_gaussian_text(text)
    assert result["geometry_convergence"]["latest"] is None
    previous = result["log_scope"]["history"][0]["geometry_convergence"]
    assert previous["table_count"] == 1
    assert previous["latest"]["status"] == "all_reported_yes"
    assert "tables" not in previous


def test_large_optimization_keeps_latest_and_explicit_bounded_trajectory():
    parsed = parse_gaussian_text(TABLE * 135)["geometry_convergence"]
    assert parsed["table_count"] == 135
    assert len(parsed["tables"]) == 128
    assert parsed["history_truncated"] is True
    assert parsed["tables"][0]["table_index"] == 7
    assert parsed["latest"]["table_index"] == 134


def test_real_archive_has_latest_frequency_stage_table_and_opt_history():
    parsed = parse_gaussian_file({"path": str(ARCHIVE), "use_cclib": False, "max_bytes": 128})[
        "parsed"
    ]
    current = parsed["geometry_convergence"]
    previous = parsed["log_scope"]["history"][0]["geometry_convergence"]
    assert current["table_count"] == 1 and previous["table_count"] == 3
    assert current["latest"]["start_line"] == 1180
    assert current["latest"]["status"] == "all_reported_yes"
    assert previous["latest"]["start_line"] == 651
    assert current["latest"]["rows"]["maximum_force"]["value"] == 0.000008
    assert current["latest"]["rows"]["rms_displacement"]["threshold"] == 0.0012


def test_repeated_malformed_rows_keep_issues_bounded():
    latest = parse_gaussian_text(HEADER + " Maximum Force ***** 0.01 NO\n" * 1000)[
        "geometry_convergence"
    ]["latest"]
    assert latest["issues"] == ["invalid:maximum_force", "duplicate:maximum_force"]
    assert latest["status"] == "invalid"
