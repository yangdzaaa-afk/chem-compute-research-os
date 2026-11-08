---
title: Reaction state identity constraints causal diagnosis and minimal recomputation
source_type: inferred
source_id: reaction-state-audit
status: conditional
workflow: free_energy surface_adsorption output_assessment
applicability: selected adsorption states, historical free-energy diagrams and result reuse
---

# 反应状态、整条路径与最小重算

Read this for 自由能图、能量异常、结构身份、质子转移、冻结基底、历史结果复用、最小重算 / reaction free-energy diagram, dissociation, isomer, proton transfer, frozen substrate, candidate reuse. This is a project-derived evidence procedure, not an official VASP algorithm or an autonomous chemistry classifier.

## Selected states before corrections

For transferred templates, changing atom orders or an empty bond-selection result, read [role-map and displacement evidence](evidence/role-mapping-and-displacement-evidence.md). Bind roles per geometry; a fixed oxygen-prefix count cannot be reused across different parent sizes. Empty required selections mean unknown, not identity passed. The optional manifest checker validates supplied links/coverage, not chemical identity.

Identify the exact selected candidate for each state, not merely the original folder. Trace relax → selected final geometry → static → frequency, including recovery/continuation parents, atom mapping, cell and coordinates. Static/frequency pairing proves only that two calculations used the same structure; it does not prove the species label, correct isomer, proton location, equilibrium geometry or valid statistical model.

For each state compare the intended molecule/isomer/site with actual periodic connectivity, adsorbate fragments, proton destinations and coadsorbates. Use minimum-image geometry with a valid periodic mapping; for skew cells do not assume independent fractional rounding always finds the nearest image. Bond distances support a calling-model judgment; no universal bond cutoff proves identity. Inspect the structure and relevant modes when ambiguous. Atom counts alone cannot distinguish dissociation or protonation isomers.

Record `matches_target`, `relabelled_branch`, `mismatch` or `unknown`, with evidence. A dissociated structure can fail the original label while retaining a legitimate whole-cell energy. When atoms remain in the cell, consider a coadsorbed branch or relabelling before discarding it. If it changes the intended pathway or claim, explain that choice. Do not remove fragment energies or apply intact-gas corrections to a dissociated adsorbate without a defensible model.

## Three-stage constraint provenance

Record relaxation, static and frequency constraints separately: active atoms/directions, lattice freedom, atom mapping, frozen coordinates and sources for the actual selected result. Frequency-only substrate freezing does not establish that geometry optimization froze the substrate. A recovery candidate can differ from its original directory.

Different relaxed substrate coordinates are not automatically evidence of incomparable calculations. Conversely, identical FFF flags do not prove a common frozen substrate: the frozen atom set and coordinates must also match. Bind the intended comparison model and group accuracy before deciding reuse. Differences can limit a strict site-activity ranking without making every within-branch energy unusable. Thermodynamic steps alone do not establish kinetic barriers or a unique mechanism.

For force summaries, use `scripts/observe_vasp.py --outcar OUTCAR --force-context force-context.json`. The optional JSON is:

```json
{
  "geometry_binding": "verified_same_equilibrium_geometry",
  "evidence_ids": ["atom-order-and-mask-review"],
  "active_cartesian": [[false, false, false], [true, true, true]]
}
```

This is a Cartesian direction mask in OUTCAR atom order. Do not blindly copy partially constrained Direct-coordinate flags into it; derive the appropriate constraint projection, or leave active-force interpretation unknown. Fully fixed/free atoms avoid that directional ambiguity. Non-axis constraints need their own projection. The observer preserves all-atom force statistics but only summarizes active residual forces with explicit linked context. Fixed-atom reaction forces are not active residual forces. IBRION 5–8 force records are not accepted as equilibrium residual forces. Missing headers in an OUTCAR tail, an unfinished table, unknown geometry binding or missing mask leave acceptance unknown. SCF convergence, optimizer termination, residual force and physical adequacy remain separate.

## Whole-path ledger and diagnosis

Before assessing a complete diagram, audit every included selected state and reaction edge, including unchanged historical states. Replacing one state cannot validate the others. A diagnostic plot can still be useful if each unresolved state/edge is marked; do not present it as a fully accepted comparison.

For final table/diagram use, unresolved mapping, changed constraints, displacement coverage or correction provenance must remain explicit state/edge gaps until reviewed. A note promising later review is not evidence. Supply an optional per-state `evidence_manifest` to `audit_campaign` when declared role/displacement data are available; failures propagate despite a generic supported numerical/thermochemistry review. Do not infer valid original artifacts from matching summary IDs.

Treat campaign edge generation as a hard admission gate: every selected state with a nonzero edge coefficient must pass identity, pairing, constraint, numerical and thermochemistry review and have selected relax/static/frequency evidence. If any included state has a gap, leave that edge's `delta_g_eV` absent and report `requires_review`; a displayed provisional arithmetic value can be separately calculated for diagnosis, but must be clearly marked diagnostic-only and never enter the accepted diagram. A dissociated state can be valid on its own branch only after it is explicitly relabelled and its actual stoichiometry and reservoirs are reviewed. For an intact-only target, do not silently accept that relabelled branch as the requested node.

For each edge write the balanced reaction with complete periodic-cell atoms, coadsorbates, electrons/protons and reservoir stoichiometry. State the energy convention, normalization, temperature, pressure/activity, potential/pH and standard states. Decompose ΔG into signed static, vibrational, reference and other corrections; prevent double counting. Check arithmetic and provenance before searching literature for an explanation. Large jumps or neighboring opposite jumps trigger investigation, not a universal eV rejection threshold. Low-frequency sensitivity cannot explain a multi-eV structural or bookkeeping error merely because both occur in one calculation.

