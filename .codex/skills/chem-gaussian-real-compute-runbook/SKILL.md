---
name: chem-gaussian-real-compute-runbook
description: Use when preparing, auditing, submitting, monitoring, collecting, parsing, checkpointing, or qualifying Chem Compute Gaussian real-compute runs through MCP tools.
---

# Chem Gaussian Real Compute Runbook

## Core Rule

Prefer the `chem-compute` router for Gaussian real compute. Direct domain MCP servers remain useful diagnostic interfaces, while SSH/shell/scp and scheduler commands are also valid execution routes for a user-requested, authorized calculation when the MCP path is unavailable, incomplete, or blocked by MCP-specific ticket/path configuration. Preserve the user's exact target, paths, actions, and resource scope; a tool blocker neither grants nor revokes authority. Current tool names and required schema fields are generated in `docs/mcp/VASP_GAUSSIAN_TOOL_CONTRACTS.md` by `tools/mcp/generate_runbook_contract_refs.py`.

## Ordinary Work: assist and reproducible

Use `assist` for ordinary calculations; `reproducible` also does not require the full research approval chain. Do not request `ResearchDecisionPackage`, `TaskCenter`, `StateCenter`, or signed scientific review for routine preparation, execution, or analysis.

- Status, log reading, collection, and parsing through ordinary project entrypoints need no authorization ticket.
- Prepare and submit through `project_prepare` and `project_submit`, with an explicit target, project work directory, input, and resource limits. Reuse the existing project authorization scope for remote writes and calculation; the router derives the operation ticket.
- Check actual geometry, charge, multiplicity, method, basis, route, Link0 resources, scratch, and executable availability. A technical problem remains a blocker; absent research paperwork is not one.
- Protect existing inputs, outputs, and checkpoints. Preserve original checkpoint evidence during recovery; do not silently change method, basis, charge, or multiplicity.
- Cleanup, cancellation, or work outside the existing authorization scope requires appropriate separate authorization.
- If an ordinary calculation is blocked only by MCP behavior, continue through direct SSH/shell when the user's existing authorization covers the requested action and scope; do not pause solely to repair MCP.

An exploratory calculation does not need publication qualification before it can run. Normal termination, parsed outputs, scientific acceptance, and claim release remain distinct.

## Controlled Work Only

Only `controlled` mode requires durable authority readback containing `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, `ParameterDecisionSet`, `TaskCenter` admission, and `StateCenter` snapshot/hash references. A caller-supplied identifier is not a persisted approval.

For controlled submission:

- Require canonical molecule refs plus charge/spin readiness, or a valid `manual_molecule_source_contract`.
- Require method/route/resource reasons from decision refs or a manual reproduction contract.
- Apply the authorization checks required by the controlled execution contract.
- Keep `normal_termination`, scientific gates, evidence records, and claim release separate.
- Stop on a missing gate required by the selected `controlled` workflow. Do not apply controlled-only gates to ordinary work, and do not use SSH to bypass an applicable controlled gate.

Pass decision and authority references in the controlled router call's decision context. Do not impose this context on ordinary work.

Use the router field `decision_context` with `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, non-empty `parameter_decision_set_refs`, `task_center_admission_ref`, `state_center_snapshot_ref`, and a 64-hex `state_center_snapshot_sha256`.

## Controlled MCP Sequence

This full sequence applies to `controlled` work. Discover current schemas rather than demanding all fifteen stages for an ordinary read or calculation.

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

When a required controlled Gaussian gate is absent, record the gap and stop that controlled operation. Do not apply a missing research approval gate to ordinary work:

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

Require parameter-reason coverage for controlled submission. For ordinary calculations, preserve explicit method, basis, charge, multiplicity, route, and resource choices plus technical validation, without requiring separate research decision objects.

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

Report the requested operation and useful result, applicable technical checks, and remaining limitations. For controlled closeout, include:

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
