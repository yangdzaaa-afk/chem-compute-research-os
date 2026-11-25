"""Collinear MAGMOM seeds from the teacher-authorized MAGMOM.py lookup table."""

from __future__ import annotations

import csv
import math
from collections import deque
from collections.abc import Sequence
from importlib.resources import files
from itertools import combinations
from pathlib import Path
from typing import Any

_TABLE = "DFT+U-5-7.csv"
_TABLE_SHA256 = "16228fddc96a928459c340d4ea3ba2d6739829b73a2bf661a277e5b2e0e4b822"


def element_table_magmom(symbols: Sequence[str], counts: Sequence[int]) -> dict[str, Any]:
    with files("chem_compute_vasp").joinpath(_TABLE).open(encoding="gbk", newline="") as stream:
        rows = csv.DictReader(stream)
        moments: dict[str, str] = {}
        for row in rows:
            for symbol in row["元素"].split():
                moments.setdefault(symbol, row["MAGMOM"].strip())

    source = {"source": _TABLE, "sha256": _TABLE_SHA256, "requires_review": True}
    if not symbols or len(symbols) != len(counts):
        return {"status": "unavailable", "reason": "poscar_element_counts_unavailable", **source}
    missing = sorted({symbol for symbol in symbols if not moments.get(symbol)})
    if missing:
        return {"status": "unavailable", "missing_elements": missing, **source}
    recommended = " ".join(
        f"{count}*{moments[symbol]}" for symbol, count in zip(symbols, counts, strict=True)
    )
    return {"status": "candidate", "recommended": recommended, "spin_mode": "collinear", **source}


def magnetic_candidate(name: str, values: list[float]) -> dict[str, Any]:
    return {
        "name": name,
        "requires_review": True,
        "moments_mu_b": values,
        "incar_overrides": {"ISPIN": 2, "MAGMOM": " ".join(f"{value:.8g}" for value in values)},
    }


def wyckoff_magnetic_candidates(
    structure_path: Path,
    group_moments: dict[str, float],
    *,
    symprec: float = 0.01,
) -> dict[str, Any]:
    """Group by element and Wyckoff letter and flip signs as in magmom_auto.py."""
    from pymatgen.io.vasp.inputs import Poscar
    from pymatgen.symmetry.analyzer import SpacegroupAnalyzer

    if not math.isfinite(symprec) or symprec <= 0:
        raise ValueError("symprec_must_be_positive")
    structure = Poscar.from_file(structure_path, check_for_potcar=False).structure
    dataset = SpacegroupAnalyzer(structure, symprec=symprec).get_symmetry_dataset()
    if dataset is None:
        raise ValueError("wyckoff_symmetry_dataset_unavailable")
    groups: dict[str, list[int]] = {}
    for index, (site, letter) in enumerate(zip(structure, dataset.wyckoffs, strict=True)):
        groups.setdefault(f"{site.species_string}_{letter}", []).append(index)
    unknown = sorted(set(group_moments) - groups.keys())
    if unknown or any(not math.isfinite(value) or value <= 0 for value in group_moments.values()):
        raise ValueError(f"invalid_magnetic_group_moments: unknown_groups={unknown}")

    participating = sorted(group_moments)
    base = [0.0] * len(structure)
    for group in participating:
        for index in groups[group]:
            base[index] = float(group_moments[group])
    candidates = [magnetic_candidate("FM_all", base)] if participating else []
    for count in (1, 2):
        if count >= len(participating):
            continue
        for reversed_groups in combinations(participating, count):
            values = base.copy()
            for group in reversed_groups:
                for index in groups[group]:
                    values[index] *= -1
            candidates.append(magnetic_candidate("AFM_" + "_".join(reversed_groups), values))
    for group in participating:
        if len(groups[group]) > 1:
            values = base.copy()
            for index in groups[group][1::2]:
                values[index] *= -1
            candidates.append(magnetic_candidate(f"AFM_internal_{group}", values))
    return {
        "status": "candidate" if candidates else "groups_detected",
        "method": "magmom_auto.wyckoff_collinear.v1",
        "symprec_angstrom": symprec,
        "groups": groups,
        "index_base": 0,
        "candidates": candidates,
    }


def read_collinear_site_moments(workdir: Path) -> dict[str, Any]:
    """Return the final per-site OUTCAR magnetization with its ordered species."""
    from pymatgen.io.vasp.inputs import Incar, Poscar
    from pymatgen.io.vasp.outputs import Outcar

    structure_path = next(
        (workdir / name for name in ("CONTCAR", "CONTCAR-", "POSCAR")
         if (workdir / name).is_file() and (workdir / name).stat().st_size),
        workdir / "POSCAR",
    )
    outcar_path = workdir / "OUTCAR"
    if not outcar_path.is_file():
        outcar_path = workdir / "OUTCAR-"
    settings = Incar.from_file(workdir / "INCAR") if (workdir / "INCAR").is_file() else {}
    if settings.get("LSORBIT") or settings.get("LNONCOLLINEAR"):
        raise ValueError("collinear_site_moments_required")
    structure = Poscar.from_file(structure_path, check_for_potcar=False).structure
    raw = Outcar(outcar_path).magnetization
    moments = [float(row["tot"]) for row in raw]
    if len(moments) != len(structure) or not all(map(math.isfinite, moments)):
        raise ValueError("complete_site_magnetization_table_required")
    initial = settings.get("MAGMOM")
    return {
        "outcar": str(outcar_path),
        "structure": str(structure_path),
        "initial_magmom": initial if isinstance(initial, list) and len(initial) == len(structure) else None,
        "species": [site.species_string for site in structure],
        "moments_mu_b": moments,
        "index_base": 0,
    }


