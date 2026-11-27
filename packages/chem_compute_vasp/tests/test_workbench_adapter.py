from __future__ import annotations

import copy

import numpy as np
import pytest
from chem_compute_core.project_scientific import ScientificEditError
from chem_compute_vasp.workbench_adapter import VaspWorkbenchAdapter


def _geometry(dto):
    return {
        key: copy.deepcopy(dto[key]) for key in ("symbols", "positions", "cell", "pbc", "site_ids")
    }


@pytest.mark.parametrize(
    "scale,mode,coordinate,cell,position",
    [
        ("-8", "Direct", ".25 .5 .75", [[2, 0, 0], [1, 2, 0], [0.5, 0.6, 2]], [1.375, 1.45, 1.5]),
        ("2 3 4", "Cartesian", ".2 .3 .4", [[2, 0, 0], [1, 3, 0], [0.5, 0.9, 4]], [0.4, 0.9, 1.6]),
    ],
)
def test_nonorthogonal_scale_golden_and_selective_extra_blocks_are_preserved(
    scale, mode, coordinate, cell, position
):
    adapter = VaspWorkbenchAdapter()
    tail = "\n .01 .02 .03\n .04 .05 .06\n"
    content = (
        f"golden source\n{scale}\n1 0 0\n.5 1 0\n.25 .3 1\nSi O\n1 1\nSelective dynamics\n{mode}\n{coordinate} T F T Si_label\n0.5 0.25 0.1 F F F O_label\n"
        + tail
    ).encode()
    dto = adapter.read_structure("POSCAR", content)
    np.testing.assert_allclose(dto["cell"], cell, atol=1e-12)
    np.testing.assert_allclose(dto["positions"][0], position, atol=1e-12)
    np.testing.assert_allclose(
        dto["metadata"]["velocities_angstrom_per_fs"],
        [[0.01, 0.02, 0.03], [0.04, 0.05, 0.06]],
        atol=1e-12,
    )
    assert adapter.write_structure("POSCAR", content, _geometry(dto)) == content
    edited = _geometry(dto)
    edited["positions"][0][0] += 0.2
    output = adapter.write_structure("POSCAR", content, edited)
    reread = adapter.read_structure("POSCAR", output)
    np.testing.assert_allclose(reread["positions"], edited["positions"], atol=1e-10)
    assert output.endswith(tail.encode())
    assert output.splitlines()[1] == scale.encode()
    assert "T F T Si_label" in output.decode() and "F F F O_label" in output.decode()
    assert reread["metadata"]["constraints"] == dto["metadata"]["constraints"]
    assert dto["site_ids"] != reread["site_ids"]
    edited["cell"][0][0] += 1
    with pytest.raises(ScientificEditError, match="extra_blocks"):
        adapter.write_structure("POSCAR", content, edited)


def test_cell_edit_uses_valid_scale_and_preserves_atom_order_and_unknown_annotations():
    adapter = VaspWorkbenchAdapter()
    content = b"source\n-8\n1 0 0\n0 1 0\n0 0 1\nSi O\n1 1\nDirect\n0 0 0 first\n.5 .5 .5 second\n"
    dto = adapter.read_structure("POSCAR", content)
    edited = _geometry(dto)
    edited["cell"][1][0] = 0.7
    output = adapter.write_structure("POSCAR", content, edited)
    np.testing.assert_allclose(
        adapter.read_structure("POSCAR", output)["cell"], edited["cell"], atol=1e-10
    )
    assert output.splitlines()[1] == b"1.0"
    edited["site_ids"].reverse()
    with pytest.raises(ScientificEditError, match="site_mapping"):
        adapter.write_structure("POSCAR", content, edited)


