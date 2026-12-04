"""Periodic-equivalent adsorption input representations; no file or scheduler writes."""

from __future__ import annotations

import hashlib
import re
from collections import deque
from typing import Any, cast

import numpy as np
from ase.geometry import find_mic
from pymatgen.core.structure import Structure
from pymatgen.io.vasp.inputs import Poscar

VERSION = "adsorption-whole-system-ab-v1"


def center_adsorption_inputs(
    poscar: str, adsorbate_indices: list[int], bonds: list[Any], incar: str = "",
    *, center_indices: list[int] | None = None,
) -> dict[str, Any]:
    """Unwrap explicit molecular bonds, then translate all atoms by the same a/b vector."""
    original = Poscar.from_str(poscar)
    structure = original.structure
    indices = list(adsorbate_indices)
    if (
        not indices or len(set(indices)) != len(indices)
        or any(type(i) is not int or not 0 <= i < len(structure) for i in indices)
    ):
        raise ValueError("adsorption_centering_atom_indices_invalid")
    selected = set(indices)
    center_indices = indices if center_indices is None else center_indices
    if not center_indices or len(set(center_indices)) != len(center_indices) or not set(center_indices) <= selected:
        raise ValueError("adsorption_centering_anchor_indices_invalid")
    adjacency: dict[int, list[int]] = {i: [] for i in indices}
    for pair in bonds:
        if len(pair) != 2 or pair[0] == pair[1] or not set(pair).issubset(selected):
            raise ValueError("adsorption_centering_bond_indices_invalid")
        first, second = pair
        adjacency[first].append(second)
        adjacency[second].append(first)
    if len(indices) > 1 and not bonds:
        raise ValueError("adsorbate_bond_pairs_required_for_centering")
    lattice = np.asarray(structure.lattice.matrix)
    positions = np.asarray(structure.cart_coords).copy()
    whole = positions.copy()
    visited: set[int] = set()
    # Each connected component remains intact. Disconnected components retain
    # their relative periodic image nearest the first component's reference.
    for root in indices:
        if root in visited:
            continue
        if visited:
            delta, _ = cast(Any, find_mic)(positions[root] - whole[indices[0]], lattice, pbc=[True, True, False])
            whole[root] = whole[indices[0]] + delta
        visited.add(root)
        queue = deque([root])
        while queue:
            first = queue.popleft()
            for second in adjacency[first]:
                delta, _ = cast(Any, find_mic)(positions[second] - positions[first], lattice, pbc=[True, True, False])
                expected = whole[first] + delta
                if second in visited:
                    if not np.allclose(whole[second], expected, atol=1e-8, rtol=0):
                        raise ValueError("adsorbate_bond_images_do_not_form_a_finite_molecule")
                else:
                    whole[second] = expected
                    visited.add(second)
                    queue.append(second)
    fractions = whole @ np.linalg.inv(lattice)
    # Numerical inversion must not introduce an out-of-plane displacement.
    fractions[:, 2] = structure.frac_coords[:, 2]
    points = fractions[center_indices, :2]
    translation = np.array([*(0.5 - (points.min(axis=0) + points.max(axis=0)) / 2), 0.0])
    translation[np.abs(translation) < 1e-12] = 0
    shifted = fractions + translation
    substrate = [i for i in range(len(structure)) if i not in selected]
    shifted[substrate, :2] %= 1.0
    centered = Structure(
        structure.lattice, structure.species, shifted,
        site_properties=structure.site_properties, to_unit_cell=False,
    )
    content = Poscar(
        centered, comment=original.comment, selective_dynamics=original.selective_dynamics,
        sort_structure=False,
    ).get_str(significant_figures=16)
    checked = Poscar.from_str(content)
    residual, _ = cast(Any, find_mic)(
        checked.structure.cart_coords - positions - translation @ lattice,
        lattice, pbc=[True, True, False],
    )
    error = float(np.linalg.norm(residual, axis=1).max())
    if (
        error > 1e-8 or checked.structure.species != structure.species
        or not np.array_equal(np.asarray(checked.selective_dynamics), np.asarray(original.selective_dynamics))
        or not np.allclose(checked.structure.frac_coords[:, 2], structure.frac_coords[:, 2], atol=1e-12, rtol=0)
    ):
        raise ValueError("adsorption_centering_equivalence_check_failed")
    result = {
        "version": VERSION,
        "fractional_translation": translation.tolist(),
        "center_indices": list(center_indices),
        "periodic_images": np.rint(shifted - structure.frac_coords - translation).astype(int).tolist(),
        "cartesian_translation_angstrom": (translation @ lattice).tolist(),
        "maximum_periodic_mapping_error_angstrom": error,
        "atom_order_preserved": True, "constraints_preserved": True,
        "fractional_z_preserved": True,
        "adsorbate_fits_ab": bool(np.all(np.ptp(fractions[indices, :2], axis=0) < 1.0 - 1e-8)),
        "files": {"POSCAR": _input_change(poscar, content)},
    }
    # DIPOL is expressed in the cell's fractional coordinates. Its reference
    # follows the same translation; leave every other tag and comment intact.
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?"
    pattern = re.compile(rf"(\bDIPOL\s*=\s*)({number})\s+({number})\s+({number})", re.I)

    def move_dipol(match: Any) -> Any:
        values = [float(match[i].replace("D", "E").replace("d", "e")) for i in (2, 3, 4)]
        shifted_values = [(value + shift) % 1.0 for value, shift in zip(values, translation, strict=True)]
        return match[1] + " ".join(f"{value:.16g}" for value in shifted_values)

    lines = []
    for line in incar.splitlines(keepends=True):
        parts = re.split(r"([#!].*)", line, maxsplit=1)
        lines.append(pattern.sub(move_dipol, parts[0]) + "".join(parts[1:]))
    centered_incar = "".join(lines)
    if centered_incar != incar:
        result["files"]["INCAR"] = _input_change(incar, centered_incar)
    return result


def _input_change(source: str, content: str) -> dict[str, Any]:
    return {
        "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "sha256": hashlib.sha256(content.encode()).hexdigest(),
        "bytes": len(content.encode()), "content": content,
    }
