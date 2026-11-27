---
name: chem-vasp-real-compute-runbook
description: Use when preparing, auditing, submitting, monitoring, collecting, parsing, or qualifying Chem Compute VASP work through MCP or an already authorized direct cluster route.
---

# Chem VASP Real Compute Runbook

Use the database task reference returned by MCP for continuation and audit. Query `chem_compute_project_tasks` for existing receipts; add new scientific checks with `view=annotate`, `note` and `evidence_refs` on that task. Do not copy full receipts into `current_run.json`, `submission_review*.json` or caches. Keep actual VASP inputs/outputs/checkpoints as files and export reviews only when requested. Upload only INCAR/POSCAR/KPOINTS/POTCAR, required NEB image inputs and explicitly selected restart files; source/path JSON and hash manifests stay local. Read background event evidence through `events`/`snapshot` and acknowledge handled events.

## Core Rule

Prefer the published `chem_compute_project_*` schemas for daily VASP work. Reuse discovered schemas throughout the same workflow. For an unfamiliar domain tool, request its specific live schema through `chem_compute_list_tools` and invoke it through `chem_compute_call_tool`. Refresh discovery if the tool version or profile changes or a schema error needs diagnosis. MCP is not the only execution route: for a user-requested, authorized calculation, direct SSH/shell/scp and scheduler commands are allowed when the MCP path is unavailable, incomplete, or blocked by MCP-specific ticket/path behavior. Keep the exact user-authorized target, directory, action, and resource scope; a tool blocker neither grants nor revokes that authority.

Chem Compute MCP is actively improving. Confirm an apparent missing or incomplete capability against live discovery, then continue through the authorized direct route for ordinary work when it can complete the same operation. Record the exact MCP gap and direct-route outcome as described in `chem-real-compute-orchestration`; keep it separate from scientific qualification. `controlled` gates still apply.

## Ordinary Work: assist and reproducible

Use the default `assist` mode for daily work; `reproducible` also does not require the full research approval chain. Do not ask for `ResearchDecisionPackage`, `TaskCenter`, `StateCenter`, or signed scientific review merely to inspect, prepare, submit, or analyze an ordinary calculation.

For new MCP-managed project work, the task record binds a readable local run under `03_计算/<name>_NN` and, for remote work, a stable `remote_root/calculations/<english_name>_NN`. Prepare/staging retries reuse that binding. New continuations are sibling runs created through `chem_compute_project_advance` or `chem_compute_project_recover`; do not use a task ID as a directory name or add `collected/`, date, or UUID layers. Collect into the bound run directory, reuse byte-identical files and preserve same-name conflicts. Shared path and depth rules are in `chem-real-compute-orchestration`.

