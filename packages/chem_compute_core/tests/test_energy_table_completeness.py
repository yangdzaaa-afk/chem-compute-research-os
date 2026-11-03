"""Descriptive energy summaries must not silently omit damaged table rows."""

import sys
from pathlib import Path

import pytest
from chem_compute_core.execution_mode import execution_mode_scope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "mcp"))
from servers import md_analysis as analysis


@pytest.fixture(params=[None, ",", "\t"], ids=["whitespace", "csv", "tsv"])
def energy_table(request, tmp_path):
    delimiter = request.param
    separator = delimiter or " "
    path = tmp_path / "energy.dat"

    def summarize(rows, *, header=("step", "potential"), surrounding=False):
        lines = [separator.join(header), *(separator.join(row) for row in rows)]
        if surrounding:
            lines = [
                "",
                "# energy observations" + separator + "metadata",
                lines[0],
                "",
                *lines[1:],
                "# end",
                "",
            ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        arguments = {"path": str(path), "column": "potential"}
        if delimiter is not None:
            arguments["delimiter"] = delimiter
        with execution_mode_scope("assist"):
            return analysis.md_analysis_energy_table(arguments)

    return summarize


@pytest.mark.parametrize("index", [1, 2], ids=["middle", "last"])
@pytest.mark.parametrize("missing", ["short-row", "empty-cell"])
def test_energy_table_rejects_missing_selected_value(energy_table, index, missing):
    rows = [["0", "-1"], ["1", "-100"], ["2", "-3"]]
    rows[index] = [str(index)] if missing == "short-row" else [str(index), ""]

    with pytest.raises(ValueError, match=r"energy_table_(row_incomplete|value_missing)"):
        energy_table(rows)


def test_energy_table_rejects_extra_columns_instead_of_skipping_observation(energy_table):
    with pytest.raises(ValueError, match="energy_table_row_incomplete"):
        energy_table([["0", "-1"], ["1", "-100", "extra"], ["2", "-3"]])


def test_energy_table_rejects_missing_selected_column(energy_table):
    with pytest.raises(ValueError, match="energy_table_column_missing"):
        energy_table([["0", "-1"], ["1", "-3"]], header=("step", "other"))


def test_energy_table_rejects_ambiguous_selected_column(energy_table):
    with pytest.raises(ValueError, match="energy_table_column_missing"):
        energy_table([["-1", "-100"]], header=("potential", "potential"))


def test_complete_energy_table_allows_blank_lines_and_full_line_comments(energy_table):
    result = energy_table([["0", "-1"], ["1", "-100"], ["2", "-3"]], surrounding=True)

    assert result["status"] == "ok"
    assert result["row_count"] == result["value_count"] == 3
    assert result["mean"] == pytest.approx(-104 / 3)
    assert result["last"] == -3
    assert result["min"] == -100
    assert result["max"] == -1
    assert result["can_promote_to_success"] is False


def test_complete_plain_energy_table_keeps_existing_statistics(energy_table):
    result = energy_table([["0", "-1"], ["1", "-3"]])

    assert result["status"] == "ok"
    assert result["row_count"] == result["value_count"] == 2
    assert result["mean"] == -2
    assert result["last"] == -3


def test_header_only_energy_table_keeps_explicit_empty_summary(energy_table):
    result = energy_table([])

    assert result["status"] == "ok"
    assert result["row_count"] == result["value_count"] == 0
    assert all(result[key] is None for key in ("mean", "min", "max", "last"))


def test_csv_energy_values_keep_standard_quoting(tmp_path):
    path = tmp_path / "quoted.csv"
    path.write_text('step,potential,label\n0,"-1","a,b"\n1,"-3","a,b"\n')
    with execution_mode_scope("assist"):
        result = analysis.md_analysis_energy_table(
            {"path": str(path), "column": "potential", "delimiter": ","}
        )

    assert result["mean"] == -2
    assert result["value_count"] == 2


@pytest.mark.parametrize("delimiter", [",", "\t"], ids=["csv", "tsv"])
@pytest.mark.parametrize("label", ["#frame", "first\n#inside quoted field\nlast"])
def test_quoted_comment_like_labels_are_data_and_keep_multiline_content(tmp_path, delimiter, label):
    path = tmp_path / "labels.dat"
    path.write_text(f'frame{delimiter}potential\n"{label}"{delimiter}-100\nnormal{delimiter}-3\n')
    rows = analysis.read_rows(path, delimiter, required_column="potential")
    with execution_mode_scope("assist"):
        result = analysis.md_analysis_energy_table(
            {"path": str(path), "column": "potential", "delimiter": delimiter}
        )

    assert rows[0]["frame"] == label
    assert result["row_count"] == result["value_count"] == 2
    assert result["mean"] == -51.5
    assert result["last"] == -3


@pytest.mark.parametrize("delimiter", [",", "\t"], ids=["csv", "tsv"])
@pytest.mark.parametrize("cell", ["", "   "], ids=["empty", "whitespace"])
def test_single_column_quoted_missing_value_is_not_a_blank_line(tmp_path, delimiter, cell):
    path = tmp_path / "single-column.dat"
    path.write_text(f'potential\n-1\n"{cell}"\n-3\n')
    with (
        execution_mode_scope("assist"),
        pytest.raises(ValueError, match="energy_table_value_missing"),
    ):
        analysis.md_analysis_energy_table(
            {"path": str(path), "column": "potential", "delimiter": delimiter}
        )


def test_unterminated_csv_quote_cannot_hide_truncated_energy_value(tmp_path):
    path = tmp_path / "truncated.csv"
    path.write_text('step,potential\n0,-1\n1,"-3\n')
    with (
        execution_mode_scope("assist"),
        pytest.raises(ValueError, match="energy_table_row_incomplete"),
    ):
        analysis.md_analysis_energy_table(
            {"path": str(path), "column": "potential", "delimiter": ","}
        )


def test_non_energy_read_rows_retains_existing_permissive_mode(tmp_path):
    path = tmp_path / "other.dat"
    path.write_text("step potential\n0 -1\n1\n")

    assert analysis.read_rows(path, None) == [{"step": "0", "potential": "-1"}]
