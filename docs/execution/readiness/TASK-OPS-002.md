task_id: TASK-OPS-002
task_title: Implement TaskCenter admission DTO gate
requested_change: Add fixture-level TaskCenter admission request/result DTOs and a pure admission gate for ResearchDecisionPackage-gated TaskGraph refs.
task_type: L2_capability_slice
affected_packages:
- chem_compute_ops
- chem_compute_core
candidate_capabilities:
- capability.ops.taskcenter_admission_gate
required_upstream_capabilities:
- capability.research.decision_package_to_taskgraph
- capability.core.authoritative_state_models
- capability.core.authorization_ticket
- capability.core.artifact_provenance_receipt
downstream_consumers:
- future persistent TaskCenter state center
- future authorization enforcement and runner admission
- future artifact/provenance/evidence binding
- future API/Web state explanations
dependency_gate: pass; upstream C2 compiler, core state seed, authorization ticket seed, and artifact/provenance seed capabilities exist at fixture-level candidate use only.
closure_gate: before no TaskCenter admission object between compiled TaskGraph planning and later execution gates; after expected L1 unit-test validated fixture-local admission/blocked DTOs only.
mock_dry_run_debt_gate: fixture-only debt declared; admission DTOs prove local shape and blocker semantics only and block promotion beyond experimental/candidate until persistent state center, authorization enforcement, runner matching, artifact/provenance persistence, event publication, and stronger integration validation exist.
mainline_eligible: yes; implements the next upstream TaskCenter admission gate on the post-C2 critical path and reduces closed-loop distance between ResearchDecisionPackage-gated TaskGraph planning and controlled execution/state admission.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema missing for TaskCenter admission.
closure_level_after_expected: L1 unit-test validated local admission/blocked records.
closed_loop_distance_effect: Adds the local admission gate needed before persistent TaskCenter and runner/authorization integration, but does not create a service, queue, store, executable node, or final input path.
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
stop_conditions: stop on any need for persistent state storage, TaskCenter service, event stream, queue consumer, runner handle, remote submit receipt, command execution, final domain input, artifact/provenance store write, database/object-store/vector-store integration, claim release, accepted/external scientific claim, capability promotion, production legacy import, direct engine import, or new workflow/orchestration dependency.