def inherit_collinear_moments(
    structure_path: Path,
    bulk_workdir: Path,
    bulk_site_map: list[int | None],
    *,
    scale: float = 1.2,
    unmapped_moments: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Propagate the supplied bulk-site correspondence in target POSCAR order."""
    from pymatgen.io.vasp.inputs import Poscar

    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("magnetic_inheritance_scale_must_be_positive")
    structure = Poscar.from_file(structure_path, check_for_potcar=False).structure
    if len(bulk_site_map) != len(structure) or all(index is None for index in bulk_site_map):
        raise ValueError("bulk_site_map_requires_one_entry_per_target_atom_and_a_mapped_site")
    bulk = read_collinear_site_moments(bulk_workdir)
    defaults = unmapped_moments or {}
    moments = []
    for site, index in zip(structure, bulk_site_map, strict=True):
        element = site.species_string
        if index is None:
            value = defaults.get(element, 0.0)
        else:
            if not 0 <= index < len(bulk["species"]) or bulk["species"][index] != element:
                raise ValueError("bulk_site_map_species_or_index_mismatch")
            value = scale * bulk["moments_mu_b"][index]
        if not math.isfinite(value):
            raise ValueError("nonfinite_inherited_moment")
        moments.append(value)
    return {
        "status": "candidate",
        "method": "collinear_bulk_site_mapping.v1",
        "source_outcar": bulk["outcar"],
        "source_structure": bulk["structure"],
        "scale": scale,
        "index_base": 0,
        "bulk_site_map": bulk_site_map,
        "candidates": [magnetic_candidate("inherited_bulk", moments)],
    }


def propagate_bulk_afm_candidate(
    structure_path: Path,
    bulk_workdir: Path,
    anchors: dict[str, int],
    *,
    tolerance: float = 0.25,
    scale: float = 1.2,
    excluded_indices: Sequence[int] = (),
) -> dict[str, Any]:
    """Adapt analyze_afm_pairs and propagate_afm from zwyang's magmom_auto.py."""
    from pymatgen.io.vasp.inputs import Poscar

    if not math.isfinite(tolerance) or tolerance <= 0 or not math.isfinite(scale) or scale <= 0:
        raise ValueError("positive_finite_afm_tolerance_and_scale_required")
    target = Poscar.from_file(structure_path, check_for_potcar=False).structure
    state = read_collinear_site_moments(bulk_workdir)
    bulk = Poscar.from_file(state["structure"], check_for_potcar=False).structure
    reference_moments = state["moments_mu_b"]
    excluded = set(excluded_indices)
    if not anchors or any(index < 0 or index >= len(target) for index in excluded):
        raise ValueError("afm_anchors_and_valid_excluded_indices_required")
    diagnostics = {}
    moments = [0.0] * len(target)
    unresolved = False
    for element, anchor in anchors.items():
        indices = [
            i for i, site in enumerate(target) if site.species_string == element and i not in excluded
        ]
        if anchor not in indices:
            raise ValueError(f"invalid_afm_anchor:{element}")
        bulk_indices = [i for i, symbol in enumerate(state["species"]) if symbol == element]
        opposite_pairs = [
            bulk.get_distance(i, j)
            for i, j in combinations(bulk_indices, 2) if reference_moments[i] * reference_moments[j] < 0
        ]
        if not opposite_pairs:
            raise ValueError(f"bulk_opposite_sign_pair_required:{element}")
        distance = min(opposite_pairs)
        adjacent: dict[int, list[int]] = {i: [] for i in indices}
        for i, j in combinations(indices, 2):
            if abs(target.get_distance(i, j) - distance) < tolerance:
                adjacent[i].append(j)
                adjacent[j].append(i)
        signs = {anchor: 1}
        queue = deque([anchor])
        conflicts = set()
        while queue:
            i = queue.popleft()
            for j in adjacent[i]:
                expected = -signs[i]
                if j not in signs:
                    signs[j] = expected
                    queue.append(j)
                elif signs[j] != expected:
                    conflicts.add(tuple(sorted((i, j))))
        unassigned = sorted(set(indices) - signs.keys())
        magnitude = scale * max(abs(reference_moments[i]) for i in bulk_indices)
        if not math.isfinite(magnitude):
            raise ValueError(f"nonfinite_afm_moment:{element}")
        for i, sign in signs.items():
            moments[i] = sign * magnitude
        unresolved |= bool(conflicts or unassigned)
        diagnostics[element] = {
            "bulk_pair_distance_angstrom": float(distance),
            "anchor_index": anchor,
            "conflicting_pairs": [list(pair) for pair in sorted(conflicts)],
            "unassigned_indices": unassigned,
        }
    return {
        "status": "unresolved" if unresolved else "candidate",
        "method": "magmom_auto.distance_afm_collinear.v1",
        "source_outcar": state["outcar"],
        "index_base": 0,
        "elements": diagnostics,
        "candidates": [] if unresolved else [magnetic_candidate("distance_afm", moments)],
    }
