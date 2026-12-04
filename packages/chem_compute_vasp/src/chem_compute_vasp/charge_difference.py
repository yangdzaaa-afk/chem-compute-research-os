"""Planar average of the total charge difference used by zwyang's chgdiff-auto."""

from __future__ import annotations

import math
import re
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from typing import Any


def planar_charge_difference(
    system_path: Path,
    slab_path: Path,
    adsorbate_path: Path,
    *,
    volume_output: Path | None = None,
) -> dict[str, Any]:
    import numpy as np
    from pymatgen.io.vasp.outputs import Chgcar

    system, slab, adsorbate = (
        Chgcar.from_file(str(path)) for path in (system_path, slab_path, adsorbate_path)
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
    if volume_output is not None:
        from pymatgen.io.vasp.inputs import Poscar

        difference = total - slab.data["total"] - adsorbate.data["total"]
        if not np.isfinite(difference).all():
            raise ValueError("nonfinite_charge_difference_volume")
        poscar = Poscar(system.structure, comment="CHGDIFF: system - slab - adsorbate")
        with TemporaryDirectory(prefix="chgdiff-", dir=volume_output.parent) as temporary:
            staging = Path(temporary) / "CHGDIFF"
            Chgcar(poscar, {"total": difference}).write_file(staging)
            with staging.open("rb") as source:
                destination = volume_output.open("xb")
                try:
                    with destination:
                        copyfileobj(source, destination)
                except BaseException:
                    volume_output.unlink(missing_ok=True)
                    raise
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
        **({"total_density_artifact": str(volume_output)} if volume_output else {}),
    }


def charge_difference_fragment_plan(
    system_path: Path,
    adsorbate_indices: list[int],
    *,
    fft_grid: tuple[int, int, int] | None = None,
) -> dict[str, Any]:
    """Split the exact density-reference structure without relaxing either fragment."""
    from pymatgen.io.vasp.inputs import Poscar
    from pymatgen.io.vasp.outputs import Chgcar

    if fft_grid is None:
        parent = Chgcar.from_file(str(system_path))
        poscar = parent.poscar
        mesh = tuple(map(int, parent.data["total"].shape))
    else:
        poscar = Poscar.from_file(system_path, check_for_potcar=False)
        mesh = fft_grid
    structure = poscar.structure
    selected = set(adsorbate_indices)
    n_atoms = len(structure)
    if (
        not 0 < len(selected) < n_atoms or len(selected) != len(adsorbate_indices)
        or min(selected) < 0 or max(selected) >= n_atoms
    ):
        raise ValueError("charge_fragment_requires_unique_zero_based_adsorbate_indices")
    if len(mesh) != 3 or min(mesh) <= 0:
        raise ValueError("invalid_charge_grid")
    settings = {
        "IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2, "LCHARG": True, "ISYM": -1,
        **dict(zip(("NGXF", "NGYF", "NGZF"), mesh, strict=True)),
    }
    fragments = {}
    partitions: tuple[tuple[str, list[int]], ...] = (
        ("slab", sorted(set(range(n_atoms)) - selected)),
        ("adsorbate", sorted(selected)),
    )
    if fft_grid is not None:
        partitions = (("system", list(range(n_atoms))), *partitions)
    for role, keep in partitions:
        subset = type(structure).from_sites([structure[index] for index in keep])
        fragment_poscar = Poscar(subset, comment=f"CHGDIFF {role} in the parent cell")
        fragments[role] = {
            "source_atom_indices": keep,
            "species_order": fragment_poscar.site_symbols,
            "poscar": fragment_poscar.get_str(),
        }
    return {
        "status": "planned",
        "method": "chgdiff_auto.fixed_parent_geometry.v1",
        "parent_structure_file" if fft_grid is not None else "parent_chgcar": str(system_path),
        "parent_species_order": poscar.site_symbols,
        "parent_species_counts": poscar.natoms,
        "index_base": 0,
        "incar_overrides": settings,
        "vacuum_review": charge_difference_vacuum_review(structure),
        "fragments": fragments,
    }


def charge_difference_vacuum_review(structure: Any) -> dict[str, Any]:
    """Use the site script's maximum periodic gap rule for a geometry review."""
    import numpy as np

    widths = {}
    for axis, label in enumerate("abc"):
        fractional = np.sort(structure.frac_coords[:, axis] % 1.0)
        gaps = np.diff(np.r_[fractional, fractional[0] + 1.0])
        widths[label] = float(gaps.max() * structure.lattice.abc[axis])
    candidates = [axis for axis, width in widths.items() if width > 10.0]
    return {
        "method": "chgdiff_auto.periodic_axis_gap.v1",
        "threshold_angstrom": 10.0,
        "axis_gaps_angstrom": widths,
        "candidate_axes": candidates,
        "unique_candidate_idipol": "abc".index(candidates[0]) + 1 if len(candidates) == 1 else None,
        "status": "review",
    }


