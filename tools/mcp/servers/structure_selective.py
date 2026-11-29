"""Explicit selective dynamics policy and readback validation."""

from __future__ import annotations

import math
import re

from chem_mcp_shared import JsonDict

from servers.structure_surface_identity import infer_slab_layers


def resolve_selective_dynamics_policy(structure: JsonDict, raw_policy: object) -> JsonDict:
    """Resolve role-grouped atom constraints without inferring roles from height."""
    policy, errors = normalize_selective_dynamics_policy(raw_policy, len(structure["atom_symbols"]))
    if errors:
        return {"status": "BLOCK", "blockers": errors}

    atom_count = len(structure["atom_symbols"])
    flags = [[True, True, True] for _ in range(atom_count)]
    group_summaries = []
    group_fixed_indices = {}
    for group in policy["groups"]:
        indices = group["indices"]
        constraint = group["constraint"]
        fixed_indices = set(indices)
        detected_layer_count = None
        if constraint == "bottom_layers":
            try:
                surface = infer_slab_layers(
                    structure,
                    indices,
                    tolerance_angstrom=policy["layer_tolerance_angstrom"],
                )
            except ValueError as exc:
                return {
                    "status": "BLOCK",
                    "blockers": ["selective_dynamics_layer_detection_failed"],
                    "details": {"group": group["name"], "reason": str(exc)},
                }
            layers = surface["layers"]
            detected_layer_count = len(layers)
            requested_layers = group["layer_count"]
            if requested_layers > detected_layer_count:
                return {
                    "status": "BLOCK",
                    "blockers": ["selective_dynamics_layer_count_exceeds_detected"],
                    "details": {
                        "group": group["name"],
                        "requested_layer_count": requested_layers,
                        "detected_layer_count": detected_layer_count,
                    },
                }
            fixed_indices = {
                atom_index
                for layer in layers[:requested_layers]
                for atom_index in layer["source_atom_indices"]
            }
        elif constraint == "z_range":
            lower = group["z_min"]
            upper = group["z_max"]
            selected = {
                index
                for index, coordinate in enumerate(structure["cartesian"])
                if lower <= coordinate[2] <= upper
            }
            if not selected or not selected.issubset(set(indices)):
                return {
                    "status": "BLOCK",
                    "blockers": ["selective_dynamics_z_range_group_mismatch"],
                    "details": {"group": group["name"]},
                }
            fixed_indices = selected
        elif constraint == "mobile":
            fixed_indices = set()
        for atom_index in fixed_indices:
            flags[atom_index] = [False, False, False]
        group_fixed_indices[group["name"]] = sorted(fixed_indices)
        group_summaries.append(
            {
                "name": group["name"],
                "role": group["role"],
                "constraint": constraint,
                "vaspkit_task_code": {
                    "bottom_layers": "402",
                    "z_range": "402",
                    "fixed": "402",
                }.get(constraint),
                "vaspkit_mode": {
                    "fixed": "1",
                    "bottom_layers": "2",
                    "z_range": "3",
                }.get(constraint),
                "atom_count": len(indices),
                "fixed_atom_count": len(fixed_indices),
                "mobile_atom_count": len(indices) - len(fixed_indices),
                **(
                    {"z_min": group["z_min"], "z_max": group["z_max"]}
                    if constraint == "z_range"
                    else {}
                ),
                **(
                    {
                        "requested_layer_count": group["layer_count"],
                        "detected_layer_count": detected_layer_count,
                    }
                    if constraint == "bottom_layers"
                    else {}
                ),
            }
        )
    fixed_indices = [index for index, row in enumerate(flags) if not any(row)]
    fixed_index_set = set(fixed_indices)
    return {
        "status": "PASS",
        "expected_flags": flags,
        "expected_fixed_indices": fixed_indices,
        "group_fixed_indices": group_fixed_indices,
        "summary": {
            "policy_version": "chem.vasp.selective_dynamics_policy.v1",
            "atom_count": atom_count,
            "fixed_atom_count": len(fixed_indices),
            "mobile_atom_count": atom_count - len(fixed_indices),
            "adsorbate_atom_count": sum(
                len(group["indices"]) for group in policy["groups"] if group["role"] == "adsorbate"
            ),
            "adsorbate_fixed_atom_count": sum(
                len(set(group["indices"]) & fixed_index_set)
                for group in policy["groups"]
                if group["role"] == "adsorbate"
            ),
            "groups": group_summaries,
            "layer_tolerance_angstrom": policy["layer_tolerance_angstrom"],
            "c_lattice_length_angstrom": math.sqrt(
                sum(value * value for value in structure["lattice"][2])
            ),
        },
        "blockers": [],
    }


