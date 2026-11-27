from __future__ import annotations

import copy

import numpy as np
import pytest
from chem_compute_core.project_cif_io import read_cif_structure
from chem_compute_core.project_scientific import ScientificEditError, structure_dto
from chem_compute_core.project_structure_candidates import (
    geometry_from_source,
    preview_structure_candidate,
    serialize_structure_candidate,
)
from chem_compute_core.project_structure_io import read_xyz_structure


def source(*, periodic=True, properties=None):
    return structure_dto(
        engine="structure",
        path="source.extxyz",
        content=b"golden-parent",
        format="extxyz",
        symbols=["Si", "O"],
        positions=[[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]],
        cell=[[3.0, 0.0, 0.0], [0.5, 3.0, 0.0], [0.0, 0.25, 3.0]]
        if periodic
        else [[0.0] * 3 for _ in range(3)],
        pbc=[periodic] * 3,
        metadata={"site_properties": properties or {}},
    )


def test_supercell_has_known_nonorthogonal_cell_positions_and_deterministic_site_mapping():
    dto = source(properties={"custom": [1.0, 2.0]})
    original = copy.deepcopy(dto)
    first = dto["site_ids"][0]
    dto["constraints"] = [{"site_id": first, "mask": [True] * 3, "basis": "fractional"}]
    arguments = (dto, None, "supercell", {"repeat": [2, 1, 1]})
    result = preview_structure_candidate(*arguments)
    assert result == preview_structure_candidate(*arguments)
    geometry = result["geometry"]
    np.testing.assert_allclose(geometry["cell"], [[6, 0, 0], [0.5, 3, 0], [0, 0.25, 3]], atol=1e-12)
    np.testing.assert_allclose(
        geometry["positions"], [[0, 0, 0], [1, 1, 1], [3, 0, 0], [4, 1, 1]], atol=1e-12
    )
    assert geometry["site_properties"]["custom"] == [1.0, 2.0, 1.0, 2.0]
    assert len(set(geometry["site_ids"])) == 4
    mapping = result["lineage"]["site_mapping"]
    assert mapping[0]["target_site_ids"] == [first, geometry["site_ids"][2]]
    assert [item["site_id"] for item in geometry["constraints"]] == mapping[0]["target_site_ids"]
    assert "kpoints" in result["requires_regeneration"]
    assert {key: value for key, value in dto.items() if key != "constraints"} == {
        key: value for key, value in original.items() if key != "constraints"
    }


def test_center_surface_and_adsorbate_golden_geometries_are_candidates_only():
    dto = structure_dto(
        engine="vasp",
        path="POSCAR",
        content=b"cubic",
        format="vasp",
        symbols=["Cu"],
        positions=[[0.0, 0.0, 0.0]],
        cell=[[2.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 2.0]],
        pbc=[True] * 3,
    )
    centered = preview_structure_candidate(dto, None, "center", {"vacuum": 5.0, "axis": [2]})
    np.testing.assert_allclose(centered["geometry"]["positions"], [[0, 0, 5]], atol=1e-12)
    assert centered["geometry"]["cell"][2][2] == pytest.approx(10.0)
    parameters = {
        "miller": [0, 0, 1],
        "layers": 3,
        "vacuum": 5.0,
        "termination": 0,
        "conventional_cell": True,
    }
    slab = preview_structure_candidate(dto, None, "surface", parameters)
    np.testing.assert_allclose(
        slab["geometry"]["positions"], [[0, 0, 5], [0, 0, 7], [0, 0, 9]], atol=1e-12
    )
    assert slab["geometry"]["cell"][2][2] == pytest.approx(14.0)
    adsorbate = {
        "symbols": ["H", "H"],
        "positions": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.74]],
        "cell": [[0.0] * 3 for _ in range(3)],
        "pbc": [False] * 3,
        "site_ids": ["molecule:H0", "molecule:H1"],
    }
    result = preview_structure_candidate(
        dto,
        slab["geometry"],
        "adsorbate",
        {
            "adsorbate_geometry": adsorbate,
            "molecule_index": 0,
            "height": 2.0,
            "position_xy": [1.0, 1.0],
        },
    )
    np.testing.assert_allclose(
        result["geometry"]["positions"][-2:], [[1, 1, 11], [1, 1, 11.74]], atol=1e-12
    )
    assert (
        result["candidate_only"] and "stoichiometry_charge_spin" in result["requires_regeneration"]
    )
    assert len(dto["symbols"]) == 1
    for bad in ({**parameters, "termination": 1}, {**parameters, "conventional_cell": False}):
        with pytest.raises(ScientificEditError):
            preview_structure_candidate(dto, None, "surface", bad)


