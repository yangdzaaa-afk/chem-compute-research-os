# Chem Compute MCP Servers

## Design

Project-owned MCP servers live under `tools/mcp/` so they can be versioned with the repository and copied into each user's Codex MCP directory during setup. The stdio protocol layer uses the official Python `mcp` SDK; Chem Compute code owns only the tool business handlers, wrappers, and installer.

Implemented servers:

- `chem-design-kb-mcp`: design KB `DOC_INDEX.yaml` refresh, vector-index refresh, verification, query, slice gate, and bounded original document reading.
- `chem-legacy-reuse-mcp`: old-project search, bounded file reading, legacy anchor lookup, and configured root listing.
- `chem-local-runtime-mcp`: direct controlled calls into registered local Windows tools, wrappers, and Python environments.
- `chem-wsl-runtime-mcp`: direct WSL command, shell, Python, and audited WSL-wrapper execution.
- `chem-remote-cluster-mcp`: SSH-backed remote shell, module, Slurm/PBS scheduler, parsed queue/node/job views, bounded project-tree listing, VASP progress snapshots, Gaussian module/probe/status/tail/submit/cancel/cleanup helpers, log, and profile commands. The call dispatcher also tolerates Codex client-prefixed tool names such as `mcp__chem_remote_cluster.remote_cluster_profile` and the observed concatenated form `mcp__chem_remote_clusterremote_cluster_profile`.
- `chem-remote-transfer-mcp`: scp, sftp, rsync, rclone, checksum, packaging, VASP artifact collection, and Gaussian bundle/output/hash helpers.
- `chem-vaspkit-vtst-mcp`: VASPKIT, VTST script, NEB/postprocess, and VASP post-processing tool entrypoints on WSL or remote backends.
- `chem-authorization-mcp`: authorization ticket, side-effect preview, and execution record helper tools.
- `chem-repair-verify-mcp`: ruff, pytest, compileall, repo-contract, and failure classification helpers.
- `chem-vasp-mcp`: VASP input checks, parser smoke, convergence diagnosis, remote version smoke helpers, a 26-section `vasp_rule_catalog` and `vasp_task_readiness_audit`, plus `vasp_compute_task_audit`, `vasp_task_dependency_dag_check`, `vasp_cost_queue_strategy`, and `vasp_canonical_directory_check` for cross-MCP task-risk aggregation. The audit tools support backend-aware local/remote path semantics, naming policies, explicit parent acceptance, method profiles such as `group_lightweight_final`, optional structure preflight merge, and read-only `backend=remote|ssh` snapshots. It also exposes generic VASP campaign operations through `classify_vasp_campaign`, `prepare_vasp_restart`, `generate_potcar_default`, parameter-reason coverage checks, and NEB endpoint consistency checks.
- `chem-structure-mcp`: ASE/pymatgen/RDKit structure probing, governed structure provider catalog/source-record dry-run, fixture replay, and live provider metadata retrieval, ASE conversion/generation, atomsk, packmol entrypoints, SMILES/PubChem/conformer/QST/reaction-complex helpers, adsorption preflight, and `structure_remote_adsorption_batch_preflight` for read-only remote POSCAR/CONTCAR/POTCAR snapshots.
- `chem-defect-mcp`: defects Python environment probing plus pydefect, shakenbreak, vise, and sxdefectalign entrypoints.
- `chem-electronic-post-mcp`: bader, critic2, lobster, Multiwfn, phonopy, sumo, ifermi, and BoltzTraP2 entrypoints.
- `chem-visualization-mcp`: ASE/matplotlib static rendering plus VESTA entrypoint discovery.
- `chem-gaussian-mcp`: Gaussian input rendering, route/input audit, parameter-reason coverage checks, cclib/text-backed log/fchk parsing, scientific gates, failure diagnosis/recovery, checkpoint/formchk/unfchk/newzmat/cubegen wrappers, and explicit boundary fields.
- `chem-mlip-mcp`: yzw-cluster CPU MLIP prescreen tools for CHGNet, SevenNet, and MatterSim model/weight selection, single-structure score, short relax, batch manifest/run/status/collect, and model-agreement summaries. It does not promote MLIP predictions to final scientific evidence.
- `chem-qc-workflow-mcp`: development QC workbench manifest, next-batch, and lineage helpers; it is not product TaskCenter.
- `chem-reaction-profile-mcp`: reaction-profile energy table, missing-node, and plot-data helpers built from Gaussian gate/energy records.
- `chem-spectroscopy-mcp`: Gaussian frequency parsing, IR broadening, XY export, and experimental peak comparison helpers.
- `chem-method-advisor-mcp`: Gaussian method/route/basis/resource evidence advisor; it does not own final MethodDecision.

