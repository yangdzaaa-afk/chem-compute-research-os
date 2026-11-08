# Declared evidence manifest

Read with [role and displacement guidance](evidence/role-mapping-and-displacement-evidence.md). This optional stdlib helper validates summaries supplied by the calling model or external executor. It cannot prove the supplied summaries match artifacts. Use IDs resolving to actual source artifacts; example IDs below are placeholders, not reviewed evidence. No calculation execution occurs.

```json
{
  "geometries": {"geometry-A": {"elements": ["Ti", "O", "N", "H"]}},
  "role_maps": [{
    "geometry_id": "geometry-A",
    "evidence_ids": ["reviewed-atom-role-map"],
    "required_roles": ["adsorbate"],
    "expected_counts": {"adsorbate": 2},
    "assignments": [
      {"atom": 3, "element": "N", "role": "adsorbate"},
      {"atom": 4, "element": "H", "role": "adsorbate"}
    ]
  }],
  "transfers": [],
  "finite_displacements": {
    "reference_geometry_id": "geometry-A", "settings_id": "settings-A",
    "plan_evidence_ids": ["reviewed-explicit-displacement-plan"],
    "expected": [{"atom": 3, "direction": "x", "amplitude_A": 0.015}],
    "observed": [{
      "atom": 3, "direction": "x", "amplitude_A": 0.015,
      "reference_geometry_id": "geometry-A", "settings_id": "settings-A",
      "scf_converged": true, "force_evidence_ids": ["converged-force-artifact"]
    }]
  }
}
```

This one-direction example demonstrates syntax only; it is not a complete physical Hessian plan. Supply the actual expected plan appropriate to the method, symmetry and active subspace. Amplitudes are signed Cartesian Angstrom values matched numerically without an implicit tolerance; normalize printed precision with an explicit reviewed rule before auditing. Output can find missing points only relative to that supplied plan. It cannot detect a consistently omitted direction in both lists. Baseline/reference force evidence, eigenvectors, mode counts, amplitude convergence and statistical treatment remain additional review requirements.

`transfers` optionally contains objects with `source_geometry_id`, `target_geometry_id`, `evidence_ids` and `pairs` of `source_atom`/`target_atom` (1-based). Each transfer must be one-to-one and element preserving. It does not enforce map completeness: declare/check required fragment counts separately. An insertion/deletion or exchanging atom identity needs a different explicit model; do not force it into a rigid-template map.

For a campaign state, optional `evidence_manifest` embeds this object and causes `audit_campaign` to propagate failed integrity as a state gap. Legacy ledgers remain readable; absent manifests are not retrospectively certified. The ordinary identity, pairing, constraints, numerical and thermochemistry reviews remain required, including for a manifest that passes.
