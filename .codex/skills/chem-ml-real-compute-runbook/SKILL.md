---
name: chem-ml-real-compute-runbook
description: Use when preparing, authorizing, training, evaluating, or independently validating ML/MLIP work through the Chem Compute router.
---

# Chem ML Real Compute Runbook

Use the MCP `task_id` and `task_record_ref` for continuation. Query existing receipts with `chem_compute_project_tasks`; attach new model/scientific checks with `view=annotate`, `note` and `evidence_refs` on the same task. Do not duplicate full MCP replies in per-call JSON or session caches. Actual datasets, models and required checkpoints remain files. Upload only explicit runtime dependencies; keep review JSON, hash manifests and macOS metadata local. Export reviews only when requested and read/acknowledge monitor events through the background tool.

Prefer `chem_compute_project_*` for daily project work. Discover the live `ml-data`, `ml-train`, and `mlip` schemas with `chem_compute_list_tools`, then call domain tools through `chem_compute_call_tool`; domain names identify catalog groups, not independent required product entrypoints. SSH/shell/scp and scheduler/backend commands are also allowed for a user-requested, authorized calculation or training task when MCP is unavailable, incomplete, or blocked by MCP-specific behavior. Preserve the user's target, paths, actions, resource limits, and authorization scope; an MCP blocker does not itself grant or revoke authority.

## Ordinary Work: assist and reproducible

Chem Compute MCP is actively improving. Confirm an apparent missing or incomplete capability against live discovery, then use the authorized direct route for ordinary work if it can complete the same operation. Record the exact MCP gap and direct-route outcome as described in `chem-real-compute-orchestration`; keep it separate from model or scientific qualification. `controlled` gates still apply.

For MCP-managed project files, follow the shared layout: local run files in `03_计算/<readable_name>_NN`, remote run files in `calculations/<english_name>_NN`, and analysis outputs in the matching analysis area, all within three directory levels. Retries reuse the bound path; a new continuation is a sibling run. Do not add engine/task-ID/collected/date/UUID wrapper folders or overwrite collected outputs.

When the submit route supports a background monitor, the Agent selects its notification profile (normally `auto`) without asking the user. Ordinary progress stays quiet; wake messages lead with readable Chinese status and next steps, with IDs and hash-checked snapshot references below.

Use default `assist` mode for daily work. Neither `assist` nor `reproducible` requires a research decision package, task-center admission, state-center snapshot, or signed scientific review merely to score structures, perform a bounded relaxation, train, or analyze an ordinary task.

