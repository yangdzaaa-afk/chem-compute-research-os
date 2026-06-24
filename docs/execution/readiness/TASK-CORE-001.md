# Task Readiness Report

task_id: TASK-CORE-001
task_title: Implement authoritative state model seeds
requested_change: Implement SLICE-CORE-001 fixture-level Mission/Campaign/TaskGraph/TaskNode authoritative state models and pure builder functions in `chem_compute_core`.
task_type: L2_capability_slice
affected_packages: `chem_compute_core`
candidate_capabilities: `capability.core.authoritative_state_models`
required_upstream_capabilities: none
downstream_consumers: campaign mission service, future TaskCenter, authorization gate, artifact/provenance slices, repair reentry, API/Web projections
dependency_gate: pass; no upstream capability is required for this model-seed slice, and `capability.research.decision_package_to_taskgraph` remains a downstream planning input rather than a prerequisite for the local state DTO builders.
closure_gate: pass; before is no repo-side authoritative state model seed capability, after expected is L1 unit-test-validated fixture construction of four state models with no storage, execution, claim, or promotion semantics.
mock_dry_run_debt_gate: fixture-only debt declared; models prove local schema/state boundaries only and block promotion beyond fixture_validated until TaskCenter/state persistence, authorization, artifact/provenance, and execution state transitions exist.
mainline_eligible: yes; implements the next upstream capability on the post-C2 critical path and reduces closed-loop distance toward a single formal state center.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only / missing capability
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: Adds the state object seed needed before TaskCenter/authorization/artifact-provenance integration, but does not create a persistent state center or executable task flow.
required_validation: RED/GREEN `uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q`, core package tests, touched-file ruff, `tools/verify_repo_contracts.py`, all-package pytest, pre-commit.
promotion_target: task completion only; capability remains experimental/candidate with fixture-only downstream use, no capability promotion.
ledger_updates: TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER.
stop_conditions: stop on any need for persistent state storage, event stream, TaskCenter service, authorization ticket, execution state machine, runner handle, artifact/provenance store, claim release, engine-specific fields, real compute, database/object-store/vector-store writes, queue consumer, new workflow dependency, legacy production import, or capability promotion.
