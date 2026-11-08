---
title: Atom-role mapping and finite-displacement evidence integrity
source_id: role-mapping-and-displacement-evidence
source_type: inferred_plus_official
status: conditional
workflow: output_assessment phonon free_energy
url: https://vasp.at/wiki/Phonons_from_finite_differences
applicability: template transfer, changed atom ordering, partial Hessians and executor evidence handoff
---

# 原子角色与位移清单：防止静默漏检

Derived from a real-use audit, reviewed 2026-10-20, and cross-checked against the [official finite-differences description](https://vasp.at/wiki/Phonons_from_finite_differences). The official source supports active Cartesian-component and displacement-method distinctions; it does not prescribe the bookkeeping schema below. No private raw conversation is packaged.

Do not infer adsorbate identity from a universal oxygen-count prefix or the last few atoms. A prefix validated for one parent can silently become an empty selection in a smaller template. Bind atom roles to each actual geometry's ordered elements and a reviewed source-to-target map. Preserve source geometry ID, source atom IDs, destination geometry ID, destination atom IDs, role, element and the evidence supporting correspondence. Element equality is necessary but cannot prove chemical identity. Index conventions must be explicit (the helper uses 1-based IDs). Review role changes after adsorption, exchange or proton transfer; tracking provenance does not mean a proton must stay on its starting molecule.

Requested role selections must be nonempty unless the model explicitly declares that role absent and no dependent identity check requires it. Empty lists, missing coordinates, failed parsing, NaN distances or an unverified map produce unknown/error, never a vacuously true all()/max(default=...) identity acceptance. A reordered structure requires rebuilding or validating its map; no stale 95-oxygen or 157-atom rule is portable. Cross-check declared role counts, index bounds, duplicates and conflicting assignments. A one-to-one map is appropriate for rigid template transfer; changed stoichiometry needs an explicit insertion/removal ledger instead.

For finite differences, modes=3N_active and an expected count of SCF cycles are count screens, not proof of displacement coverage. Require an explicit expected plan appropriate to IBRION, NFREE, symmetry, active Cartesian subspace and build: reference geometry ID, settings ID, and each displacement's atom/direction/signed amplitude. Bind each observed converged force snapshot to that plan. Report missing, unexpected, repeated or conflicting points, including mixed reference geometry/settings. Symmetry-reduced reconstruction requires its own verified mapping; do not force a +/- plan onto every implementation. A resumed/concatenated OUTCAR may duplicate cycles without completing a missing direction.

Use `scripts/audit_evidence_manifest.py --manifest manifest.json` for declared role maps and displacement-force manifests. It checks links, one-to-one mapping, basic coverage and finite values using only the standard library. Follow [evidence manifest schema](../evidence-manifest-schema.md). It does not derive expected displacements from an INCAR, read force files, verify hashes against artifacts, classify bonds, reconstruct Hessians or certify parser correctness. Evidence IDs and reference IDs are assertions whose artifacts the calling model must inspect. Role-map validity, displacement coverage, mode completeness, numerical convergence and scientific interpretation remain distinct.

Before using results in a final free-energy diagram, run the existing campaign ledger audit and review every included state's actual mapping, constraints, structure/energy/frequency pairing, numerical results, thermochemistry and each balanced edge/reference. A correct replacement does not validate the other states. If a finite-difference manifest is supplied, its failed/unknown integrity must remain visible despite a generic supported frequency review. Final output remains calling-model scientific review, not automatic acceptance. Diagnostic plots can display unresolved results when clearly labeled.

Minimum evidence: per-geometry ordered element/role map and source links; explicit required roles; reviewed transfer correspondence where used; actual expected displacement plan and observed force evidence; absence/duplication/mismatch checks; mode/statistical model; whole-path comparison and constraint ledger. External tools own calculation execution and dependencies; give each state its real artifact dependencies rather than requiring all independent states to finish first.
