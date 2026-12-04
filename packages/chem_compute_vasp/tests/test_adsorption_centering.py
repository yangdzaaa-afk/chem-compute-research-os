from __future__ import annotations

import hashlib

import numpy as np
import pytest
from chem_compute_vasp.adsorption_centering import center_adsorption_inputs
from pymatgen.core import Lattice, Structure
from pymatgen.io.vasp.inputs import Poscar


def source_poscar():
    structure = Structure(
        Lattice([[10, 0, 0], [3, 9, 0], [1, .5, 24]]), ["Ag", "Ag", "C", "N"],
        [[.2, .2, .3], [.6, .6, .3], [.98, .97, .5], [.04, .03, .5]],
        site_properties={"selective_dynamics": [[False]*3, [False, True, False], [True]*3, [True]*3]},
    )
    return Poscar(structure).get_str()


def test_centering_preserves_periodic_geometry_order_flags_and_whole_molecule():
    source = source_poscar()
    before = Poscar.from_str(source)
    result = center_adsorption_inputs(source, [2, 3], [[2, 3]])
    after = Poscar.from_str(result["files"]["POSCAR"]["content"])
    fractions = after.structure.frac_coords
    np.testing.assert_allclose((fractions[2:, :2].max(axis=0) + fractions[2:, :2].min(axis=0))/2, [.5, .5])
    np.testing.assert_allclose(before.structure.distance_matrix, after.structure.distance_matrix, atol=1e-10)
    np.testing.assert_allclose(before.structure.frac_coords[:, 2], fractions[:, 2], atol=1e-12)
    np.testing.assert_allclose(after.structure[2].distance(after.structure[3], jimage=[0, 0, 0]), before.structure[2].distance(before.structure[3]))
    assert before.structure.species == after.structure.species
    np.testing.assert_array_equal(before.selective_dynamics, after.selective_dynamics)
    assert result["files"]["POSCAR"]["source_sha256"] == hashlib.sha256(source.encode()).hexdigest()
    assert result["maximum_periodic_mapping_error_angstrom"] < 1e-10


def test_explicit_dipol_follows_translation_and_comments_are_preserved():
    incar = "# DIPOL = 0 0 0\r\nNCORE = 4 # keep DIPOL = 0 0 0\r\nDIPOL = .5 .5 .5 # reference\r\n"
    result = center_adsorption_inputs(source_poscar(), [2, 3], [[2, 3]], incar)
    content = result["files"]["INCAR"]["content"]
    assert content.startswith("# DIPOL = 0 0 0\r\nNCORE = 4 # keep DIPOL = 0 0 0\r\n")
    assert content.endswith("# reference\r\n")
    values = [float(x) for x in content.splitlines()[2].split("=", 1)[1].split("#")[0].split()]
    np.testing.assert_allclose(values, (np.array([.5]*3) + result["fractional_translation"]) % 1)


def test_centering_is_idempotent():
    first = center_adsorption_inputs(source_poscar(), [2, 3], [[2, 3]])
    second = center_adsorption_inputs(first["files"]["POSCAR"]["content"], [2, 3], [[2, 3]])
    assert second["fractional_translation"] == [0, 0, 0]
    np.testing.assert_allclose(Poscar.from_str(first["files"]["POSCAR"]["content"]).structure.cart_coords,
                               Poscar.from_str(second["files"]["POSCAR"]["content"]).structure.cart_coords, atol=1e-10)


def test_missing_bonds_does_not_guess_how_to_unwrap_a_molecule():
    with pytest.raises(ValueError, match="bond_pairs_required"):
        center_adsorption_inputs(source_poscar(), [2, 3], [])


def test_anchor_centering_moves_entire_non_crossing_system_and_records_images():
    source = source_poscar().replace("0.9800000000000000", "0.3500000000000000").replace("0.9700000000000000", "0.6500000000000000")
    before = Poscar.from_str(source)
    result = center_adsorption_inputs(source, [2, 3], [[2, 3]], center_indices=[2])
    after = Poscar.from_str(result["files"]["POSCAR"]["content"])
    np.testing.assert_allclose(after.structure.frac_coords[2, :2], [.5, .5], atol=1e-12)
    np.testing.assert_allclose(before.structure.distance_matrix, after.structure.distance_matrix, atol=1e-10)
    assert result["center_indices"] == [2]
    assert len(result["periodic_images"]) == len(before.structure)
