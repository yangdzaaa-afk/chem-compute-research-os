"""Adsorbate-only constraints from the greedy matching in zwyang's vibrate_auto."""

from __future__ import annotations

import math
from typing import Any, cast


def adsorbate_vibration_policy(
    bare: dict[str, Any], system: dict[str, Any], *, max_match_distance_angstrom: float
) -> dict[str, Any]:
    import numpy as np
    from ase.geometry import get_distances

    if not math.isfinite(max_match_distance_angstrom) or max_match_distance_angstrom <= 0:
        raise ValueError("adsorbate_vibration_match_distance_invalid")
    bare_elements = bare["atom_symbols"]
    system_elements = system["atom_symbols"]
    if not 0 < len(bare_elements) < len(system_elements):
        raise ValueError("adsorbate_vibration_requires_extra_atoms")
    if not np.allclose(bare["lattice"], system["lattice"], rtol=0, atol=1e-6):
        raise ValueError("adsorbate_vibration_lattice_mismatch")

    _, distances = cast(Any, get_distances)(
        system["cartesian"], bare["cartesian"], cell=system["lattice"], pbc=True
    )
    pairs = sorted(
        (float(distances[i, j]), i, j)
        for i, element in enumerate(system_elements)
        for j, bare_element in enumerate(bare_elements)
        if element == bare_element and distances[i, j] <= max_match_distance_angstrom
    )
    matches: dict[int, tuple[int, float]] = {}
    bare_used: set[int] = set()
    for distance, i, j in pairs:
        if i in matches or j in bare_used:
            continue
        matches[i] = (j, distance)
        bare_used.add(j)
        if len(matches) == len(bare_elements):
            break
    if len(matches) != len(bare_elements):
        raise ValueError("adsorbate_vibration_slab_match_incomplete")

    mobile = sorted(set(range(len(system_elements))) - matches.keys())
    if system["selective_dynamics"] and any(
        not all(system["selective_flags"][i]) for i in mobile
    ):
        raise ValueError("adsorbate_vibration_mobile_atoms_already_constrained")
    return {
        "status": "candidate",
        "algorithm": "vibrate_auto.element_matched_periodic_greedy.v1",
        "max_match_distance_angstrom": max_match_distance_angstrom,
        "slab_matches": [
            {"system_index": i, "bare_index": j, "distance_angstrom": distance}
            for i, (j, distance) in sorted(matches.items())
        ],
        "selective_dynamics_policy": {
            "groups": [
                {"name": "slab", "role": "support", "indices": sorted(matches), "constraint": "fixed"},
                {"name": "adsorbate", "role": "adsorbate", "indices": mobile, "constraint": "mobile"},
            ]
        },
        "incar_candidates": {"IBRION": 5},
    }
