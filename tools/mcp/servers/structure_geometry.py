"""Periodic adsorption geometry and distance summaries."""

from __future__ import annotations

import hashlib
import json
import math
from itertools import pairwise

from chem_mcp_shared import JsonDict

from servers.structure_poscar import frac_to_cart


def _adsorption_geometry_digest(structure: JsonDict, fractional: list[list[float]]) -> str:
    # Use the same precision for a preview and a recentered POSCAR read-back.
    identity = {
        "ordered_elements": structure["atom_symbols"],
        "lattice_angstrom": [
            [round(value, 12) or 0.0 for value in row] for row in structure["lattice"]
        ],
        "fractional": [[round(value, 12) or 0.0 for value in row] for row in fractional],
        "selective_flags": structure["selective_flags"],
    }
    serialized = json.dumps(identity, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def adsorption_periodic_representation(
    structure: JsonDict, adsorbate_indices: list[int]
) -> JsonDict:
    fractional = structure["fractional"]
    axis_summaries = {}
    shifts = [0.0, 0.0, 0.0]
    for axis, name in ((0, "x"), (1, "y")):
        values = [float(fractional[index][axis]) for index in adsorbate_indices]
        wrapped = sorted(value % 1.0 for value in values)
        gaps = [second - first for first, second in pairwise(wrapped)]
        gaps.append(1.0 + wrapped[0] - wrapped[-1])
        largest_gap_index = max(range(len(gaps)), key=gaps.__getitem__)
        arc_start = wrapped[(largest_gap_index + 1) % len(wrapped)]
        arc_width = max(0.0, 1.0 - gaps[largest_gap_index])
        center = (arc_start + arc_width / 2.0) % 1.0
        raw_span = max(values) - min(values)
        wrapped_span = wrapped[-1] - wrapped[0]
        display_span = max(raw_span, wrapped_span)
        crosses_boundary = display_span > 0.5 and arc_width + 1e-8 < display_span
        shift = (0.5 - center) % 1.0 if crosses_boundary else 0.0
        if shift > 0.5:
            shift -= 1.0
        shifts[axis] = shift
        axis_summaries[name] = {
            "raw_fractional_span": raw_span,
            "wrapped_fractional_span": wrapped_span,
            "minimum_periodic_span": arc_width,
            "crosses_cell_boundary": crosses_boundary,
            "whole_system_translation_fractional": shift,
            "center_after_translation_fractional": (center + shift) % 1.0,
            "continuous_inside_cell_after_translation": arc_width < 1.0 - 1e-8,
        }
    translated_preview = [
        [
            (coordinate[0] + shifts[0]) % 1.0,
            (coordinate[1] + shifts[1]) % 1.0,
            coordinate[2],
        ]
        for coordinate in fractional
    ]
    needs_review = any(item["crosses_cell_boundary"] for item in axis_summaries.values())
    return {
        "status": "review" if needs_review else "ok",
        "in_plane_axes": axis_summaries,
        "whole_system_translation_fractional": shifts,
        "whole_system_fractional_preview": translated_preview,
        "transform_review": {
            "schema_version": "chem.compute.vasp.adsorption-periodic-review.v1",
            "source_poscar_sha256": structure["source_poscar_sha256"],
            "source_geometry_sha256": _adsorption_geometry_digest(structure, fractional),
            "preview_geometry_sha256": _adsorption_geometry_digest(structure, translated_preview),
            "translation_cartesian_angstrom": frac_to_cart(shifts, structure["lattice"]),
        },
        "preserves_relative_geometry": True,
        "z_coordinates_unchanged": True,
        "writes_structure": False,
    }


def adsorption_vertical_layout(
    structure: JsonDict, adsorbate_indices: list[int], slab_indices: list[int]
) -> JsonDict:
    fractional = structure["fractional"]
    lattice = structure["lattice"]
    slab_z = [fractional[index][2] for index in slab_indices]
    adsorbate_z = [fractional[index][2] for index in adsorbate_indices]
    a, b, c = lattice
    cross_ab = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    area_ab = math.sqrt(sum(value * value for value in cross_ab))
    cell_volume = abs(
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    c_height = cell_volume / area_ab if area_ab > 1e-12 else None
    highest_z = max(fractional[index][2] for index in range(len(fractional)))
    vacuum_above = (1.0 - highest_z) * c_height if c_height is not None else None
    above = min(adsorbate_z) > max(slab_z)
    reasons = []
    if not above:
        reasons.append("adsorbate_not_above_substrate_z")
    if highest_z > 1.0 + 1e-8 or highest_z < -1e-8:
        reasons.append("highest_atom_outside_cell_z_range")
    return {
        "status": "review" if reasons else "ok",
        "slab_fractional_z_range": [min(slab_z), max(slab_z)],
        "adsorbate_fractional_z_range": [min(adsorbate_z), max(adsorbate_z)],
        "adsorbate_above_substrate_z": above,
        "highest_atom_fractional_z": highest_z,
        "cell_c_height_angstrom": c_height,
        "vacuum_above_highest_atom_angstrom": vacuum_above,
        "review_reasons": reasons,
        "z_geometry_modified": False,
    }


def adsorption_key_bond_lengths(
    structure: JsonDict, adsorbate_indices: list[int], raw_pairs: object
) -> tuple[list[JsonDict] | None, list[str]]:
    if raw_pairs is None:
        return None, []
    if not isinstance(raw_pairs, list):
        return None, ["adsorbate_bond_pairs_invalid"]
    adsorbate_set = set(adsorbate_indices)
    lengths = []
    problems = []
    seen: set[tuple[int, int]] = set()
    for pair in raw_pairs:
        if (
            not isinstance(pair, (list, tuple))
            or len(pair) != 2
            or any(type(index) is not int for index in pair)
        ):
            problems.append("adsorbate_bond_pairs_invalid")
            continue
        first, second = pair
        normalized = tuple(sorted((first, second)))
        if first == second or not set(normalized).issubset(adsorbate_set):
            problems.append("adsorbate_bond_pair_outside_adsorbate_indices")
            continue
        if normalized in seen:
            problems.append("adsorbate_bond_pairs_duplicate")
            continue
        seen.add(normalized)
        lengths.append(
            {
                "indices": [first, second],
                "elements": [structure["atom_symbols"][first], structure["atom_symbols"][second]],
                "distance_angstrom": minimum_in_plane_image_distance(structure, first, second),
            }
        )
    return lengths, list(dict.fromkeys(problems))


def minimum_in_plane_image_distance(
    structure: JsonDict, first_index: int, second_index: int
) -> float:
    first = structure["fractional"][first_index]
    second = structure["fractional"][second_index]
    fractional_delta = [second[axis] - first[axis] for axis in range(3)]
    lattice = structure["lattice"]
    base_shift_a = -round(fractional_delta[0])
    base_shift_b = -round(fractional_delta[1])
    return min(
        math.sqrt(
            sum(
                (
                    (fractional_delta[0] + shift_a) * lattice[0][axis]
                    + (fractional_delta[1] + shift_b) * lattice[1][axis]
                    + fractional_delta[2] * lattice[2][axis]
                )
                ** 2
                for axis in range(3)
            )
        )
        for shift_a in (base_shift_a - 1, base_shift_a, base_shift_a + 1)
        for shift_b in (base_shift_b - 1, base_shift_b, base_shift_b + 1)
    )


def adsorption_height_summary(
    structure: JsonDict, adsorbate_indices: list[int], slab_indices: list[int]
) -> JsonDict:
    cartesian = structure["cartesian"]
    if not adsorbate_indices or not slab_indices:
        return {"min_height_above_slab": None, "max_slab_z": None, "min_adsorbate_z": None}
    max_slab_z = max(cartesian[index][2] for index in slab_indices)
    min_adsorbate_z = min(cartesian[index][2] for index in adsorbate_indices)
    return {
        "max_slab_z": max_slab_z,
        "min_adsorbate_z": min_adsorbate_z,
        "min_height_above_slab": min_adsorbate_z - max_slab_z,
    }


def nearest_adsorbate_slab_distance(
    structure: JsonDict, adsorbate_indices: list[int], slab_indices: list[int]
) -> float | None:
    if not adsorbate_indices or not slab_indices:
        return None
    nearest = None
    for ads_index in adsorbate_indices:
        for slab_index in slab_indices:
            distance = minimum_in_plane_image_distance(structure, ads_index, slab_index)
            nearest = distance if nearest is None else min(nearest, distance)
    return nearest


def slab_vacuum_thickness(structure: JsonDict) -> float | None:
    cartesian = structure["cartesian"]
    if not cartesian:
        return None
    c_length = math.sqrt(sum(value * value for value in structure["lattice"][2]))
    z_values = [coord[2] for coord in cartesian]
    return c_length - (max(z_values) - min(z_values))


def selective_dynamics_summary(structure: JsonDict, fixed_layer_indices: list[int]) -> JsonDict:
    flags = structure.get("selective_flags") or []
    unfixed = []
    for index in fixed_layer_indices:
        if index < 0 or index >= len(flags) or any(flags[index]):
            unfixed.append(index)
    actual_fixed = (
        [index for index, atom_flags in enumerate(flags) if not any(atom_flags)]
        if structure.get("selective_dynamics")
        else []
    )
    expected_fixed = sorted(set(fixed_layer_indices))
    unexpected_fixed = sorted(set(actual_fixed) - set(expected_fixed))
    return {
        "selective_dynamics": bool(structure.get("selective_dynamics")),
        "fixed_layer_indices": fixed_layer_indices,
        "actual_fixed_indices": actual_fixed,
        "unfixed_requested_indices": unfixed,
        "unexpected_fixed_indices": unexpected_fixed,
        "exact_fixed_mask": actual_fixed == expected_fixed,
    }


def min_lateral_image_distance(structure: JsonDict, adsorbate_indices: list[int]) -> float | None:
    if not adsorbate_indices:
        return None
    fractional = structure["fractional"]
    lattice = structure["lattice"]
    min_distance: float | None = None
    for index in adsorbate_indices:
        frac = fractional[index]
        for shift_a, shift_b in [
            (-1, 0),
            (1, 0),
            (0, -1),
            (0, 1),
            (-1, -1),
            (1, 1),
            (-1, 1),
            (1, -1),
        ]:
            shifted = [frac[0] + shift_a, frac[1] + shift_b, frac[2]]
            delta = [
                (shifted[0] - frac[0]) * lattice[0][axis] + shift_b * lattice[1][axis]
                for axis in range(3)
            ]
            distance = math.sqrt(sum(value * value for value in delta))
            min_distance = distance if min_distance is None else min(min_distance, distance)
    return min_distance
