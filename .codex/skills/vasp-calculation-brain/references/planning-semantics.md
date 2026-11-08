# Task constraints, scientific dependencies and method conflicts

Use this reference when constructing a plan, handling mixed or contradictory
requests, or revising a plan after returned evidence. The deterministic helpers
make explicit constraints and dependencies inspectable. Their output is a
conditional planning object, not executable instructions or scientific acceptance.

## Task constraints before retrieval

route_intent() calls semantics.analyze_task() before keyword routing. Preserve
task_semantics in the handoff. Explicit action negation is different from a
failed calculation: "do not calculate phonons" excludes new phonon calculations;
"SCF did not converge" reports a symptom. Chinese 不要/不做/无需 and English
skip/omit/without are supported for named targets. "Not only"/不要只 is additive.

Constraints distinguish:

- exclude_new_calculation: do not propose that acquisition stage.
- defer: not part of the current work; not a permanent method prohibition.
- use_existing_evidence: analysis/reuse is allowed, but provenance and acceptance
  still have to be established from returned data.
- exclude_setting_value: a forbidden TAG=value is not a proposed input setting.
- scoped_exclusion: bind the restriction to its stage before producing a joint
  configuration. "No SOC during relaxation; SOC for bands" is not global no-SOC.

Negated clauses are masked for routing; other clauses keep their original text.
Comparisons such as "with and without SOC" or "NEB vs dimer" retain alternatives.
Explicit first/then and 先/然后 order becomes a constraint. A conflicting order
is reported as a graph cycle instead of silently changing the scientific order.
Unknown scope and contradictory positive/negative requests become explicit
ambiguities and an unresolved task-scope gate. Do not discard them based on the
router's primary workflow or infer that a named result already exists.

## Build and inspect the graph

### Model interpretation for complex expressions

For conditions, double/nested negation, history, revisions, pronouns or stage
changes, the calling Codex model must first interpret the original text. No
additional model or agent is invoked. Keep conditions and unresolved references
explicit; inspect every negative clause, exception, stage and method alternative.
Do not claim the deterministic parser understands arbitrary language.

Supply `interpretation` in the context JSON:

```json
{
  "interpretation": {
    "stages": [
      {
        "id": "hse_dos",
        "objective": "HSE DOS",
        "action": "calculate",
        "source_span": {"start": 0, "end": 7, "text": "HSE DOS"},
        "settings": {"LHFCALC": true, "ICHARG": 2},
        "depends_on": [],
        "reuse_from": []
      }
    ],
    "unresolved": []
  }
}
```

Offsets are Python Unicode character indices in the exact task passed to the
CLI, end-exclusive. Each stage needs an objective, an exact original source
span, and an action: calculate, analyze_existing, exclude, defer, historical,
compare or decide. Cover all alphanumeric task text using one or more spans;
overlap is allowed when several stages interpret the same clause. Coverage and
exact quotes establish traceability, not correctness. Preserve any `condition`
as an explicit expression. Do not discard conditions merely because the model
believes they hold; returned scientific evidence must establish that separately.

`review_interpretation` validates graph references, coverage and source quotes,
checks each active stage's settings separately, flags exclusions turned into
calculations and forbidden settings, and requires artifact provenance review
for `reuse_from`. Reuse sources must exist and be direct dependencies. Historical,
excluded and deferred stages do not supply active configuration facts.

The CLI returns `interpretation_review` alongside the original plan. This is a
review record, not an automatic rewrite or resolution of that plan. Invalid
records must be repaired; pending source scopes, conditions, provenance and
conflicts must be addressed with evidence or explicit method decisions. A
`structurally_checked` interpretation is not semantic/scientific certification.
For an unresolved reference such as "use the earlier one", keep it in
`unresolved` until its intended stage/model is established. Expand each accepted
stage through the normal planner with its own settings and scientific gates.

### Explicit inheritance and reference binding

`inherit_from` names one stage whose effective settings are copied, with the
current stage's explicit `settings` overriding them. Its source must exist and
be a direct `depends_on` dependency. Dependency alone never copies parameters.
The review returns `effective_settings`, `setting_origins` and
`setting_overrides` so that inherited conflicts and deliberate changes remain
visible. No settings are silently inherited from an excluded, deferred or
historical stage, or between different named alternative `branch` values.
Reusing an actual historical calculation requires a separately validated
existing-artifact stage; a historical narrative is not an artifact producer.
Scientific context is not silently inherited with INCAR settings.

