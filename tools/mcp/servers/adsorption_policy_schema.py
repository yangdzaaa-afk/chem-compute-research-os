"""Shared public fields for project adsorption rules and periodic representation."""


def adsorption_policy_schema_properties() -> dict:
    indices = {"type": "array", "items": {"type": "integer", "minimum": 0}, "uniqueItems": True}
    return {
        "adsorption_scientific_policy": {
            "type": "object",
            "description": "Versioned project admission rules. Recomputed against the final POSCAR before submit; radius scales are explicit project settings.",
            "properties": {
                "version": {"type": "string", "minLength": 1},
                **{name: indices for name in ("adsorbate_indices", "slab_indices", "anchor_indices", "fixed_layer_indices", "parent_slab_indices")},
                "allowed_anchor_elements": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "contact": {"type": "object", "properties": {
                    "min_distance_angstrom": {"type": "number", "exclusiveMinimum": 0},
                    "max_distance_angstrom": {"type": "number", "exclusiveMinimum": 0},
                    "covalent_radius_scale": {"type": "number", "exclusiveMinimum": 0},
                    "require_all_anchors": {"type": "boolean"},
                }, "additionalProperties": False},
                "bond_pairs": {"type": "array", "items": {"type": "array", "items": {"type": "integer", "minimum": 0}, "minItems": 2, "maxItems": 2}},
                "bond_radius_scale": {"type": "number", "exclusiveMinimum": 0},
                **{name: {"type": "boolean"} for name in (
                    "require_exact_bond_graph", "require_connected_adsorbate", "require_all_hydrogen_parents",
                    "require_exact_fixed_mask", "allow_common_translation",
                )},
                "hydrogen_parents": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
                "parent_structure_path": {"type": "string"},
                "parent_poscar_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "max_parent_displacement_angstrom": {"type": "number", "exclusiveMinimum": 0},
            },
            "required": ["version", "adsorbate_indices", "slab_indices", "anchor_indices", "allowed_anchor_elements", "contact"],
            "additionalProperties": False,
        },
        "adsorption_scientific_review": {"type": "object", "description": "Earlier admission result. Its policy_sha256 and poscar_sha256 must still match; submit always reruns the rule checks."},
        "xy_centering_policy": {"type": "string", "enum": ["off", "boundary_only", "always"], "default": "boundary_only"},
        "xy_centering_reference": {"type": "string", "enum": ["adsorbate", "anchors"], "default": "adsorbate"},
        "xy_centering_anchor_indices": indices,
    }
