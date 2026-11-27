---
name: chem-gaussian-real-compute-runbook
description: Use when preparing, auditing, submitting, monitoring, collecting, parsing, checkpointing, or qualifying Chem Compute Gaussian work through MCP or an already authorized direct cluster route.
---

# Chem Gaussian Real Compute Runbook

Keep the MCP `task_id` and `task_record_ref`; query existing receipts through `chem_compute_project_tasks`. Save new scientific checks on the same task using `view=annotate`, `note` and `evidence_refs`. Do not duplicate MCP replies into per-call JSON or session caches. Retain actual inputs, logs and checkpoints as files; export a review only when requested. Upload only the selected Gaussian input and its required runtime/checkpoint dependencies, keeping audit JSON and hash manifests local. Read background evidence through `events`/`snapshot` and acknowledge handled events.

## Core Rule

Prefer `chem_compute_project_*` for ordinary Gaussian work. Discover domains with `chem_compute_list_servers`, inspect the live `gaussian` and `remote-cluster` schemas with `chem_compute_list_tools`, and invoke domain tools through `chem_compute_call_tool`. Generated contract docs and names in this skill are examples, not a complete live inventory. SSH/shell/scp and scheduler commands are also valid routes for a user-requested, authorized calculation when MCP is unavailable, incomplete, or blocked by MCP-specific behavior. Preserve the user's exact target, paths, actions, and resource scope; a tool blocker neither grants nor revokes authority.

Chem Compute MCP is actively improving. Confirm an apparent missing or incomplete capability against live discovery, then use the authorized direct route for ordinary work if it can complete the same operation. Record the exact MCP gap and direct-route outcome as described in `chem-real-compute-orchestration`; keep this separate from Gaussian termination and scientific qualification. `controlled` gates still apply.

For MCP-managed project files, follow the shared layout: local run files in `03_计算/<readable_name>_NN`, remote run files in `calculations/<english_name>_NN`, and analysis outputs in the matching analysis area, all within three directory levels. Retries reuse the bound path; a new continuation is a sibling run. Do not add engine/task-ID/collected/date/UUID wrapper folders or overwrite collected outputs.

When the submit route supports a background monitor, the Agent selects its notification profile (normally `auto`) without asking the user. Ordinary progress stays quiet; wake messages lead with readable Chinese status and next steps, with IDs and hash-checked snapshot references below.

## Ordinary Work: assist and reproducible

Use `assist` for ordinary calculations; `reproducible` also does not require the full research approval chain. Do not request `ResearchDecisionPackage`, `TaskCenter`, `StateCenter`, or signed scientific review for routine preparation, execution, or analysis.

- Read-only status, log reading, and local parsing need no write ticket. `chem_compute_project_collect` defaults to a preview; `execute=true` performs collection under the applicable project authorization scope.
- Apply later user-authorized resource/action changes before consulting old ticket limits. Create a new ID through the existing `authorization_create_project_lease`, preserve the previous execution record, and pass the returned `lease_path` explicitly as `project_lease_path`; do not reuse a stale ticket or ask for the same permission again. Reconcile the new scheduler resources with `%nprocshared` and `%mem`. Retain constraints the user did not change; an agent's earlier resource choice is not itself a user limit.
- With complete input and execution choices, call `chem_compute_project_submit(execute=true)` directly when the user requests calculation. Keep explicit target, project work directory, input and resource limits; the service performs preflight internally. Use `execute=false` only when the user requests a preview, scientific choices remain unresolved or diagnosis needs it. `chem_compute_project_prepare(execute=true)` remains available for preparing/staging inputs independently. Reuse the existing project lease for ordinary remote writes and calculation.
- Once submission returns a trusted job ID, wait for monitor events; do not immediately run a fixed sequence of status, queue, detail and progress. The same persisted task/input/resources reuse the confirmed job; only an uncertain response or conflicting identity requires reconcile. Input corrections preserve the original delivery goal and return to `submit_ready` after preparation succeeds.
- `chem_compute_project_status` defaults to lightweight scheduler observation. Request progress or intermediate logs explicitly when needed for diagnosis. Requested collection runs once with `execute=true`; a file-list preview is only needed when explicitly requested.
- Daily molecular preparation can use `input_bundle_arguments` with exactly one `smiles` or read-only XYZ/MOL/SDF `structure_path`, plus explicit `scientific_spec` values for method+basis or route, integer charge and multiplicity, and resource limits. The supported preparation path renders a single-section Cartesian input, stages it, verifies readback, and runs submission preflight; custom basis/ECP, Link1, or checkpoint-read cases need their specialized path. `execute=false` does not render or stage files.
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

