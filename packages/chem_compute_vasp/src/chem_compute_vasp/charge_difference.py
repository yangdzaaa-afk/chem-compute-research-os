"""Planar average of the total charge difference used by zwyang's chgdiff-auto."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def planar_charge_difference(
    system_path: Path, slab_path: Path, adsorbate_path: Path
) -> dict[str, Any]:
    import numpy as np
    from pymatgen.io.vasp.outputs import Chgcar

    system, slab, adsorbate = (
        Chgcar.from_file(path) for path in (system_path, slab_path, adsorbate_path)
    )
    matrix = system.structure.lattice.matrix
    volume = system.structure.volume
    if not np.isfinite(volume) or volume <= 0:
        raise ValueError("invalid_charge_grid_cell")
    total = system.data["total"]
    for fragment in (slab, adsorbate):
        if total.shape != fragment.data["total"].shape:
            raise ValueError("charge_grid_shape_mismatch")
        if not np.allclose(fragment.structure.lattice.matrix, matrix, rtol=0, atol=1e-6):
            raise ValueError("charge_grid_lattice_mismatch")
    # The fragment grids must describe atoms at the same sites as the parent.
    parent_sites = list(system.structure)
    fragment_sites = [site for fragment in (slab, adsorbate) for site in fragment.structure]
    symbols = {site.species_string for site in parent_sites}
    if len(parent_sites) != len(fragment_sites) or symbols != {
        site.species_string for site in fragment_sites
    }:
        raise ValueError("charge_fragment_composition_mismatch")
    for symbol in symbols:
        parent_coords = [site.frac_coords for site in parent_sites if site.species_string == symbol]
        fragment_coords = [
            site.frac_coords for site in fragment_sites if site.species_string == symbol
        ]
        if len(parent_coords) != len(fragment_coords):
            raise ValueError("charge_fragment_composition_mismatch")
        matches = system.structure.lattice.get_all_distances(parent_coords, fragment_coords) <= 1e-5
        if not (np.all(matches.sum(axis=0) == 1) and np.all(matches.sum(axis=1) == 1)):
            raise ValueError("charge_fragment_geometry_mismatch")

    planar = (
        total.mean(axis=(0, 1))
        - slab.data["total"].mean(axis=(0, 1))
        - adsorbate.data["total"].mean(axis=(0, 1))
    ) / volume
    if not np.isfinite(planar).all():
        raise ValueError("nonfinite_charge_density")
    height = volume / np.linalg.norm(np.cross(matrix[0], matrix[1]))
    normal_distances = np.arange(total.shape[2]) * height / total.shape[2]
    return {
        "status": "ok",
        "schema_version": "chem.compute.vasp.planar-charge-difference.v1",
        "paths": {
            "system": str(system_path),
            "slab": str(slab_path),
            "adsorbate": str(adsorbate_path),
        },
        "grid_shape": list(total.shape),
        "distance_along_ab_plane_normal_angstrom": normal_distances.tolist(),
        "delta_density_e_per_angstrom3": planar.tolist(),
        "integrated_delta_charge_e": float(planar.mean() * volume),
    }