- Reading status and existing results needs no authorization ticket.
- Apply the latest applicable user authorization when resources or actions change. A conversation update can replace an old ticket's limits; an agent-selected default is not a permanent user cap. Record an authorized change with the existing `authorization_create_project_lease` under a new ID, retain the prior record, and pass its returned `lease_path` explicitly as `project_lease_path` instead of reusing the old ticket. Do not request the same permission again. Flexible scheduling stays within the user's updated scope, remaining limits, and site policy; see `chem-real-compute-orchestration` for the update procedure.
- Use `chem_compute_project_prepare` to inspect or prepare inputs. `execute=false` is a plan/preview; `execute=true` may write and stage inputs and run preflight, but does not submit a job. Local file creation must respect project boundaries and avoid overwriting existing files.
- For remote VASP prepare, pass the cluster `remote_root` and the task's absolute `remote_workdir`. Providing `remote_workdir` selects the remote backend when `backend` is omitted. The assist MCP prepare, submit, and status receipts are compact by default. Use `receipt_detail="full"` when reviewing the exact Slurm script or diagnosing a specific preflight or monitoring issue.
- When complete inputs and execution choices are available and the user requests calculation, call `chem_compute_project_submit(execute=true)` directly. Server-side input, lease, resource and duplicate-job checks run within the operation. Use `execute=false` only for an explicitly requested preview, unresolved scientific choices or diagnosis. Supply explicit `target`, `remote_workdir`, `task_family`, and `resources` including nodes, tasks, and partition. Give `walltime` when the user specifies one. If it is omitted, the VASP daily submit path reads the selected Slurm partition's `DefaultTime` and `MaxTime`, records the effective limit, and proceeds only when the scheduler semantics are parseable. Reuse the immutable `project_lease_path` and `lease_id` through the ordinary workflow. Each write boundary validates the lease and appends its separate execution log. Historical operation tickets remain readable for compatibility.
- A trusted job ID ends the submit operation; wait for monitor events without a mandatory status/queue/detail/progress round. The same persisted input, resource plan and target reuse the confirmed job ID. Use reconcile for an actual uncertain result or identity conflict. After correcting input, retain the original task intent and continue from `submit_ready`.
- `chem_compute_project_status` reads lightweight scheduler state by default. Request `include_progress=true` or `include_intermediate=true` only for deeper diagnosis or user-requested intermediate results. For requested collection, call `chem_compute_project_collect(execute=true)` once under the existing project lease. File-list previews remain available when requested. Per-file read-only transfers remain ticket-free. Remote archive creation and cleanup use the collector's artifact and path checks.
- Input consistency, task-family checks, geometry, input hashes, remote path boundaries, budget, duplicate-job checks, and existing-output protection remain necessary.
- A hash-bound `reviewed_slurm_script` may list multiple candidate nodes for a request whose `resources.nodes` is smaller than the list. Keep `authorized_nodes` equal to the script's candidate list. Preflight still requires each candidate to exist, be eligible for the selected partition and resources, and remain inside the authorized scope. The script digest binds the reviewed bytes, and the submitted script is preserved unchanged.
- If remote input staging wrote the expected files before a later preparation check failed, retrying the same task and remote path can verify and reuse the directory when its complete file tree contains only the expected inputs and image directories and every staged hash matches. A mismatch, symlink, or extra output blocks reuse without replacing existing files.
- Structured project lease limits `max_nodes`, `max_cpus`, and `max_walltime_minutes` are copied into VASP submit authorization and combined with text budgets using the tighter limit. State these values explicitly in `resource_limits`; memory limits and any required excluded nodes continue to come from the lease resource budget text.
- A project status response should retain the scheduler snapshot time and source observations. Missing fields may be filled from a second successful scheduler source. Conflicting job ID, state, exit code, work directory, or active queue state remains `unknown`; use a bounded, read-only check of the exact job with `sacct`, `scontrol`, and `squeue` before acting on a disputed terminal state.
- When MCP cannot submit an otherwise authorized ordinary task and SSH is used, record the SSH fallback against the same immutable project lease with `execution_source="ssh_fallback"`, the exact command SHA-256, target, remote workdir, resources, `dry_run`, and the actual scheduler receipt. This appends an SSH-sourced record only. It does not execute SSH or submit through MCP, and an SSH result must not be described as MCP submission success. Use the legacy ticket recorder only when an existing controlled or historical caller explicitly supplies a ticket.
- Built-in INCAR preparation for `relax`, `slab`, and `adsorption` defaults to the group relaxation layout `group-relaxation-v1` with `NELMIN=5` and `NELM=200`. The renderer keeps the English headings and tag comments alongside a Chinese parameter explanation and the reason for the selected value. Use `input_bundle_arguments.incar_overrides` for task-specific values, including the optimizer step, spin, smearing, dispersion, and parallel settings. The compiler reports `incar_template_version`. An explicit `vaspkit_incar_template` selects the native template.
- For each newly generated INCAR, write a Chinese `parameter_reasons` entry for every active tag, including any value retained from a template. Explain why the tag is assigned, why this exact value fits this system and stage, and what evidence or prior input supports it. For an exploratory setting, state what makes it a reasonable starting point and which convergence evidence is still missing. Read the annotated preview and fill any missing reasons. For stage advance or recovery, pass the reasons at the top level.
- Also use `parameter_reasons` for any omitted tag that documents a deliberate decision for this stage or an implicit behavior that materially affects the calculation. Use observed input facts when available, and describe defaults conditionally when they depend on another setting or the input files. The complete Chinese tag reference is available at `docs/usage/VASP_INCAR_TAG_REFERENCE.md` in the source and portable installation.
- Existing restart files and continuation calculations use their dedicated continuation path. Do not disguise a continuation as a fresh run or fabricate input approvals to unlock it.
- For a bound remote continuation, reuse the parent run's remote `POTCAR` by its saved SHA-256 identity when available; do not copy a local collected `POTCAR` into the child just because it exists locally. The child remains a sibling run and inherits only required inputs/checkpoints.
- Collection and analysis should use the ordinary project entrypoints. Treat previews, submissions, parsed outputs, and scientific qualification as separate results.

Deletion, overwrite, cancellation, or work outside the existing scope needs appropriate authorization. Resolve technical blockers using the best available route; MCP-specific blockers do not require pausing an otherwise authorized ordinary calculation. Do not use SSH to bypass a requirement that applies to the selected `controlled` workflow. A missing publication or claim approval does not block an exploratory calculation.