Rows named `server.tool` identify a domain catalog entry and are invoked through `chem_compute_call_tool`, not as separate required MCP endpoints.

| Step | Purpose | MCP/tool surface | Stop when |
|---|---|---|---|
| 1 | Molecule readiness | `gaussian.gaussian_submit_ready_task` | Canonical molecule, charge, spin, or manual source contract missing |
| 2 | Route audit | `gaussian.gaussian_route_check` and input audit/render handlers | Method, basis, job type, or route options unclear |
| 3 | Parameter reasons | `gaussian.gaussian_parameter_reason_coverage`; inspect its `gate_status` | Method, basis, route, charge, spin, or resource rationale is missing |
| 4 | Link0 resources | Discover `gaussian` tools such as `gaussian_rewrite_link0_resources` and `gaussian_audit_resource_policy` | `%mem`, `%nprocshared`, `%chk`, or scheduler resources conflict |
| 5 | Authorization | Discover `authorization` tools and inspect the actual submit preflight | The selected mode's applicable authorization check fails |
| 6 | Module probe | Discover `remote-cluster.remote_gaussian_module_probe` | Gaussian module/executable unavailable |
| 7 | Scratch check | Discover `remote-cluster.remote_gaussian_scratch_check` | Scratch path unavailable or unsafe |
| 8 | Stage | Discover `remote-transfer.remote_stage_gaussian_bundle` | Input bundle or manifest missing |
| 9 | Submit | Use `chem_compute_project_submit` for daily work; discover specialized Gaussian submit tools when needed | Submit preflight blocks |
| 10 | Monitor | Discover `remote-cluster.remote_gaussian_status`, `remote_gaussian_tail_log`, `remote_gaussian_progress` | Only scheduler was checked; log was not inspected |
| 11 | Collect | Use `chem_compute_project_collect` or discovered `remote-transfer` collectors and hash checks | Collection was not explicitly executed or the artifact manifest is incomplete |
| 12 | Parse | Discover `gaussian` parsers such as `gaussian_parse_log_summary`, `gaussian_parse_fchk_with_cclib` | Parser fails or critical sections are missing |
| 13 | Checkpoint utilities | Discover current `gaussian` checkpoint utilities | Checkpoint missing or utility unavailable |
| 14 | Scientific gate | Discover current Gaussian task-family gates and inspect the actual result | Normal termination lacks scientific acceptance |
| 15 | Record | Use the applicable router execution record and task response | Job ID, commands, artifacts, or outcome are not recorded |

`gaussian_parameter_reason_coverage` is a registered, standalone audit that returns `gate_status`; its existence does not prove every Gaussian submit route automatically enforces it. For controlled work, satisfy the selected contract and inspect the actual preflight/submit response. Declare an MCP gap only after live discovery confirms the needed operation or schema is absent.

## Parameter Reason Gate

For controlled review, run the registered parameter-reason audit and use its returned blockers according to the selected execution contract. The audit alone does not submit or establish enforcement by another tool. For ordinary calculations, preserve explicit method, basis, charge, multiplicity, route, and resource choices plus technical validation, without requiring separate research decision objects.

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

Use scheduler state for ordinary status requests. Diagnose Gaussian progress or termination with bounded log evidence when requested or when monitor events indicate a problem:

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
