"""Streaming OUTCAR energy tracks the last complete finite record."""

import hashlib
import json

import pytest
from chem_compute_vasp.text_output import stream_outcar_summary

INVALID = ["NaN", "Infinity", "*****", "", "-2.5junk", "1E+", "1e999", ".", "-"]


def _parse(tmp_path, text):
    path = tmp_path / "OUTCAR"
    path.write_text(text, encoding="utf-8")
    result = stream_outcar_summary(path, buffer_bytes=128)
    assert result["source_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["source_unchanged"] is True
    assert result["source_bytes"] == result["consumed_bytes"] == path.stat().st_size
    assert result["consumed_byte_ranges"] == [[0, path.stat().st_size]]
    assert result["truncated"] is False
    json.dumps(result, allow_nan=False)
    return result


@pytest.mark.parametrize("token", INVALID)
@pytest.mark.parametrize("newline", ["\n", ""], ids=["newline", "end-of-file"])
def test_invalid_last_energy_clears_prior_value_without_crashing(tmp_path, token, newline):
    text = "free  energy   TOTEN  = -12 eV\n"
    text += " diagnostic output\n" * 20
    text += f"free  energy   TOTEN  = {token} eV" + newline

    result = _parse(tmp_path, text)

    assert result["total_energy_ev"] is None


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("0", 0.0),
        ("+0", 0.0),
        ("-0", 0.0),
        ("-2.5", -2.5),
        (".5", 0.5),
        ("1.E-2", 0.01),
        ("2e+1", 20.0),
        ("-2E-2", -0.02),
    ],
)
def test_complete_finite_final_energy_replaces_prior_record(tmp_path, token, expected):
    result = _parse(tmp_path, f"free energy TOTEN = -12 eV\nfree energy TOTEN = {token} eV")

    assert result["total_energy_ev"] == pytest.approx(expected)


@pytest.mark.parametrize("invalid", ["NaN", "1E+", "1e999"])
def test_valid_record_after_invalid_record_restores_energy(tmp_path, invalid):
    result = _parse(
        tmp_path,
        f"free energy TOTEN = -12 eV\nfree energy TOTEN = {invalid} eV\n"
        "free energy TOTEN = -2.5 eV",
    )

    assert result["total_energy_ev"] == -2.5


def test_blank_energy_does_not_consume_number_from_next_line(tmp_path):
    result = _parse(tmp_path, "free energy TOTEN = -12 eV\nfree energy TOTEN =\n -2.5 eV\n")

    assert result["total_energy_ev"] is None


def test_every_marker_clears_energy_even_after_an_intervening_valid_record(tmp_path):
    result = _parse(
        tmp_path,
        "free energy TOTEN = -12 eV\nfree energy TOTEN = NaN eV\n"
        "free energy TOTEN = 0 eV\nfree energy TOTEN = ***** eV\n",
    )

    assert result["total_energy_ev"] is None


def test_small_buffer_preserves_energy_record_across_block_boundaries(tmp_path):
    text = " diagnostic output\n" * 7
    text += " " * 110 + "free  energy   TOTEN  = -1.25E+02 eV\n"
    text += " diagnostic output\n" * 9
    text += " " * 121 + "free energy TOTEN = +.25e-1 eV"
    assert len(text.encode()) > 4 * 128

    result = _parse(tmp_path, text)

    assert result["total_energy_ev"] == pytest.approx(0.025)


def test_no_energy_record_keeps_unknown_value(tmp_path):
    result = _parse(tmp_path, "vasp.6.4\n unrelated energy = -12\n")

    assert result["total_energy_ev"] is None


def test_last_marker_on_the_same_line_clears_earlier_valid_energy(tmp_path):
    result = _parse(tmp_path, "free energy TOTEN = -12 eV free energy TOTEN = NaN eV")

    assert result["total_energy_ev"] is None


def test_frequency_modes_and_imaginary_modes_are_summarized(tmp_path):
    result = _parse(
        tmp_path,
        "NIONS = 10\n"
        "  1 f  =   1.000000 THz   33.356410 cm-1\n"
        "  2 f  =  -0.500000 THz  -16.678205 cm-1\n"
        "  2 f  =  -0.500000 THz  -16.678205 cm-1\n",
    )

    assert result["nions"] == 10
    assert result["frequency_mode_count"] == 2
    assert result["frequency_imaginary_mode_count"] == 1
    assert result["frequency_imaginary_modes_cm1"] == pytest.approx([-16.678205])