## Background Notifications

The Agent selects notification policy without a user menu. For routine relaxation use default
`notification_profile=auto` (effective `quiet_science`); use `balanced` for an observed convergence/walltime risk,
`quiet_end` for a short SCF, `milestones` when start/convergence/end are useful, and `debug` only for diagnosis.
Other supported profiles are `queue_watch` and `custom` (`wake_on` required); `monitoring_intent` can select
short, at-risk, diagnostic, milestone or queue behavior and the effective choice is recorded.
Pass choices in submit `monitor_options`, including a readable `display_name` and `notification_reason`.
Use monitor `action=update` to change a supported running worker's settings without replacing its ID or deadline.
Ordinary checkpoint updates and advancing first-SCF output do not require a wake or a new user question.
Read the Chinese summary and next step first; IDs and snapshot references follow for Agent handling. Use
`status.latest_snapshot_ref` directly with `action=snapshot`, or the SHA-256 reference on an event; the monitor
verifies the selected snapshot hash. Read detailed events only when needed and acknowledge handled events.
Full-cycle EDIFF evidence, active-force EDIFFG, frozen geometry and any enabled identity profile determine supported
SCF/fixed-cell relaxation monitoring convergence. Missing evidence, MD/NEB, energy-based EDIFFG and changing cells
remain unconfirmed; Slurm COMPLETED never substitutes for scientific qualification.

## Remote Inspection and Developer Validation

Read-only remote inspection and input snapshots do not need a run write ticket. Prefer the current VASP MCP snapshot/audit path to check remote inputs; if transport or snapshot support fails, use authorized SSH inspection for an ordinary calculation rather than treating the MCP failure as a stop condition. Snapshot evidence must preserve the distinction between original remote POTCAR metadata (hash, byte size, dataset terminator count) and the local redacted `POTCAR.symbols` proxy. Use the proxy only for element order and safe family/mapping summaries; never treat its hash, byte size, or missing terminator lines as evidence about the original POTCAR.

For bounded development verification, use an applicable task authorization already supplied by the repository. Before any remote write, confirm the remote user identity and user-owned test root through read-only inspection, then use a unique isolated task directory under that root. Keep writes and any created jobs/artifacts within that directory; this authorization does not cover shared or production paths, or other users' jobs/data. For ordinary calculations, use the directory and scope authorized for that user task. A product MCP snapshot failure does not by itself block SSH inspection or execution; distinguish direct execution evidence from MCP/CLI acceptance and scientific qualification. Keep evidence outside the repository in `CHEM_COMPUTE_EVIDENCE_ROOT`.

For more than one SSH target, `CHEM_REMOTE_PROJECT_ROOTS` may map each SSH alias or normalized destination to its own absolute project root; an unmatched target falls back to `CHEM_REMOTE_PROJECT_ROOT`. A call-level `remote_root` overrides that call only. The remote profile/layout/path-plan, VASP progress, monitor-snapshot, and single-file tail routes use the selected target root and continue to confine reads within it. `remote_slurm_queue` applies `user` at the remote scheduler with `squeue -u <user>`. `remote_vasp_monitor_snapshot` can request parser files and stable bounded `POSCAR`/`CONTCAR` reads across multiple workdirs. Structure files are command-size-batched and each missing or rejected path is reported independently; parser-file requests retain one workdir per batch.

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

## Candidate Prescreen and VASP Handoff

Use `chem_compute_project_structure_screen` when a checked candidate manifest or an adsorption request should be prescreened before VASP. The adsorption route calls the registered VASP candidate generator, then ranks candidates with either `ase_emt` or an explicitly selected local MLIP and returns a stable Top-K plus an in-memory VASP preparation preview. Discover the current schema before calling it; the registered mode is `preview` or `execute_local`. The `local_mlip` option binds a supported model ID, local absolute weight path and SHA-256, and explicit `cpu`, `mps`, or `cuda` device. `CHEM_LOCAL_MLIP_PYTHONS` can register named absolute Python interpreters and compatible model IDs; select `python_environment` when needed, while a single compatible entry can be resolved automatically. Keep a virtual environment's configured `bin/python` path as-is, including its symlink, because resolving it can bypass that environment's `site-packages`. Missing or ambiguous registry matches are reported, and an unregistered setup uses the MCP process interpreter. MCP does not download weights or install packages. MatGL directory weights use a sorted relative-path/content digest, while other supported models use a single checkpoint file; SevenNet also requires an explicit `model_modal`. The receipt includes model/version/weight/device/runtime provenance, eV energy, per-atom eV/Å forces, and force summaries. Optional FIRE or BFGS relaxation requires explicit `fmax_ev_per_angstrom` (0 < value ≤ 0.5) and `max_steps` (1–50), and binds the optimized structure hash into the VASP preview. Set `deduplicate_geometry=true` to cluster equivalent scored or relaxed geometries within their substrate/composition/constraint group before Top-K selection; the receipt records member IDs, representatives, selection reasons, hashes, and the `geometry_match_ltol`, `geometry_match_stol`, and `geometry_match_angle_tol_deg` tolerances.

