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
