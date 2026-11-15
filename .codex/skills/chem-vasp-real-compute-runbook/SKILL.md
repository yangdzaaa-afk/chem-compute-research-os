---
name: chem-vasp-real-compute-runbook
description: Use when preparing, auditing, submitting, monitoring, collecting, parsing, or qualifying Chem Compute VASP real-compute runs through MCP tools.
---

# Chem VASP Real Compute Runbook

## Core Rule

Prefer the `chem-compute` router for VASP work and discover current schemas through `chem_compute_list_tools`; the reference file `docs/mcp/VASP_GAUSSIAN_TOOL_CONTRACTS.md` may describe controlled-only tools. MCP is not the only execution route: for a user-requested, authorized calculation, direct SSH/shell/scp and scheduler commands are allowed when the MCP path is unavailable, incomplete, or blocked by MCP-specific ticket/path configuration. Keep the exact user-authorized target, directory, action, and resource scope; a tool blocker neither grants nor revokes that authority.

## Ordinary Work: assist and reproducible

Use the default `assist` mode for daily work; `reproducible` also does not require the full research approval chain. Do not ask for `ResearchDecisionPackage`, `TaskCenter`, `StateCenter`, or signed scientific review merely to inspect, prepare, submit, or analyze an ordinary calculation.

- Reading status and existing results needs no authorization ticket.
- Use `project_prepare` to prepare inputs and preview the actual technical checks. Local file creation must respect project boundaries and avoid overwriting existing files.
- Use `project_submit` for an ordinary calculation in a new remote work directory. Supply explicit `target`, `remote_workdir`, `task_family`, and `resources` including nodes, tasks, walltime, and partition. Reuse an existing project authorization scope; the router derives the operation ticket. Do not create a second manual ticket for the same permitted operation.
- Input consistency, task-family checks, geometry, input hashes, remote path boundaries, budget, duplicate-job checks, and existing-output protection remain necessary.
- Existing restart files and continuation calculations use their dedicated continuation path. Do not disguise a continuation as a fresh run or fabricate input approvals to unlock it.
- Collection and analysis should use the ordinary project entrypoints. Treat previews, submissions, parsed outputs, and scientific qualification as separate results.

Deletion, overwrite, cancellation, or work outside the existing scope needs appropriate authorization. Resolve technical blockers using the best available route; MCP-specific blockers do not require pausing an otherwise authorized ordinary calculation. Do not use SSH to bypass a requirement that applies to the selected `controlled` workflow. A missing publication or claim approval does not block an exploratory calculation.

## Remote Inspection and Developer Validation

Read-only remote inspection and input snapshots do not need a run write ticket. Prefer the current VASP MCP snapshot/audit path to check remote inputs; if transport or snapshot support fails, use authorized SSH inspection for an ordinary calculation rather than treating the MCP failure as a stop condition. Snapshot evidence must preserve the distinction between original remote POTCAR metadata (hash, byte size, dataset terminator count) and the local redacted `POTCAR.symbols` proxy. Use the proxy only for element order and safe family/mapping summaries; never treat its hash, byte size, or missing terminator lines as evidence about the original POTCAR.

For bounded development verification, use an applicable task authorization already supplied by the repository. Before any remote write, confirm the remote user identity and user-owned test root through read-only inspection, then use a unique isolated task directory under that root. Keep writes and any created jobs/artifacts within that directory; this authorization does not cover shared or production paths, or other users' jobs/data. For ordinary calculations, use the directory and scope authorized for that user task. A product MCP snapshot failure does not by itself block SSH inspection or execution; distinguish direct execution evidence from MCP/CLI acceptance and scientific qualification. Keep evidence outside the repository in `CHEM_COMPUTE_EVIDENCE_ROOT`.

## Controlled Work Only

Only `controlled` mode requires durable authority readback containing `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, `ParameterDecisionSet`, `TaskCenter` admission, and `StateCenter` snapshot/hash references. A caller-supplied identifier is not persisted approval.

For controlled submission:

- Require `ResearchDecisionPackage` refs or a valid `manual_reproduction_contract`.
- Require the authorization checks defined by the controlled execution contract.
- Never expose POTCAR content; only use order, hash, size, and source summaries.
- Keep scheduler completion, parser success, convergence checks, result qualification, evidence packet construction, and claim release separate.
- Stop on a missing gate required by the selected `controlled` workflow. Do not apply controlled-only gates to ordinary work, and do not use SSH to bypass an applicable controlled gate.

Pass the decision and authority references in the controlled router call's decision context. Do not apply this context requirement to ordinary calls.

Use the router field `decision_context` with `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, non-empty `parameter_decision_set_refs`, `task_center_admission_ref`, `state_center_snapshot_ref`, and a 64-hex `state_center_snapshot_sha256`.