These MCP servers are developer tools. They do not own product state, evidence promotion, authorization, or scientific conclusions.

## Research entry and continuation

`chem_compute_research_orchestrate` accepts the question, characterization, materials,
and allowed resources. Recognized connected routes generate project-tool steps;
other routes return candidate methods, assumptions, expected outputs, and the
explicit `execution_route_unavailable` boundary. A route candidate is not a final
method choice or proof that the backend is ready.

When caller-supplied `steps` are absent, the persisted plan also contains
read-only `planning_steps`. These nodes expose question identification,
characterization review, candidate-route review, input readiness, and the
ResearchDecision/authorization gate. They have `execution_ready=false` and are
never dispatched; only the separate `steps` collection can reach a project tool.

Every non-executed response exposes the same top-level planning metadata:
`plan_id` and `planning_status` identify the persisted plan,
`execution_skipped_reason` distinguishes `preview_only`, `needs_information`,
and `blocked`, and `next_action` explains what the caller can do next. Blocked
continuation and persistence failures also expose `failure_reason`,
`needs_user_intervention`, `current_stage`, `waiting_stages`, `failed_steps`,
`skipped_steps`, `qualification_ceiling`, and an explicit `resume_token=null`;
these fields describe the safe boundary and never authorize replay. When
`needs_information` is returned, `information_requests` remains the source of
the missing-input reason codes; `clarification_requests` adds user-answerable
questions, answer shapes, and the planning stages they unblock. No project tool
is called and no `resume_token` is issued.

Use `chem_compute_research_replan` with the saved `parent_plan_id` and one answer
for every `clarification_requests[].request_id`. The handler validates the parent
plan integrity, rejects unknown, duplicate, missing, or type-mismatched answers,
and writes a new deterministic plan with `parent_plan_id` lineage while leaving
the parent untouched. A material/structure-source answer can populate the new
plan's explicit `materials`; other answers remain user clarification context and
cannot directly create scientific decisions or parameters. This entry is
non-executing, never issues a `resume_token`, and rejects `execute=true`.

Preview (`execute=false`) and execution use the same logical plan ID. Plans and
compact continuation receipts are derived project-local records, not compute
authorization or the authoritative task database. The entry resolves a project
root from the explicit arguments/resource scope, falling back to
`CHEM_COMPUTE_PROJECT_ROOT`; contradictory explicit roots are rejected. Real
execution still requires a nonempty declared resource scope and the existing
operation-level checks and external evidence root.

Before any project tool runs, the plan and an `executing` marker must be saved.
Save errors are returned in `plan_persistence`; a failed preview can still show
the plan but is marked unrecoverable. Repeating an executed plan returns its
saved waiting/completed state without replay. After a crash or a failed final
save, reconcile existing jobs before attempting further execution.

Use `chem_compute_research_continue` with the project root, plan ID and current
`resume_token` from a waiting receipt. Continuation holds a per-plan process lock,
checks the current waiting stage, preserves prerequisites, and rotates the token
on each new wait. A stale/empty token or terminal receipt cannot replay work.
`execute=false` reads the waiting state without invoking tools or consuming the
token. Redacted execution context must be resolved from the external task
authority before execution; `[redacted]` is never a usable remote path.