def test_vacancy_substitute_selected_group_rotate_translate_and_constraints():
    dto = source(periodic=False)
    identifiers = dto["site_ids"]
    translated = preview_structure_candidate(
        dto, None, "translate", {"site_ids": [identifiers[1]], "vector": [1.0, 0.0, 0.0]}
    )
    assert translated["geometry"]["positions"][0] == [0, 0, 0]
    np.testing.assert_allclose(translated["geometry"]["positions"][1], [2, 1, 1], atol=1e-12)
    rotated = preview_structure_candidate(
        dto,
        None,
        "rotate",
        {
            "site_ids": [identifiers[1]],
            "axis": [0.0, 0.0, 1.0],
            "angle_degrees": 90.0,
            "center": [0.0, 0.0, 0.0],
        },
    )
    np.testing.assert_allclose(rotated["geometry"]["positions"][1], [-1, 1, 1], atol=1e-12)
    doped = preview_structure_candidate(
        dto, None, "substitute", {"site_ids": [identifiers[0]], "symbol": "Ge"}
    )
    assert doped["geometry"]["symbols"] == ["Ge", "O"]
    vacancy = preview_structure_candidate(dto, None, "vacancy", {"site_ids": [identifiers[1]]})
    assert (
        vacancy["geometry"]["symbols"] == ["Si"]
        and vacancy["lineage"]["site_mapping"][1]["target_site_ids"] == []
    )
    frozen = preview_structure_candidate(
        dto,
        None,
        "constraints",
        {"site_ids": [identifiers[1]], "mask": [True, False, True], "basis": "cartesian"},
    )
    assert frozen["geometry"]["constraints"] == [
        {"site_id": identifiers[1], "mask": [True, False, True], "basis": "cartesian"}
    ]
    unfrozen = preview_structure_candidate(
        dto, frozen["geometry"], "constraints", {"site_ids": [identifiers[1]], "mode": "remove"}
    )
    assert unfrozen["geometry"]["constraints"] == []


def test_explicit_extxyz_conversion_preserves_properties_and_cartesian_constraints():
    dto = source(properties={"custom": [1.25, 2.5]})
    geometry = geometry_from_source(dto)
    geometry["constraints"] = [
        {"site_id": dto["site_ids"][0], "mask": [True, False, True], "basis": "cartesian"}
    ]
    result = serialize_structure_candidate(dto, geometry, "extxyz")
    reread = result["structure"]
    np.testing.assert_allclose(reread["positions"], geometry["positions"], atol=1e-8)
    assert reread["metadata"]["site_properties"] == {"custom": [1.25, 2.5]}
    assert reread["constraints"][0]["mask"] == [True, False, True]
    assert result["conversion_losses"] == []


def test_conversion_losses_must_be_acknowledged_and_never_keep_stale_ml_labels():
    raw = b"1\nProperties=species:S:1:pos:R:3:forces:R:3 energy=-1\nH 0 0 0 0 0 .1\n"
    dto = read_xyz_structure("ml", "labelled.extxyz", raw)
    candidate = preview_structure_candidate(
        dto, None, "translate", {"site_ids": dto["site_ids"], "vector": [1.0, 0.0, 0.0]}
    )
    assert "reference_calculation_labels" in candidate["requires_regeneration"]
    preview = serialize_structure_candidate(dto, candidate["geometry"], "extxyz", require_ack=False)
    assert "source_calculation_labels_removed" in preview["conversion_losses"]
    assert b"forces" not in preview["content"] and b"energy" not in preview["content"]
    with pytest.raises(ScientificEditError, match="loss_acknowledgement_required"):
        serialize_structure_candidate(dto, candidate["geometry"], "extxyz")
    saved = serialize_structure_candidate(
        dto, candidate["geometry"], "extxyz", acknowledged_losses=preview["conversion_losses"]
    )
    assert (
        saved["losses_acknowledged"]
        and not saved["structure"]["metadata"]["has_calculation_labels"]
    )


