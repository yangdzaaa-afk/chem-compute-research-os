# Tool-independent contracts

Use JSON-like objects across the scientific plan and execution tools. An external executor or authorized terminal/SSH operation may supply execution evidence. Permission and job control follow [execution-authorization.md](execution-authorization.md); the Python contracts and planners do not perform those operations.

## Operational record

Keep authorization scope, canonical project root, resource limits, exact job identity, input snapshots, parent artifact hashes and retry history alongside the scientific plan. See the session job ledger in [execution-authorization.md](execution-authorization.md). This sidecar is not an additional required field in the existing Python contract classes and is not validated by the scientific-plan checker. A valid plan does not authorize execution, and a job ledger entry does not itself authorize cancellation.

## CalculationPlan

Required fields: `plan_id`, `objective`, `system`, `vasp`, `workflow`, `assumptions`, `steps`, `external_requests`, `required_return`, `blocking_unknowns`, and `evidence_ids`.

Each step includes `id`, `depends_on`, `files`, `parameters`, `acceptance`, and `stop_conditions`. Each parameter includes `value`, `role`, `basis`, `conditions`, `vasp_versions`, and `evidence_ids`.

## Rendered answer provenance

The structured JSON checker validates the handoff envelope. A user-facing Markdown
answer that contains calculation recommendations must also retain `basis`,
`conditions`, `vasp_versions`, and `evidence_ids` for every recommendation. Put
those in a `## Recommendations`/`## 建议` table. Use explicit `unknown` or
`not_applicable` when justified; do not substitute blank cells, `-`, `TBD`, or
invent a version/source. A version field must contain a concrete version or an
explicit `version-independent`, `unknown`, or `not_applicable` scope.
Evidence-based bases require traceable evidence IDs;
`proposed` must be labelled as proposed and include applicable conditions.
The checker also scans later sections and catches common action wording, but
the JSON checker requires detected actionable wording in `sections.answer` to
also appear as structured recommendations. These wording checks are
conservative heuristics: they cannot decide whether every natural-language
sentence is actually a recommendation or whether evidence supports the claim.
Non-recommendation explanations do not need a table.
Run `python scripts/check_response_contract.py --markdown answer.md` to check a
saved response, or pipe the exact final draft to
`python scripts/check_response_contract.py --markdown --markdown-stdin` before
sending it. This lets the model validate the precise user-facing draft without
creating a temporary file. Both checkers validate structure only; the model
must still verify that each claim and citation actually supports the
recommendation. Standard-input validation is an explicit pre-send check, not an
automatic interceptor for chat output.

## VASP executable identity

Version-sensitive plans need a record containing the declared release, flavor,
backend, build identifier, evidence IDs, and provenance. A complete record is
reported as `complete_declaration_unverified`: the skill checks required fields
and consistency, but it cannot authenticate a remote cluster binary or prove
that the recorded executable produced a returned output. If the record is
missing, incomplete, or mismatches the requested release, preserve the blocking
unknown.

Multi-workflow plans always retain an unresolved composition-review decision,
including registered regression cases. Such a case proves only its named test
assertions. The calling model must review the active workflows' shared state,
interfaces, references, ordering, uncertainties, and exclusions; route coverage
and a non-cyclic DAG are not scientific-completeness evidence.

The Python StepSpec field is step_id (serialized by to_dict); planner skeletons
use id and must be mapped explicitly to StepSpec before constructing a
CalculationPlan. Preserve task constraints, branch/method decisions and
artifact evidence gates during that conversion; never drop an unresolved gate.
CalculationPlan.validate checks dependency existence, self edges and cycles.
scripts/plan_workflow.py returns the richer advisory skeleton and readiness
states documented in planning-semantics.md; it does not authorize execution.

## RunFeedback

Required fields: `run_id`, `plan_id`, `execution`, `inputs`, `observations`, `files`, `diagnostics`, `returned_by`, and `evidence_ids`.

`inputs` records hashes/snapshots and interpreted settings. `observations` may be bounded: electronic summaries, ionic steps, energies, forces/stresses/moments, phonons, trajectory statistics. Missing raw files are explicit in `files.missing`.

Observer schema version 2 stores `observations.outcar.electronic`,
`observations.outcar.ionic`, `observations.outcar.diagnostics`,
`observations.oszicar`, `observations.vasprun`, and `observations.files`.
Pass the complete `observe_calculation()` result as `RunFeedback.observations`
and its `files` as `RunFeedback.files`. `electronic.final_status` is
`converged|not_converged|unknown`; historical `convergence_markers` is diagnostic
only. Legacy flattened observations remain readable but counts alone never
establish final convergence. Execution completion and ionic/physical adequacy
require separate evidence.

## Assessment

Required fields: `run_id`, `execution`, `numerical`, `physical`, `findings`, `next_actions`, `blocking_unknowns`.

Use `unknown` or `not_applicable` instead of null-as-zero. Suggested status values are `confirmed`, `reported`, `inferred`, `proposed`, `unknown`, and `superseded`.

## Evidence record

```json
{
  "evidence_id": "vasp-wiki-encut",
  "claim": "ENCUT affects the target quantity and must be held fixed for comparable energies",
  "source_id": "vasp-wiki:ENCUT",
  "source_type": "official",
  "status": "confirmed",
  "vasp_versions": ["version-stated-by-source-or-unknown"],
  "applies_to": ["convergence", "energy-comparison"],
  "excludes": [],
  "notes": "Example values are not universal defaults"
}
```

## Stop and hand back

Block only the stage, operation or conclusion affected by missing required inputs, build/PAW metadata, comparison invariants, authorization or evidence. Continue independent authorized preparation, inspection and diagnosis. Retrieve available evidence before declaring it missing. Unsupported convergence blocks an accepted-result or parent-artifact claim; it does not prohibit reading the output or performing an authorized recovery. Ask for authorization only for an uncovered action or expansion of scope, not for an operation already authorized in the session.
