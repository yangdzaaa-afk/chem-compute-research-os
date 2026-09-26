---
name: chem-gaussian-real-compute-runbook
description: Use when preparing, auditing, submitting, monitoring, collecting, parsing, checkpointing, or qualifying Chem Compute Gaussian real-compute runs through MCP tools.
---

# Chem Gaussian Real Compute Runbook

## Core Rule

Use this skill to route Gaussian real compute through the `chem-compute` router. Direct `chem-gaussian`, `chem-remote-cluster`, and `chem-remote-transfer` servers are diagnostic interfaces only. Current tool names and required schema fields are generated in the repository file `docs/mcp/VASP_GAUSSIAN_TOOL_CONTRACTS.md` by `tools/mcp/generate_runbook_contract_refs.py`.

Before any Gaussian input staging, submission, checkpoint operation, collection, cleanup, or scheduler action, require a successful durable authority readback containing `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, `ParameterDecisionSet`, `TaskCenter` admission, and `StateCenter` snapshot/hash references. A caller-supplied identifier without a persisted readback is a blocker.

Every Gaussian real-compute path must preserve these boundaries:

- Require canonical molecule refs plus charge/spin readiness, or a valid `manual_molecule_source_contract`.
- Require method/route/resource reasons from decision refs or a manual reproduction contract.
- Require authorization before SSH, scheduler submit, cancel, scratch cleanup, or artifact movement.
- Keep `normal_termination`, scientific gates, evidence records, and claim release separate.
- Stop on any missing gate. Do not replace blocked MCP gates with direct shell commands.

Pass the decision and authority references in the router call's decision context. The router may strip that context before the target handler, but the target call must never proceed when the context is missing or incomplete.

Use the router field `decision_context` with `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, non-empty `parameter_decision_set_refs`, `task_center_admission_ref`, `state_center_snapshot_ref`, and a 64-hex `state_center_snapshot_sha256`.

## Required MCP Sequence

| Step | Purpose | MCP/tool surface | Stop when |
|---|---|---|---|
| 1 | Molecule readiness | `chem-gaussian.gaussian_submit_ready_task` | Canonical molecule, charge, spin, or manual source contract missing |
| 2 | Route audit | `chem-gaussian.gaussian_route_check` and input audit/render handlers | Method, basis, job type, or route options unclear |
| 3 | Parameter reasons | `chem-gaussian.gaussian_parameter_reason_coverage` when available | Critical reasons missing; if tool absent, record as MCP gap |
| 4 | Link0 resources | `gaussian_rewrite_link0_resources`, `gaussian_link0_resource_check` | `%mem`, `%nprocshared`, `%chk`, or scheduler resources conflict |
| 5 | Authorization | `chem-authorization.authorization_create_ticket`, Gaussian submit ticket validation | Ticket invalid, expired, or command not allowed |
| 6 | Module probe | `chem-remote-cluster.remote_gaussian_module_probe` | Gaussian module/executable unavailable |
| 7 | Scratch check | `chem-remote-cluster.remote_gaussian_scratch_check` | Scratch path unavailable or unsafe |
| 8 | Stage | `chem-remote-transfer.remote_stage_gaussian_bundle` | Input bundle or manifest missing |
| 9 | Submit | `chem-remote-cluster.remote_submit_canonical_gaussian_task` | Submit preflight blocks |
| 10 | Monitor | `remote_gaussian_status`, `remote_gaussian_tail_log`, `remote_gaussian_progress` | Only scheduler was checked; log not tailed |
| 11 | Collect | `remote_collect_gaussian_outputs`, `remote_gaussian_hash_check` | Log/checkpoint/fchk/cube manifest missing |
| 12 | Parse | `gaussian_parse_log_summary`, `gaussian_parse_fchk_with_cclib` | Parser fails or critical sections missing |
| 13 | Checkpoint utilities | `gaussian_check_chk`, `gaussian_formchk`, `gaussian_unfchk`, `gaussian_restart_from_chk` | Checkpoint missing or utility unavailable |
| 14 | Scientific gate | Gaussian gate handler and recovery tools | Normal termination lacks scientific acceptance |
| 15 | Record | `authorization_record_execution` and compute run registry when task scope allows | Job ID, commands, artifacts, or outcome not recorded |

## Current MCP Gap Capture

When a required Gaussian gate is absent, emit a gap item and stop:

```json
{
  "gap_type": "missing_mcp_capability",
  "engine": "gaussian",
  "missing_tool_or_gate": "gaussian_parameter_reason_coverage",
  "blocked_step": "parameter reasons",
  "required_behavior": "Block final-ish Gaussian submit when method, basis, route, charge, multiplicity, or Link0 resources lack reasons.",
  "candidate_test": "test_gaussian_submit_ready_blocks_missing_reason_gate"
}
```

Use these gap items as acceptance criteria for the next MCP optimization batch.

## Parameter Reason Gate

If `gaussian_parameter_reason_coverage` exists, require it before final-ish submit. If absent, record a P1 MCP gap.

Critical baseline fields:

```text
method, basis, job_type, charge, multiplicity, %nprocshared, %mem, %chk
```

Task-family additions:

| Family | Additional reasons |
|---|---|
| `opt` | optimizer settings, SCF settings |
| `freq` | frequency purpose, temperature policy, scale-factor policy |
| `opt_freq` | optimizer, frequency, SCF, thermal correction policy |
| `td` | TD settings and state count |
| `irc` | direction, step size, max points |
| `scan` | coordinate choice and `ModRedundant` section |

## Monitoring Rule

Never report Gaussian status from scheduler state alone. Pair scheduler state with bounded log evidence:

- `remote_gaussian_status`
- `remote_gaussian_tail_log`
- `remote_gaussian_progress`
- checkpoint/fchk state when relevant

Report these states separately:

```text
submitted
running
scheduler_completed
normal_termination
collected
parsed
scientific_gate_passed
blocked
failed
```

Do not report `scientifically_successful` unless product evidence and claim gates exist and pass.

## Recovery Rule

Use recovery tools only inside the authorization boundary:

- classify error before proposing recovery
- preserve original input, route, and checkpoint refs
- do not silently change method, basis, charge, multiplicity, or scientific defaults
- record whether restart is a continuation, resource adaptation, or method change proposal

Scratch cleanup and job cancellation require explicit authorization.

## Output Standard

When using this skill, return:

- molecule readiness status
- route/input audit status
- parameter reason status or gap item
- Link0/resource status
- authorization ticket status
- module/scratch status
- scheduler/job/log status
- collected artifact manifest status
- parser/checkpoint status
- scientific gate status
- explicit statement: `publication_ready=false` unless a product claim gate has passed

## Common Mistakes

| Mistake | Correct behavior |
|---|---|
| Treating `Normal termination` as final success | Run scientific gates and evidence checks |
| Changing `%nprocshared` without provenance | Use resource rewrite/check tools and record adaptation |
| Cleaning scratch directly | Require explicit cleanup authorization |
| Restarting from checkpoint after method changes | Treat as new method/modeling decision or manual reproduction |
| Only checking `squeue` | Tail log and parse progress |