def test_xyz_and_constraint_basis_losses_are_explicit_before_saving():
    dto = source()
    geometry = geometry_from_source(dto)
    geometry["constraints"] = [
        {"site_id": dto["site_ids"][0], "mask": [True, False, False], "basis": "fractional"}
    ]
    preview = serialize_structure_candidate(dto, geometry, "xyz", require_ack=False)
    assert set(preview["conversion_losses"]) == {
        "cell_and_periodic_boundary_metadata_removed",
        "constraints_not_representable_in_target",
    }
    assert preview["structure"]["pbc"] == [False] * 3
    ext = serialize_structure_candidate(dto, geometry, "extxyz", require_ack=False)
    assert "constraint_basis_not_representable_in_target" in ext["conversion_losses"]
    assert ext["structure"]["constraints"] == []


ORDERED_CIF = b"""data_simple
_cell_length_a 2
_cell_length_b 2
_cell_length_c 2
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_space_group_name_H-M 'P -1'
loop_
_symmetry_equiv_pos_as_xyz
'x,y,z'
'-x,-y,-z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Si1 Si .1 .2 .3 1
"""


def test_cif_symmetry_expansion_retains_container_evidence_and_explicit_p1_conversion():
    import json

    dto = read_cif_structure("vasp", "source.cif", ORDERED_CIF)
    assert json.loads(json.dumps(dto, allow_nan=False))["metadata"]["structure_model"]
    assert dto["metadata"]["is_ordered"] and len(dto["symbols"]) == 2
    np.testing.assert_allclose(dto["positions"], [[0.2, 0.4, 0.6], [1.8, 1.6, 1.4]], atol=1e-10)
    assert dto["metadata"]["species_occupancies"] == [{"Si": 1.0}, {"Si": 1.0}]
    assert "_symmetry_equiv_pos_as_xyz" in dto["metadata"]["cif_blocks"]["simple"]
    assert not dto["capabilities"]["operations"]["coordinates"]["supported"]
    assert all(item["supported"] for item in dto["capabilities"]["save_formats"])
    assert any(item["supported"] for item in dto["candidate_operations"])
    preview = serialize_structure_candidate(
        dto, geometry_from_source(dto), "cif", require_ack=False
    )
    assert (
        "cif_source_symmetry_refinement_container_replaced_by_expanded_p1"
        in preview["conversion_losses"]
    )
    assert b"P 1" in preview["content"]
    assert len(preview["structure"]["symbols"]) == 2


@pytest.mark.parametrize(
    "rows", [b"Si1 Si .1 .2 .3 .5\nGe1 Ge .1 .2 .3 .5\n", b"Si1 Si .1 .2 .3 .5\n"]
)
def test_disordered_and_partial_occupancy_cif_is_never_cast_to_ordered_atoms(rows):
    raw = ORDERED_CIF.replace(b"Si1 Si .1 .2 .3 1\n", rows)
    dto = read_cif_structure("vasp", "disordered.cif", raw)
    assert not dto["metadata"]["is_ordered"] and not dto["editable"]
    assert dto["symbols"] == ["X", "X"]
    assert all(not item["supported"] for item in dto["candidate_operations"])
    assert all(not item["supported"] for item in dto["capabilities"]["save_formats"])
    with pytest.raises(ScientificEditError, match="ordered_full_occupancy"):
        serialize_structure_candidate(dto, geometry_from_source(dto), "vasp", require_ack=False)


def test_cif_candidate_keeps_mixed_element_atom_order_after_independent_readback():
    dto = structure_dto(
        engine="vasp",
        path="source.extxyz",
        content=b"mixed-nonorthogonal",
        format="extxyz",
        symbols=["O", "Si", "O"],
        positions=[[1.0, 1.0, 1.0], [0.0, 0.0, 0.0], [2.0, 2.0, 2.0]],
        cell=[[3.0, 0.2, 0.1], [0.5, 4.0, 0.3], [0.2, 0.25, 5.0]],
        pbc=[True] * 3,
    )
    converted = serialize_structure_candidate(
        dto, geometry_from_source(dto), "cif", require_ack=False
    )
    fresh = read_cif_structure("vasp", "fresh.cif", converted["content"])
    assert fresh["symbols"] == converted["structure"]["symbols"] == dto["symbols"]
    assert fresh["site_ids"] == converted["structure"]["site_ids"]
    assert fresh["metadata"]["expanded_site_labels"] == ["ccsite0", "ccsite1", "ccsite2"]
    assert (
        "cif_cartesian_frame_reexpressed_with_same_lattice_metric" in converted["conversion_losses"]
    )
    before_metric = np.asarray(dto["cell"]) @ np.asarray(dto["cell"]).T
    after_metric = np.asarray(fresh["cell"]) @ np.asarray(fresh["cell"]).T
    np.testing.assert_allclose(before_metric, after_metric, atol=1e-8)


