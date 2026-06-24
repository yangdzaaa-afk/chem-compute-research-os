# Task Readiness Report

task_id: TASK-CORE-003
task_title: Implement artifact provenance receipt model seeds
requested_change: Implement SLICE-CORE-003 fixture-level ArtifactReceipt/ProvenanceEvent models and pure builder functions in `chem_compute_core`.
task_type: L2_capability_slice
affected_packages: `chem_compute_core`
candidate_capabilities: `capability.core.artifact_provenance_receipt`
required_upstream_capabilities: `capability.core.authoritative_state_models`
downstream_consumers: future knowledge evidence/claim basics, collection packages, TaskCenter/execution admission, repair reentry, engine parser/renderer evidence binding, API/Web projections
dependency_gate: pass; `capability.core.authoritative_state_models` exists as experimental/candidate/unit fixture capability and is usable only as a fixture-level upstream for this local model-construction slice. No persistent state center or runner capability is required.
closure_gate: pass; before is no repo-side ArtifactReceiptModel/ProvenanceEventModel seed capability under the SLICE-CORE-003 field spec, after expected is L1 unit-test-validated fixture construction of receipt/event objects with no artifact store, provenance store, runner, remote, claim, or promotion semantics.
mock_dry_run_debt_gate: fixture-only debt declared; models prove local schema/integrity/evidence-ceiling boundaries only and block promotion beyond fixture_validated until artifact/provenance storage, event publication, TaskCenter admission, runner execution, collection, and evidence/claim integration exist.
mainline_eligible: yes; implements the next upstream artifact/provenance seed capability from the design queue and reduces closed-loop distance toward evidence and claim boundaries.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only / missing capability
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: Adds artifact/provenance receipt object seeds needed before knowledge evidence, collection, repair, and engine parser evidence slices can bind outputs, but does not create artifact storage, provenance persistence, event bus, runner submission, or scientific evidence promotion.
required_validation: RED/GREEN `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q`, core package tests, touched-file ruff, `tools/verify_repo_contracts.py`, all-package pytest, pre-commit.
promotion_target: task completion only; capability remains experimental/candidate with fixture-only downstream use, no capability promotion.
ledger_updates: TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER.
stop_conditions: stop on any need for persistent artifact/provenance storage, content-addressed store, event bus, TaskCenter service, execution state machine, runner handle, remote submit receipt, accepted/external scientific claim, capability promotion, engine-specific parser/rendering logic, database/object-store/vector-store writes, queue consumer, new workflow dependency, legacy production import, or final success wording.
