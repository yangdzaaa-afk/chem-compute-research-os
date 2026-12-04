from __future__ import annotations

import hashlib
import importlib

import numpy as np
import pytest
from _mcp_test_helpers import import_structure_server, import_vasp_server
from pymatgen.io.vasp.inputs import Poscar


def _inputs(tmp_path):
    source = """adsorption
1.0
10 0 0
0 10 0
0 0 24
Co O
2 1
Selective dynamics
Direct
.1 .1 .2 F F F
.352 .648 .3 F F F
.352 .648 .4523333333333333 T T T
"""
    path = tmp_path / "POSCAR"
    path.write_text(source)
    return path, {
        "structure_path": str(path), "adsorbate_indices": [2], "slab_indices": [0, 1],
        "fixed_layer_indices": [0, 1], "adsorbate_bond_pairs": [],
        "require_selective_dynamics": True, "min_adsorbate_height": .8,
        "min_adsorbate_slab_distance": .8, "min_lateral_image_distance": 6,
        "min_vacuum_thickness": 12,
    }, {
        "version": "no3rr-v1", "adsorbate_indices": [2], "slab_indices": [0, 1],
        "anchor_indices": [2], "allowed_anchor_elements": ["N", "O"],
        "contact": {"covalent_radius_scale": 1.2}, "fixed_layer_indices": [0, 1],
    }


def test_project_admission_catches_long_contact_that_generic_geometry_accepts(tmp_path):
    module = import_structure_server()
    _, args, policy = _inputs(tmp_path)
    generic = module.structure_adsorption_preflight(args)
    assert generic["status"] == "ok", generic
    assert abs(generic["nearest_adsorbate_slab_distance"] - 3.656) < 1e-8
    checked = module.structure_adsorption_preflight({**args, "adsorption_scientific_policy": policy})
    assert checked["status"] == "invalid", checked
    assert "adsorption_policy_anchor_contact_missing" in checked["problems"]


@pytest.mark.parametrize("family", ["adsorption", "relax"])
def test_submit_gate_rechecks_final_poscar_and_invalidates_stale_review(tmp_path, family):
    import_vasp_server()
    gates = importlib.import_module("servers.vasp_submit_input_gates")
    path, args, policy = _inputs(tmp_path)
    policy["contact"] = {"max_distance_angstrom": 4.0}
    args.update(adsorption_scientific_policy=policy)
    result = gates.build_vasp_submit_structure_preflight_gate(args, family=family, family_workdir=tmp_path)
    assert result["status"] == "PASS", result
    review = result["adsorption_scientific_review"]
    source = path.read_text()
    (tmp_path / "CONTCAR").write_text(source)
    path.write_text(source.replace("adsorption", "changed final input"))
    checked = gates.build_vasp_submit_structure_preflight_gate({**args, "adsorption_scientific_review": review}, family=family, family_workdir=tmp_path)
    assert checked["status"] == "BLOCK", checked
    assert checked["structure_source"] == "POSCAR"
    assert "adsorption_scientific_review_changed:poscar_sha256" in checked["problems"]


def test_always_centers_non_crossing_anchor_and_binds_review_to_centered_bytes(tmp_path):
    module = import_structure_server()
    path, args, policy = _inputs(tmp_path)
    policy["contact"] = {"max_distance_angstrom": 4.0}
    args.update(adsorption_scientific_policy=policy)
    for mode in ("off", "boundary_only"):
        checked = module.structure_adsorption_preflight({**args, "xy_centering_policy": mode})
        assert "adsorption_centering" not in checked
    source = path.read_bytes()
    result = module.structure_adsorption_preflight({
        **args, "xy_centering_policy": "always", "xy_centering_reference": "anchors",
    })
    assert result["status"] == "ok", result
    change = result["adsorption_centering"]["files"]["POSCAR"]
    centered = Poscar.from_str(change["content"])
    np.testing.assert_allclose(centered.structure.frac_coords[2, :2], [.5, .5], atol=1e-12)
    assert result["adsorption_scientific_review"]["poscar_sha256"] == change["sha256"]
    assert change["source_sha256"] == hashlib.sha256(source).hexdigest()
    assert path.read_bytes() == source


def test_public_structure_schema_exposes_project_policy_and_centering_modes():
    module = import_structure_server()
    tool = {tool.name: tool for tool in module.tools()}["structure_adsorption_preflight"]
    props = tool.input_schema["properties"]
    assert props["xy_centering_policy"]["enum"] == ["off", "boundary_only", "always"]
    assert "adsorption_scientific_policy" in props


def test_poscar_crlf_bytes_are_preserved_in_review_hash(tmp_path):
    module = import_structure_server()
    path, args, policy = _inputs(tmp_path)
    policy["contact"] = {"max_distance_angstrom": 4.0}
    source = path.read_bytes().replace(b"\n", b"\r\n")
    path.write_bytes(source)
    result = module.structure_adsorption_preflight({**args, "adsorption_scientific_policy": policy})
    assert result["status"] == "ok", result
    review = result["adsorption_scientific_review"]
    assert review["poscar_sha256"] == hashlib.sha256(source).hexdigest()
    path.write_bytes(source.replace(b"\r\n", b"\n"))
    checked = module.structure_adsorption_preflight({**args, "adsorption_scientific_policy": policy, "adsorption_scientific_review": review})
    assert "adsorption_scientific_review_changed:poscar_sha256" in checked["problems"]