Independent material branches proceed during the same call while other branches
wait. `waiting_stages` lists all outstanding monitors, while `current_stage`
retains the first for compatibility with earlier single-wait receipts. A later
continuation re-observes each waiting monitor, collects/analyzes only newly
completed branches, and retains completed branches. Join steps wait for every
prerequisite. This uses the existing tool dependency graph and does not add a
second scheduler or expand resource budgets.

This entry advances during active calls; it does not itself start an offline
worker, install/register an MCP, select missing scientific parameters, or qualify
scientific results. Existing project operations retain all resource, path,
authorization and overwrite protection.

## Canonical Discovery and Invocation Contracts

Current repository source exposes one developer-MCP contract across direct SDK calls and the `chem-compute` router:

- `chem_mcp_shared.ToolSpec` is the single tool specification owner. Direct `tools/list` publishes each tool's real strict `inputSchema`, optional `outputSchema`, SDK annotations, examples, defaults, canonical name, and every accepted compatibility alias. Compatibility aliases remain accepted but are explicitly marked `deprecated`; discovery publishes each canonical tool only once.
- Router discovery uses `contract_version=chem.mcp.discovery.v1`. Router call results use `contract_version=chem.mcp.invocation.v1` and separate transport/invocation success (`call_status`) from the handler's business result (`result_status`). Direct SDK success and domain `BLOCK` payloads remain official SDK `structuredContent` with `isError=false`; a handler-returned policy or scientific `BLOCK` is not rewritten as a protocol failure.
- Unknown tools, schema failures, and sanitized handler exceptions use `chem.mcp.error.v1`. Direct SDK invocation errors set `isError=true` and include `structuredContent`; handler exception text and tracebacks are not returned. Invalid arguments are rejected against the published Draft 2020-12 JSON Schema before the handler executes.

These contracts describe current-source developer-tool discovery and invocation only. They are not transport receipts, durable campaign state, compute authorization, scientific qualification, claim release, or capability-promotion authority. Installed copies and live Codex processes may remain stale until a later explicitly verified sync and restart.

## Coherent Slurm/VASP Monitor Observation

Current repository source exposes `remote_vasp_monitor_snapshot` on `remote-cluster` with the output contract `chem_compute_core.monitor_snapshot.v1`.

- One client `observed_at` and one transport receipt bind queue, physical nodes/partitions, `scontrol`, `sacct`, bounded VASP progress/log observations, optional-file outcomes, and monitor-only numeric NEB image discovery.
- Jobs use `lookup_by_job` and `errors_by_job`; nodes expose named allocated/idle/other/total CPU fields and exact full-node-idle evidence. Repeated OMP/KMP warnings and the existing VASP runtime-fatal vocabulary are counted with at most three samples plus source references.
- `job_ids` and `workdirs` must be unique non-empty strings and are capped at 64 and 32 entries respectively. Remote stdout remains bytes until frame offsets are consumed; tails have line and byte caps, progress objects have a deterministic byte ceiling, and optional missing files report `exists=false` without turning the whole snapshot into a failed call.
- `chem_compute_real_run_status(engine="vasp")` delegates exactly once and projects its compatibility `scheduler` and `progress` fields from that same snapshot. Old `scheduler_arguments.fixture_stdout` or `progress_arguments.fixture_stdout` values are not convertible to the framed snapshot; such calls fail closed unless `snapshot_arguments.fixture_stdout` is supplied.

This is a coherent observation, not a transactional Slurm database snapshot. It cannot authorize execution, submit work, establish durable campaign state, parse per-image energy/force/convergence or magnetism, qualify science, release claims, or promote capability. Installed-copy and live-cluster parity remain a separate authorized validation step.

## Bounded VASP/NEB Parser Observation

Current repository source exposes `chem_compute_vasp.neb_observation.v1` through `vasp_parse_neb` and `vasp_neb_check`, while `vasp_validate_incar_profile` reuses the same bounded root parser-file snapshot for remote validation.

