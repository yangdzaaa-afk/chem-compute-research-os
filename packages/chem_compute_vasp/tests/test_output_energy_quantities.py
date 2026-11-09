"""Collected-output energy identity, using only synthetic VASP text and XML."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import GateStatus

from chem_compute_vasp import VaspRealOutputDirectoryRequest, parse_vasp_real_output_directory

FIXTURES = Path(__file__).with_name("fixtures")


def _xml(fr="-20.0", e0="-19.9", without="-19.8", *, extra=""):
    fields = {"e_fr_energy": fr, "e_0_energy": e0, "e_wo_entrp": without}
    return (
        "<calculation><energy>"
        + "".join(
            f'<i name="{key}">{value}</i>' for key, value in fields.items() if value is not None
        )
        + "</energy>"
        + extra
        + '<varray name="forces">'
        + '<v>0.01 -0.02 0.03</v><v>-0.01 0.00 0.02</v><v>0.00 0.01 -0.01</v>'
        + '</varray></calculation>'
    )


def _parse(tmp_path, *, toten="-20.0", xml=None, prefix=""):
    outcar = (FIXTURES / "outcar_minimal_converged.txt").read_text()
    outcar = prefix + outcar.replace("-12.34560000", toten)
    (tmp_path / "OUTCAR").write_text(outcar)
    (tmp_path / "vasprun.xml").write_text(
        "<modeling>" + (_xml() if xml is None else xml) + "</modeling>"
    )
    structure = (FIXTURES / "contcar_minimal_converged.txt").read_bytes()
    for name in ("POSCAR", "CONTCAR"):
        (tmp_path / name).write_bytes(structure)
    return parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id="task.energy.synthetic",
            run_label="run.energy.synthetic",
            output_directory=str(tmp_path),
            expected_poscar_sha256=sha256(structure).hexdigest(),
            expected_contcar_sha256=sha256(structure).hexdigest(),
            expected_atom_count=3,
            execution_evidence_ref="fixture.synthetic.not-real-execution",
        )
    )


def test_different_free_and_sigma0_energy_are_not_a_cross_file_mismatch(tmp_path):
    package = _parse(tmp_path)
    assert package.parser_quality_gate.status is GateStatus.PASS
    energy = package.parsed_result.data["energy_summary"]
    assert energy["outcar_toten_ev"] == -20.0
    assert energy["vasprun_free_energy_ev"] == -20.0
    assert energy["vasprun_e0_energy_ev"] == -19.9
    assert energy["vasprun_energy_without_entropy_ev"] == -19.8
    assert energy["selected_total_energy_ev"] == -20.0
    assert energy["selected_energy_kind"] == "free_energy"
    assert energy["selected_energy_source"] == "OUTCAR.TOTEN"


def test_matching_e0_cannot_hide_different_free_energy(tmp_path):
    package = _parse(tmp_path, xml=_xml(fr="-20.2", e0="-20.0"))
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert "outcar_vasprun_free_energy_mismatch" in package.parser_quality_gate.blockers


def test_energy_payload_and_parser_are_versioned_and_receipt_round_trips(tmp_path):
    package = _parse(tmp_path)
    assert package.parsed_result.parser_id == "vasp.output.real_directory.v2"
    assert package.parsed_result.data["schema_version"] == "vasp.output.real_directory.v2"
    assert package.parsed_result.data["energy_summary"]["schema_version"] == (
        "chem_compute_vasp.energy_summary.v2"
    )
    restored = type(package).model_validate_json(package.model_dump_json())
    assert restored.parser_receipt == package.parser_receipt
    assert restored.parsed_result == package.parsed_result


@pytest.mark.parametrize("missing", ["e0", "without"])
def test_optional_quantity_is_not_filled_from_another_energy(tmp_path, missing):
    package = _parse(
        tmp_path,
        xml=_xml(
            e0=None if missing == "e0" else "-19.9",
            without=None if missing == "without" else "-19.8",
        ),
    )
    assert package.parser_quality_gate.status is GateStatus.PASS
    energy = package.parsed_result.data["energy_summary"]
    assert (
        energy["vasprun_e0_energy_ev" if missing == "e0" else "vasprun_energy_without_entropy_ev"]
        is None
    )


def test_missing_xml_free_energy_is_not_replaced_by_e0(tmp_path):
    package = _parse(tmp_path, xml=_xml(fr=None, e0="-20.0"))
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert "vasprun_free_energy_missing" in package.parser_quality_gate.blockers
    assert package.parsed_result.data["energy_summary"]["vasprun_free_energy_ev"] is None


def test_zero_energy_values_are_preserved(tmp_path):
    package = _parse(tmp_path, toten="0.0", xml=_xml(fr="0.0", e0="0.0", without="0.0"))
    assert package.parser_quality_gate.status is GateStatus.PASS
    energy = package.parsed_result.data["energy_summary"]
    assert energy["selected_total_energy_ev"] == 0.0
    assert energy["vasprun_e0_energy_ev"] == 0.0


def test_final_ionic_energies_ignore_nested_electronic_steps(tmp_path):
    nested = '<scstep><energy><i name="e_fr_energy">-999</i><i name="e_0_energy">-888</i></energy></scstep>'
    package = _parse(tmp_path, xml=_xml(extra=nested))
    assert package.parser_quality_gate.status is GateStatus.PASS
    assert package.parsed_result.data["energy_summary"]["vasprun_e0_energy_ev"] == -19.9


def test_final_ionic_forces_ignore_nested_electronic_steps(tmp_path):
    nested = (
        '<scstep><varray name="forces"><v>99 99 99</v>'
        '<v>99 99 99</v><v>99 99 99</v></varray></scstep>'
    )
    package = _parse(tmp_path, xml=_xml(extra=nested))
    force = package.parsed_result.data["vasprun_summary"]
    assert package.parser_quality_gate.status is GateStatus.PASS
    assert force["force_row_count"] == 3
    assert force["max_force_ev_per_ang"] < 1


@pytest.mark.parametrize("bad_value", ["3NaN", "1e999", "broken"])
def test_invalid_final_ionic_force_row_blocks_instead_of_extracting_numbers(tmp_path, bad_value):
    xml = _xml().replace("<v>0.01 -0.02 0.03</v>", f"<v>0.01 -0.02 {bad_value}</v>")
    package = _parse(tmp_path, xml=xml)
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert "vasprun_force_invalid_row_1" in package.parser_quality_gate.blockers or (
        "vasprun_force_nonfinite_row_1" in package.parser_quality_gate.blockers
    )


def test_final_ionic_force_rows_must_cover_final_structure(tmp_path):
    xml = _xml().replace('<v>-0.01 0.00 0.02</v>', "")
    package = _parse(tmp_path, xml=xml)
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert "vasprun_force_row_count_mismatch" in package.parser_quality_gate.blockers


def test_missing_final_ionic_energy_does_not_reuse_old_or_electronic_values(tmp_path):
    final = (
        '<calculation><scstep><energy><i name="e_fr_energy">-20</i></energy></scstep></calculation>'
    )
    package = _parse(tmp_path, xml=_xml() + final)
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert package.parsed_result.data["energy_summary"]["vasprun_free_energy_ev"] is None


def test_only_last_ionic_step_is_selected(tmp_path):
    package = _parse(tmp_path, xml=_xml(fr="-100") + _xml())
    assert package.parser_quality_gate.status is GateStatus.PASS
    assert package.parsed_result.data["energy_summary"]["vasprun_free_energy_ev"] == -20.0


def test_energy_outside_an_ionic_calculation_is_not_selected(tmp_path):
    package = _parse(tmp_path, xml='<energy><i name="e_fr_energy">-20</i></energy>')
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert package.parsed_result.data["energy_summary"]["vasprun_free_energy_ev"] is None


@pytest.mark.parametrize("free_energy,expected", [("-20.00005", "pass"), ("-20.0002", "blocked")])
def test_existing_absolute_energy_tolerance_applies_to_same_quantity(
    tmp_path, free_energy, expected
):
    package = _parse(tmp_path, xml=_xml(fr=free_energy))
    assert package.parser_quality_gate.status.value == expected


@pytest.mark.parametrize("value", ["NaN", "inf", "-Infinity", "1e999", "*****", "-20junk"])
def test_invalid_final_outcar_energy_never_falls_back_to_earlier_value(tmp_path, value):
    package = _parse(tmp_path, toten=value, prefix="free energy TOTEN = -20.0 eV\n")
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert package.parsed_result.data["energy_summary"]["outcar_toten_ev"] is None


@pytest.mark.parametrize("value", ["NaN", "inf", "1e999", "*****"])
@pytest.mark.parametrize("field", ["fr", "e0", "without"])
def test_invalid_xml_energy_quantities_block_without_cross_quantity_fallback(
    tmp_path, value, field
):
    package = _parse(tmp_path, xml=_xml(**{field: value}))
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    energy = package.parsed_result.data["energy_summary"]
    key = {
        "fr": "vasprun_free_energy_ev",
        "e0": "vasprun_e0_energy_ev",
        "without": "vasprun_energy_without_entropy_ev",
    }[field]
    assert energy[key] is None
    assert package.model_dump_json()  # Invalid floats do not escape in receipts/payloads.


def test_duplicate_final_quantity_blocks_instead_of_last_value_wins(tmp_path):
    xml = _xml().replace("</energy>", '<i name="e_fr_energy">-20.0</i></energy>', 1)
    package = _parse(tmp_path, xml=xml)
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert "vasprun_duplicate_e_fr_energy" in package.parser_quality_gate.blockers


def test_multiple_final_ionic_energy_blocks_are_ambiguous(tmp_path):
    xml = _xml().replace("</energy>", '</energy><energy><i name="e_fr_energy">-20</i></energy>', 1)
    package = _parse(tmp_path, xml=xml)
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert "vasprun_final_energy_ambiguous" in package.parser_quality_gate.blockers
