---
name: chem-ml-real-compute-runbook
description: Use when preparing, authorizing, training, evaluating, or independently validating ML/MLIP work through the Chem Compute router.
---

# Chem ML Real Compute Runbook

Use the `chem-compute` router as the only normal MCP entrypoint. Direct `chem-ml-data`, `chem-ml-train`, and `chem-mlip` servers are diagnostic interfaces and must not bypass the router or authorization boundary.

Before training, relaxation, scoring, or remote execution, require a durable authority readback containing:

- `ResearchDecisionPackage` reference;
- `MethodDecision` reference;
- `ModelingDecision` reference;
- `ParameterDecisionSet` reference;
- `TaskCenter` admission reference and `StateCenter` authority snapshot reference/hash.

The authority reference must bind the dataset/version, split policy, target/property definition, model family, hyperparameters, seed policy, resource budget, and intended qualification ceiling. A caller supplied reference without durable readback is insufficient.

The router payload uses `decision_context` with `research_decision_package_ref`, `method_decision_ref`, `modeling_decision_ref`, non-empty `parameter_decision_set_refs`, `task_center_admission_ref`, `state_center_snapshot_ref`, and a 64-hex `state_center_snapshot_sha256`.

Required sequence:

1. Discover current `ml-data`, `ml-train`, and `mlip` schemas through `chem_compute_list_tools`.
2. Hash and validate dataset provenance, deduplication, train/validation/test or group split, leakage controls, units, labels, and missing-value policy.
3. Validate model decision, parameter decision set, resource budget, checkpoint/artifact manifest, and independent evaluation plan.
4. Create/check authorization before training, remote transfer, checkpoint writes, or cleanup.
5. Execute only through an authorized router call; never use direct shell, scheduler, or backend fallback.
6. Evaluate on a frozen independent split or external benchmark. Report uncertainty, seed/replica variation, calibration/error by subgroup, and out-of-distribution behavior.
7. For MLIP relaxation or screening, label results as screening/input proposals until an independent scientific engine validates them.
8. Persist artifacts, provenance, evidence, and report inputs. Keep model prediction, parser success, and scheduler completion separate from scientific acceptance and claim release.

Block on leakage, non-reproducible split, missing independent validation, missing decision or authority reference, expired authorization, or unbound model/data artifacts. Preserve `publication_ready=false` unless a separate product claim gate passes.