- Callers use either local `workdir` or remote `target + remote_workdir`; ambiguous path modes and non-absolute/traversing remote POSIX paths fail before local `Path` construction or transport. Remote calls delegate exactly once to `remote_vasp_monitor_snapshot(include_parser_files=true)`.
- The parser binds every root and image file to the snapshot transport receipt's single observed absolute `vasp_workdir`. A coherent but out-of-scope alias such as `/tmp/INCAR` plus `/tmp/01/OUTCAR`, a target mismatch, a duplicate/missing trusted workdir, or a symlink/read failure fails closed while retaining sanitized transport evidence.
- Each image reports bounded observations for the latest ionic step and energy, the last complete force block, required-accuracy marker state, runtime fatal markers, selected structure text, representation fingerprints, and a complete finite `magnetization (x)` table where available. Missing or truncated evidence remains partial, incomplete, or unknown.

Representation fingerprints describe the observed text representation only; they are not physical-equivalence hashes. Parser completeness, scheduler completion, required-accuracy text, and local moments do not establish NEB convergence, magnetic-state validity, endpoint consistency, barrier/MEP/TS validity, scientific qualification, claim release, or capability promotion. Installed-copy and live-cluster parity remain WP-11 work.

## Install Into Local Codex

For a Codex-facing, non-registering installation flow, use the repository
bootstrap interface from the source root:

```text
python tools/codex_install.py check --json
python tools/codex_install.py install --install-root "/absolute/path/to/chem-mcp" --json
python tools/codex_install.py verify --install-root "/absolute/path/to/chem-mcp" --json
```

This interface copies only the current Chem Compute project, reports missing
Python distributions without installing them, and never changes Codex global
configuration or installs cluster software. The `install_local_codex_mcp.ps1`
path below is a separate Windows registration helper and is not the portable
cross-platform interface.

Install a runtime copy into the Codex MCP directory:

```powershell
$repo = "D:\SYSTEM\Desktop\chem_compute_codex_workspace"
& "$repo\tools\mcp\install_local_codex_mcp.ps1" -RepoRoot $repo -UpdateConfig
```

The installer copies the MCP runtime to `C:\Users\<you>\.codex\mcp\chem-compute-project-mcp` and generates fast-start wrapper entrypoints in `C:\Users\<you>\.codex\mcp`. The project remains the source of truth for development; the local Codex directory is an install copy.

By design, the recommended Codex Desktop registration is `-ConfigProfile router`: Codex registers only the lightweight `chem-compute` router MCP. The router is the stable operator entrypoint for Chem Compute MCP work; it keeps the active Codex tool surface small while routing to domain MCP tools through governed calls.

Codex starts each registered MCP server with the Python selected by `-ProtocolPython`, `CHEM_COMPUTE_PROTOCOL_PYTHON`, or the first `python` found in the current computer's `PATH`. The generated `chem-*.ps1` wrappers embed that local choice so a new process does not depend on the project installation directory. This only stabilizes the MCP protocol process. Scientific backends use the local environment variables and tools configured on that computer; no machine-specific drive or username is a project default. Do not duplicate heavy scientific dependencies into the protocol Python just because an MCP tool calls them.

Use the router profile for normal local installation:

```powershell
$repo = "D:\SYSTEM\Desktop\chem_compute_codex_workspace"
& "$repo\tools\mcp\install_local_codex_mcp.ps1" -RepoRoot $repo -UpdateConfig -ConfigProfile router
```

Use `-ConfigProfile full` or `-ConfigProfile hybrid` only for diagnostics or development sessions that intentionally need every individual domain MCP server exposed directly. Do not treat those profiles as the default production/operator registration.

The `chem-compute` router is the normal contract. Every individual domain MCP
server exposed by `full` or `hybrid` is a diagnostic direct entrypoint only;
its presence, tool listing, or successful handler call does not authorize
execution, establish scientific success, or promote a capability.

