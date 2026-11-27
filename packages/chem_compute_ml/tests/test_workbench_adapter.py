from __future__ import annotations

import copy

import pytest
from chem_compute_core.project_scientific import ScientificEditError
from chem_compute_ml.workbench_adapter import MlWorkbenchAdapter


def _geometry(dto):
    return {
        key: copy.deepcopy(dto[key]) for key in ("symbols", "positions", "cell", "pbc", "site_ids")
    }


def test_manifest_updates_preserve_unknown_keys_and_do_not_infer_training_support():
    adapter = MlWorkbenchAdapter()
    content = b'{"model":"local", "unknown":{"future":[1,2]}, "batch_size":4}'
    output = adapter.write_parameters("manifest.json", content, {"updates": {"batch_size": 8}})
    dto = adapter.read_parameters("manifest.json", output)
    fields = {field["key"]: field["value"] for field in dto["fields"]}
    assert fields["unknown"] == {"future": [1, 2]} and fields["batch_size"] == 8
    assert dto["metadata"]["training_support_inferred"] is False
    assert adapter.write_parameters("manifest.json", content, {"updates": {}}) == content
    with pytest.raises(ScientificEditError, match="parse_failed"):
        adapter.read_parameters("manifest.json", b'{"model":1,"model":2}')


def test_yaml_preserves_raw_comments_and_requires_raw_for_form_updates():
    adapter = MlWorkbenchAdapter()
    content = b"# trusted source\nmodel: local\nunknown: yes\n"
    assert (
        adapter.write_parameters("settings.yaml", content, {"raw_text": content.decode()})
        == content
    )
    assert all(
        not item["editable"] for item in adapter.read_parameters("settings.yaml", content)["fields"]
    )
    with pytest.raises(ScientificEditError, match="preserve_comments"):
        adapter.write_parameters("settings.yaml", content, {"updates": {"model": "different"}})


def test_extxyz_site_properties_and_cell_are_preserved_after_coordinate_edit():
    adapter = MlWorkbenchAdapter()
    content = b'2\nLattice="3 0 0 0 3 0 0 0 3" Properties=species:S:1:pos:R:3:custom:R:1 pbc="T T T"\nSi 0 0 0 1.25\nO 1 1 1 2.5\n'
    dto = adapter.read_structure("structure.extxyz", content)
    assert dto["metadata"]["site_properties"] == {"custom": [1.25, 2.5]}
    assert adapter.write_structure("structure.extxyz", content, _geometry(dto)) == content
    edited = _geometry(dto)
    edited["positions"][1][0] = 1.25
    output = adapter.write_structure("structure.extxyz", content, edited)
    reread = adapter.read_structure("structure.extxyz", output)
    assert reread["metadata"]["site_properties"] == dto["metadata"]["site_properties"]
    assert reread["cell"] == dto["cell"] and reread["pbc"] == dto["pbc"]


def test_labelled_or_multiframe_structures_cannot_silently_drop_labels_or_frames():
    adapter = MlWorkbenchAdapter()
    labelled = b"1\nProperties=species:S:1:pos:R:3:forces:R:3 energy=-1\nH 0 0 0 0 0 .1\n"
    dto = adapter.read_structure("training.extxyz", labelled)
    assert "labelled_structure" in dto["blockers"][0]
    edited = _geometry(dto)
    edited["positions"][0][0] = 1
    with pytest.raises(ScientificEditError, match="edit_blocked"):
        adapter.write_structure("training.extxyz", labelled, edited)
    multi = b"1\nframe1\nH 0 0 0\n1\nframe2\nH 0 0 1\n"
    assert (
        "multiple_structure_frames"
        in adapter.read_structure("trajectory.xyz", multi)["blockers"][0]
    )


def test_native_extxyz_cartesian_constraint_changes_round_trip_without_rewriting_positions():
    adapter = MlWorkbenchAdapter()
    raw = b'2\nLattice="3 0 0 .5 3 0 0 0 3" Properties=species:S:1:pos:R:3 pbc="T T T"\nSi 0 0 0\nO 1 1 1\n'
    dto = adapter.read_structure("source.extxyz", raw)
    assert dto["capabilities"]["operations"]["constraints"]["supported"]
    edited = _geometry(dto)
    edited["constraints"] = [
        {"site_id": dto["site_ids"][1], "mask": [True, False, True], "basis": "cartesian"}
    ]
    result = adapter.read_structure(
        "source.extxyz", adapter.write_structure("source.extxyz", raw, edited)
    )
    assert result["positions"] == dto["positions"]
    assert result["constraints"] == [
        {"site_id": result["site_ids"][1], "mask": [True, False, True], "basis": "cartesian"}
    ]


def test_source_capabilities_distinguish_plain_xyz_and_labelled_extxyz():
    adapter = MlWorkbenchAdapter()
    xyz = adapter.read_structure("plain.xyz", b"1\nsource\nH 0 0 0\n")
    assert xyz["capabilities"]["operations"]["atom_count"]["supported"]
    assert not xyz["capabilities"]["operations"]["cell"]["supported"]
    assert not xyz["capabilities"]["operations"]["constraints"]["supported"]
    labelled = adapter.read_structure(
        "labelled.extxyz", b"1\nProperties=species:S:1:pos:R:3 energy=-1\nH 0 0 0\n"
    )
    assert not any(item["supported"] for item in labelled["capabilities"]["operations"].values())
    assert all(item["supported"] for item in labelled["capabilities"]["save_formats"])
