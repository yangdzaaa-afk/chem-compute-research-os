"""Canonical component constraints mapped through stable source site IDs."""

from __future__ import annotations

from typing import Any, cast

from chem_compute_core.project_scientific import ScientificEditError, checked_constraints


def constraints_from_ase(atoms: Any, identifiers: list[str]) -> list[dict[str, Any]]:
    from ase.constraints import FixAtoms, FixCartesian, FixScaled

    result: dict[str, dict[str, Any]] = {}
    for item in atoms.constraints:
        if not isinstance(item, (FixAtoms, FixCartesian, FixScaled)):
            raise ScientificEditError("source_constraint_type_not_supported")
        basis = "fractional" if isinstance(item, FixScaled) else "cartesian"
        mask = [True, True, True] if isinstance(item, FixAtoms) else item.mask.tolist()
        for index in item.index:
            identifier = identifiers[int(index)]
            previous = result.get(identifier)
            if (
                previous
                and previous["basis"] != basis
                and not all(previous["mask"])
                and not all(mask)
            ):
                raise ScientificEditError("mixed_constraint_bases_not_supported")
            if previous:
                mask = [a or b for a, b in zip(previous["mask"], mask, strict=True)]
            result[identifier] = {"site_id": identifier, "mask": mask, "basis": basis}
    return checked_constraints(list(result.values()), identifiers)


def apply_geometry_constraints(
    atoms: Any, constraints: list[dict[str, Any]], identifiers: list[str]
) -> None:
    from ase.constraints import FixAtoms, FixCartesian, FixScaled

    checked = checked_constraints(constraints, identifiers)
    result = []
    fixed = []
    for item in checked:
        index = identifiers.index(item["site_id"])
        if all(item["mask"]):
            fixed.append(index)
        elif item["basis"] == "cartesian":
            result.append(cast(Any, FixCartesian)(index, mask=item["mask"]))
        else:
            if atoms.cell.rank != 3:
                raise ScientificEditError("fractional_constraints_require_full_rank_cell")
            result.append(cast(Any, FixScaled)(index, mask=item["mask"]))
    if fixed:
        result.append(cast(Any, FixAtoms)(indices=fixed))
    atoms.set_constraint(result)
