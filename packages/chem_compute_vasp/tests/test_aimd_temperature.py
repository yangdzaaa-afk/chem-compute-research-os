import hashlib
import json

from chem_compute_vasp.text_output import (
    AIMD_TEMPERATURE_HISTORY_SCHEMA_VERSION,
    stream_outcar_summary,
)


def test_stream_outcar_summary_extracts_explicit_temperature_observations(tmp_path):
    path = tmp_path / "OUTCAR"
    path.write_text(
        ""
        "  1 T= 300.00 E= -10.0\n"
        " temperature T = 2.50E+02 K\n"
        " kinetic energy = 999.0\n"
        "  2 T= 301.25 E= -9.9\n",
        encoding="utf-8",
    )

    result = stream_outcar_summary(path, buffer_bytes=128)

    assert result["aimd_temperature_history_schema_version"] == (
        AIMD_TEMPERATURE_HISTORY_SCHEMA_VERSION
    )
    assert result["aimd_temperature_history"] == [
        {"observation": 1, "temperature_k": 300.0},
        {"observation": 2, "temperature_k": 250.0},
        {"observation": 3, "temperature_k": 301.25},
    ]
    assert result["source_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    json.dumps(result, allow_nan=False)


def test_stream_outcar_summary_rejects_invalid_or_ambiguous_temperature_values(tmp_path):
    path = tmp_path / "OUTCAR"
    path.write_text(
        "T= -1 K\nT= nan K\nT= inf K\nT= 1e309 K\n"
        "target temperature = 400 K\nthermostat setting: 350 K\n",
        encoding="utf-8",
    )

    result = stream_outcar_summary(path)

    assert result["aimd_temperature_history"] == []


def test_stream_outcar_summary_without_temperature_keeps_empty_history(tmp_path):
    path = tmp_path / "OUTCAR"
    path.write_text("free energy TOTEN = -1.0\n", encoding="utf-8")

    result = stream_outcar_summary(path)

    assert result["aimd_temperature_history"] == []
    assert result["aimd_temperature_history_schema_version"] == (
        AIMD_TEMPERATURE_HISTORY_SCHEMA_VERSION
    )