def test_incar_updates_keep_unknown_tags_comments_and_no_defaults():
    adapter = VaspWorkbenchAdapter()
    content = b"# original comment\r\nENCUT = 400 ; SIGMA = 0.05 ! retain comment\r\nFOO_CUSTOM = alpha beta\r\nMAGMOM = 2*1.5\r\n"
    dto = adapter.read_parameters("INCAR", content)
    assert dto["metadata"]["defaults_applied"] is False
    assert {field["key"] for field in dto["fields"]} == {"ENCUT", "SIGMA", "FOO_CUSTOM", "MAGMOM"}
    output = adapter.write_parameters("INCAR", content, {"updates": {"ENCUT": 520}})
    assert b"FOO_CUSTOM = alpha beta\r\nMAGMOM = 2*1.5\r\n" in output
    assert b"; SIGMA = 0.05 ! retain comment\r\n" in output
    fields = {
        field["key"]: field["value"] for field in adapter.read_parameters("INCAR", output)["fields"]
    }
    assert fields["ENCUT"] == 520
    assert fields["MAGMOM"] == [1.5, 1.5]
    assert adapter.write_parameters("INCAR", content, {"updates": {}}) == content
    with pytest.raises(ScientificEditError, match="duplicate"):
        adapter.write_parameters("INCAR", b"ENCUT=400\nENCUT=500\n", {"updates": {"ENCUT": 600}})


def test_incar_units_follow_explicit_physical_context_without_guessing_ibrion():
    adapter = VaspWorkbenchAdapter()
    for settings, unit in (
        (b"POTIM=.5\n", None),
        (b"IBRION=0\nPOTIM=.5\n", "fs"),
        (b"IBRION=5\nPOTIM=.01\n", "angstrom"),
    ):
        fields = {
            field["key"]: field for field in adapter.read_parameters("INCAR", settings)["fields"]
        }
        assert fields["POTIM"].get("unit") == unit
    fields = adapter.read_parameters("INCAR", b"EDIFFG=-.02\n")["fields"]
    assert fields[0]["unit"] == "eV/angstrom"


def test_unknown_or_state_dependent_poscar_extra_blocks_remain_raw_and_block_geometry_edits():
    adapter = VaspWorkbenchAdapter()
    content = b"source\n1\n3 0 0\n0 3 0\n0 0 3\nSi\n1\nDirect\n0 0 0\n\nUNKNOWN EXTRA STATE\n"
    dto = adapter.read_structure("POSCAR", content)
    assert not dto["editable"] and "extra_block_semantics" in dto["blockers"][0]
    assert adapter.write_structure("POSCAR", content, _geometry(dto)) == content
    edited = _geometry(dto)
    edited["positions"][0][0] = 0.1
    with pytest.raises(ScientificEditError, match="edit_blocked"):
        adapter.write_structure("POSCAR", content, edited)


@pytest.mark.parametrize("existing_selective", [True, False])
def test_native_fractional_constraints_edit_preserves_labels_and_nonorthogonal_geometry(
    existing_selective,
):
    adapter = VaspWorkbenchAdapter()
    rows = (
        "0 0 0 T T T first\n.5 .5 .5 F F F second\n"
        if existing_selective
        else "0 0 0 first\n.5 .5 .5 second\n"
    )
    content = (
        "source\n1\n3 0 0\n.5 3 0\n0 .25 3\nSi O\n1 1\n"
        + ("Selective dynamics\n" if existing_selective else "")
        + "Direct\n"
        + rows
    ).encode()
    dto = adapter.read_structure("POSCAR", content)
    assert dto["capabilities"]["operations"]["constraints"]["supported"]
    geometry = _geometry(dto)
    geometry["constraints"] = [
        {"site_id": dto["site_ids"][0], "mask": [True, False, True], "basis": "fractional"}
    ]
    output = adapter.write_structure("POSCAR", content, geometry)
    result = adapter.read_structure("POSCAR", output)
    np.testing.assert_allclose(result["positions"], dto["positions"], atol=1e-12)
    assert b"F T F first" in output and b"T T T second" in output
    assert result["constraints"] == [
        {"site_id": result["site_ids"][0], "mask": [True, False, True], "basis": "fractional"}
    ]
    next_geometry = _geometry(result)
    next_geometry["constraints"] = []
    released = adapter.write_structure("POSCAR", output, next_geometry)
    assert adapter.read_structure("POSCAR", released)["constraints"] == []
    assert b"T T T first" in released and b"T T T second" in released