For phrases such as "same settings", "the former", "the latter", "previous
stage", 前者, 后者 or 其余参数不变, provide `reference_bindings`:

```json
{
  "inherit_from": "reference_stage",
  "depends_on": ["reference_stage"],
  "settings": {"ICHARG": 2},
  "reference_bindings": [
    {"phrase": "same settings", "stage_id": "reference_stage", "role": "settings"}
  ]
}
```

Each phrase must occur verbatim in that stage's original source span, and the
target must exist and differ from the current stage. A settings reference must
match `inherit_from`; an artifact reference must match `reuse_from`; a comparison
reference identifies a method stage without copying it. A valid binding records
the calling model's interpretation; it does not establish user intent or physics
by itself. Review the actual antecedent in the task. Known source method targets
that disappear from a stage paraphrase are reported for review.

### Physical context and bounded compatibility coverage

Pass `scientific_context` either at the CLI context root or on each interpreted
stage. Currently used fields are `electronic_character` (metal or insulator),
`charge` (actual signed net charge) and `cell_shape` (cubic or noncubic). These
are declarations to substantiate with returned evidence, not values inferred
from NELECT, material name or a guessed band gap.

`compatibility_review` reports findings, missing physical context and specialized
method selectors requiring review. It always reports
`compatibility_certified=false`. Missing findings alone cannot establish that
an arbitrary combination is supported. The planner adds an unresolved
`decision:compatibility_context` for reported gaps.

Checks additionally cover MBJ/LMBJ variational targets, meta-GGA LASPH accuracy,
metallic PEAD, insulating Methfessel-Paxton smearing, and charged LDIPOL with a
noncubic cell. These have different severities; an accuracy recommendation is
not an implementation prohibition. Check the corresponding primary Wiki pages
METAGGA, LASPH, LPEAD, ISMEAR and LDIPOL in the local index for exact conditions.

Selectors whose full compatibility model is not represented, including XC,
Libxc, finite-field/polarization, constrained occupations and ML_MODE, request
specialized evidence when active. After actual method/build review, an external
record can be supplied under `scientific_context.method_reviews.TAG`, containing
`status=validated_external`, `evidence_ids`, `provenance` and the exact complete
normalized `settings` dictionary. A changed configuration invalidates that
record. It records an external assertion, does not validate the evidence itself,
and never suppresses a matched conflict rule or missing physical context.

```bash
python3 scripts/plan_workflow.py --task "不重算声子；使用已有声子规划 harmonic free energy" --context /path/to/context.json
```

An optional context object binds settings, method choices and external evidence:

```json
{
  "settings": {"LHFCALC": true, "ICHARG": 2},
  "choices": {"free_energy_method": "harmonic"},
  "evidence": {
    "validated_force_constants_and_modes": {
      "status": "validated_external",
      "provenance": {"structure_hash": "actual-returned-hash", "method": "actual-recorded-method"},
      "evidence_ids": ["external:actual-mode-evidence"]
    }
  }
}
```

Only an explicit external assertion with provenance and evidence_ids satisfies
an artifact gate; words such as "已有" alone do not. A validated artifact can
replace acquisition without a new calculation. If acquisition is forbidden or
deferred and evidence is missing, retain an awaiting-evidence gate and the
blocking reason. Do not silently restore the forbidden acquisition as a
prerequisite. An input-only plan should not create a fresh SCF calculation.

The planner expands:

- A shared declared electronic-model/reference gate, without assuming a new
  semilocal PBE calculation is scientifically required for every method.
- Hybrid regular-mesh validation before path/DOS branches; path visualization
  and DOS integration have separate sampling requirements.
- A stationary-geometry gate before force-response/phonon analysis.
- Free-energy method decisions: harmonic, QHA, TI, reaction_cycle or electronic.
  Only a bound method adds its corresponding inputs; the generic free-energy
  request is not automatically a request for every method. Reaction cycles need
  per-species chemical potentials/corrections; do not silently pick harmonic
  adsorbate or ideal-gas models without evidence.
