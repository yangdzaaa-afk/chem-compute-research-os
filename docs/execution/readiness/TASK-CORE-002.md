# Task Readiness Report

task_id: TASK-CORE-002
task_title: Implement authorization ticket model seeds
requested_change: Implement SLICE-CORE-002 fixture-level ApprovalRequest/ApprovalDecision/AuthorizationTicket models and pure builder functions in `chem_compute_core`.
task_type: L2_capability_slice
affected_packages: `chem_compute_core`
candidate_capabilities: `capability.core.authorization_ticket`
required_upstream_capabilities: none
downstream_consumers: future TaskCenter, execution package admission, runner authorization gates, artifact/provenance receipt slices, repair reentry, API/Web projections
dependency_gate: pass; design queue lists no required upstream for local authorization ticket DTO builders, and existing `ComputeAuthorization`/`NoOpRunner` remain downstream consumers rather than prerequisites.
closure_gate: pass; before is no repo-side ApprovalRequest/ApprovalDecision/AuthorizationTicket model seed capability, after expected is L1 unit-test-validated fixture construction of the request -> decision -> ticket chain with no persistence, runner, remote, claim, or promotion semantics.
mock_dry_run_debt_gate: fixture-only debt declared; models prove local schema/side-effect boundary only and block promotion beyond fixture_validated until persistent authorization storage, TaskCenter admission, runner command matching, artifact/provenance, and real execution transitions exist.
mainline_eligible: yes; implements the next upstream authorization capability on the post-C2 critical path and reduces closed-loop distance toward controlled side-effect admission.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only / missing capability
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: Adds the authorization-ticket object seed needed before TaskCenter/execution/artifact-provenance integration, but does not create an approval workflow, authorization store, runner submission path, or real compute flow.
required_validation: RED/GREEN `uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q`, core package tests, touched-file ruff, `tools/verify_repo_contracts.py`, all-package pytest, pre-commit.
promotion_target: task completion only; capability remains experimental/candidate with fixture-only downstream use, no capability promotion.
ledger_updates: TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER.
stop_conditions: stop on any need for persistent authorization storage, event stream, TaskCenter service, execution state machine, runner handle, remote submit receipt, artifact/provenance store, claim release, engine-specific fields, real compute, database/object-store/vector-store writes, queue consumer, new workflow dependency, legacy production import, or capability promotion.