def audit_selective_dynamics_policy(structure: JsonDict, raw_policy: object) -> JsonDict:
    resolved = resolve_selective_dynamics_policy(structure, raw_policy)
    if resolved["status"] != "PASS":
        return resolved
    expected = resolved["expected_flags"]
    actual = structure.get("selective_flags") or []
    if not structure.get("selective_dynamics"):
        actual = [[True, True, True] for _ in expected]
    mixed_indices = [
        index for index, row in enumerate(actual) if len(row) != 3 or len(set(row)) > 1
    ]
    mismatches = [
        index
        for index, (expected_row, actual_row) in enumerate(zip(expected, actual, strict=False))
        if expected_row != actual_row
    ]
    if len(actual) != len(expected):
        mismatches.extend(range(min(len(actual), len(expected)), max(len(actual), len(expected))))
    actual_fixed_count = sum(1 for row in actual if len(row) == 3 and not any(row))
    blockers = []
    if mixed_indices:
        blockers.append("selective_dynamics_policy_partial_atom_constraints")
    if mismatches:
        blockers.append("selective_dynamics_policy_mask_mismatch")
    summary = {
        **resolved["summary"],
        "actual_fixed_atom_count": actual_fixed_count,
        "mismatch_atom_count": len(set(mismatches)),
        "partial_constraint_atom_count": len(mixed_indices),
        "mismatch_indices_preview": sorted(set(mismatches))[:16],
        "mismatch_indices_truncated": len(set(mismatches)) > 16,
        "match": not blockers,
    }
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": summary,
        "blockers": blockers,
    }


def normalize_selective_dynamics_policy(
    raw_policy: object, atom_count: int
) -> tuple[JsonDict, list[str]]:
    if not isinstance(raw_policy, dict) or set(raw_policy) - {
        "groups",
        "layer_tolerance_angstrom",
    }:
        return {}, ["selective_dynamics_policy_invalid"]
    raw_groups = raw_policy.get("groups")
    if not isinstance(raw_groups, list) or not raw_groups:
        return {}, ["selective_dynamics_policy_groups_required"]
    try:
        tolerance = float(raw_policy.get("layer_tolerance_angstrom", 0.35))
    except (TypeError, ValueError):
        return {}, ["selective_dynamics_policy_layer_tolerance_invalid"]
    if not math.isfinite(tolerance) or tolerance <= 0:
        return {}, ["selective_dynamics_policy_layer_tolerance_invalid"]
    groups = []
    seen_names = set()
    assigned_indices = set()
    for raw_group in raw_groups:
        if not isinstance(raw_group, dict) or set(raw_group) - {
            "name",
            "role",
            "indices",
            "constraint",
            "layer_count",
            "z_min",
            "z_max",
        }:
            return {}, ["selective_dynamics_policy_group_invalid"]
        name = raw_group.get("name")
        role = raw_group.get("role")
        indices = raw_group.get("indices")
        constraint = raw_group.get("constraint")
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", name)
            or name in seen_names
            or not isinstance(indices, list)
            or not indices
            or any(type(index) is not int or not 0 <= index < atom_count for index in indices)
            or len(indices) != len(set(indices))
            or not isinstance(role, str)
            or role not in {"support", "catalyst_particle", "active_site", "adsorbate", "other"}
            or not isinstance(constraint, str)
            or constraint not in {"fixed", "mobile", "bottom_layers", "z_range"}
        ):
            return {}, ["selective_dynamics_policy_group_invalid"]
        if assigned_indices.intersection(indices):
            return {}, ["selective_dynamics_policy_group_overlap"]
        layer_count = raw_group.get("layer_count")
        if constraint == "bottom_layers":
            if type(layer_count) is not int or layer_count < 1:
                return {}, ["selective_dynamics_policy_layer_count_invalid"]
        elif layer_count is not None:
            return {}, ["selective_dynamics_policy_unexpected_layer_count"]
        z_min = raw_group.get("z_min")
        z_max = raw_group.get("z_max")
        if constraint == "z_range":
            if (
                isinstance(z_min, bool)
                or not isinstance(z_min, (int, float))
                or not math.isfinite(z_min)
                or isinstance(z_max, bool)
                or not isinstance(z_max, (int, float))
                or not math.isfinite(z_max)
                or z_min >= z_max
            ):
                return {}, ["selective_dynamics_policy_z_range_invalid"]
        elif z_min is not None or z_max is not None:
            return {}, ["selective_dynamics_policy_unexpected_z_range"]
        seen_names.add(name)
        assigned_indices.update(indices)
        groups.append(
            {
                "name": name,
                "role": role,
                "indices": list(indices),
                "constraint": constraint,
                **({"layer_count": layer_count} if layer_count is not None else {}),
                **(
                    {"z_min": float(z_min), "z_max": float(z_max)}
                    if constraint == "z_range"
                    else {}
                ),
            }
        )
    if assigned_indices != set(range(atom_count)):
        return {}, ["selective_dynamics_policy_atom_partition_incomplete"]
    return {"groups": groups, "layer_tolerance_angstrom": tolerance}, []
