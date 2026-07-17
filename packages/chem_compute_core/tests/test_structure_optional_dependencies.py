from __future__ import annotations

import subprocess
import sys
from io import StringIO

import pytest


def test_core_import_keeps_structure_backends_lazy() -> None:
    code = """
import sys
import chem_compute_core

optional_backends = {"ase", "pint", "pymatgen", "rdkit"}
loaded_backends = optional_backends.intersection(sys.modules)
if loaded_backends:
    raise SystemExit(f"optional structure backends loaded eagerly: {sorted(loaded_backends)}")
"""

    completed = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr


def test_pymatgen_constructs_periodic_structure() -> None:
    pytest.importorskip("pymatgen")
    from pymatgen.core import Lattice, Structure

    structure = Structure(
        Lattice.cubic(5.43),
        ["Si", "Si"],
        [[0.0, 0.0, 0.0], [0.25, 0.25, 0.25]],
    )

    assert len(structure) == 2
    assert structure.composition.reduced_formula == "Si"
    assert structure.lattice.volume == pytest.approx(5.43**3)


def test_ase_round_trips_structure_in_memory() -> None:
    pytest.importorskip("ase")
    from ase import Atoms
    from ase.io import read, write

    atoms = Atoms(
        "H2O",
        positions=[
            (0.0, 0.0, 0.0),
            (0.9572, 0.0, 0.0),
            (-0.2390, 0.9270, 0.0),
        ],
    )
    stream = StringIO()
    write(stream, atoms, format="xyz")

    converted = read(StringIO(stream.getvalue()), format="xyz")

    assert converted.get_chemical_symbols() == ["H", "H", "O"]
    assert converted.get_positions() == pytest.approx(atoms.get_positions())


def test_rdkit_builds_explicit_topology_and_conformer() -> None:
    pytest.importorskip("rdkit")
    from rdkit import Chem
    from rdkit.Chem import AllChem

    molecule = Chem.MolFromSmiles("CCO")
    assert molecule is not None
    assert molecule.GetNumAtoms() == 3
    assert molecule.GetNumBonds() == 2

    molecule_with_hydrogens = Chem.AddHs(molecule)
    parameters = AllChem.ETKDGv3()
    parameters.randomSeed = 20260717

    assert AllChem.EmbedMolecule(molecule_with_hydrogens, parameters) == 0
    assert molecule_with_hydrogens.GetNumConformers() == 1


def test_pint_converts_explicit_length_units() -> None:
    pint = pytest.importorskip("pint")
    registry = pint.UnitRegistry()

    converted = (1.0 * registry.angstrom).to(registry.nanometer)

    assert converted.magnitude == pytest.approx(0.1)