## Local Modeling Tools

The existing `chem-vasp` server also exposes local modeling adapters before a
VASP run is prepared. Discover their exact schemas through
`chem_compute_list_tools` with `server="vasp"`.

Available operations include:

- `vasp_modeling_slab_candidates` for slab, termination, and vacuum candidates;
- `vasp_modeling_adsorption_sites` and `vasp_modeling_adsorbate_candidates` for
  adsorption sites, placement, and bounded coverage enumeration;
- `vasp_modeling_supercell` and `vasp_modeling_defect_candidates` for supercell,
  vacancy, and substitution candidates;
- `vasp_modeling_neb_interpolate` and `vasp_modeling_neb_optimize` for initial
  NEB paths and bounded local optimization;
- `vasp_modeling_geometry_preoptimize`, `vasp_modeling_preoptimize_candidates`,
  and `vasp_modeling_rank_candidates` for local candidate screening;
- `vasp_modeling_phonon_displacements`, `vasp_modeling_phonon_analyze`,
  `vasp_modeling_elastic_strains`, `vasp_modeling_elastic_analyze`, and
  `vasp_modeling_defect_formation_energy` for derived modeling inputs and
  supplied-result analysis;
- `vasp_modeling_pyxtal_candidates`, `vasp_modeling_genetic_search`, and
  `vasp_modeling_reevaluation_render` for structure search and VASP input
  rendering handoff.

These operations return engineering-validation candidates or analysis receipts.
They do not submit VASP jobs and do not establish a scientific result. The
ordinary local modeling adapters do not require persisted research authority.
Inspect current schemas for operation-specific resource and write limits.

## Controlled MCP Sequence

The following complete approval sequence applies to `controlled` work. It is not a mandatory checklist for an ordinary calculation. Confirm current tool schemas; locator-only controlled submit tools do not accept a fabricated dry-run flag.