def test_vasp_candidate_preserves_fractional_constraint_direction_on_nonorthogonal_cell():
    dto = source()
    geometry = geometry_from_source(dto)
    geometry["constraints"] = [
        {"site_id": dto["site_ids"][1], "mask": [False, True, False], "basis": "fractional"}
    ]
    converted = serialize_structure_candidate(dto, geometry, "vasp")
    assert converted["conversion_losses"] == []
    constraint = converted["structure"]["constraints"][0]
    assert constraint["mask"] == [False, True, False] and constraint["basis"] == "fractional"
    assert b"T   F   T" in converted["content"]
    sheared = {"matrix": [[1, 1, 0], [0, 1, 0], [0, 0, 1]]}
    with pytest.raises(ScientificEditError, match="partial_fractional_constraints"):
        preview_structure_candidate(dto, geometry, "supercell", sheared)


def test_invalid_or_unimplemented_candidate_geometry_operations_have_explicit_blockers():
    dto = source(periodic=False)
    with pytest.raises(ScientificEditError, match="three_periodic"):
        preview_structure_candidate(dto, None, "supercell", {"repeat": [2, 1, 1]})
    with pytest.raises(ScientificEditError, match="selected_site_ids"):
        preview_structure_candidate(dto, None, "vacancy", {"site_ids": ["other-source:1"]})
    with pytest.raises(ScientificEditError, match="cannot_remove_all_atoms"):
        preview_structure_candidate(dto, None, "vacancy", {"site_ids": dto["site_ids"]})
    with pytest.raises(ScientificEditError, match="operation_not_supported"):
        preview_structure_candidate(dto, None, "unimplemented", {})
    with pytest.raises(ScientificEditError, match="fractional_constraints_require_full_rank_cell"):
        preview_structure_candidate(
            dto,
            None,
            "constraints",
            {"site_ids": [dto["site_ids"][0]], "mask": [True, False, False], "basis": "fractional"},
        )
    with pytest.raises(ScientificEditError, match="full_rank_cell"):
        serialize_structure_candidate(dto, geometry_from_source(dto), "vasp", require_ack=False)


def test_sheared_supercell_mapping_is_consistent_with_original_lattice_images():
    dto = source()
    result = preview_structure_candidate(
        dto, None, "supercell", {"matrix": [[1, 1, 0], [-1, 1, 0], [0, 0, 1]]}
    )
    np.testing.assert_allclose(
        result["geometry"]["cell"], [[3.5, 3, 0], [-2.5, 3, 0], [0, 0.25, 3]], atol=1e-12
    )
    assert len(result["geometry"]["symbols"]) == 4
    for index, mapping in enumerate(result["lineage"]["site_mapping"]):
        assert len(mapping["target_site_ids"]) == 2
        for identifier in mapping["target_site_ids"]:
            target = result["geometry"]["site_ids"].index(identifier)
            displacement = (
                np.asarray(result["geometry"]["positions"][target]) - dto["positions"][index]
            )
            fractional_image = displacement @ np.linalg.inv(dto["cell"])
            np.testing.assert_allclose(fractional_image, np.round(fractional_image), atol=1e-12)


def test_111_surface_golden_interlayer_spacing_and_plane_metric():
    dto = structure_dto(
        engine="vasp",
        path="POSCAR",
        content=b"cubic-111",
        format="vasp",
        symbols=["Cu"],
        positions=[[0.0, 0.0, 0.0]],
        cell=[[2.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 2.0]],
        pbc=[True] * 3,
    )
    result = preview_structure_candidate(
        dto,
        None,
        "surface",
        {
            "miller": [1, 1, 1],
            "layers": 3,
            "vacuum": 5.0,
            "termination": 0,
            "conventional_cell": True,
        },
    )
    positions = np.asarray(result["geometry"]["positions"])
    np.testing.assert_allclose(np.diff(np.sort(positions[:, 2])), [2 / np.sqrt(3)] * 2, atol=1e-12)
    a, b = np.asarray(result["geometry"]["cell"])[:2]
    assert np.linalg.norm(a) == pytest.approx(2 * np.sqrt(2), abs=1e-12)
    assert np.linalg.norm(b) == pytest.approx(2 * np.sqrt(2), abs=1e-12)
    assert np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)) == pytest.approx(0.5, abs=1e-12)


