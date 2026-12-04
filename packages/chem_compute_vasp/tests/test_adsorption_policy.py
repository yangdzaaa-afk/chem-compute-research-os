from __future__ import annotations

import hashlib

import pytest
from chem_compute_vasp.adsorption_policy import assess_adsorption_policy


def adsorption_poscar(height=2.0):
    z = (7.2 + height) / 24
    return f"""Co-NH2O
1.0
10 0 0
0 10 0
0 0 24
Co N O H
2 1 1 2
Selective dynamics
Direct
.1 .1 .2 F F F
.35 .65 .3 F F F
.35 .65 {z:.16g} T T T
.47 .65 {z:.16g} T T T
.31 .72 {z:.16g} T T T
.31 .58 {z:.16g} T T T
"""


def project_policy():
    return {
        "version": "no3rr-contact-v1", "adsorbate_indices": [2, 3, 4, 5],
        "slab_indices": [0, 1], "anchor_indices": [2, 3],
        "allowed_anchor_elements": ["N", "O"],
        "contact": {"covalent_radius_scale": 1.20, "max_distance_angstrom": 2.8},
        "bond_pairs": [[2, 3], [2, 4], [2, 5]], "bond_radius_scale": 1.20,
        "require_exact_bond_graph": True, "require_connected_adsorbate": True,
        "hydrogen_parents": {"4": 2, "5": 2}, "require_all_hydrogen_parents": True,
        "fixed_layer_indices": [0, 1], "require_exact_fixed_mask": True,
    }


def test_far_nh2o_is_rejected_by_project_rule_and_bound_to_final_input():
    source = adsorption_poscar(3.656)
    rejected = assess_adsorption_policy(source, project_policy())
    assert rejected["status"] == "BLOCK"
    assert "adsorption_policy_anchor_contact_missing" in rejected["blockers"]
    assert rejected["poscar_sha256"] == hashlib.sha256(source.encode()).hexdigest()
    admitted = assess_adsorption_policy(adsorption_poscar(), project_policy())
    assert admitted["status"] == "PASS", admitted
    assert admitted["bond_graph"] == [[2, 3], [2, 4], [2, 5]]


@pytest.mark.parametrize("change", ["input", "policy"])
def test_review_is_invalidated_by_input_or_rule_change(change):
    source, policy = adsorption_poscar(), project_policy()
    review = assess_adsorption_policy(source, policy)
    if change == "input":
        source = source.replace("Co-NH2O", "changed comment")
    else:
        policy["version"] = "v2"
    result = assess_adsorption_policy(source, policy, review=review)
    assert result["status"] == "BLOCK"
    assert any(item.startswith("adsorption_scientific_review_changed:") for item in result["blockers"])


def test_hydrogen_ownership_and_fixed_layer_are_enforced():
    policy = project_policy()
    policy["hydrogen_parents"]["4"] = 3
    result = assess_adsorption_policy(adsorption_poscar().replace(".1 .1 .2 F F F", ".1 .1 .2 T T T"), policy)
    assert "adsorption_policy_hydrogen_parent_mismatch:4" in result["blockers"]
    assert "adsorption_policy_fixed_layer_not_fixed" in result["blockers"]


def test_parent_substrate_hash_and_displacement_are_enforced():
    source = adsorption_poscar()
    policy = project_policy()
    policy.update(parent_structure_path="parent/POSCAR", parent_poscar_sha256=hashlib.sha256(source.encode()).hexdigest(),
                  parent_slab_indices=[0, 1], max_parent_displacement_angstrom=.05)
    admitted = assess_adsorption_policy(source, policy, parent_poscar=source)
    assert admitted["status"] == "PASS", admitted
    shifted = source.replace(".1 .1 .2", ".11 .1 .2")
    rejected = assess_adsorption_policy(shifted, policy, parent_poscar=source)
    assert "adsorption_policy_parent_displacement_exceeded" in rejected["blockers"]
    rejected_parent = assess_adsorption_policy(source, policy, parent_poscar=source + "\n")
    assert "adsorption_policy_parent_poscar_hash_mismatch" in rejected_parent["blockers"]


def test_radius_scale_is_required_only_when_project_requests_bond_classification():
    policy = project_policy()
    del policy["bond_radius_scale"]
    with pytest.raises(ValueError, match="bond_radius_scale_required"):
        assess_adsorption_policy(adsorption_poscar(), policy)