def charge_difference_nbands_review(outcar: Path, *, explicit_nbands: bool) -> dict[str, Any]:
    """Apply the site NBANDS heuristic when the referenced OUTCAR supplies its inputs."""
    patterns = {
        "NBANDS": re.compile(r"\bNBANDS\s*=\s*(\d+)"),
        "NELECT": re.compile(r"\bNELECT\s*=\s*(\d+(?:\.\d*)?)"),
        "NIONS": re.compile(r"\bNIONS\s*=\s*(\d+)"),
    }
    observed: dict[str, str] = {}
    with outcar.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            for key, pattern in patterns.items():
                if key not in observed and (match := pattern.search(line)):
                    observed[key] = match[1]
            if len(observed) == len(patterns):
                break
    if len(observed) != len(patterns):
        return {"status": "insufficient_evidence", "observed": observed}
    base = (
        math.ceil(float(observed["NELECT"]) / 2 + int(observed["NIONS"]) / 2)
        if explicit_nbands else int(observed["NBANDS"])
    )
    return {
        "status": "review", "method": "chgdiff_auto.nbands_multiplier.v1",
        "observed": observed, "explicit_parent_nbands": explicit_nbands,
        "baseline": base, "multiplier": 1.6, "recommended_nbands": math.ceil(base * 1.6),
    }


def charge_difference_fragment_inputs(
    plan: dict[str, Any], reference: Path,
) -> dict[str, dict[str, bytes]]:
    """Render neutral static fragments using the density reference's local input files."""
    from pymatgen.io.vasp.inputs import Incar, Potcar

    parent_order = plan["parent_species_order"]
    parent_counts = plan["parent_species_counts"]
    potentials = Potcar.from_file(str(reference / "POTCAR"))
    if len(set(parent_order)) != len(parent_order) or parent_order != [p.element for p in potentials]:
        raise ValueError("charge_reference_requires_matching_unique_paw_species_order")
    incar = Incar.from_file(reference / "INCAR")
    if "ENCUT" not in incar:
        raise ValueError("charge_reference_requires_explicit_encut")
    if (incar.get("LDIPOL") or incar.get("IDIPOL")) and "DIPOL" not in incar:
        raise ValueError("charge_reference_requires_explicit_dipole_center")
    if any(tag in incar for tag in ("FERWE", "FERDO", "NUPDOWN", "M_CONSTR", "I_CONSTRAINED_M")):
        raise ValueError("charge_reference_requires_unconstrained_fragment_occupations_and_moments")
    if "NELECT" in incar:
        neutral = sum(n * p.nelectrons for n, p in zip(parent_counts, potentials, strict=True))
        if not math.isclose(float(incar.pop("NELECT")), neutral, rel_tol=0, abs_tol=1e-6):
            raise ValueError("charge_reference_requires_neutral_electron_count")

    kpoints = reference / "KPOINTS"
    shared_files = {"KPOINTS": kpoints.read_bytes()} if kpoints.is_file() else {}
    if not shared_files and "KSPACING" not in incar:
        raise ValueError("charge_reference_requires_kpoints_or_kspacing")

    bundles = {}
    atom_count = sum(parent_counts)
    for role, fragment in plan["fragments"].items():
        species_slots = [parent_order.index(symbol) for symbol in fragment["species_order"]]
        settings = incar.copy()
        settings.update(plan["incar_overrides"])
        for tag in ("LDAUL", "LDAUU", "LDAUJ", "ROPT"):
            if tag in settings:
                values = settings[tag]
                if not isinstance(values, list) or len(values) != len(parent_order):
                    raise ValueError(f"charge_reference_species_count_mismatch:{tag}")
                settings[tag] = [values[slot] for slot in species_slots]
        if "MAGMOM" in settings:
            moments = settings["MAGMOM"]
            if not isinstance(moments, list) or len(moments) != atom_count:
                raise ValueError("charge_reference_magmom_count_mismatch")
            settings["MAGMOM"] = [moments[index] for index in fragment["source_atom_indices"]]
        fragment_potcar = Potcar()
        fragment_potcar.extend(potentials[slot] for slot in species_slots)
        bundles[role] = {
            **shared_files,
            "INCAR": str(settings).encode(),
            "POSCAR": fragment["poscar"].encode(),
            "POTCAR": str(fragment_potcar).encode(),
        }
    return bundles