This is an engineering prescreen only: the manifest issuer is not authenticated, EMT and MLIP scores are not DFT energies, and the operation does not write files, materialize POTCAR, upload inputs, submit jobs, or establish scientific qualification. It does not automatically dispatch the selected candidates or return a ready-to-run prepare request. After reviewing a candidate, create a separate task and explicitly provide its selected `poscar_preview` as `input_bundle_arguments.poscar_content` to `chem_compute_project_prepare`; inspect input/readback verification, then explicitly submit with `chem_compute_project_submit` if appropriate. Attach the candidate identity only when the current prepare schema accepts the complete hash-bound `candidate_source`; do not claim the lineage is bound when it is only present in the screen response.

Before handing an MLIP candidate to VASP, run `vasp_validate_input_set` on the exact input directory. It strictly parses `POSCAR` and reports atom count, element/count order, coordinate mode, Selective Dynamics flags, and any nonempty content after the declared coordinates; malformed structure input returns `invalid`. For adsorption geometry, use the current `structure_adsorption_preflight` or `vasp_compute_task_audit` schema with explicit `adsorbate_indices`, `slab_indices`, and (when checking the frozen mask) `fixed_layer_indices`; provide `adsorbate_bond_pairs` when key bond lengths must be checked. Missing group indices or omitted bond pairs are reported for review rather than inferred. The preflight reports periodic minimum-image distances, x/y boundary continuity, preview-only whole-system in-plane translation, and vacuum above the highest atom. The suggested representation preserves relative geometry and leaves z unchanged; it does not modify the source file.

## Local Modeling Tools

The `vasp` domain catalog also exposes local modeling adapters before a
VASP run is prepared. Discover their exact schemas through
`chem_compute_list_tools` with `server="vasp"`.

Available operations include:

- `vasp_modeling_slab_candidates` for slab, termination, and vacuum candidates;
- `vasp_modeling_adsorption_sites` and `vasp_modeling_adsorbate_candidates` for
  adsorption sites, placement, and bounded coverage enumeration. Candidate requests
  can enumerate `azimuth_angles_deg` around an `orientation_anchor_index`; outputs
  retain each angle and site source. On compatible fcc(111) slabs, `fcc` and `hcp`
  hollows are classified from subsurface registry. Unknown site kinds are rejected
  with a diagnostic rather than treated as an empty result;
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

## Remote POTCAR Preparation

For daily remote VASP preparation, a local licensed `POTCAR` is not always required. If the configured remote VASPKIT profile is available, `chem_compute_project_prepare` can stage the other inputs, generate POTCAR on the remote host, and verify safe element order plus redacted hash/size metadata. `execute=false` only previews; `execute=true` performs preparation and still does not submit. POTCAR contents are not returned or copied to the local machine. This route is currently unavailable to `controlled` execution because its remote POTCAR bundle-binding gate is not implemented; do not describe the controlled path as supported.

## VASPKIT Execution Location

Use local VASPKIT for input preparation and small result sets already on the Mac. Local analysis snapshots and validates its declared inputs, limits their combined size to 32 MiB, and publishes only checked derived outputs. On the patched macOS VASPKIT 1.5.0 binary, task 402 is interactive and runs through the local PTY path with the native `04 -> 402` menu. The local menu writes the independent `POSCAR_FIX.vasp` output. Chem Compute audits its geometry and complete selective-dynamics mask against the source `POSCAR`, while preserving existing fixed directions. When a Mac-prepared input set will be uploaded, task 104 can generate POTCAR from the configured local PBE library; verify element order and POTCAR metadata before staging the bundle.

