"""Postconditions for prescribed geometry generation, never relaxation limits."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from chem_compute_vasp.modeling.structures import LocalStructureSnapshot

# Absolute roundoff allowances in angstroms, not scientific displacement limits.
_CELL_ATOL_ANGSTROM = 1e-8
_POSITION_ATOL_ANGSTROM = 1e-7


def _geometry_arrays(
    species: Sequence[str], cell_input: Any, fractional_input: Any, *, label: str
) -> tuple[Any, Any]:
    cell = np.asarray(cell_input, dtype=float)
    fractional = np.asarray(fractional_input, dtype=float)
    if cell.shape != (3, 3) or fractional.shape != (len(species), 3):
        raise ValueError(f"{label}: invalid cell or atom-coordinate shape")
    if not np.isfinite(cell).all() or not np.isfinite(fractional).all():
        raise ValueError(f"{label}: non-finite cell or atom coordinates")
    if np.linalg.det(cell) == 0:
        raise ValueError(f"{label}: singular cell")
    positions = fractional @ cell
    if not np.isfinite(positions).all():
        raise ValueError(f"{label}: non-finite Cartesian coordinates")
    return cell, positions


def _validate_generation_source(snapshot: LocalStructureSnapshot, *, label: str) -> None:
    if snapshot.constraints:
        raise ValueError(
            f"{label}: constraints cannot be preserved without an explicit constraint mapping; "
            "prescribed geometry generation refused"
        )
    _geometry_arrays(
        snapshot.species, snapshot.lattice_angstrom, snapshot.fractional_coordinates, label=label
    )


def _validate_generated_geometry(
    snapshot: LocalStructureSnapshot,
    *,
    reference_species: Sequence[str],
    reference_cell: Any,
    reference_fractional: Any,
    expected_displacements_angstrom: Any,
    expected_pbc: tuple[bool, bool, bool],
    label: str,
) -> None:
    """Compare actual output to an independently specified Cartesian displacement.

    Keep the raw displacement: reducing the residual modulo the cell would hide
    exactly the accidental whole-cell jumps this check must catch. Callers must
    specify any intentional endpoint wrapping in their reference coordinates.
    """
    if tuple(snapshot.species) != tuple(reference_species):
        raise ValueError(f"{label}: atom count or species ordering changed")
    if snapshot.pbc != expected_pbc:
        raise ValueError(f"{label}: periodic-boundary flags changed")
    if snapshot.constraints:
        raise ValueError(f"{label}: unexpected constraints in generated structure")
    cell, reference = _geometry_arrays(
        reference_species, reference_cell, reference_fractional, label=f"{label} reference"
    )
    actual_cell, actual = _geometry_arrays(
        snapshot.species, snapshot.lattice_angstrom, snapshot.fractional_coordinates, label=label
    )
    if not np.allclose(actual_cell, cell, rtol=0, atol=_CELL_ATOL_ANGSTROM):
        raise ValueError(f"{label}: cell changed during prescribed displacement")
    expected = np.asarray(expected_displacements_angstrom, dtype=float)
    if expected.shape != reference.shape or not np.isfinite(expected).all():
        raise ValueError(f"{label}: invalid prescribed Cartesian displacements")
    actual_displacement = actual - reference
    errors = np.linalg.norm(actual_displacement - expected, axis=1)
    invalid = np.flatnonzero(~np.isfinite(errors) | (errors > _POSITION_ATOL_ANGSTROM))
    if len(invalid):
        index = int(invalid[0])
        stationary = "stationary atom moved; " if not np.any(expected[index]) else ""
        raise ValueError(
            f"{label}: atom {index} {stationary}Cartesian displacement mismatch: "
            f"expected {expected[index].tolist()} angstrom, "
            f"actual {actual_displacement[index].tolist()} angstrom "
            f"(vector error {errors[index]:.9g} angstrom)"
        )
