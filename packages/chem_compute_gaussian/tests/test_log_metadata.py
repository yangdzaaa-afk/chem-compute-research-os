from __future__ import annotations

from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactReceipt, ArtifactRole, GateStatus
from chem_compute_gaussian.parse import parse_gaussian_log_fixture
from chem_compute_gaussian.toolkit import (
    gate_gaussian_result,
    parse_gaussian_file,
    parse_gaussian_text,
)

FIXTURE = Path(__file__).parent / "fixtures/gaussian_opt_freq_thermo_realistic.txt"


@pytest.mark.parametrize("buffer", [128, 256, 4000000])
def test_daily_stream_retains_route_conditions_and_thermal_values(tmp_path, buffer):
    text = FIXTURE.read_text().replace(
        "#p B3LYP/6-31G(d) Opt Freq SCF=Tight",
        "#p Opt B3LYP/6-31G(d)\n Freq SCF=Tight",
    )
    text = text.replace(
        " Zero-point correction=",
        " Temperature 298.150 Kelvin. Pressure 1.00000 Atm.\n"
        " Charge = 0 Multiplicity = 1\n Zero-point correction=",
    )
    path = tmp_path / "sample.log"
    path.write_text(text)
    parsed = parse_gaussian_file({"path": str(path), "use_cclib": False, "max_bytes": buffer})[
        "parsed"
    ]
    assert parsed["route_metadata"]["method"] == "B3LYP"
    assert parsed["route_metadata"]["basis"] == "6-31G(d)"
    assert "Freq" in parsed["route_metadata"]["job_keywords"]
    assert parsed["thermochemistry"]["sum_electronic_thermal_gibbs_hartree"] == -76.396544
    assert parsed["thermochemistry_available"] is True
    assert parsed["conditions"] == {"temperature_kelvin": 298.15, "pressure_atm": 1.0}
    assert parsed["charge"] == 0 and parsed["multiplicity"] == 1
    text_result = parse_gaussian_text(text)
    for field in ("route_metadata", "route_history", "thermochemistry", "conditions", "charge"):
        assert parsed[field] == text_result[field]


def test_later_route_does_not_reuse_prior_thermal_fields(tmp_path):
    text = FIXTURE.read_text() + "\n#p MP2/cc-pVDZ SP\n-----\nNormal termination of Gaussian\n"
    path = tmp_path / "sample.log"
    path.write_text(text)
    result = parse_gaussian_file({"path": str(path), "use_cclib": False, "max_bytes": 128})[
        "parsed"
    ]
    assert len(result["route_history"]) == 2
    assert result["route_metadata"]["method"] == "MP2"
    assert result["thermochemistry_available"] is False
    assert all(value is None for value in result["thermochemistry"].values())


def test_thermal_values_in_same_route_do_not_mix_between_temperature_blocks():
    result = parse_gaussian_text(
        "# HF/STO-3G Freq\n-----\n"
        " Temperature 298.15 Kelvin. Pressure 1.0 Atm.\n"
        " Zero-point correction= 0.012\n"
        " Sum of electronic and thermal Free Energies= -1.11\n"
        " Temperature 350.0 Kelvin. Pressure 2.0 Atm.\n"
        " Zero-point correction= 0.013\n"
    )
    assert result["conditions"] == {"temperature_kelvin": 350.0, "pressure_atm": 2.0}
    assert result["thermochemistry"]["sum_electronic_thermal_gibbs_hartree"] is None


def test_scientific_notation_preserves_values_instead_of_mantissas():
    result = parse_gaussian_text(
        "#p HF/STO-3G SP\n-----\n"
        " SCF Done: E(RHF) = -1.234567D+02 A.U.\n"
        " Frequencies -- -1.2D+01 3.4E+02\n"
        " Thermal correction to Gibbs Free Energy= 1.0D-03\n"
    )
    assert result["last_scf_energy_hartree"] == -123.4567
    assert result["frequencies_cm1"] == [-12.0, 340.0]
    assert result["thermochemistry"]["thermal_correction_gibbs_hartree"] == 0.001


def test_overflow_is_not_serialized_as_a_valid_scientific_number():
    with pytest.raises(ValueError, match="gaussian_nonfinite_number"):
        parse_gaussian_text("SCF Done: E(RHF) = -1.0D+999 A.U.")


@pytest.mark.parametrize("invalid", ["NaN", "Infinity", "1e999", "broken"])
def test_invalid_frequency_tokens_block_gaussian_minimum_gate(invalid):
    result = gate_gaussian_result(
        "minimum",
        {
            "log_text": (
                "#p B3LYP/6-31G(d) Opt Freq\n"
                "SCF Done: E(RB3LYP) = -1.0 A.U.\n"
                "Optimization completed.\n"
                "Stationary point found.\n"
                f"Frequencies -- 100.0 {invalid} 200.0\n"
                "Normal termination of Gaussian 16\n"
            )
        },
    )

    assert result["status"] == "BLOCK"
    assert result["parsed"]["frequency_count"] == 2
    assert result["parsed"]["invalid_frequency_count"] == 1
    assert "frequency_values_invalid_or_nonfinite" in result["blockers"]


