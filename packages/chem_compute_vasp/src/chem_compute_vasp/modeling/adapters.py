from __future__ import annotations

from typing import Any, Literal, cast

from chem_compute_core.contracts import CanonicalStructure, CoordinateSet, DomainRef
from pydantic import BaseModel, ConfigDict

from chem_compute_vasp.modeling.common import (
    ModelingRequestBase,
    require_dependency,
)
from chem_compute_vasp.modeling.structures import AtomIdentity, LocalStructureSnapshot


class VaspStructureInputs(BaseModel):
    """Canonical structure objects consumed by the VASP input compiler."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    canonical_structure: CanonicalStructure
    coordinate_set: CoordinateSet
    lattice_vectors_angstrom: tuple[tuple[float, float, float], ...]
    coordinate_mode: Literal["direct"] = "direct"
    selective_dynamics_flags: tuple[tuple[bool, bool, bool], ...]
    atom_identity_by_row: tuple[AtomIdentity, ...]
    source_index_by_row: tuple[int, ...]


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
    element_order = tuple(dict.fromkeys(snapshot.species))
    source_rows = tuple(
        index for symbol in element_order for index, item in enumerate(snapshot.species) if item == symbol
    )
    reordered_species = [snapshot.species[index] for index in source_rows]
    reordered_coordinates = [snapshot.fractional_coordinates[index] for index in source_rows]
    reordered_flags = tuple(selective_flags[index] for index in source_rows)
    reordered_identity = tuple(snapshot.atom_identity[index] for index in source_rows)
    structure_id = canonical_object_id or f"canonical.vasp.{snapshot.content_sha256}"
    coordinate_set_id = f"coordinates.vasp.{snapshot.content_sha256}"
    canonical = CanonicalStructure(
        canonical_object_id=structure_id,
        source_artifact_ref=DomainRef(
            ref_id=f"artifact.local-structure.{snapshot.content_sha256}",
            ref_type="artifact",
        ),
        representation_kind="periodic_structure",
        element_symbols=reordered_species,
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
            "atom_identity_by_row": [item.model_dump(mode="json") for item in reordered_identity],
            "source_index_by_row": [snapshot.atom_identity[index].source_index for index in source_rows],
        },
    )
    coordinates = CoordinateSet(
        coordinate_set_id=coordinate_set_id,
        coordinate_system="direct",
        unit="fractional",
        atom_labels=reordered_species,
        coordinates=reordered_coordinates,
        source_ref=canonical.ref(),
        metadata={
            "source_structure_sha256": snapshot.content_sha256,
            "constraints": [list(group) for group in snapshot.constraints],
            "atom_identity_by_row": [item.model_dump(mode="json") for item in reordered_identity],
            "source_index_by_row": [snapshot.atom_identity[index].source_index for index in source_rows],
        },
    )
    return VaspStructureInputs(
        canonical_structure=canonical,
        coordinate_set=coordinates,
        lattice_vectors_angstrom=tuple(snapshot.lattice_angstrom),
        selective_dynamics_flags=reordered_flags,
        atom_identity_by_row=reordered_identity,
        source_index_by_row=tuple(snapshot.atom_identity[index].source_index for index in source_rows),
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


def snapshot_from_pymatgen_supercell(
    structure: Any,
    *,
    source_snapshot: LocalStructureSnapshot,
    scaling_matrix: tuple[int, int, int] | tuple[tuple[int, int, int], ...],
    structure_id: str,
) -> LocalStructureSnapshot:
    """Carry atom roles and fixed-atom constraints through a pymatgen supercell."""

    matrix = _normalize_supercell_matrix(scaling_matrix)
    determinant = _determinant_3x3(matrix)
    if determinant == 0:
        raise ValueError("supercell scaling matrix must be nonsingular")
    converted = snapshot_from_pymatgen(structure, structure_id=structure_id)
    expected_atom_count = len(source_snapshot.species) * abs(determinant)
    if len(converted.species) != expected_atom_count:
        raise ValueError("pymatgen supercell atom count does not match its scaling matrix")

    source_rows: list[int] = []
    for symbol, fractional in zip(
        converted.species, converted.fractional_coordinates, strict=True
    ):
        source_coordinates = tuple(
            sum(fractional[row] * matrix[row][column] for row in range(3))
            for column in range(3)
        )
        matches = [
            index
            for index, (source_symbol, source_fractional) in enumerate(
                zip(source_snapshot.species, source_snapshot.fractional_coordinates, strict=True)
            )
            if source_symbol == symbol
            and _periodic_coordinates_match(cast(tuple[float, float, float], source_coordinates), source_fractional)
        ]
        if len(matches) != 1:
            raise ValueError("pymatgen supercell atom cannot be bound uniquely to its source")
        source_rows.append(matches[0])

    replicated_constraints = tuple(
        tuple(
            output_index
            for output_index, source_index in enumerate(source_rows)
            if source_index in source_group
        )
        for source_group in source_snapshot.constraints
    )
    base = LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=converted.species,
        lattice_angstrom=converted.lattice_angstrom,
        fractional_coordinates=converted.fractional_coordinates,
        pbc=converted.pbc,
        constraints=replicated_constraints,
    )
    identity = tuple(
        AtomIdentity(
            source_index=output_index,
            parent_source_index=source_snapshot.atom_identity[source_index].source_index,
            element=symbol,
            role=source_snapshot.atom_identity[source_index].role,
            constraint_identity=base.atom_identity[output_index].constraint_identity,
        )
        for output_index, (symbol, source_index) in enumerate(
            zip(converted.species, source_rows, strict=True)
        )
    )
    return LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=converted.species,
        lattice_angstrom=converted.lattice_angstrom,
        fractional_coordinates=converted.fractional_coordinates,
        pbc=converted.pbc,
        constraints=replicated_constraints,
        atom_identity=identity,
    )


def _normalize_supercell_matrix(
    scaling_matrix: tuple[int, int, int] | tuple[tuple[int, int, int], ...],
) -> tuple[tuple[int, int, int], ...]:
    if len(scaling_matrix) == 3 and all(type(value) is int for value in scaling_matrix):
        vector = cast(tuple[int, int, int], scaling_matrix)
        return (
            (vector[0], 0, 0),
            (0, vector[1], 0),
            (0, 0, vector[2]),
        )
    if len(scaling_matrix) == 3 and all(
        isinstance(row, (tuple, list))
        and len(row) == 3
        and all(type(value) is int for value in row)
        for row in scaling_matrix
    ):
        matrix = cast(tuple[tuple[int, int, int], ...], scaling_matrix)
        return tuple(cast(tuple[int, int, int], tuple(int(value) for value in row)) for row in matrix)
    raise ValueError("supercell scaling matrix must be a three-vector or 3x3 integer matrix")


def _determinant_3x3(matrix: tuple[tuple[int, int, int], ...]) -> int:
    a, b, c = matrix
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def _periodic_coordinates_match(
    actual: tuple[float, float, float], expected: tuple[float, float, float]
) -> bool:
    return all(
        abs((left - right) - round(left - right)) <= 1e-6
        for left, right in zip(actual, expected, strict=True)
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

        cast(Any, atoms.set_constraint)(cast(Any, FixAtoms)(indices=sorted(fixed_indices)))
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
    atom_identity: tuple[AtomIdentity, ...] | None = None,
) -> LocalStructureSnapshot:
    return LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=[str(symbol) for symbol in atoms.get_chemical_symbols()],
        lattice_angstrom=atoms.cell.array.tolist(),
        fractional_coordinates=atoms.get_scaled_positions(wrap=False).tolist(),
        pbc=(bool(atoms.pbc[0]), bool(atoms.pbc[1]), bool(atoms.pbc[2])),
        constraints=constraints,
        atom_identity=atom_identity,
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
