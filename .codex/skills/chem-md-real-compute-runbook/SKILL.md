---
name: chem-md-real-compute-runbook
description: Use when preparing, authorizing, running, monitoring, collecting, or statistically qualifying Chem Compute molecular-dynamics work through MCP or an already authorized direct execution route.
---

# Chem MD Real Compute Runbook

Continue tasks using the MCP `task_id` and `task_record_ref`. Query existing receipts with `chem_compute_project_tasks`; attach new statistical/scientific checks with `view=annotate`, `note` and `evidence_refs` on the same task. Do not save parallel full-receipt JSON or session caches. Actual topology, coordinates, trajectory and checkpoints remain files. Upload only the explicit runtime dependency list; keep review JSON, hash manifests and macOS metadata local. Export a review only when requested, and read/acknowledge monitor events through the background tool.

Prefer `chem_compute_project_*` for daily project work. Discover the live `md-engine` and `md-analysis` schemas with `chem_compute_list_tools`, then call domain tools through `chem_compute_call_tool`; the domain names identify catalog groups, not independent required product entrypoints. SSH/shell/scp and scheduler commands are also allowed for a user-requested, authorized calculation when MCP is unavailable, incomplete, or blocked by MCP-specific behavior. Preserve the user's authorized target, paths, action, and resources; an MCP blocker does not itself grant or revoke authority.

## Ordinary Work: assist and reproducible

Chem Compute MCP is actively improving. Confirm an apparent missing or incomplete capability against live discovery, then use the authorized direct route for ordinary work if it can complete the same operation. Record the exact MCP gap and direct-route outcome as described in `chem-real-compute-orchestration`; keep it separate from MD statistical qualification. `controlled` gates still apply.

For MCP-managed project files, follow the shared layout: local run files in `03_计算/<readable_name>_NN`, remote run files in `calculations/<english_name>_NN`, and analysis outputs in the matching analysis area, all within three directory levels. Retries reuse the bound path; a new continuation is a sibling run. Do not add engine/task-ID/collected/date/UUID wrapper folders or overwrite collected outputs.

When the submit route supports a background monitor, the Agent selects its notification profile (normally `auto`) without asking the user. Ordinary progress stays quiet; wake messages lead with readable Chinese status and next steps, with IDs and hash-checked snapshot references below.

Use default `assist` mode for daily work. Neither `assist` nor `reproducible` requires the full research approval chain merely to prepare, execute, collect, or analyze an ordinary task. Do not request research decision packages, task-center admission, state-center snapshots, or signed scientific reviews for those operations.

- Discover current `md-engine` and `md-analysis` schemas through `chem_compute_list_tools`.
- Apply the user's latest resource/action authorization, including explicit changes to an earlier scope. Update the MCP record with a new `authorization_create_project_lease` ID, keep the old execution record, and explicitly pass its returned `lease_path` as `project_lease_path`; do not let an obsolete ticket override the user or request the same permission again. Keep unchanged constraints and actual backend limits; an agent-selected default is not a permanent user cap.
- For an existing complete TPR and an explicit request to calculate, call `md_engine_gromacs_run(operation="submit", execute=true)` once. It prepares the bounded plan and submits internally; do not add a preceding preview or `md_system_preflight`. Use `operation="preview"` when the user requests a plan. The same handler supports `status|collect|analyze`; keep its implemented resource/project checks and do not extend this path to other backends.
- `md_engine_openmm_probe` checks only local OpenMM import/version. LAMMPS and CP2K tools are short remote executable/module smoke checks, not full run lifecycles. `md_system_preflight` checks declared reference presence; it does not validate force-field science or run MD.
- Read-only status and local analysis do not need a write ticket. A project-facade collection with `execute=false` is a preview; explicit `execute=true` collection is a side effect and must use the applicable existing project authorization scope.
- Other ordinary remote writes or calculations reuse an existing project authorization scope; the router derives operation tickets where required. Do not ask the user to recreate the same permission for each step.
- Validate actual system/force-field compatibility, ensemble, integrator, timestep, thermostat/barostat, seed, run length, resource/storage limits, path boundaries, and stop conditions. Keep overwrite, cleanup, and cancellation controls.
- Prefer current router execution paths. If an ordinary calculation is blocked only by an MCP implementation or MCP-specific ticket/path restriction, continue through SSH/shell when the user's existing authorization covers the action and scope. A genuine missing authorization still blocks side effects. Bounded developer validation follows repository standing authority rather than product ticket paperwork.

The current `md_analysis_energy_table` returns descriptive statistics with unverified units/sampling; `md_analysis_rdf_from_distances` returns an unnormalized raw histogram; `md_analysis_diffusion_from_msd` returns an estimate with source units, diffusion regime, PBC, correlation, uncertainty, and finite-size corrections unverified. None independently establishes statistical or scientific qualification. Record actual progress and collect useful outputs. Equilibration, effective sample size, uncertainty, replica agreement, finite-size/time-step sensitivity, and observable convergence determine what the outputs support. Missing statistical qualification limits the scientific conclusion; it does not prohibit an exploratory simulation or reading its results. Preserve `publication_ready=false` unless a separate product gate proves otherwise.

## Controlled Work Only

Before controlled execution, require one persisted authority snapshot containing:

- `ResearchDecisionPackage` reference;
- `MethodDecision` reference;
- `ModelingDecision` reference;
- `ParameterDecisionSet` reference;
- `TaskCenter` admission reference and `StateCenter` authority snapshot reference/hash.

Resolve and read back those references through the project authority adapter before calling the router. A caller supplied ID without a successful durable readback is a blocker.

The router payload uses `decision_context` with `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, non-empty `parameter_decision_set_refs`, `task_center_admission_ref`, `state_center_snapshot_ref`, and a 64-hex `state_center_snapshot_sha256`.

Controlled sequence:

1. Route `chem_compute_list_tools` and use the current catalog/schema for `md-engine` and `md-analysis`.
2. Validate the decision and authority context, system/force-field model, ensemble, integrator, timestep, thermostat/barostat, seed policy, equilibration, production length, and stop conditions.
3. Validate trajectory/output manifest, storage budget, and artifact/provenance/evidence destinations.
4. Create and check authorization before local writes, remote transfer, scheduler submission, or cleanup.
5. Submit through an engine-specific authorized MCP tool. Do not use SSH/shell to bypass controlled-mode authorization or gates; the fallback described under ordinary work does not apply here.
6. Monitor scheduler and MD progress separately. Scheduler completion is not trajectory validity.
7. Collect byte-hashed trajectories, logs, topology/parameter files, seeds, and environment records.
8. Parse with bounded tools and run statistical checks: equilibration removal, autocorrelation/effective sample size, block/bootstrap uncertainty, replica agreement, finite-size/time-step sensitivity where required, and convergence of the reported observable.
9. Record a non-authorizing evidence package. Do not call the result scientific success, claim-ready, or publication-ready without the product qualification and claim-release gates.

In controlled work, enforce required decision references, authority readback, authorization, and provenance bindings. Missing replica/seed or statistical evidence blocks the corresponding scientific qualification, not an unrelated read or exploration. Do not apply this controlled sequence as a prerequisite for ordinary mode.