Run `uv sync --all-packages --all-extras --dev` before installation in a fresh clone so the official `mcp` SDK and test dependencies are available.

Run the installer again after changing files under `tools/mcp/`, otherwise Codex will keep using the older installed copy.

After installation, verify source/install/new-process parity without remote or
scientific side effects:

```powershell
$repo = "D:\SYSTEM\Desktop\chem_compute_codex_workspace"
$installed = "C:\Users\<you>\.codex\mcp\chem-compute-project-mcp\tools\mcp"
python `
  "$repo\tools\mcp\runtime_parity.py" `
  "$repo\tools\mcp" $installed
```

The report compares every MCP source byte and imports the installed router in
a fresh process. A match is runtime freshness evidence only, not scientific
validation or production readiness.

The installer rewrites only the Chem Compute MCP entries it manages in `C:\Users\<you>\.codex\config.toml`; unrelated MCP entries such as Firecrawl, Serena, paper search, and patent search are preserved. It currently installs wrappers for these MCP server names, but the recommended router profile configures only the `chem-compute` router:

Authorization and evidence roots are project-scoped. The installer deliberately does not write `CHEM_COMPUTE_EVIDENCE_ROOT` or `CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT` into the global Codex configuration. When those variables are absent, the MCP process uses its current project working directory as the project identity and derives `.chem-compute\evidence\authorization_tickets` beneath that project. Set `CHEM_COMPUTE_PROJECT_ROOT` explicitly when the process working directory is not the calculation project. An explicitly empty project or evidence root remains fail-closed. A ticket root supplied to the installer must be an existing child directory of the supplied evidence root; an unrelated project path is rejected before any install files are written.

- `chem-compute` router wrapper, configured by the recommended `-ConfigProfile router` profile and by `-ConfigProfile hybrid`
- `chem-design-kb`
- `chem-legacy-reuse`
- `chem-local-runtime`
- `chem-wsl-runtime`
- `chem-remote-cluster`
- `chem-remote-transfer`
- `chem-vaspkit-vtst`
- `chem-authorization`
- `chem-repair-verify`
- `chem-vasp`
- `chem-structure`
- `chem-defect`
- `chem-electronic-post`
- `chem-visualization`
- `chem-gaussian`
- `chem-md-engine`
- `chem-md-analysis`
- `chem-ml-data`
- `chem-mlip`
- `chem-literature-source`
- `chem-codex-ops`
- `chem-ml-train`
- `chem-knowledge-claim`
- `chem-report-render`
- `chem-notebook-experiment`
- `chem-qc-workflow`
- `chem-reaction-profile`
- `chem-spectroscopy`
- `chem-method-advisor`

Restart Codex after changing MCP configuration.

## Boundaries

- `chem-design-kb-mcp` can refresh `DOC_INDEX.yaml` and the local `.kb` vector index after desktop design-tree changes; run refresh before query/slice-gate when documents were edited.
- `chem-compute` router exposes `chem_compute_real_run_plan` for operator-facing VASP/Gaussian run sequencing. It lists the required decision, structure/molecule, input, parameter-reason, authorization, submit, monitor, collect, parse, qualify, and record steps without executing side effects or approving scientific success.
- `chem-compute` router exposes `chem_compute_real_run_preflight` and `chem_compute_real_run_submit` so operators can use one entrypoint for submit-readiness checks and submit delegation. These tools plan by default; when explicitly executed, they delegate to existing VASP/Gaussian domain submit tools, preserve those tools' authorization behavior, and do not approve final inputs or scientific success.
  - `chem-compute` router also exposes real-run lifecycle facade tools for status, bounded preview, collect, parse, qualify, record, and cancel routing. These tools delegate to existing domain MCP tools, keep each target tool's authorization behavior, and keep scheduler/parser/qualification/record/cancel success separate from scientific success. Status routing now marks evidence complete only when scheduler evidence and engine progress evidence are both observed; scheduler-only status returns `REVIEW` rather than a complete `ok`. VASP and Gaussian collect routing goes through the existing remote-transfer collectors; local fixture collection may write a local manifest, while remote artifact transfer through the router requires an authorization ticket when explicitly executed. Parse routing returns a parser-backend receipt; Gaussian parse can explicitly route to the text-summary parser or the existing cclib-backed fchk parser, unsupported parser requests block instead of pretending to parse, and missing parser inputs return `BLOCK` instead of raising handler exceptions. Delegated invocation failures preserve the canonical `target_error` and cause the lifecycle facade to block without fabricating a successful domain result. Qualify routing propagates rejected or blocked target qualification results as outer `BLOCK`, so a successful tool call cannot hide a failed scientific/result gate.
