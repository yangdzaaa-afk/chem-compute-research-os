# Task Readiness Report

task_id: TASK-OPS-001
task_title: Implement repair admission and reentry model seeds
requested_change: Add fixture-level repair admission, repair attempt, and reentry decision model seeds plus pure builders for SLICE-OPS-001.
task_type: L2_capability_slice
affected_packages:
- chem_compute_core
- chem_compute_ops
candidate_capabilities:
- capability.ops.repair_admission_and_reentry
required_upstream_capabilities:
- capability.core.authoritative_state_models: current status experimental/candidate/unit; usable only as fixture-level upstream for local state refs.
- capability.core.authorization_ticket: current status experimental/candidate/unit; usable only as fixture-level upstream for local authorization refs.
downstream_consumers:
- future TaskCenter repair admission and sandbox lifecycle
- future capability restore decisions
- future evidence/claim review and report qualification boundary
dependency_gate: Pass for implementation_allowed because TASK-CORE-001 and TASK-CORE-002 added fixture-level state and authorization seed models; no promoted state center, approval workflow, runner, store, or repair runtime is assumed.
closure_gate: Before L0 schema missing for SLICE-OPS-001; after expected L1 unit-test validated fixture-local admission/attempt/reentry objects only.
mock_dry_run_debt_gate: Fixture-only local model construction remains; no sandbox runtime, file patching, runner execution, validation execution, persistent state, repair ledger, claim release, or capability promotion.
mainline_eligible: Yes, this adds a missing upstream repair boundary capability on the main state/authorization/artifact/evidence path.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only / missing slice-specific repair models
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: Reduces distance from failure event -> bounded repair branch -> validation attempt -> explicit reentry decision by adding local records with sandbox refs and forbidden reentry boundaries.
required_validation:
- uv run pytest packages/chem_compute_ops/tests/test_repair_admission.py -q
- uv run pytest packages/chem_compute_ops -q
- uv run pytest packages/chem_compute_core -q
- uv run ruff check packages/chem_compute_core/src/chem_compute_core/repair_contracts.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_ops/src/chem_compute_ops/repair_ops.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_repair_admission.py
- uv run python tools/verify_repo_contracts.py
- uv run --all-packages pytest -q
- uv run pre-commit run --all-files
promotion_target: Task completion only; no capability promotion beyond experimental/candidate/unit registry entry.
ledger_updates:
- docs/execution/TASK_REGISTRY.md
- docs/execution/TASK_LOG.md
- docs/execution/PR_LEDGER.md
- docs/execution/TEST_EVIDENCE.md
- docs/execution/CAPABILITY_REGISTRY.md
- docs/execution/COMPONENT_REGISTRY.md
- docs/execution/INTERFACE_REGISTRY.md
- docs/execution/OSS_REUSE_LEDGER.md
- docs/execution/LEGACY_REUSE_LEDGER.md
stop_conditions:
- acceptance matrix entry missing
- slice function signature missing
- legacy anchor unresolved
- new dependency required without official version/license verification
- implementation attempts network, file patching, runner execution, claim release, capability promotion, or final success
