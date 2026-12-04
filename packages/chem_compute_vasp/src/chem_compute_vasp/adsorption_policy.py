"""Project-specific adsorption admission, bound to exact input and rule bytes."""

from __future__ import annotations

import hashlib
import json
from itertools import combinations
from typing import Any, cast

import numpy as np
from ase.data import atomic_numbers, covalent_radii
from ase.geometry import find_mic
from pymatgen.io.vasp.inputs import Poscar


def assess_adsorption_policy(
    poscar: str, policy: dict[str, Any], *, parent_poscar: str | None = None, review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply only explicit project thresholds; no universal bond cutoff is inferred."""
    if not isinstance(policy, dict) or not str(policy.get("version") or "").strip():
        raise ValueError("adsorption_scientific_policy_version_required")
    digest = hashlib.sha256(
        json.dumps(policy, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    source_digest = hashlib.sha256(poscar.encode()).hexdigest()
    parsed = Poscar.from_str(poscar)
    structure = parsed.structure
    count = len(structure)
    symbols = [site.specie.symbol for site in structure]
    blockers: list[str] = []

    def indices(name: str, *, required: bool = False) -> list[int]:
        values = policy.get(name, [])
        if (
            not isinstance(values, list) or (required and not values)
            or any(type(i) is not int or not 0 <= i < count for i in values)
            or len(values) != len(set(values))
        ):
            raise ValueError("adsorption_scientific_policy_indices_invalid:" + name)
        return values

    adsorbate = indices("adsorbate_indices", required=True)
    slab = indices("slab_indices", required=True)
    anchors = indices("anchor_indices", required=True)
    fixed = indices("fixed_layer_indices")
    if set(adsorbate) & set(slab) or set(adsorbate + slab) != set(range(count)):
        blockers.append("adsorption_policy_atom_roles_not_partitioned")
    if not set(anchors) <= set(adsorbate):
        blockers.append("adsorption_policy_anchors_outside_adsorbate")
    if not set(fixed) <= set(slab):
        blockers.append("adsorption_policy_fixed_atoms_outside_substrate")
    allowed = policy.get("allowed_anchor_elements")
    if not isinstance(allowed, list) or not allowed or any(symbols[i] not in allowed for i in anchors):
        blockers.append("adsorption_policy_anchor_element_not_allowed")
    positions = np.asarray(structure.cart_coords)
    lattice = np.asarray(structure.lattice.matrix)

    def distance(first: int, second: int) -> float:
        _, value = cast(Any, find_mic)(positions[first] - positions[second], lattice, pbc=[True, True, False])
        return float(value)

    def positive(value: Any, name: str) -> float:
        if isinstance(value, bool):
            raise ValueError("adsorption_scientific_policy_threshold_invalid:" + name)
        number = float(value)
        if not np.isfinite(number) or number <= 0:
            raise ValueError("adsorption_scientific_policy_threshold_invalid:" + name)
        return number

    contact = policy.get("contact")
    if not isinstance(contact, dict) or not (set(contact) & {"max_distance_angstrom", "covalent_radius_scale"}):
        raise ValueError("adsorption_scientific_policy_contact_threshold_required")
    minimum = positive(contact["min_distance_angstrom"], "contact.min") if "min_distance_angstrom" in contact else 0.0
    maximum = positive(contact["max_distance_angstrom"], "contact.max") if "max_distance_angstrom" in contact else None
    scale = positive(contact["covalent_radius_scale"], "contact.scale") if "covalent_radius_scale" in contact else None
    contacts = []
    for first in adsorbate:
        for second in slab:
            limit = maximum
            if scale is not None:
                radii_limit = scale * (covalent_radii[atomic_numbers[symbols[first]]] + covalent_radii[atomic_numbers[symbols[second]]])
                limit = min(limit, radii_limit) if limit is not None else radii_limit
            value = distance(first, second)
            if value < minimum:
                blockers.append(f"adsorption_policy_contact_too_short:{first}:{second}")
            assert limit is not None
            if value <= limit:
                contacts.append({"adsorbate_index": first, "slab_index": second, "distance_angstrom": value, "maximum_angstrom": float(limit)})
                if first not in anchors:
                    blockers.append(f"adsorption_policy_disallowed_contact:{first}:{second}")
    bonded_anchors = {row["adsorbate_index"] for row in contacts}
    if not bonded_anchors.intersection(anchors):
        blockers.append("adsorption_policy_anchor_contact_missing")
    if contact.get("require_all_anchors") is True and not set(anchors) <= bonded_anchors:
        blockers.append("adsorption_policy_anchor_contact_incomplete")

    pairs = policy.get("bond_pairs", [])
    if not isinstance(pairs, list) or any(
        not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
        or any(type(i) is not int or i not in adsorbate for i in pair) for pair in pairs
    ):
        raise ValueError("adsorption_scientific_policy_bond_pairs_invalid")
    expected = {tuple(sorted(pair)) for pair in pairs}
    if len(expected) != len(pairs):
        raise ValueError("adsorption_scientific_policy_bond_pairs_duplicate")
    bond_scale = positive(policy["bond_radius_scale"], "bond_radius_scale") if "bond_radius_scale" in policy else None
    if expected and bond_scale is None:
        raise ValueError("adsorption_scientific_policy_bond_radius_scale_required")
    actual = set()
    if bond_scale is not None:
        for first, second in combinations(adsorbate, 2):
            limit = bond_scale * (covalent_radii[atomic_numbers[symbols[first]]] + covalent_radii[atomic_numbers[symbols[second]]])
            if distance(first, second) <= limit:
                actual.add(tuple(sorted((first, second))))
        for pair in sorted(expected - actual):
            blockers.append(f"adsorption_policy_required_bond_missing:{pair[0]}:{pair[1]}")
        if policy.get("require_exact_bond_graph") is True:
            for pair in sorted(actual - expected):
                blockers.append(f"adsorption_policy_unexpected_bond:{pair[0]}:{pair[1]}")
    if policy.get("require_connected_adsorbate") is True:
        if bond_scale is None:
            raise ValueError("adsorption_scientific_policy_bond_radius_scale_required")
        connected = {adsorbate[0]}
        while True:
            expanded = connected | {i for pair in actual if connected.intersection(pair) for i in pair}
            if expanded == connected:
                break
            connected = expanded
        if connected != set(adsorbate):
            blockers.append("adsorption_policy_adsorbate_disconnected")
    parents = policy.get("hydrogen_parents", {})
    if not isinstance(parents, dict):
        raise ValueError("adsorption_scientific_policy_hydrogen_parents_invalid")
    if parents and bond_scale is None:
        raise ValueError("adsorption_scientific_policy_bond_radius_scale_required")
    for raw_index, parent in parents.items():
        index = int(raw_index)
        if index not in adsorbate or symbols[index] != "H" or type(parent) is not int or parent not in adsorbate:
            raise ValueError("adsorption_scientific_policy_hydrogen_parents_invalid")
        neighbors = {pair[0] if pair[1] == index else pair[1] for pair in actual if index in pair}
        if neighbors != {parent}:
            blockers.append(f"adsorption_policy_hydrogen_parent_mismatch:{index}")
    if policy.get("require_all_hydrogen_parents") is True and {int(i) for i in parents} != {i for i in adsorbate if symbols[i] == "H"}:
        blockers.append("adsorption_policy_hydrogen_parent_coverage_missing")
    if fixed:
        flags = None if parsed.selective_dynamics is None else np.asarray(parsed.selective_dynamics).tolist()
        if flags is None or any(any(flags[i]) for i in fixed):
            blockers.append("adsorption_policy_fixed_layer_not_fixed")
        if policy.get("require_exact_fixed_mask") is True:
            actual_fixed = {i for i, row in enumerate(flags if flags is not None else []) if not any(row)}
            if actual_fixed != set(fixed):
                blockers.append("adsorption_policy_fixed_mask_mismatch")

    parent_evidence = None
    if policy.get("parent_structure_path"):
        if parent_poscar is None:
            raise ValueError("adsorption_scientific_policy_parent_structure_required")
        parent_digest = hashlib.sha256(parent_poscar.encode()).hexdigest()
        if policy.get("parent_poscar_sha256") != parent_digest:
            blockers.append("adsorption_policy_parent_poscar_hash_mismatch")
        parent = Poscar.from_str(parent_poscar).structure
        parent_indices = policy.get("parent_slab_indices", list(range(len(parent))))
        if (
            not isinstance(parent_indices, list) or len(parent_indices) != len(slab)
            or any(type(i) is not int or not 0 <= i < len(parent) for i in parent_indices)
            or len(set(parent_indices)) != len(parent_indices)
        ):
            raise ValueError("adsorption_scientific_policy_parent_indices_invalid")
        if [parent[i].specie.symbol for i in parent_indices] != [symbols[i] for i in slab] or not np.allclose(parent.lattice.matrix, lattice, atol=1e-8, rtol=0):
            blockers.append("adsorption_policy_parent_identity_mismatch")
        deltas, _ = cast(Any, find_mic)(positions[slab] - parent.cart_coords[parent_indices], lattice, pbc=[True, True, False])
        translation = np.median(deltas, axis=0) if policy.get("allow_common_translation") is True else np.zeros(3)
        residual, _ = cast(Any, find_mic)(deltas - translation, lattice, pbc=[True, True, False])
        displacement = float(np.linalg.norm(residual, axis=1).max())
        limit = positive(policy.get("max_parent_displacement_angstrom"), "max_parent_displacement_angstrom")
        if displacement > limit:
            blockers.append("adsorption_policy_parent_displacement_exceeded")
        parent_evidence = {"poscar_sha256": parent_digest, "maximum_displacement_angstrom": displacement, "common_translation_angstrom": translation.tolist()}

    if review is not None:
        if not isinstance(review, dict):
            raise ValueError("adsorption_scientific_review_invalid")
        for name, actual_value in (("policy_sha256", digest), ("poscar_sha256", source_digest)):
            if review.get(name) != actual_value:
                blockers.append("adsorption_scientific_review_changed:" + name)
    return {
        "schema_version": "chem.compute.adsorption-scientific-review.v1",
        "policy_version": policy["version"], "policy_sha256": digest, "poscar_sha256": source_digest,
        "status": "BLOCK" if blockers else "PASS", "blockers": sorted(set(blockers)),
        "contacts": contacts, "bond_graph": [list(pair) for pair in sorted(actual)],
        "parent_substrate": parent_evidence, "publication_ready": False,
    }
