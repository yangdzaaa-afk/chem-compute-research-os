task_id: TASK-CORE-004
task_title: Implement local state transition and explanation seeds
requested_change: Add fixture-level StateTransition and StateExplanation DTOs plus pure builders in `chem_compute_core` for authoritative state and explanation records.
task_type: L2_capability_slice
affected_packages:
- chem_compute_core
candidate_capabilities:
- capability.core.state_center
- capability.core.authoritative_state_models
required_upstream_capabilities:
- capability.core.authoritative_state_models
- capability.core.authorization_ticket
- capability.core.artifact_provenance_receipt
downstream_consumers:
- future unique state center
- future TaskCenter admission and state explanations
- future repair reentry and API/Web state projection
dependency_gate: pass; the existing core state, authorization, and artifact/provenance fixture capabilities are available as fixture-level upstreams, and this slice only needs local DTO construction.
closure_gate: pass; before is no repo-side state transition or explanation DTO seed capability, after expected is L1 unit-test-validated local state transition/explanation records only.
mock_dry_run_debt_gate: fixture-only debt declared; records prove local state/explanation shape, blocker semantics, and participant-status reporting only and block promotion beyond fixture_validated until persistent state ownership, TaskCenter integration, authorization enforcement, event publication, projection refresh, and stronger integration validation exist.
mainline_eligible: yes; implements the next upstream state-center seed capability and reduces closed-loop distance between TaskCenter admission and user-visible state explanation.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only / missing capability
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: Adds the local state/explanation seed needed before unique state-center and TaskCenter projection slices can explain authoritative refs, blockers, and next actions, but does not create persistence, event streaming, or execution authority.
required_validation:
- uv run pytest packages/chem_compute_core/tests/test_state_center.py -q
- uv run pytest packages/chem_compute_core -q
- uv run ruff check packages/chem_compute_core/src/chem_compute_core/state_center.py packages/chem_compute_core/src/chem_compute_core/__init__.py packages/chem_compute_core/tests/test_state_center.py
- uv run python tools/verify_repo_contracts.py
- uv run --all-packages pytest -q
- uv run pre-commit run --all-files
promotion_target: capability.core.state_center remains experimental/candidate with unit validation; no downstream internal/production promotion.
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
stop_conditions: stop on any need for persistent state storage, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, command execution, final domain input rendering, artifact/provenance store write, database/object-store/vector-store integration, claim release, accepted/external scientific claim, capability promotion, production legacy import, direct engine import, or new workflow/orchestration dependency.