- `chem-design-kb-mcp` returns must-read pointers; it does not replace opening original files.
- `chem-legacy-reuse-mcp` exposes legacy behavior references; it does not authorize legacy imports as production dependencies.
- `chem-local-runtime-mcp` runs registered local tools; results are local execution evidence only and cannot be promoted to final scientific success.
- `chem-wsl-runtime-mcp` runs WSL tools and wrappers directly; results are WSL runtime evidence only.
- `chem-remote-cluster-mcp` runs SSH/module/scheduler/log commands and exposes stable parsed helpers: `remote_targets`, `remote_slurm_queue`, `remote_node_status`, `remote_job_detail`, `remote_project_tree`, and `remote_vasp_progress`. `remote_targets` exposes the default `yzw-cluster` target and aliases; `remote_job_detail` queries multiple Slurm jobs with separate `scontrol show job <id> -o` calls. These wrap short bounded commands such as `squeue`, `sinfo`, `scontrol show job`, `find`, and `tail`; they do not replace compute authorization or product runner contracts.
- Current-source local subprocess, SSH subprocess, guarded tail, VASP progress, remote snapshot, and local VASP parser adapters emit `chem_compute_core.transport_observation.v1`. The receipt keeps `client_workdir`, remote requested/resolved POSIX paths, and `local_materialization_path` separate; records `required`, `report`, or `not_applicable` missing policy; and never upgrades scheduler, parser, scientific, claim, or promotion status. Installed/live parity is not implied until WP-11 validation.
- Gaussian submit/cancel/scratch cleanup tools require an authorization ticket. With a ticket they execute real scheduler/file operations; without one they return `BLOCK` rather than a pretend dry-run success.
- `chem-remote-transfer-mcp` moves and verifies bytes; it does not promote artifacts into the product artifact/evidence system.
- `chem-gaussian-mcp` emits `scheduler_completed`, `gaussian_normal_termination`, `scientific_gate_status`, `publication_ready=false`, and `can_promote_to_success=false` fields so parser/tool success cannot be mistaken for scheduler completion, scientific gate acceptance, or publication readiness.
- `gaussian_parameter_reason_coverage` checks that critical route, Link0 resource, charge, and multiplicity choices have decision-backed or manual-reproduction reasons. It is an audit gate only; it does not render final input, submit Gaussian, or qualify scientific success.
- `chem-vaspkit-vtst-mcp` exposes VASPKIT/VTST tooling; VASPKIT/VTST outputs are postprocess/setup evidence and must not be treated as VASP completion, NEB proof, or final scientific conclusions.
- `chem-vasp-mcp` owns the unified VASP readiness/audit entrypoint. It performs lightweight standard-library parsing of INCAR/KPOINTS/POSCAR/POTCAR/OUTCAR/OSZICAR and emits structured risk findings plus `recommended_followup_tools` for specialized MCP owners. `vasp_compute_task_audit` merges readiness, family acceptance, postprocess readiness, provenance refs, dependency-DAG checks, cost/queue estimates, canonical-directory duplicate checks, optional structure preflight, method profile, naming policy, and explicit parent acceptance into one JSON developer report. With `backend=remote|ssh`, it reads a bounded read-only white-list snapshot from a remote workdir and argument/metadata parent/dependency dirs, then reuses the same local audit chain without resolving remote paths through Windows. It does not submit jobs, transfer artifacts into product storage, mutate remote files, duplicate mature structure/defect/electronic-post/remote/VASPKIT/VTST/MD-analysis/knowledge-claim tool responsibilities, or replace product validators.
- `vasp_parameter_reason_coverage` checks that critical INCAR and task-family parameters have explicit decision-backed or manual-reproduction reasons. `vasp_neb_input_consistency_gate` checks NEB endpoint atom count, species order, species counts, image count consistency, and common NEB warnings. These are pre-submit audit gates only; they do not approve final VASP inputs, run VASP, collect artifacts, or release claims.
- `vasp_task_dependency_dag_check` checks declared parent/child dependencies such as relax -> static and static -> postprocess. It reads explicit MCP arguments and local metadata only; it does not discover authoritative product state.
- `vasp_cost_queue_strategy` estimates cost and queue priority from atom count, KPOINTS mesh, task family, and optional resource hints. It does not submit jobs or approve budgets.
- `vasp_canonical_directory_check` scans only the caller-provided campaign root for `metadata.json` duplicates of a logical task. It does not move, delete, or rewrite directories.
- `classify_vasp_campaign` is backend-aware: local paths are read locally, while `backend=remote|ssh` or remote-style `/home/...` paths read JSON/TSV/list manifests and task directories through bounded read-only remote snapshots before classifying finished, running/pending, continuable, not started, and blocked states with energy, ionic-step, max-force, and EDIFFG hints.
- `prepare_vasp_restart` is backend-aware: local paths are read locally, while `backend=remote|ssh` snapshots the remote workdir before producing restart/continuation plans. Explicit `write=true` can apply the bounded remote plan for safe file operations such as `CONTCAR -> POSCAR`, failed-start cleanup, and declared INCAR overrides.
- `generate_potcar_default` builds an ordered local POTCAR from POSCAR element order and a caller-provided POTCAR root, or returns/executes a remote VASPKIT-backed command path when explicitly requested. POTCAR generation is auditable and order-verified when output exists.
- Deep structure checks should use `chem-structure-mcp` with ASE/pymatgen-backed tools such as `structure_scientific_preflight_by_task_family`, `structure_adsorption_preflight`, `structure_remote_adsorption_batch_preflight`, and `structure_build_slab`. VASP audit findings for structure sections are routing/gating signals, not a replacement for those tools.
- `structure_provider_catalog` and `structure_resolve_source_record` expose provider/source metadata for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB. They support dry-run, fixture replay, and live provider metadata retrieval. Live retrieval hashes bounded provider responses and records adapter/status metadata, but returns no raw payload preview. When explicitly requested with `write_source_artifact=true`, source resolution can write a bounded local source artifact snapshot for MCP handoff and return its path/hash/ref; this is still a developer-tool snapshot, not a product artifact-store record. They return only secret environment-variable names and existence status, never secret values. Source records have `source_metadata_only` evidence ceilings and cannot replace `ResearchDecisionPackage`, canonical structures, conversion receipts, structure gates, engine preflight, final input approval, or claim evidence.
- `structure_prepare_canonical_package` can consume either an explicit local structure path or a source record that carries a local source artifact snapshot path. Its package includes source artifact, canonical object, conversion receipt, lineage, task-family gate, and a compact handoff manifest for submit-gate verification. `submit_canonical_vasp_task` requires structure package refs for structure-sensitive families and verifies any supplied structure package refs against that compact summary before scheduler submission. These checks still do not resolve refs through persistent stores, approve final inputs, expose POTCAR content, run VASP, or promote scientific success.
- `chem-structure-mcp`, `chem-defect-mcp`, `chem-electronic-post-mcp`, and `chem-visualization-mcp` expose installed local/WSL scientific utilities for controlled developer calls; product workflows must still route accepted state, artifacts, gates, and claims through Chem Compute contracts.
