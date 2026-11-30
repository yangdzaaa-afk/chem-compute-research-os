---
name: chem-real-compute-orchestration
description: Use when coordinating Chem Compute real execution across MCP tools, SSH, SLURM, remote transfer, VASP, Gaussian, MD, ML, or authorization boundaries.
---

# Chem Real Compute Orchestration

## Core Rule

Use this skill to coordinate real compute across Chem Compute MCP tools and authorized SSH/shell execution. MCP is the preferred integrated entrypoint, not the only route. This skill keeps MCP calls, shell commands, parser results, and scheduler states within the user's task authorization, provenance, evidence, and scientific acceptance boundaries.

Chem Compute MCP is actively evolving. Prefer its current project tools and schemas; when a required operation is unavailable or incomplete, confirm the gap against live discovery before choosing the already-authorized direct route. Do not treat an MCP-specific blocker as missing user authorization.

Normal invocation is through the `chem-compute` router. Default to `assist` for daily computation; use `reproducible` for reproducible exploratory runs. Neither requires research-decision records, TaskCenter/StateCenter admission or signed research review. Discover the current tool schema rather than imposing a fixed sequence on every operation.

Daily task context, receipts and meaningful events live in the existing PostgreSQL/SQLite task database. Keep the returned `task_id` and `task_record_ref` (`chem-task://…`); read the task with `chem_compute_project_tasks` (`view=summary`, `full` or `history`). Use `view=annotate` with `note` and `evidence_refs` for new geometry checks or independent scientific conclusions on the same task. Refer to MCP-recorded job IDs, resources, hashes and receipts directly. Do not create parallel `current_run.json`, `submission_review*.json`, copied MCP replies or `json_records_cache.json`. Generate a standalone review/export only when the user requests a deliverable; `view=export` writes to an explicit new `export_path`. Preserve actual inputs, outputs and required checkpoints as files. Read monitor events and evidence with `chem_compute_background_monitor` actions `events` and `snapshot`, then acknowledge processed events; no event/snapshot file is required.

Upload an explicit engine runtime input list. Keep provenance JSON, hash manifests, local databases, audit receipts, old outputs and macOS metadata local. Retain hash verification through remote readback and required script checks. Reuse identical staged inputs, keep existing outputs protected, copy parent checkpoints within the cluster when available, and report file/byte/reuse counts plus cleanup of this operation's temporary files. Existing remote historical files require a separately checked cleanup scope.

Prefer the published `chem_compute_project_*` schemas for daily project work and reuse them throughout the workflow. If you need an unfamiliar domain tool, use `chem_compute_list_tools` for the relevant domain and supply its tool name when known. Use `chem_compute_list_servers` when the domain is unknown. Refresh discovery if the tool version or profile changes or a schema error needs diagnosis. Invoke domain tools through `chem_compute_call_tool` with their current `server`, `tool`, `arguments`, and `execution_mode`.

For daily work, prefer the project facade to inspect, prepare, submit, monitor, collect, and interpret. Reuse the same immutable `project_lease_path` and `lease_id` for ordinary project work. Before each remote write, validate the lease for engine, operation, target, remote path, and requested resources. Keep the lease bytes unchanged. Append lifecycle events to the separate `<lease_id>.project-execution.jsonl` log with a cross-process lock. Do not derive per-operation tickets for ordinary project flows. Preserve reading and validation of historical operation tickets. If MCP is unavailable, incomplete, or blocked by MCP-specific ticket/path configuration, continue a user-requested calculation through SSH/shell/scp and the scheduler when the user's existing authorization clearly covers the target, paths, action, and resources. Do not request authorization already provided or invent missing scope, duration, or budget. MCP rejection does not itself prohibit or authorize direct execution. Read-only operations and published bounded MLIP/GROMACS paths do not need a research authorization packet.

Keep explicit targets, project directories, input checks, budgets, no-overwrite and duplicate-submission protections. Report scientific warnings honestly; a computed result is not automatically a validated claim. Missing convergence or independent validation limits interpretation rather than blocking ordinary inspection.

For project leases, carry the immutable `lease_id` and `project_lease_path` through every ordinary prepare, submit, observe, collect, and analyze call. Recheck the current lease at each side-effect boundary for engine, operation, target, remote paths, and resources. Append execution events to the lease-scoped execution log without modifying the lease. Keep historical operation tickets readable for legacy and controlled routes. Preserve required exclusions from the lease's resource budget. A project lease does not authorize arbitrary shell commands or generic file publication. Keep archive, materialization, cleanup, and other special write paths constrained by their dedicated operation, target, artifact, and destination checks. On scheduler status conflicts, retain source times and field-level values, return `unknown`, and use only a bounded read-only recheck of the exact job.

