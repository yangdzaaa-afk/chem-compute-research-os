# Task Readiness Report

task_id: TASK-C2-001
task_title: Implement ResearchQuestion intake gate
requested_change: Add the first C2 research-decision gate so a mission/user goal becomes a campaign-owned `ResearchQuestionModel` or an explicit clarification block before any executable TaskGraph or final domain input can exist.
task_type: L2_capability_slice
affected_packages: `chem_compute_campaign`
candidate_capabilities: `capability.research.question_intake`
required_upstream_capabilities: `capability.campaign.mission_service` is not promoted as a full mission service yet; this slice accepts a minimal mission mapping only and does not claim MissionModel closure.
downstream_consumers: `capability.research.context_package`, `capability.research.candidate_workflows`, `capability.research.decision_package_to_taskgraph`
dependency_gate: pass for fixture-level intake because the builder consumes only local mission-like mappings and emits no downstream executable objects; blocked for promoted downstream use until the remaining C2 chain exists.
closure_gate: before `L0 schema_only`; after `L1 unit_test_validated` for ResearchQuestion fixture construction and ambiguity blocking.
mock_dry_run_debt_gate: no mocks or dry-run edges added; local fixture classification is not a source, route, parameter, TaskGraph, execution, or claim authority.
mainline_eligible: yes; implements the missing upstream research-question gate required before TaskGraph/final input compilation.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: reduces closed-loop distance by inserting the first mandatory C2 object between raw mission text and downstream campaign planning.
required_validation: focused RED/GREEN research-decision tests, campaign package tests, repo contract verifier, full pytest, pre-commit.
promotion_target: mark `capability.research.question_intake` as `experimental` / `candidate`, approved only as a fixture-level upstream for the next C2 slice.
ledger_updates: TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, EXTERNAL_DEPENDENCY_REGISTRY.
stop_conditions: stop if implementation emits TaskGraphModel, final domain input, RunHandle, remote submit receipt, accepted claim, scientific conclusion, capability promotion, network call, real compute, or persistent store write.
