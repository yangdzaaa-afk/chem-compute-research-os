"""Monitoring and EOS retain only complete finite values from the last record."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "mcp"))
from servers import vasp

INVALID = ["NaN", "Infinity", "*****", "", "-2.5junk", "1E+", "1e999"]
VALID = [("0", 0.0), ("-2.5", -2.5), (".5", 0.5), ("1.E-2", 0.01)]
METRICS = {"toten": "energy_toten_ev", "free": "oszicar_last_free_energy_ev"}


def _task_dir(tmp_path, *, toten="-2.5", free="-2.5"):
    workdir = tmp_path / "relax"
    workdir.mkdir()
    (workdir / "INCAR").write_text("NSW=40\n")
    (workdir / "OUTCAR").write_text(
        "free  energy   TOTEN  = -7 eV\n" + f"free  energy   TOTEN  = {toten} eV\n"
    )
    (workdir / "OSZICAR").write_text(
        " 1 F= -7 E0= -7 d E =-.1\n" + f" 2 F= {free} E0= -2.5 d E =-.1\n"
    )
    return workdir


@pytest.fixture(params=["local", "remote-script"])
def campaign(request, tmp_path):
    def classify(**values):
        workdir = _task_dir(tmp_path, **values)
        if request.param == "local":
            return vasp.classify_vasp_task_dir(workdir, {})
        script = vasp.build_remote_campaign_summary_script([str(workdir)])
        result = subprocess.run(
            ["bash", "-c", script], check=True, capture_output=True, text=True, timeout=30
        )
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        assert len(rows) == 1
        return vasp.classify_remote_campaign_summary(rows[0], {})

    return classify


@pytest.mark.parametrize("field", ["toten", "free"])
@pytest.mark.parametrize("token", INVALID)
def test_invalid_last_campaign_energy_cannot_borrow_old_value(campaign, field, token):
    task = campaign(**{field: token})

    assert task["metrics"][METRICS[field]] is None


@pytest.mark.parametrize(("token", "expected"), VALID)
def test_complete_finite_campaign_energy_preserves_zero_and_numeric_forms(
    campaign, token, expected
):
    task = campaign(toten=token, free=token)

    assert task["metrics"][METRICS["toten"]] == pytest.approx(expected)
    assert task["metrics"][METRICS["free"]] == pytest.approx(expected)


@pytest.mark.parametrize("field", ["toten", "free"])
def test_empty_campaign_record_does_not_consume_a_number_on_the_next_line(campaign, field):
    task = campaign(**{field: "\n -2.5"})

    assert task["metrics"][METRICS[field]] is None


def test_large_campaign_tail_cannot_borrow_head_toten(campaign):
    padding = " diagnostic output without energy records\n" * 8_000
    assert len(padding.encode()) > 262_144

    task = campaign(toten="-2.5 eV\n" + padding)

    assert task["metrics"][METRICS["toten"]] is None


@pytest.mark.parametrize("field", ["free_energy", "e0", "delta_e"])
@pytest.mark.parametrize("token", INVALID)
def test_oszicar_retains_invalid_last_step_with_unknown_numeric_field(tmp_path, field, token):
    values = {"free_energy": "-2.5", "e0": "-2.5", "delta_e": "-.1"}
    values[field] = token
    path = tmp_path / "OSZICAR"
    path.write_text(
        " 1 F= -7 E0= -7 d E =-.7\n"
        + f" 2 F= {values['free_energy']} E0= {values['e0']} d E ={values['delta_e']}\n"
    )

    result = vasp.vasp_parse_oszicar({"path": str(path)})

    assert result["ionic_step_count"] == 2
    assert [step["step"] for step in result["ionic_steps"]] == [1, 2]
    assert result["ionic_steps"][-1][field] is None
    if field == "free_energy":
        assert result["last_free_energy"] is None


@pytest.mark.parametrize(("token", "expected"), VALID)
def test_oszicar_accepts_complete_finite_numeric_forms(tmp_path, token, expected):
    path = tmp_path / "OSZICAR"
    path.write_text(f" 1 F= {token} E0= {token} d E ={token}\n")

    result = vasp.vasp_parse_oszicar({"path": str(path)})

    assert result["ionic_step_count"] == 1
    for field in ("free_energy", "e0", "delta_e"):
        assert result["ionic_steps"][0][field] == pytest.approx(expected)
    assert result["last_free_energy"] == pytest.approx(expected)


def test_oszicar_empty_fields_do_not_consume_numbers_on_later_lines(tmp_path):
    path = tmp_path / "OSZICAR"
    path.write_text(" 1 F=\n -2.5\n E0=\n -2.5\n d E =\n -.1\n")

    result = vasp.vasp_parse_oszicar({"path": str(path)})

    assert result["ionic_step_count"] == 1
    assert all(
        result["ionic_steps"][0][field] is None for field in ("free_energy", "e0", "delta_e")
    )


def _eos_result(tmp_path, *, energy="-2.5", volume="10"):
    (tmp_path / "OUTCAR").write_text(
        "volume of cell : 20\nfree  energy   TOTEN  = -7 eV\n"
        + f"volume of cell : {volume}\nfree  energy   TOTEN  = {energy} eV\n"
    )
    return vasp.parse_elastic_eos_result(tmp_path)


@pytest.mark.parametrize("field", ["energy", "volume"])
@pytest.mark.parametrize("token", INVALID)
def test_eos_invalid_final_value_is_not_admitted_to_fit_input(tmp_path, field, token):
    result = _eos_result(tmp_path, **{field: token})

    assert result["row_count"] == 1
    assert result["rows"][0][field] is None
    assert result["fit_input"] == []


@pytest.mark.parametrize(
    ("volume", "energy", "expected_volume", "expected_energy"),
    [("10", "0", 10.0, 0.0), ("1.E2", "-2.5", 100.0, -2.5), (".5", "1.E-2", 0.5, 0.01)],
)
def test_eos_complete_finite_rows_remain_available_for_fitting(
    tmp_path, volume, energy, expected_volume, expected_energy
):
    result = _eos_result(tmp_path, volume=volume, energy=energy)

    assert len(result["fit_input"]) == 1
    assert result["fit_input"][0]["volume"] == pytest.approx(expected_volume)
    assert result["fit_input"][0]["energy"] == pytest.approx(expected_energy)


@pytest.mark.parametrize("field", ["energy", "volume"])
def test_eos_empty_record_does_not_consume_a_number_on_the_next_line(tmp_path, field):
    result = _eos_result(tmp_path, **{field: "\n 12.5"})

    assert result["rows"][0][field] is None
    assert result["fit_input"] == []


def test_large_eos_tail_cannot_borrow_head_energy_for_current_volume(tmp_path):
    padding = " diagnostic output without energy records\n" * 55_000
    assert len(padding.encode()) > 2_000_000
    (tmp_path / "OUTCAR").write_text(
        "volume of cell : 10\nfree  energy   TOTEN  = -7 eV\n" + padding + "volume of cell : 11\n"
    )

    result = vasp.parse_elastic_eos_result(tmp_path)

    assert result["row_count"] == 1
    assert result["rows"][0]["volume"] == 11.0
    assert result["rows"][0]["energy"] is None
    assert result["fit_input"] == []
