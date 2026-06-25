task_id: TASK-OPS-003
task_title: Bridge TaskCenter admission to state explanation
requested_change: Add an ops-owned fixture-level helper that converts existing TaskCenter admission records into core-owned StateExplanation DTOs.
task_type: L2_capability_slice
affected_packages:
- chem_compute_ops
- chem_compute_core
candidate_capabilities:
- capability.ops.taskcenter_admission_gate
- capability.core.state_center
required_upstream_capabilities:
- capability.ops.taskcenter_admission_gate
- capability.core.state_center
- capability.research.decision_package_to_taskgraph
downstream_consumers:
- future persistent TaskCenter state writer
- future StateCenter projection refresh
- future API/Web/CLI state explanation payloads
- future repair reentry state explanations
dependency_gate: pass; TaskCenter admission DTOs and core state transition/explanation seeds exist at fixture-level candidate use only, and this slice only maps the two existing records.
closure_gate: pass; before TaskCenter admission records and StateExplanation DTOs are separate local capabilities; after expected L1 unit-test validated bridge from admission state to authoritative TaskGraph explanation only.
mock_dry_run_debt_gate: fixture-only debt declared; the helper proves local mapping of admission/readiness into an explanation DTO and blocks promotion beyond experimental/candidate until persistent state ownership, event/projection integration, authorization enforcement, artifact/provenance/evidence binding, and runner admission are validated.
mainline_eligible: yes; connects two existing upstream fixture capabilities on the post-C2 critical path and reduces closed-loop distance between TaskCenter admission and user-visible state explanation.
allowed_action_mode: integration_allowed
closure_level_before: L1 unit-test validated local TaskCenter admission and state explanation DTOs, not connected.
closure_level_after_expected: L1 unit-test validated local bridge from admission record to StateExplanation DTO.
closed_loop_distance_effect: Adds the local explanation bridge needed before persistent TaskCenter/StateCenter projection slices can expose admission state, but does not create persistence, event streaming, execution approval, final input rendering, or runner dispatch.
required_validation:
- uv run pytest packages/chem_compute_ops/tests/test_task_center_admission.py -q
- uv run pytest packages/chem_compute_ops -q
- uv run pytest packages/chem_compute_core -q
- uv run ruff check packages/chem_compute_ops/src/chem_compute_ops/task_center.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_task_center_admission.py
- uv run python tools/verify_repo_contracts.py
- uv run --all-packages pytest -q
- uv run pre-commit run --all-files
promotion_target: capability.ops.taskcenter_admission_gate remains experimental/candidate with unit validation; no downstream internal/production promotion.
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
stop_conditions: stop on any need for persistent state storage, projection service, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, command execution, final domain input rendering, artifact/provenance store write, database/object-store/vector-store integration, claim release, accepted/external scientific claim, capability promotion, production legacy import, direct engine import, or new workflow/orchestration dependency.
