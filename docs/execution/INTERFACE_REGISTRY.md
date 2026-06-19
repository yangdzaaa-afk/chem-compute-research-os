# Interface Registry

| Interface ID | Name | Package | Schema/Contract | Stability | Notes |
|---|---|---|---|---|---|
| IF-0001 | CalculationEngine | chem_compute_core | `chem_compute_core.contracts.CalculationEngine` | draft | All engine plugins implement. |
| IF-0002 | Runner | chem_compute_core | `chem_compute_core.contracts.Runner` | draft | All compute execution goes through Runner. |
| IF-0003 | ArtifactStore | chem_compute_core | `chem_compute_core.contracts.ArtifactStore` | draft | All artifact writes go through core port. |
| IF-0004 | GateResult | chem_compute_core | `schemas/gate_result.schema.json` | draft | All validators return GateResult. |
| IF-0005 | PluginManifest | schemas | `schemas/plugin_manifest.schema.json` | draft | Each plugin ships a manifest. |
| IF-0006 | ComputeAuthorization | schemas | `schemas/compute_authorization.schema.json` | draft | Required for real compute. |
| IF-0007 | MethodProfile | chem_compute_core | `chem_compute_core.contracts.MethodProfile` | draft | Versioned scientific defaults and validator/citation requirements. |
| IF-0008 | ScientificSystem | chem_compute_core | `chem_compute_core.contracts.ScientificSystem` | draft | Stable system reference for molecules, structures, trajectories, and datasets. |
| IF-0009 | WorkflowGraph | chem_compute_core | `chem_compute_core.contracts.WorkflowGraph` | draft | Planning DAG contract, not an execution engine. |
| IF-0010 | ProvenanceEvent | chem_compute_core | `chem_compute_core.contracts.ProvenanceEvent` | draft | Event envelope binding tasks, runs, authorizations, artifacts, and gates. |
| IF-0011 | EvidenceLedger | chem_compute_core | `schemas/evidence_ledger.schema.json`; `chem_compute_core.contracts.EvidenceLedger` | draft | Records evidence levels and claim eligibility; dry-run, fixture, parser replay, remote receipt, model prediction, and background-only sources cannot be silently promoted. |
| IF-0012 | ClaimReleasePolicy | chem_compute_core | `schemas/claim_release_policy.schema.json`; `chem_compute_core.contracts.ClaimReleasePolicy` | draft | Defines minimum evidence eligibility for claim states. |
| IF-0013 | ClaimReleaseDecision | chem_compute_core | `schemas/claim_release_decision.schema.json`; `chem_compute_core.contracts.ClaimReleaseDecision` | draft | Applies a release policy to evidence records for a target claim state. |
| IF-0014 | ScientificRuleKernel | chem_compute_core | `schemas/scientific_rule_kernel.schema.json`; `chem_compute_core.contracts.ScientificRuleKernel` | draft | Versioned binding of rule references, gates, method profiles, and claim release policy. |
| IF-0015 | ReferenceState | chem_compute_core | `schemas/reference_state.schema.json`; `chem_compute_core.contracts.ReferenceState` | draft | Snapshot tying rule kernel, evidence ledger, release policy, and method profile references together. |
| IF-0016 | RepairAttempt | chem_compute_core | `schemas/repair_attempt.schema.json`; `chem_compute_core.contracts.RepairAttempt` | draft | Governs self-repair attempts with diff, rollback, validation level, evidence, and capability promotion. |