def test_invalid_frequency_tokens_block_fixture_parser_quality_gate():
    text = FIXTURE.read_text(encoding="utf-8").replace(
        "Frequencies --    1000.0000              1500.0000              3650.0000",
        "Frequencies --    1000.0000              NaN                    3650.0000",
    )
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.gaussian.invalid-frequency",
        uri="fixture://gaussian-invalid-frequency.log",
        sha256="f" * 64,
        byte_size=len(text.encode("utf-8")),
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.gaussian.invalid-frequency",
    )

    package = parse_gaussian_log_fixture(
        task_id="task.gaussian.invalid-frequency.fixture",
        artifact=artifact,
        text=text,
    )

    assert package.parser_quality_gate.status == GateStatus.BLOCKED
    assert "frequency_values_invalid_or_nonfinite" in package.parser_quality_gate.blockers
    assert package.parsed_result.data["invalid_frequency_count"] == 1


def test_internal_frequency_route_keeps_stage_history_and_latest_method():
    parsed = parse_gaussian_text(
        "#p HF/STO-3G Opt Freq\n-----\nOptimization completed.\n"
        "#P Geom=AllCheck Guess=TCheck RHF/STO-3G\n Freq\n-----\n"
        " Charge = 0 Multiplicity = 1\n"
        " Temperature 298.15 Kelvin. Pressure 1.0 Atm.\n"
        " Zero-point correction= 1.2D-02\n"
    )
    assert parsed["route_metadata"]["method"] == "RHF"
    assert parsed["thermochemistry_requested"] is True
    assert parsed["route_history"][0]["job_keywords"] == ["Opt", "Freq"]
    assert parsed["optimization_completed"] is True
    assert parsed["thermochemistry"]["zero_point_correction_hartree"] == 0.012


@pytest.mark.parametrize(
    "route", ["ONIOM(B3LYP/6-31G(d):UFF)", "ONIOM( B3LYP/6-31G(d) :UFF)", "IOp(3/33=1)"]
)
def test_complex_route_does_not_invent_a_method_basis_pair(route):
    parsed = parse_gaussian_text(f"#p {route}\n-----\n")
    assert parsed["route_metadata"]["method"] is None
    assert parsed["route_metadata"]["basis"] is None
    assert route in parsed["route_metadata"]["route_line"]


def test_route_history_is_bounded_and_explicit_when_truncated():
    parsed = parse_gaussian_text("#p HF/STO-3G SP\n-----\n" * 70)
    assert len(parsed["route_history"]) == 64
    assert parsed["route_history_truncated"] is True
    with pytest.raises(ValueError, match="gaussian_route_metadata_exceeds_limit"):
        parse_gaussian_text("#p " + "a" * 16384)


def test_stream_job_type_does_not_depend_on_buffer_size(tmp_path):
    text = (
        "#p HF/STO-3G Opt Freq\n-----\n"
        " Frequencies -- 123.45\n" + " padding line\n" * 20 + " Optimization completed.\n"
    )
    path = tmp_path / "stages.log"
    path.write_text(text)
    small = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": False})["parsed"]
    large = parse_gaussian_file({"path": str(path), "use_cclib": False})["parsed"]
    assert small == large
    assert small["job_type"] == parse_gaussian_text(text)["job_type"] == "frequency"


def test_compact_excerpt_keeps_route_separate_from_output():
    result = parse_gaussian_text(
        "#p HF/STO-3G Freq\n"
        "Charge = 0 Multiplicity = 1\n"
        "Temperature 298.15 Kelvin. Pressure 1.0 Atm.\n"
        "Zero-point correction= 0.012\n"
    )
    assert result["route"] == "#p HF/STO-3G Freq"
    assert result["charge"] == 0 and result["multiplicity"] == 1
    assert result["thermochemistry"]["zero_point_correction_hartree"] == 0.012


def test_stream_retains_failure_links_and_input_context_across_chunks(tmp_path):
    text = (
        "Wanted a floating point number as input.\nFound an integer as input.\n"
        "B 1 2 S 20 -0.100000\n"
        + "padding line\n" * 20
        + "Error termination via Lnk1e in l101.exe\n"
    )
    path = tmp_path / "failure.log"
    path.write_text(text)
    parsed = parse_gaussian_file({"path": str(path), "max_bytes": 128, "use_cclib": False})[
        "parsed"
    ]
    assert parsed["failure_stage"] == "input_parsing"
    assert parsed["failure_link"] == parsed["error_link"] == "l101.exe"
    assert parsed["offending_token"] == "20"