- NEB endpoint/mapping checks or a dimer trial direction, followed by saddle-mode
  and connectivity evidence. Transition-state thermochemistry depends on the
  saddle result when the task asks for rates/prefactors/activation quantities.
- Equilibration before AIMD production/statistics. A diffusion size correction
  is not a defect electrostatic correction.
- GW reference/screening before BSE when that route is requested. BSE by itself
  exposes a reference choice; it does not universally demand a new GW run.
- Defect state/geometry and screening evidence before correction assessment.

Other catalog workflows retain their ordered stages with explicit input/model
gates and acceptance fields. They are draft templates, not specialized complete
plans for every response method. Map each step to the actual material, observable,
constraints and version before proposing numerical values.

Independent branches stay parallel unless scientific prerequisites or the user
specify an ordering. A user's arbitrary ordering cannot invalidate physical
prerequisites: graph errors must be resolved before the plan is handed off.
Comparison branches have an unresolved method decision rather than being
implicitly cumulative; choices.alternative_1 can bind a named workflow branch.
To carry out both as a comparison, keep two explicit, separate plans with their
own models and acceptance; do not merge incompatible settings into one INCAR.

For stage-scoped ambiguity, inspect the generated node IDs and provide
choices.scope_bindings keyed by ambiguity index. Each binding identifies
node_ids, a nonempty resolution and any explicit stage settings. These bindings
are declarations to review, not proof of compatible physics. Until every
ambiguity is bound the task-scope gate remains unresolved. A revised precise
task is also valid; never resolve contradictory authorization from silence.

## Method conflict records

conflicts.method_conflicts() uses task mentions and optional structured settings.
references/workflows/method-conflicts.json contains conditions, affected workflows,
resolution and primary source links. Current checks cover hybrid ICHARG=11,
line-path DOS, bulk eFNV for nonbulk geometry, fast MLFF/Bayesian uncertainty,
dimer lattice optimization, VTST optimizer/stock-build mismatch, unstable
harmonic references and potentially overlapping dispersion prescriptions.
Additional checks cover hybrid/LEPSILON, combined LEPSILON/LOPTICS, d- and
f-orbital DFT+U fixed-density LMAXMIX, and the documented noncollinear
ISPIN/MAGMOM build gate. Rules distinguish implementation limitations, workflow
recommendations, provenance review and version gates through `severity`.
Typed settings accept ordinary INCAR scalar strings as well as JSON values.
Predicate checks are three-valued: missing LDAUL or LMAXMIX yields
`evaluation=needs_context` with the missing tags, never a fabricated orbital
identity. A false condition excludes that rule. For DFT+U, producer CHGCAR
settings must also be verified; consumer settings alone cannot prove validity.

A task mentioning incompatible methods may be asking for an explanation or
comparison. Findings therefore block a combined calculation configuration,
not explanation/research. Alternative comparisons receive
alternative_branch_review only for conflicts present in that comparison clause.
An unrelated comparison cannot downgrade a conflict elsewhere; supplied combined
settings retain a resolution gate even when the task also discusses alternatives.
A missing conflict finding is not a general
compatibility certificate; stage-specific input checking and exact-build gates
remain necessary. Do not automatically rewrite inputs to resolve a conflict.

## Readiness and validation

planner.assess_plan_readiness() checks dependency layers and returned completion
assertions. It distinguishes awaiting_evidence, waiting_dependencies,
needs_method_choice, blocked_conflict, inactive_alternative and satisfied.
A downstream completion claim with unsatisfied prerequisites is reported as an
error. CalculationPlan.validate() rejects cycles, unknown steps and self edges.
Existing validated artifacts also respect upstream scope and conflict gates;
their provenance does not authorize bypassing an unresolved method decision.

The generated plan and planner script are advisory: they never launch VASP,
submit jobs, allocate resources or authenticate to a cluster. Authorized tool
operations may execute an accepted stage under
[execution-authorization.md](execution-authorization.md). A plan's readiness
status is neither permission to execute nor scientific proof of its results.
Test with tests/test_semantic_planning.py and the full suite after planner
changes. Parsing is bounded and deterministic; unsupported language must remain
an explicit scope question instead of a fabricated plan.
