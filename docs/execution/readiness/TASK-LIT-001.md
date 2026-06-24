# Task Readiness Report

task_id: TASK-LIT-001
task_title: Add fixture-level source route and quality gate
requested_change: Implement `SLICE-LIT-001` from the design queue so C2 research context can depend on a local source route package and source quality gate.
task_type: L2_capability_slice
affected_packages: `chem_compute_lit`
candidate_capabilities: `capability.lit.source_route_and_quality`
required_upstream_capabilities: source provider contracts already exist through `SourceProvider`; full authoritative mission state remains incomplete but is not needed for this local fixture slice.
downstream_consumers: `capability.research.context_package`
dependency_gate: pass for fixture-level route/gate construction; blocked for live provider or production evidence use.
closure_gate: before `L0 schema_only`; after `L1 unit_test_validated` for local source routing and source-type quality gating.
mock_dry_run_debt_gate: no network or mocks added; source records are local fixtures and cannot support claims or parameter decisions by themselves.
mainline_eligible: yes; implements missing upstream capability required by `TASK-C2-002`.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: reduces C2 dependency gap by adding source route and source-quality gate objects for ResearchContextPackage inputs.
required_validation: focused source-route tests, lit package tests, repo contract verifier, full all-package pytest, pre-commit.
promotion_target: mark `capability.lit.source_route_and_quality` as `experimental` / `candidate`, usable only as a fixture-level upstream.
ledger_updates: TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER.
stop_conditions: stop if implementation performs network calls, file writes, runner submission, claim release, capability promotion, or treats source/tool availability as parameter authority.
