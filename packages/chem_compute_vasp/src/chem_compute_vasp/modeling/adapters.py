from __future__ import annotations

from typing import Any

from chem_compute_vasp.modeling.common import (
    ModelingRequestBase,
    require_dependency,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


def snapshot_to_pymatgen(snapshot: LocalStructureSnapshot) -> Any:
    require_dependency("pymatgen", "pymatgen")
    from pymatgen.core import Lattice, Structure

    return Structure(
        Lattice(snapshot.lattice_angstrom),
        list(snapshot.species),
        list(snapshot.fractional_coordinates),
        coords_are_cartesian=False,
    )


def snapshot_from_pymatgen(structure: Any, *, structure_id: str) -> LocalStructureSnapshot:
    return LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=[str(site.specie) for site in structure.sites],
        lattice_angstrom=structure.lattice.matrix.tolist(),
        fractional_coordinates=structure.frac_coords.tolist(),
        pbc=(True, True, True),
    )


def snapshot_to_ase(snapshot: LocalStructureSnapshot) -> Any:
    require_dependency("ase", "ase")
    from ase import Atoms

    return Atoms(
        symbols=list(snapshot.species),
        scaled_positions=list(snapshot.fractional_coordinates),
        cell=snapshot.lattice_angstrom,
        pbc=snapshot.pbc,
    )


def snapshot_from_ase(atoms: Any, *, structure_id: str) -> LocalStructureSnapshot:
    return LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=[str(symbol) for symbol in atoms.get_chemical_symbols()],
        lattice_angstrom=atoms.cell.array.tolist(),
        fractional_coordinates=atoms.get_scaled_positions(wrap=False).tolist(),
        pbc=tuple(bool(value) for value in atoms.pbc),
    )


def validate_modeling_request(request: ModelingRequestBase) -> None:
    request.validate_decisions()
