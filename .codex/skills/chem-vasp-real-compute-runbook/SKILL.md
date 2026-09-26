---
name: chem-vasp-real-compute-runbook
description: Use when preparing, auditing, submitting, monitoring, collecting, parsing, or qualifying Chem Compute VASP real-compute runs through MCP tools.
---

# Chem VASP Real Compute Runbook

## Core Rule

Use this skill to turn the `chem-compute` router into a strict VASP real-compute sequence. Direct `chem-vasp`, `chem-structure`, and `chem-remote-cluster` servers are diagnostic interfaces only; do not use them to bypass the router contract. Current tool names and required schema fields are generated in the repository file `docs/mcp/VASP_GAUSSIAN_TOOL_CONTRACTS.md` by `tools/mcp/generate_runbook_contract_refs.py`.

Before any input materialization, staging, submission, collection, cleanup, or scheduler action, require a successful durable authority readback containing `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, `ParameterDecisionSet`, `TaskCenter` admission, and `StateCenter` snapshot/hash references. A caller-supplied identifier without a persisted readback is a blocker.

Every VASP real-compute path must preserve these boundaries:

- Require `ResearchDecisionPackage` refs or a valid `manual_reproduction_contract`.
- Require a `chem-authorization` ticket before SSH, SLURM, VASP, remote mutation, or artifact movement.
- Never expose POTCAR content; only use order, hash, size, and source summaries.
- Keep scheduler completion, parser success, convergence checks, result qualification, evidence packet construction, and claim release separate.
- Stop on any missing gate. Do not replace a blocked MCP gate with a direct shell command.

Pass the decision and authority references in the router call's decision context. The router may strip that context before the target handler, but the target call must never proceed when the context is missing or incomplete.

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
current MCP contract still requires persisted authority context for these
execution-facing modeling calls; changing that policy requires an MCP code
change, not a Skill-only update.

## Required MCP Sequence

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
| 9 | Submit preflight | `chem-vasp.submit_canonical_vasp_task` with dry-run/preflight mode | Structure/input/decision/auth gates do not pass |
| 10 | Authorized submit | `chem-vasp.submit_canonical_vasp_task` or `chem-remote-cluster.remote_submit_canonical_vasp_task` | No valid ticket or unsafe command |
| 11 | Monitor | `chem-remote-cluster.remote_job_detail`, `remote_slurm_queue`, `remote_vasp_progress` | Only scheduler was checked; OUTCAR/OSZICAR not inspected |
| 12 | Collect | `chem-remote-transfer.remote_collect_vasp_artifacts` | Artifact hashes or transfer manifest missing |
| 13 | Parse | `chem-vasp.vasp_parse_oszicar`, `vasp_parse_outcar_summary`, `vasp_parse_vasprun` | Parser fails or outputs incomplete |
| 14 | Qualify | `chem-vasp.vasp_acceptance_check`, `vasp_compute_task_audit`, result-qualification gate | Gate not passing |
| 15 | Record | `chem-authorization.authorization_record_execution` and compute run registry when task scope allows | Job ID, commands, artifacts, or outcome not recorded |

## Current MCP Gap Capture

When a required step names a tool that is not implemented or not strong enough, do not improvise. Emit a gap item in this shape:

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

If `vasp_parameter_reason_coverage` exists, require it before final-ish submit. If it does not exist, block final-ish submit unless the current task explicitly allows scaffold-only or analysis-only work.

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

When using this skill, return:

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
| Direct `ssh`/`sbatch` because MCP lacks a gate | Stop and record MCP gap |
| Treating `COMPLETED` as VASP success | Collect, parse, and qualify outputs |
| Printing POTCAR content | Only report order/hash/size |
| Using MLIP-relaxed structure as final DFT evidence | Treat as screening or input proposal only |
| Parser found final energy | Still run result qualification |
