"""Synthetic file identities; no VASP execution or scientific qualification."""

import runpy
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import GateStatus
from chem_compute_vasp.parse import VaspRealOutputDirectoryRequest, parse_vasp_real_output_directory

from chem_compute_vasp import modeling

_helpers = runpy.run_path(str(Path(__file__).with_name("test_collected_electrochemical_states.py")))
_request = _helpers["_request"]
_review_changed_source = _helpers["_review_changed_source"]


def _refresh_manifest(request):
    root = Path(request.output_directory)
    for artifact in request.artifact_bundle.artifacts:
        raw = (root / artifact.uri.rsplit("/", 1)[-1]).read_bytes()
        artifact.sha256 = sha256(raw).hexdigest()
        artifact.byte_size = len(raw)
    _review_changed_source(request)


def _parse(request):
    root = Path(request.output_directory)
    return parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id=request.task_id,
            run_label=request.run_id,
            output_directory=str(root),
            expected_poscar_sha256=sha256((root / "POSCAR").read_bytes()).hexdigest(),
            expected_contcar_sha256=sha256((root / "CONTCAR").read_bytes()).hexdigest(),
            expected_atom_count=request.expected_atom_count,
            execution_evidence_ref=request.execution_evidence_ref,
        )
    )


def test_same_atom_count_wrong_alloy_cannot_bind_energy(tmp_path):
    request = _request(tmp_path)
    contcar = Path(request.output_directory) / "CONTCAR"
    contcar.write_text(contcar.read_text().replace("Pt C O\n", "Ni C O\n"))
    # Even fully matching hashes and caller-supplied PASS reviews cannot hide
    # an input/output inconsistency observable in the original source bytes.
    _refresh_manifest(request)
    with pytest.raises(ValueError, match="poscar_contcar_species_mismatch"):
        modeling.bind_vasp_collected_energy_state(request)


@pytest.mark.parametrize("name", ["POSCAR", "CONTCAR"])
@pytest.mark.parametrize(
    "old,new,blocker",
    [
        ("Pt C O\n", "Ni C O\n", "poscar_contcar_species_mismatch"),
        ("Pt C O\n", "O C Pt\n", "poscar_contcar_species_mismatch"),
        ("1 1 1\n", "2 0 1\n", "poscar_contcar_species_counts_mismatch"),
        ("1 1 1\n", "-1 2 2\n", "structure_incomplete"),
        ("1 1 1\n", "0 0 0\n", "structure_incomplete"),
        ("1 1 1\n", "1.0 1 1\n", "structure_incomplete"),
    ],
)
def test_both_structure_files_are_checked_despite_matching_hashes(
    tmp_path, name, old, new, blocker
):
    request = _request(tmp_path)
    path = Path(request.output_directory) / name
    path.write_text(path.read_text().replace(old, new))
    _refresh_manifest(request)
    package = _parse(request)
    assert package.parser_quality_gate.status is GateStatus.BLOCKED
    assert any(blocker in reason for reason in package.parser_quality_gate.blockers)
    with pytest.raises(ValueError, match="collected output parser blocked"):
        modeling.bind_vasp_collected_energy_state(request)


@pytest.mark.parametrize("name", ["POSCAR", "CONTCAR"])
def test_incomplete_input_or_output_coordinates_block_state_binding(tmp_path, name):
    request = _request(tmp_path)
    path = Path(request.output_directory) / name
    path.write_text("\n".join(path.read_text().splitlines()[:-1]) + "\n")
    _refresh_manifest(request)
    assert _parse(request).parser_quality_gate.status is GateStatus.BLOCKED
    with pytest.raises(ValueError, match="structure_incomplete"):
        modeling.bind_vasp_collected_energy_state(request)


def test_equal_names_do_not_erase_potential_group_boundaries(tmp_path):
    request = _request(tmp_path)
    root = Path(request.output_directory)
    for name in ("POSCAR", "CONTCAR"):
        path = root / name
        path.write_text(path.read_text().replace("Pt C O\n", "Pt Pt O\n"))
    contcar = root / "CONTCAR"
    contcar.write_text(contcar.read_text().replace("1 1 1\n", "2 0 1\n"))
    _refresh_manifest(request)
    # Expanded species and total composition match, but POTCAR group mapping
    # would differ. Comparing only a composition dictionary would miss this.
    with pytest.raises(ValueError, match="poscar_contcar_species_counts_mismatch"):
        modeling.bind_vasp_collected_energy_state(request)


def test_matching_invalid_negative_counts_cannot_pass_as_three_atoms(tmp_path):
    request = _request(tmp_path)
    for name in ("POSCAR", "CONTCAR"):
        path = Path(request.output_directory) / name
        path.write_text(path.read_text().replace("1 1 1\n", "-1 2 2\n"))
    _refresh_manifest(request)
    with pytest.raises(ValueError, match="structure_incomplete"):
        modeling.bind_vasp_collected_energy_state(request)


@pytest.mark.parametrize(
    "change",
    ["positions", "cell", "cartesian", "comment", "blank_comment", "long_label", "zero_group"],
)
def test_valid_relaxed_structures_and_declared_label_format_remain_replayable(tmp_path, change):
    request = _request(tmp_path)
    root = Path(request.output_directory)
    if change == "zero_group":
        for name in ("POSCAR", "CONTCAR"):
            path = root / name
            path.write_text(path.read_text().replace("1 1 1\n", "2 0 1\n"))
    else:
        name = "POSCAR" if change in {"blank_comment", "long_label"} else "CONTCAR"
        path = root / name
        text = path.read_text()
        if change == "positions":
            text = text.replace("0.500000 0.500000 0.500000", "0.400000 0.450000 0.600000")
        elif change == "cell":
            text = text.replace("3.000000", "3.200000")
        elif change == "cartesian":
            text = text.replace("\nDirect\n", "\nCartesian\n")
        elif change == "comment":
            text = "different harmless comment\n" + text.split("\n", 1)[1]
        elif change == "blank_comment":
            text = "\n" + text.split("\n", 1)[1]
        else:
            text = text.replace("Pt C O\n", "Pt_long C O\n")
        path.write_text(text)
    _refresh_manifest(request)
    before = {path: path.read_bytes() for path in root.iterdir()}
    assert _parse(request).parser_quality_gate.status is GateStatus.PASS
    receipt = modeling.bind_vasp_collected_energy_state(request)
    saved = modeling.VaspCollectedEnergyReceipt.model_validate_json(receipt.model_dump_json())
    assert modeling.validate_vasp_collected_energy_receipt(saved) == receipt
    assert {path: path.read_bytes() for path in root.iterdir()} == before