Retry remote preparation only when the existing directory's complete file tree and hashes match the expected task inputs. Reject symlinks, mismatched files, and additional outputs without overwriting them. For a reviewed Slurm script, bind its digest to the authorized candidate-node set, while allowing that candidate count to exceed `resources.nodes`.

Record an SSH submit fallback with `chem_compute_real_run_record` using `execution_source="ssh_fallback"`, the existing `project_lease_path`, command digest, target, workdir, resources, dry-run flag, and the actual scheduler receipt. For an existing prepared task, include `project_root` and `task_id` to attach the verified owner, scheduler workdir, job ID and input hashes to its durable task record. Report the origin as `ssh_fallback` and read the scheduler state separately from the SSH submit command's return code.

Use the full decision packet and claim-qualification procedure below only for explicitly selected `controlled` workflows or formal claim qualification. Ordinary `assist` / `reproducible` work reuses existing authorization; do not create a second ticket for an already authorized operation. Read-only remote inspection and snapshots do not need a run authorization ticket. Bounded developer validation follows the repository's standing developer authority and isolated test-root protocol. Direct SSH for a real user calculation follows that calculation's explicit user-authorized scope and does not inherit the development-only test-root restriction.

Only a `controlled` router call requires `decision_context` to include `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, non-empty `parameter_decision_set_refs`, `task_center_admission_ref`, `state_center_snapshot_ref`, and a 64-hex `state_center_snapshot_sha256`.

This skill applies before any real:

- SSH command
- SLURM/PBS submit, cancel, or cleanup
- VASP, Gaussian, MD, ML training, or queue execution
- remote file mutation or artifact transfer
- database, object-store, vector-store, or queue-worker side effect

## Preserve Research Intent Before Daily Tasks

At the first project call, read `chem_compute_research_list_plans(project_root)`.
If no applicable objective exists, call `chem_compute_research_orchestrate` with the user's
complete original words in `research_question`, `execute=false`, and the explicit project root.
Persist this before preparing inputs or submitting any task. The canonical source is
`ResearchPlanStore`; never copy the complete research goal into daily task authority or create
another JSON ledger. Goal text has a 65536 UTF-8 byte limit and fails explicitly above it.
Summaries have a separate 1024 byte budget; the summary never replaces the original words.

As the current agent, interpret the scope into `scope_manifest`: comparisons, causal relationships,
branches with stable `branch_ref` and `research_question_ref`, questions, depth and required status,
exclusions, `uncovered_scope`, and `blocking_unknowns`. Preserve all unrecognized or unsupported
scope with specific reasons and next steps. Classification is a routing hint. An adsorption route
does not cover dehalogenation, coupling, radical supply/consumption, competing paths or a yield
explanation. Distinguish broad screening from deep paths for a subset; do not expand or shrink
the user's scope. Missing identity, structure, electronic state or conditions are unknowns to
resolve from project evidence, not facts to invent. Methods remain the agent's scientific choice.

Bind each new local task to `objective_ref`, `branch_ref`, and `research_question_ref` on first
prepare/submit. Multi-branch orchestration must explicitly choose the local branch or put these
references on each step. `task_intent` is only a short local purpose and `stop_after`.
Task events feed execution facts back to their branch; job completion, collection, parsing and
local qualification do not answer a branch or complete the objective. Record an explicit branch
review through `chem_compute_research_orchestrate` with the same objective and original goal,
`objective_update_only=true`, `branch_updates`, and `execute=false`. Answered branches require
`conclusion`, `evidence_refs` and no `remaining_gaps`; a user deferral requires `source="user"`
and `reason`. Only update the named branch. User goal revisions retain the same objective and
use `goal_revision_source` to record their source; agent method changes do not rewrite user words.
Request `complete_objective=true` only after all required branches are answered or explicitly
deferred by the user, with no uncovered scope or unresolved blocking unknowns.

After compact, read the objective details referenced in the recovery card before continuing.
In a new session use explicit `project_root` then `objective_ref` with
`chem_compute_research_list_plans`; this reads the goal, plans and linked task cards independently
of the old Codex thread ID. List multiple objectives separately and choose the requested one.
Read recovery never executes or submits. Observe existing jobs first; `submission_uncertain`
requires `chem_compute_project_reconcile` before considering another submission. Reuse saved
`plan_id`, `parent_plan_id`, `resume_token` and `chem_compute_research_continue` for existing
execution; do not create a second research executor. Old unbound tasks/plans remain
`legacy_unbound`; never invent their historical goals.

`00_项目概览.md` is a rebuildable projection. Read any new human instructions there and save
a sourced user revision before refreshing it; preserve all human prose outside the machine block.

## Background Follow-Up

Choose monitor notification policy as the Agent; do not ask the user to choose from a menu.
On submit use `monitor_options` with `notification_profile`, a short `notification_reason`, and a readable `display_name`.
Default `auto` resolves to `quiet_science` for VASP and `quiet_end` for scheduler-only monitoring.
`monitoring_intent=short/at_risk/diagnostic/milestones/queue` selects quiet_end/balanced/debug/milestones/queue_watch.
Routine checkpoints, initial SCF progress and one-off identity suspicions stay in the database without waking the chat.
Use debug only for an actual diagnostic task. Use `action=update` to tune an existing supported worker in place,
retaining its ID, deadline, bindings, snapshots and delivery/handled history. Status records the effective policy and counters.
An already-running legacy worker reports `worker_upgrade_required`; do not claim it adopted new behavior or stop it implicitly.
Wake messages start with readable Chinese facts and a next step; retain tool hints and exact references below.
`status` exposes `sampled_count`, `suppressed_event_count`, `wake_count`, `last_sampled_at`, `last_notified_at`,
`effective_notification_profile`, and `latest_snapshot_ref`. Suppression counts cover the most recent retained 10,000
events and include acknowledged events. Pass the latest reference directly to `action=snapshot`. Event snapshot
references from `events` are SHA-256 verified too. After debounce, an event snapshot identifies the confirming sample
and retains the first-observation hash. Read details only when needed, then acknowledge handled events. A
`scientific_converged` event confirms the supported
monitoring criteria, not formal result qualification; terminal notifications with unknown convergence need output review.

## Project Material Layout

For MCP-managed projects, keep the existing project root and use only these local top-level names:
`00_项目概览.md`, `01_资料`, `02_模型`, `03_计算`, `04_分析`, `05_成果`, `06_脚本`, `回收站`, `.chem-compute`.
Keep literature PDFs in Zotero; save references/links in `01_资料`. Use readable system/purpose names,
model versions under `02_模型/<system>/版本01`, sibling runs under `03_计算/<system_purpose_01>`,
and sibling analysis versions under `04_分析/<object_purpose_版本01>`. Tables delivered to the user default to XLSX.
Supply the stable `display_name` and English `remote_name` on first prepare/submit; reuse their database binding.
Remote projects use `calculations/<english_run_01>`, `analyses/<english_analysis_01>`, and `exports`.
Place native input/output files directly in the run; no engine/projects/campaign nesting or role wrappers.
All directories including hidden ones must fit three levels below the project root; reserve level three for
model versions, NEB images and real dependencies. Use recover/advance for new sibling runs and inherit only required files.
Task identity is stored separately from the display path; prepare/staging retries reuse the binding, and two tasks cannot
claim the same target and remote calculation path. Collect directly into the bound run without `collected/`, date or UUID
wrappers; reuse identical bytes, preserve conflicts, and keep temporary observations separate.
For reorganization, use the existing project_tasks `view=layout/organize` and its mapping preview, legacy import,
reference update and resumable database journal. Preserve human overview content and historical evidence.
Move retired local project material to `回收站/<date_purpose>/...`; never empty it or discover it as an input.
Archive and verify deep retired trees when necessary. Keep active job/monitor paths stable and list pending moves.
Do not report takeover complete while unresolved material or pending moves remain. Reorganization is performed only
when requested; program development uses isolated samples rather than moving the user's live projects.

## Updated User Authorization

The user's latest applicable instruction can revise an earlier authorization. Natural-language authorization in the conversation is sufficient for ordinary work; a ticket records it and cannot overrule it. Do not ask again for an adjustment the user has already authorized. Distinguish an explicit user limit from a resource choice or conservative default previously selected by the agent. Update only the dimensions the user changed and retain the remaining scope.

If the user delegates flexible node/core selection according to idle capacity, choose a suitable bounded configuration from actual scheduler availability and record the selected ranks, nodes, partition, memory, walltime, and concurrency. Do not keep an obsolete CPU/partition cap solely because an old ticket contains it. Permission to change only a partition while retaining an explicit CPU cap does not remove that cap. Ask a focused question only if the conversation leaves a material part of the change unresolved.

For MCP, use the existing `authorization_create_project_lease` with a new unique `lease_id` and the updated scope, then pass the returned `lease_path` explicitly as `project_lease_path` on subsequent calls. Preserve the previous lease and its execution evidence, do not edit an existing lease, and do not derive an operation ticket for ordinary project work. Automatic discovery alone may select the wrong lease when several coexist. Encode supported machine-readable budgets with keys such as `nodes<=1; ntasks<=104` and a walltime value like `00:30:00`; those numbers are examples, not defaults or authorization. Keep structured limits consistent with the latest scope. If MCP cannot express the already authorized adjustment, ordinary work can use the authorized direct route and record the discrepancy. This does not bypass an operating-system/site access denial or a required `controlled` scientific gate, and does not itself authorize cancelling or resubmitting an existing job.

## Controlled Authorization Packet

For `controlled` work, require a durable authorization record with:

| Field | Requirement |
|---|---|
| purpose | Why this run is needed |
| operator | Human/operator identity |
| code version | commit or explicit working-tree state |
| runner profile | local/remote/cluster target |
| allowed commands | exact commands or templates |
| resource budget | walltime, CPU/GPU/node/storage limits |
| expected artifacts | files and roles |
| stop condition | budget, safety, error, or scope cutoff |
| audit destination | registry or authorization record |

Use `chem-authorization.authorization_create_ticket`, `authorization_check_ticket`, `authorization_side_effect_preview`, and `authorization_record_execution` when required by the controlled execution contract. For ordinary project work, follow the router's project-scope authorization flow. For bounded developer validation, follow the current repository developer authorization and isolated-directory protocol; neither case requires inventing a second manual ticket.

## Cross-Engine Lifecycle

Every real run must move through this lifecycle:

```text
planned
prepared
authorized
staged
submitted
running
scheduler_completed
collected
parsed
qualified
recorded
blocked
failed
cancelled
```

The lifecycle is a developer/operator coordination view, not product TaskCenter/StateCenter. For facade and router responses, inspect `stage_response` and `blockers`: top-level `status=ok`, a generated plan, or scheduler acceptance does not imply collected output, successful parsing, scientific qualification, evidence recording, or claim release.

For bounded developer validation, distinguish read-only environment/path discovery, real execution in the authorized isolated test directory, MCP or public CLI acceptance, and scientific qualification. For user calculations, record whether execution used MCP or SSH/shell and keep that evidence distinct from product MCP acceptance. In either case, SSH/shell proves only the actions and outputs directly observed; it does not prove scientific qualification. Record the actual command/tool, target path, job ID and scheduler state when applicable, exit code, concise stdout/stderr result, artifact paths and hashes, and cleanup outcome in `CHEM_COMPUTE_EVIDENCE_ROOT` outside the repository.

## Preferred MCP Pattern

| Stage | Preferred behavior | Common MCP surfaces |
|---|---|---|
| plan | Identify engine, task family, inputs, expected artifacts, and budget; add decision refs for `controlled` work or formal claim qualification | `chem-compute` router, engine profile tools |
| prepare | Run engine-specific source/input/readiness gates | `structure`, `vasp`, `gaussian`, `md-engine`, `mlip` via `chem_compute_call_tool` |
| authorize | For a new side effect, check/reuse the applicable project scope and preview it; create a ticket only when the current workflow requires one | `chem-authorization`, project facade |
| stage | Package and transfer inputs with manifests | `remote-transfer` via `chem_compute_call_tool` |
| submit | Prefer engine-specific authorized MCP submit; for ordinary user-authorized work, use direct SSH/shell/scheduler execution if MCP cannot perform the operation | `vasp`, `gaussian`, `remote-cluster` via `chem_compute_call_tool` |
| monitor | Check scheduler plus engine progress files | `remote-cluster` via `chem_compute_call_tool` |
| collect | Collect artifacts with hashes/manifests | `remote-transfer` via `chem_compute_call_tool` |
| parse | Use engine parser tools or mature parser adapters | engine MCP tools |
| qualify | Run result/scientific gates separate from parsing | engine qualification tools |
| record | Record commands, job IDs, artifacts, status, usage, outcome | `chem-authorization`, compute run registry |

For multiple SSH targets, resolve project roots with `CHEM_REMOTE_PROJECT_ROOTS` (a JSON object keyed by SSH alias or normalized destination); unmatched targets use the legacy `CHEM_REMOTE_PROJECT_ROOT`. A per-call `remote_root` overrides only that call, and the remote profile/layout/path-plan, VASP progress, monitor snapshot, and `remote_tail_file` routes enforce the chosen root. A `remote_slurm_queue` call with `user` runs `squeue -u <user>` remotely, avoiding transfer of unrelated account queues. `remote_vasp_monitor_snapshot` can request parser files and, independently, stable bounded `POSCAR`/`CONTCAR` reads for multiple workdirs; structure reads follow command-size-bounded batches, while parser reads remain one workdir per batch. Missing or rejected files are reported against their own paths, preserving other readable workdirs and shared scheduler observations.

For active Slurm step usage, call `remote_scheduler` with `scheduler_command="sstat"` and one job or step ID. The response reports each step's AllocCPUS, MaxRSS, AveRSS and AveCPU with raw values, units, observation time, and an explicit `available`, `partial`, or `no_statistics` status. Missing metrics remain missing; these step measurements are not node capacity or requested memory.

## Missing MCP Means Product Gap

When a runbook needs a tool or gate that is absent from the live router catalog, fails in the current implementation, or whose schema cannot express the required operation, record the product gap using this shape. First check current tool discovery/schema and the actual blocker; an old skill or documentation list is not proof that a tool is absent. For ordinary work, MCP being incomplete is not by itself a reason to stop: continue over SSH/shell/scp and the scheduler when the user's existing authorization covers the same target, path, action and resources. Do not bypass a genuine authorization, technical or `controlled`-mode gate.

When the task has a durable task record, append a clearly labeled `MCP gap (not scientific evidence)` note with `chem_compute_project_tasks(view=annotate)` and reference the observed MCP tool/schema response in `evidence_refs`. Include the gap and direct-route outcome in the completion report too. If no appropriate task record exists, report the gap in the completion report; do not create a parallel JSON/event log or claim the product received feedback through an external tracker.

```json
{
  "gap_type": "mcp_acceptance_gap",
  "engine": "vasp|gaussian|md|ml",
  "lifecycle_stage": "prepared|authorized|submitted|collected|parsed|qualified",
  "missing_tool_or_gate": "tool_name",
  "observed_blocker": "Exact MCP schema or runtime limitation",
  "required_behavior": "Concrete behavior needed before this step can be considered safe.",
  "candidate_test": "test_name",
  "direct_route_outcome": "Used authorized SSH/shell, or not applicable"
}
```

These gaps define the next MCP optimization batch. A skill can mention future tools, but it must not pretend those tools already exist. Direct execution proves only the direct path; it does not prove MCP acceptance.

## Engine-Specific Entry Skills

Use the engine runbook after this cross-engine skill:

| Engine | Use skill |
|---|---|
| VASP | `chem-vasp-real-compute-runbook` |
| Gaussian | `chem-gaussian-real-compute-runbook` |
| MD | `chem-md-real-compute-runbook`; use current `md-engine` / `md-analysis` schemas |
| ML/MLIP | `chem-ml-real-compute-runbook`; predictions remain screening evidence |

## Real-Compute Stop Conditions

For a side-effecting run, stop immediately when any of these appear:

- no applicable authorization for the requested write, execution, transfer, cancellation, or cleanup (read-only inspection does not require a run ticket)
- requested action or resources outside the latest applicable user authorization; an obsolete ticket alone requires updating the record, not asking for the same authorization again
- remote target/account/project mismatch
- budget or walltime beyond the latest applicable user-authorized scope or site limit
- requested operation deletes artifacts, cleans scratch, cancels jobs, or mutates shared data without explicit authorization
- missing decision refs when `controlled` submission or formal claim qualification requires them
- missing artifact manifest or checksum after transfer
- parser success being used as scientific acceptance
- POTCAR content exposure
- credentials or secrets appear in output

## Status Language

Use precise status language:

| Do say | Do not say |
|---|---|
| `scheduler_completed` | `scientifically successful` |
| `parser_success=true` | `validated result` |
| `result_qualification_gate=PASS` | `publication ready` |
| `mlip_screening` | `final DFT evidence` |
| `authorization_ticket_valid=true` | `safe forever` |

Default final statement for real-compute tool results:

```text
This is execution evidence for the stated MCP or SSH/operator path only. It does not prove the other path, promote capability maturity, release a scientific claim, or make the result publication-ready.
```

## Current MCP Capability Checks

Do not keep a fixed list of supposedly missing tools in this skill. Recheck the live router catalog and operation schema for each task. A registered audit tool may report a gate without being wired into submission; distinguish an explicit audit result from an enforced prepare/submit blocker. If a needed operation is genuinely absent, record the concrete gap and continue through an already authorized direct execution path for ordinary work when possible. Keep `controlled` workflow gates intact.

## Output Standard

When using this skill, return:

- selected engine and task family
- lifecycle stage reached
- authorization ticket status
- side effects executed or blocked
- MCP tools called or missing
- artifact/manifest/hash status
- parser and qualification status
- explicit remaining gaps
- explicit statement that no claim release or capability promotion occurred unless product gates prove it