When comparing two edges, subtract their algebra first. Identical reference species, conventions and coefficients cancel. Such a common reference can explain an absolute offset but cannot explain a remaining site-to-site static-energy difference. References with different standard states or correction models must have different IDs, even if their species names match.

Maintain a hypothesis table: proposed cause, observable it could affect, predicted sign/scale, supporting evidence, counterevidence, status (`supported|refuted|unresolved`), cheapest discriminating check. A settings difference is a hypothesis, not proof. Check continuation geometry mapping and numerical convergence before blaming different substrate coordinates. Retire refuted hypotheses rather than repeatedly requesting the same metadata.

## Reuse before recomputation

Search existing candidates, correct single-site templates, continuation backups and in-progress repairs first. Check identity and constraint model before preferring a candidate because it has fewer imaginary modes. A generated geometric H addition is a proposed structure, not inherited evidence of the target isomer. Verify the actual protonated atom. A closely matching distance pattern does not prove exact parent-coordinate inheritance.

Prefer justified relabelling, reviewed reuse, a missing static/frequency stage, or targeted local relaxation over blind rebuilding. Give the reason, evidence gap and expected benefit of each proposed action; preserve the user's group precision and accepted conditional estimates. Do not turn a small imaginary mode into a universal full-recompute trigger. No candidate existence or pending task alone makes it reusable. The external execution tool owns scheduling and resource limits.

## Optional deterministic ledger

Use `scripts/audit_campaign.py --ledger ledger.json` for a multi-state reaction diagram or reuse audit. Construct this summary from real artifacts with the calling model; do not load the entire project or raw session. The tool checks links, missing fields and arithmetic, not whether an asserted review is true. A `supported` review requires `basis` and `evidence_ids`; those fields are assertions to inspect, not independent proof. Keep original artifact IDs so a reviewer can inspect the evidence.

Schema (energies finite numeric values, eV per selected cell; signed edge coefficients convert to the declared reaction event):

```json
{
  "comparison_review": {"status":"supported","basis":"Explicit constraint/reference model and claim scope","evidence_ids":["comparison-review"]},
  "states": [{
    "id":"S0", "target_label":"intact adsorbate at site A",
    "normalization":"eV_per_selected_cell", "electronic_eV":-100.0, "vib_eV":0.4,
    "selected": {
      "relax":{"source":"candidate-A/relax","geometry_id":"geom-A","evidence_ids":["relax-review"]},
      "static":{"source":"candidate-A/static","geometry_id":"geom-A","evidence_ids":["static-review"]},
      "frequency":{"source":"candidate-A/freq","geometry_id":"geom-A","evidence_ids":["frequency-review"]}
    },
    "identity_review":{"status":"supported","relation":"matches_target","basis":"Periodic mapping, connectivity/isomer and proton evidence","evidence_ids":["identity-review"]},
    "pairing_review":{"status":"supported","basis":"Actual static/frequency geometries paired","evidence_ids":["pairing-review"]},
    "constraint_review":{"status":"supported","basis":"Three-stage masks and frozen coordinates checked","evidence_ids":["constraint-review"]},
    "numerical_review":{"status":"supported","basis":"Electronic and appropriate ionic evidence","evidence_ids":["convergence-review"]},
    "thermochemistry_review":{"status":"supported","basis":"Mode identity/completeness, correction model and uncertainty","evidence_ids":["thermo-review"]},
    "candidates":[{"id":"candidate-A","reuse_review":{"status":"supported","basis":"Correct identity and required stages under intended model","evidence_ids":["reuse-review"]}}]
  }],
  "references": {"reservoir-A":{"mu_eV":-1.0,"convention":"Explicit species, standard state, T and applicable electrochemical scale","evidence_ids":["reference-review"]}},
  "edges": [{
    "id":"R0", "state_coefficients":{"S0":1}, "reference_coefficients":{"reservoir-A":-1},
    "balance_review":{"status":"supported","basis":"Illustrative field only: replace with the actual balanced full-cell reaction","evidence_ids":["balance-review"]},
    "other_eV":0.0,
    "other_corrections_review":{"status":"supported","basis":"No additional correction in this illustrative model","evidence_ids":["correction-review"]}
  }],
  "edge_comparisons":[]
}
```

The example illustrates fields, not a physically validated reaction. Use `unknown`/`mismatch` when evidence does not support a review; never copy example assertions as real evidence. `relabelled_branch` additionally requires `actual_label`. `candidates[].status = in_progress` discourages duplicate repair but does not validate that candidate. A supported reuse review is a candidate for consideration, never permission to recompute or an automatic selection.

Tool result `evidence_linked_bookkeeping` is not scientific acceptance. The calling model must still inspect linked evidence and unresolved hypotheses, choose diagnostic-only or qualified scientific use, and explain limits. Corrections outside adsorption harmonic/reaction-cycle use require an adapted physical model rather than filling arbitrary zeros.

## Evidence and scope

Developed from a local real-use audit on 2026-10-18; this reference contains generalized procedures, not raw private conversation data. Retrieve official LREAL, IBRION, EDIFFG and selective-dynamics documentation plus the thermochemistry evidence cards for method-specific statements. The downloaded official LREAL page explicitly lists `Auto (or A)` and `On (or O)`; normalization must preserve distinctions between these modes. Sources: https://www.vasp.at/wiki/index.php/LREAL ; https://www.vasp.at/wiki/index.php/IBRION ; https://www.vasp.at/wiki/index.php/EDIFFG ; https://www.vasp.at/wiki/index.php/POSCAR . Local primary documents reviewed; no new web fetch is implied.