- Discover current `ml-data`, `ml-train`, and `mlip` schemas through `chem_compute_list_tools`.
- For models on the current computer, query `mlip_runtime_profile` with `execution_site="local"` and follow its `config_path`, `handoff_path`, and machine inventory. General local MLIP routes support `chgnet`, `sevennet`, `mattersim`, `matgl`, `mace`, `aimnet2`, `orb`, and `upet`; AIMNet2 uses the molecular route. Omitted `execution_site` retains the remote defaults and does not enumerate local installations. A catalog entry is a registration, not a model-load check: verify its current weight path/hash and named environment before execution. Preserve separate compatibility environments and historical installation receipts; update the current machine registration when a verified weight is found elsewhere.
- For local VASP adsorption-candidate prescreening, discover `chem_compute_project_structure_screen` and its current `local_mlip` schema. It accepts a checked structure manifest or an adsorption request and supports `chgnet`, `sevennet`, `mattersim`, `mace`, `matgl`, `orb`, or `upet`, bound to a local absolute weight path, SHA-256 and explicit `cpu`, `mps`, or `cuda` device. `CHEM_LOCAL_MLIP_PYTHONS` may register named Python interpreters as a JSON object whose entries contain an absolute `python` path and optional supported `models` list. The screen can select `python_environment` explicitly or resolve the single compatible registered environment; ambiguous matches block. Keep a virtual environment's configured `bin/python` path as-is, including its symlink, because resolving it can bypass that environment's `site-packages`. When the explicit interpreter registry is absent, the screen also consults the installed local model catalog before its MCP-interpreter fallback. MCP does not download weights or install packages. MatGL directory weights are hashed using sorted relative paths plus file bytes, and SevenNet requires `model_modal`.
- Treat MLIP structures as screening candidates. Before VASP handoff, run `vasp_validate_input_set` on the exact input directory; the current validator checks strict POSCAR structure, atom/species order, coordinate mode, Selective Dynamics flags, and nonempty trailing content after the declared atom coordinates. For adsorption geometry checks, provide explicit adsorbate/slab indices and any key bond pairs to `structure_adsorption_preflight` or `vasp_compute_task_audit`; missing indices or bond pairs remain review items, and the tools do not infer atom groups. A suggested x/y whole-system shift is a preview only and preserves all relative geometry and z coordinates.
- `mlip_compare_model_agreement` requires each result row to carry `comparison_group` for candidates with the same substrate, composition, and intermediate. It computes per-model relative energies and tie-aware ranks, then normalized consensus ranks, rank spans, and Top-K unions; absolute energy offsets between models are not compared. Incomplete or conflicting duplicate results are reported as partial issues and must not be interpreted as agreement.
- An optional local FIRE/BFGS relaxation is bounded to at most 50 steps and requires explicit `fmax_ev_per_angstrom` (0 < value ≤ 0.5) and `max_steps` (1–50). Receipts bind input and optimized structure hashes, model/package version, weight digest, device, energy, per-atom forces and force summaries; the VASP preview consumes the optimized structure when relaxation is enabled. The tool is in-memory only: it does not write files, upload, submit Slurm/VASP, or establish scientific qualification.
- Reading status or existing model/results needs no authorization ticket.
- Apply the user's latest applicable resource/action authorization when it revises an older scope. Use a new ID with the existing `authorization_create_project_lease`, keep the prior execution record, and explicitly pass the returned `lease_path` as `project_lease_path` for subsequent calls. Do not reuse a stale ticket, treat an agent-selected default as a permanent user cap, or ask again for an already authorized adjustment. Preserve unchanged constraints and distinguish user authorization from actual backend/resource enforcement.
- Existing bounded MLIP single-structure scoring and short-relaxation paths retain their ticket exemptions, step/resource limits, allowed-target checks, project confinement, and output protection. Do not extend those exemptions to batch training or unbounded compute.
- For a selected remote MLIP batch, prefer `chem_compute_project_submit(engine="ml", execute=true)` with `structures`, a new `manifest_path`, and the selected model/weight/operation in `parameters`. It delegates to `mlip_submit_batch`, creates the manifest and runs the CPU batch internally, returning the manifest hash, task count and result summary. A synchronous batch has no Slurm job ID. Omit `structures` when resuming an existing manifest; keep `mlip_prepare_batch_manifest` for explicit manifest preparation or inspection. Batch operations reuse the existing project authorization scope and keep their current execution/resource limits.
- `ml_train_prepare_inputs`, `ml_train_evaluation_preview` and training manifests prepare or inspect data only. The current ML helper has no training execution backend and does not train or dispatch. Report a successful preview or manifest as preparation; use an explicitly configured external training backend only when the user's task and authorization cover it. Other remote writes reuse an existing project scope; do not request duplicate manual tickets for each permitted step.
- Validate actual data units and labels, dataset/model/checkpoint identity, resource limits, split consistency, path boundaries, and prevention of overwrite. Expose seed and parameter choices rather than silently changing them.
- Prefer router execution paths. If MCP blocks an ordinary task because of an implementation gap or MCP-specific ticket/path restriction, continue through SSH/shell when the user's existing authorization covers that exact task and scope. Resolve technical failures and do not bypass real authorization or resource limits. Bounded developer validation follows repository standing authority rather than product ticket paperwork.

For model-quality claims, assess leakage, independent validation, uncertainty, seed variation, subgroup error, and out-of-distribution behavior. Missing independent evaluation prevents a validated-performance claim; it does not prohibit exploratory training or scoring. MLIP-relaxed structures remain screening/input proposals until independently validated. Preserve `publication_ready=false` unless a separate product claim gate passes.

## Controlled Work Only

Before controlled execution, require a durable authority readback containing:

- `ResearchDecisionPackage` reference;
- `MethodDecision` reference;
- `ModelingDecision` reference;
- `ParameterDecisionSet` reference;
- `TaskCenter` admission reference and `StateCenter` authority snapshot reference/hash.

The authority reference must bind the dataset/version, split policy, target/property definition, model family, hyperparameters, seed policy, resource budget, and intended qualification ceiling. A caller supplied reference without durable readback is insufficient.

The router payload uses `decision_context` with `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, non-empty `parameter_decision_set_refs`, `task_center_admission_ref`, `state_center_snapshot_ref`, and a 64-hex `state_center_snapshot_sha256`.

Controlled sequence:

1. Discover current `ml-data`, `ml-train`, and `mlip` schemas through `chem_compute_list_tools`.
2. Hash and validate dataset provenance, deduplication, train/validation/test or group split, leakage controls, units, labels, and missing-value policy.
3. Validate model decision, parameter decision set, resource budget, checkpoint/artifact manifest, and independent evaluation plan.
4. Create/check authorization before training, remote transfer, checkpoint writes, or cleanup.
5. Execute through an authorized router call. Do not use direct shell, scheduler, or backend execution to bypass controlled-mode authorization or gates; the fallback described under ordinary work does not apply here.
6. Evaluate on a frozen independent split or external benchmark. Report uncertainty, seed/replica variation, calibration/error by subgroup, and out-of-distribution behavior.
7. For MLIP relaxation or screening, label results as screening/input proposals until an independent scientific engine validates them.
8. Persist artifacts, provenance, evidence, and report inputs. Keep model prediction, parser success, and scheduler completion separate from scientific acceptance and claim release.

For controlled execution, enforce required decision/authority references, valid authorization, and bound model/data artifacts. Leakage, split defects, or missing independent validation block the affected model-quality claim. Do not impose the controlled approval sequence on ordinary tasks, and do not describe an exploratory result as independently validated.
