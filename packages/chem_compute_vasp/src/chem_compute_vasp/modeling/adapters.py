from __future__ import annotations

from typing import Any, Literal

from chem_compute_core.contracts import CanonicalStructure, CoordinateSet, DomainRef
from pydantic import BaseModel, ConfigDict

from chem_compute_vasp.modeling.common import (
    ModelingRequestBase,
    require_dependency,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class VaspStructureInputs(BaseModel):
    """Canonical structure objects consumed by the VASP input compiler."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    canonical_structure: CanonicalStructure
    coordinate_set: CoordinateSet
    lattice_vectors_angstrom: tuple[tuple[float, float, float], ...]
    coordinate_mode: Literal["direct"] = "direct"
    selective_dynamics_flags: tuple[tuple[bool, bool, bool], ...]


def snapshot_to_vasp_structure_inputs(
    snapshot: LocalStructureSnapshot,
    *,
    canonical_object_id: str | None = None,
) -> VaspStructureInputs:
    """Bind a periodic local snapshot to the shared VASP structure contracts.

    Constraints are retained in metadata and expanded into explicit per-atom
    selective-dynamics flags for the VASP renderer. Constraint groups use the
    snapshot's zero-based atom indices and represent atoms fixed on all axes.
    """

    if snapshot.pbc != (True, True, True):
        raise ValueError("VASP re-evaluation requires a fully periodic structure")
    if len(snapshot.species) != len(snapshot.fractional_coordinates):
        raise ValueError("structure species and coordinates must have the same length")
    fixed_indices = _fixed_atom_indices(snapshot)
    selective_flags = tuple(
        (False, False, False) if index in fixed_indices else (True, True, True)
        for index in range(len(snapshot.species))
    )
    structure_id = canonical_object_id or f"canonical.vasp.{snapshot.content_sha256}"
    coordinate_set_id = f"coordinates.vasp.{snapshot.content_sha256}"
    canonical = CanonicalStructure(
        canonical_object_id=structure_id,
        source_artifact_ref=DomainRef(
            ref_id=f"artifact.local-structure.{snapshot.content_sha256}",
            ref_type="artifact",
        ),
        representation_kind="periodic_structure",
        element_symbols=list(snapshot.species),
        coordinate_ref=DomainRef(ref_id=coordinate_set_id, ref_type="coordinate_set"),
        coordinate_units="fractional",
        cell_ref=DomainRef(
            ref_id=f"cell.vasp.{snapshot.content_sha256}",
            ref_type="periodic_cell",
        ),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[
            DomainRef(
                ref_id=f"provenance.preoptimization.{snapshot.content_sha256}",
                ref_type="provenance_event",
            )
        ],
        periodic_boundary_flags=snapshot.pbc,
        source_metadata={
            "source_structure_id": snapshot.structure_id,
            "source_structure_sha256": snapshot.content_sha256,
            "constraints": [list(group) for group in snapshot.constraints],
        },
    )
    coordinates = CoordinateSet(
        coordinate_set_id=coordinate_set_id,
        coordinate_system="direct",
        unit="fractional",
        atom_labels=list(snapshot.species),
        coordinates=list(snapshot.fractional_coordinates),
        source_ref=canonical.ref(),
        metadata={
            "source_structure_sha256": snapshot.content_sha256,
            "constraints": [list(group) for group in snapshot.constraints],
        },
    )
    return VaspStructureInputs(
        canonical_structure=canonical,
        coordinate_set=coordinates,
        lattice_vectors_angstrom=tuple(snapshot.lattice_angstrom),
        selective_dynamics_flags=selective_flags,
    )


def snapshot_to_pymatgen(snapshot: LocalStructureSnapshot) -> Any:
    require_dependency("pymatgen", "pymatgen")
    from pymatgen.core.lattice import Lattice
    from pymatgen.core.structure import Structure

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

    atoms = Atoms(
        symbols=list(snapshot.species),
        scaled_positions=list(snapshot.fractional_coordinates),
        cell=snapshot.lattice_angstrom,
        pbc=snapshot.pbc,
    )
    fixed_indices = _fixed_atom_indices(snapshot)
    if fixed_indices:
        from ase.constraints import FixAtoms

        atoms.set_constraint(FixAtoms(indices=sorted(fixed_indices)))
    return atoms


def _fixed_atom_indices(snapshot: LocalStructureSnapshot) -> set[int]:
    atom_count = len(snapshot.species)
    fixed: set[int] = set()
    for group in snapshot.constraints:
        for index in group:
            if index < 0 or index >= atom_count:
                raise ValueError(
                    f"constraint atom index out of range: {index} for {atom_count} atoms"
                )
            fixed.add(int(index))
    return fixed


def snapshot_from_ase(
    atoms: Any,
    *,
    structure_id: str,
    constraints: tuple[tuple[int, ...], ...] = (),
) -> LocalStructureSnapshot:
    return LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=[str(symbol) for symbol in atoms.get_chemical_symbols()],
        lattice_angstrom=atoms.cell.array.tolist(),
        fractional_coordinates=atoms.get_scaled_positions(wrap=False).tolist(),
        pbc=(bool(atoms.pbc[0]), bool(atoms.pbc[1]), bool(atoms.pbc[2])),
        constraints=constraints,
    )


def validate_modeling_request(request: ModelingRequestBase) -> None:
    request.validate_decisions()


def deduplicate_snapshots(
    snapshots: list[LocalStructureSnapshot] | tuple[LocalStructureSnapshot, ...],
) -> tuple[LocalStructureSnapshot, ...]:
    """Keep the first representative of each pymatgen-equivalent structure."""
    require_dependency("pymatgen", "pymatgen")
    from pymatgen.analysis.structure_matcher import StructureMatcher

    matcher = StructureMatcher(
        ltol=0.2,
        stol=0.3,
        angle_tol=5,
        primitive_cell=False,
        scale=False,
        attempt_supercell=False,
        allow_subset=False,
    )
    unique: list[LocalStructureSnapshot] = []
    unique_structures: list[Any] = []
    for snapshot in snapshots:
        structure = snapshot_to_pymatgen(snapshot)
        if any(matcher.fit(existing, structure) for existing in unique_structures):
            continue
        unique.append(snapshot)
        unique_structures.append(structure)
    return tuple(unique)