def adsorption_source(positions=None):
    positions = positions or [[0.0, 0.0, 0.0]]
    return structure_dto(
        engine="vasp",
        path="POSCAR",
        content=b"adsorption-golden",
        format="vasp",
        symbols=["Cu"] * len(positions),
        positions=positions,
        cell=[[4.0, 0.0, 0.0], [0.0, 4.0, 0.0], [0.0, 0.0, 4.0]],
        pbc=[True] * 3,
    )


def adsorption_parameters(**updates):
    return {
        "adsorbate_geometry": {
            "symbols": ["H", "H"],
            "positions": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.74]],
            "cell": [[0.0] * 3 for _ in range(3)],
            "pbc": [False] * 3,
            "site_ids": ["molecule:H0", "molecule:H1"],
        },
        "molecule_index": 0,
        "height": 2.0,
        "position_xy": [1.0, 1.0],
        **updates,
    }


def test_adsorbate_orientation_rotates_around_anchor_and_preserve_is_explicit_default():
    dto = adsorption_source()
    original = copy.deepcopy(dto)
    parameters = adsorption_parameters(molecule_axis=[0.0, 0.0, 1.0], direction=[1.0, 0.0, 0.0])
    rotated = preview_structure_candidate(dto, None, "adsorbate", parameters)
    np.testing.assert_allclose(
        rotated["geometry"]["positions"][-2:], [[1, 1, 2], [1.74, 1, 2]], atol=1e-12
    )
    assert rotated == preview_structure_candidate(dto, None, "adsorbate", parameters)
    orientation = rotated["lineage"]["parameters"]["orientation"]
    assert (
        orientation["mode"] == "align_molecule_axis_to_direction"
        and orientation["center"] == "binding_atom"
    )
    preserved = preview_structure_candidate(dto, None, "adsorbate", adsorption_parameters())
    np.testing.assert_allclose(
        preserved["geometry"]["positions"][-2:], [[1, 1, 2], [1, 1, 2.74]], atol=1e-12
    )
    assert preserved["lineage"]["parameters"]["orientation"]["mode"] == "preserve_supplied_geometry"
    assert dto == original
    for invalid in (
        adsorption_parameters(molecule_axis=[0.0, 0.0, 1.0]),
        adsorption_parameters(molecule_axis=[0.0, 0.0, 0.0], direction=[1.0, 0.0, 0.0]),
    ):
        with pytest.raises(ScientificEditError, match="orientation"):
            preview_structure_candidate(dto, None, "adsorbate", invalid)


def test_adsorbate_neighbor_screen_reports_measured_periodic_contact_and_threshold_provenance():
    dto = adsorption_source()
    result = preview_structure_candidate(
        dto, None, "adsorbate", adsorption_parameters(height=0.1, position_xy=[3.9, 0.0])
    )
    report = result["contact_report"]
    assert report["protocol_version"] == "chem_compute.structure.adsorbate_contacts.v1"
    assert report["minimum_distance"] == 0.5 and report["threshold_source"] == "default_v1"
    assert report["minimum_observed_distance"] == pytest.approx(np.sqrt(0.1**2 + 0.1**2), abs=1e-12)
    assert report["nearest_pair"]["source_site_id"] == dto["site_ids"][0]
    assert report["nearest_pair"]["adsorbate_site_id"] == result["geometry"]["site_ids"][1]
    assert report["nearest_pair"]["periodic_shift"] == [-1, 0, 0]
    assert report["too_close_count"] == report["reported_too_close_count"] == 1
    assert not report["scientific_qualification_passed"]
    assert "adsorbate_substrate_contacts_below_display_screening_threshold" in result["warnings"]
    explicit = preview_structure_candidate(
        dto,
        None,
        "adsorbate",
        adsorption_parameters(height=0.1, position_xy=[3.9, 0.0], minimum_distance=0.1),
    )
    assert explicit["contact_report"]["threshold_source"] == "explicit"
    assert explicit["contact_report"]["too_close_count"] == 0


def test_adsorbate_contact_output_is_bounded_without_losing_full_count():
    dto = adsorption_source([[index * 0.001, 0.0, 0.0] for index in range(130)])
    result = preview_structure_candidate(
        dto, None, "adsorbate", adsorption_parameters(height=0.1, position_xy=[0.0, 0.0])
    )
    report = result["contact_report"]
    assert report["too_close_count"] == 130
    assert report["reported_too_close_count"] == report["output_limit"] == 100
    assert len(report["too_close_contacts"]) == 100 and report["truncated"]