Use `vaspkit_run_task` with `backend=remote`, `verify_analysis=true`, and the result directory as `workdir` for large cluster outputs. The analysis runs beside those files, retains only validated derived tables there, and returns their summaries and hashes without downloading DOSCAR, PROCAR, or other large inputs. For projected DOS, the local macOS VASPKIT 1.5.0 contract requires `DOSCAR`, `INCAR`, `POSCAR`, and `PROCAR`, and produces `PDOS_ELEMENTS*.dat`. The cluster VASPKIT 1.3.0 route needs `DOSCAR`, `INCAR`, and `POSCAR` and produces `LDOS_ELEMENTS*.dat`; do not apply the local PROCAR requirement to that remote version.

When a child calculation continues on the same cluster, recover `CONTCAR` in the cluster work directory and use remote VASPKIT there when constraints must be regenerated. Reuse the parent POTCAR only after its hash and element mapping match the child input; generate it remotely when that identity does not match. Local tasks with missing configuration, unsupported versions, or unverified outputs must return their concrete blocker and remain on the remote route until validated.

## Controlled MCP Sequence

The following complete approval sequence applies to `controlled` work. It is not a mandatory checklist for an ordinary calculation. Confirm current tool schemas; locator-only controlled submit tools do not accept a fabricated dry-run flag.

Rows named `server.tool` identify a domain catalog entry and are invoked through `chem_compute_call_tool`, not as separate required MCP endpoints.

| Step | Purpose | MCP/tool surface | Stop when |
|---|---|---|---|
| 1 | Decision source | `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, `ParameterDecisionSet`, or `manual_reproduction_contract` | No decision refs or manual contract |
| 2 | Structure source | `structure.structure_resolve_source_record` | Source metadata is absent or untrusted |
| 3 | Canonical package | `structure.structure_prepare_canonical_package` | Conversion receipt, lineage, or task-family gate is missing |
| 4 | VASP input audit | `vasp.vasp_validate_input_set`, `vasp_task_readiness_audit`, `vasp_task_family_check` | Required files or task-family checks block |
| 5 | Input bundle | `vasp.vasp_input_bundle_compile` | Submit handoff, file hashes, materialization preflight, or POTCAR safe summary missing |
| 6 | Parameter reasons | `vasp.vasp_parameter_reason_coverage`; inspect the VASP submit preflight's `parameter_reason_coverage.gate_status` for the actual task | Critical INCAR reasons or decision source are missing |
| 7 | Cost and queue | Discover current `vasp` and `remote-cluster` tools; for example `vasp_cost_queue_strategy`, `remote_node_status`, `remote_slurm_queue` | Resource estimate exceeds budget |
| 8 | Authorization | Discover current `authorization` tools; for example `authorization_create_ticket`, `authorization_check_ticket`, `authorization_side_effect_preview` | Selected mode's applicable authorization check fails |
| 9 | Submit preflight | Controlled project preparation and submission preflight | Structure/input/decision/auth gates do not pass |
| 10 | Authorized submit | `chem_compute_project_submit` for daily work; discover `vasp` submit tools through `chem_compute_call_tool` for specialized workflows | Preflight blocks or the selected authorization check fails |
| 11 | Monitor | Discover `remote-cluster` tools such as `remote_job_detail`, `remote_slurm_queue`, `remote_vasp_progress` | Only scheduler was checked; engine output was not inspected |
| 12 | Collect | `chem_compute_project_collect` or a discovered `remote-transfer` collector | Collection was not explicitly executed or hashes/manifest are missing |
| 13 | Parse | Discover `vasp` parser tools such as `vasp_parse_oszicar`, `vasp_parse_outcar_summary`, `vasp_parse_vasprun` | Parser fails or outputs are incomplete |
| 14 | Qualify | Discover `vasp` task-family gates and inspect the actual result | Scientific gate does not pass |
| 15 | Record | Use the applicable router execution record and task response | Job ID, commands, artifacts, or outcome are not recorded |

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

The registered `vasp_neb_input_consistency_gate` checks endpoint parseability, atom count, element order/count, and an `IMAGES` mismatch when both values are supplied. These mismatches block. Non-`ISIF=2`, missing `LCLIMB`, and `IBRION=3` without `IOPT` are warnings, not blockers; review them explicitly and do not describe the tool as enforcing those settings.

## Monitoring Rule

Report scheduler state directly for an ordinary status request. Use bounded file evidence when diagnosing scientific progress, checkpoint freshness or convergence. For live Slurm step usage, `remote_scheduler` accepts `scheduler_command="sstat"` with one job or step ID and returns per-step AllocCPUS, MaxRSS, AveRSS and AveCPU. Check `usage_status` and `missing_metrics`; unavailable values are not zero and step metrics are not node capacity. Scientific progress diagnosis can use:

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
