---
name: chem-md-real-compute-runbook
description: Use when preparing, authorizing, running, monitoring, collecting, or statistically qualifying real molecular-dynamics work through the Chem Compute router.
---

# Chem MD Real Compute Runbook

Prefer the `chem-compute` router as the integrated entrypoint. Direct `chem-md-engine` and `chem-md-analysis` servers remain diagnostic interfaces; SSH/shell/scp and scheduler commands are also allowed for a user-requested, authorized calculation when MCP is unavailable, incomplete, or blocked by MCP-specific ticket/path behavior. Preserve the user's authorized target, paths, action, and resources; an MCP blocker does not itself grant or revoke authority.

## Ordinary Work: assist and reproducible

Use default `assist` mode for daily work. Neither `assist` nor `reproducible` requires the full research approval chain merely to prepare, execute, collect, or analyze an ordinary task. Do not request research decision packages, task-center admission, state-center snapshots, or signed scientific reviews for those operations.

- Discover current `md-engine` and `md-analysis` schemas through `chem_compute_list_tools`.
- Read status, collect existing outputs, and analyze through ordinary project entrypoints without a ticket.
- The existing bounded GROMACS short-run path can preview, submit, monitor, collect, and analyze within its implemented limits without a full ticket or project lease. Do not extend that exception to unbounded production runs or unrelated remote writes.
- Other ordinary remote writes or calculations reuse an existing project authorization scope; the router derives operation tickets where required. Do not ask the user to recreate the same permission for each step.
- Validate actual system/force-field compatibility, ensemble, integrator, timestep, thermostat/barostat, seed, run length, resource/storage limits, path boundaries, and stop conditions. Keep overwrite, cleanup, and cancellation controls.
- Prefer current router execution paths. If an ordinary calculation is blocked only by an MCP implementation or MCP-specific ticket/path restriction, continue through SSH/shell when the user's existing authorization covers the action and scope. A genuine missing authorization still blocks side effects. Bounded developer validation follows repository standing authority rather than product ticket paperwork.

Record actual progress and collect useful outputs. Equilibration, effective sample size, uncertainty, replica agreement, finite-size/time-step sensitivity, and observable convergence determine what the outputs support. Missing statistical qualification limits the scientific conclusion; it does not prohibit an exploratory simulation or reading its results. Preserve `publication_ready=false` unless a separate product gate proves otherwise.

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