| Step | Purpose | MCP/tool surface | Stop when |
|---|---|---|---|
| 1 | Decision source | `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, `ParameterDecisionSet`, or `manual_reproduction_contract` | No decision refs or manual contract |
| 2 | Structure source | `chem-structure.structure_resolve_source_record` | Source metadata is absent or untrusted |
| 3 | Canonical package | `chem-structure.structure_prepare_canonical_package` | Conversion receipt, lineage, or task-family gate is missing |
| 4 | VASP input audit | `chem-vasp.vasp_validate_input_set`, `vasp_task_readiness_audit`, `vasp_task_family_check` | Required files or task-family checks block |
| 5 | Input bundle | `chem-vasp.vasp_input_bundle_compile` | Submit handoff, file hashes, materialization preflight, or POTCAR safe summary missing |
| 6 | Parameter reasons | `chem-vasp.vasp_parameter_reason_coverage` when available | Critical INCAR reasons missing; if tool absent, record as MCP gap |
| 7 | Cost and queue | `chem-vasp.vasp_cost_queue_strategy`, `chem-remote-cluster.remote_node_status`, `remote_slurm_queue` | Resource estimate exceeds budget |
| 8 | Authorization | `chem-authorization.authorization_create_ticket`, `authorization_check_ticket`, `authorization_side_effect_preview` | Ticket invalid, expired, or command not allowed |
| 9 | Submit preflight | Controlled project preparation and submission preflight | Structure/input/decision/auth gates do not pass |
| 10 | Authorized submit | `chem-vasp.submit_canonical_vasp_task` or `chem-remote-cluster.remote_submit_canonical_vasp_task` | No valid ticket or unsafe command |
| 11 | Monitor | `chem-remote-cluster.remote_job_detail`, `remote_slurm_queue`, `remote_vasp_progress` | Only scheduler was checked; OUTCAR/OSZICAR not inspected |
| 12 | Collect | `chem-remote-transfer.remote_collect_vasp_artifacts` | Artifact hashes or transfer manifest missing |
| 13 | Parse | `chem-vasp.vasp_parse_oszicar`, `vasp_parse_outcar_summary`, `vasp_parse_vasprun` | Parser fails or outputs incomplete |
| 14 | Qualify | `chem-vasp.vasp_acceptance_check`, `vasp_compute_task_audit`, result-qualification gate | Gate not passing |
| 15 | Record | `chem-authorization.authorization_record_execution` and compute run registry when task scope allows | Job ID, commands, artifacts, or outcome not recorded |

## Current MCP Gap Capture

When a required controlled step is missing, record the gap rather than fabricate approval. Do not impose that missing research approval step on an ordinary task. Example:

```json
{
  "gap_type": "missing_mcp_capability",
  "engine": "vasp",
  "missing_tool_or_gate": "vasp_parameter_reason_coverage",
  "blocked_step": "parameter reasons",
  "required_behavior": "Block final-ish VASP submit when critical INCAR parameters lack decision-backed reasons.",
  "candidate_test": "test_vasp_submit_blocks_missing_parameter_reason_summary"
}
```

Use those gap items as acceptance criteria for the next MCP optimization batch.

## Parameter Reason Gate

For controlled submission, require parameter-reason coverage. For ordinary work, make the proposed parameters explicit and retain technical input validation; do not require a separate research decision object for each parameter. An unqualified exploratory result must remain labeled as such.

Critical baseline INCAR parameters:

```text
ENCUT, ISPIN, ISMEAR, SIGMA, EDIFF, EDIFFG, ISIF, IBRION, NSW,
MAGMOM, LDAU, LDAUU, LDAUL, LDAUJ
```

Task-family additions:

| Family | Additional reasons |
|---|---|
| `neb` | `IMAGES`, `LCLIMB`, `SPRING`, `IOPT`, `POTIM`, `LWAVE`, `LCHARG` |
| `band` | `ICHARG`, `LWAVE`, `LORBIT`, KPOINTS path |
| `dos` | `NEDOS`, `LORBIT`, dense KPOINTS |
| `phonon` | displacement settings, `IBRION`, `POTIM`, `NFREE` |
| `aimd` | `MDALGO`, `TEBEG`, `TEEND`, `POTIM`, `NSW`, `SMASS` |
| `soc` | `LSORBIT`, `SAXIS`, `MAGMOM`, `GGA_COMPAT` |
| `hybrid` | `LHFCALC`, `HFSCREEN`, `AEXX`, `ALGO`, `TIME` |

## NEB Extra Gate

For NEB, require these before submit:

- Initial and final structures have the same atom count.
- Initial and final structures have the same element order.
- `IMAGES` matches the declared image count.
- `ISIF` does not allow unintended cell changes.
- `LCLIMB`, `SPRING`, and VTST optimizer settings are explicit or recorded as warnings.
- NEB output parsing never substitutes for NEB input validation.

If `vasp_neb_input_consistency_gate` does not exist, record it as a P1 MCP gap.

## Monitoring Rule

Never report VASP status from scheduler state alone. Pair scheduler state with bounded file evidence:

- `remote_job_detail` or `remote_slurm_queue`
- `remote_vasp_progress`
- bounded `OUTCAR`, `OSZICAR`, and `vasp.err` summaries

Report statuses as engineering states:

```text
submitted
running
scheduler_completed
collected
parsed
qualified
blocked
failed
```

Do not report `scientifically_successful` unless product evidence and claim gates exist and pass.

## Output Standard

Report the requested operation, useful result, applicable checks, and remaining limitations. Do not demand every item below for a simple read or ordinary run. For controlled closeout, include:

- decision source mode and refs
- structure package status
- input bundle status
- parameter reason status or gap item
- authorization ticket status
- scheduler/job status
- collected artifact manifest status
- parser status
- result qualification status
- explicit statement: `publication_ready=false` unless a product claim gate has passed

## Common Mistakes

| Mistake | Correct behavior |
|---|---|
| Direct `ssh`/`sbatch` because MCP lacks a gate | For an ordinary task, proceed only when user authorization covers the action and scope; record the MCP gap separately. For `controlled`, retain its required gates. |
| Treating `COMPLETED` as VASP success | Collect, parse, and qualify outputs |
| Printing POTCAR content | Only report order/hash/size |
| Using MLIP-relaxed structure as final DFT evidence | Treat as screening or input proposal only |
| Parser found final energy | Still run result qualification |
