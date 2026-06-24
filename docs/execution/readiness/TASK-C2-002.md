# Task Readiness Report

task_id: TASK-C2-002
task_title: Implement ResearchContextPackage source/tool evidence gate
requested_change: Add the second C2 research-decision gate so a `ResearchQuestionModel` plus fixture-level source-quality inputs become a campaign-owned `ResearchContextPackageModel` with explicit method/parameter evidence gaps before candidate workflow generation.
task_type: L2_capability_slice
affected_packages: `chem_compute_campaign`
candidate_capabilities: `capability.research.context_package`
required_upstream_capabilities: `capability.research.question_intake` is `experimental` / `candidate`; `capability.lit.source_route_and_quality` is `experimental` / `candidate`; both are usable only as fixture-level upstreams.
downstream_consumers: `capability.research.candidate_workflows`, `capability.research.method_parameter_decisions`, `capability.research.decision_package_to_taskgraph`
dependency_gate: pass for fixture-level context packaging; blocked for live provider, durable source registry, parameter authority, real execution, accepted claim, or production promotion.
closure_gate: before `L0 schema_only`; after `L1 unit_test_validated` for source-need inference, context package construction, evidence-role separation, and gap blocking.
mock_dry_run_debt_gate: local source/tool/legacy refs and source candidates are fixtures only; no network, MCP runtime call, source store, or live tool audit is used as authority.
mainline_eligible: yes; implements the missing C2 context gate between `ResearchQuestionModel` and candidate workflow generation.
allowed_action_mode: implementation_allowed
closure_level_before: L0 schema_only
closure_level_after_expected: L1 unit_test_validated
closed_loop_distance_effect: reduces C2 critical-path distance by adding the mandatory research-context object and preventing silent method/parameter defaults.
required_validation: focused RED/GREEN research-decision tests, campaign package tests, touched-file ruff, repo contract verifier, full all-package pytest, pre-commit.
promotion_target: mark `capability.research.context_package` as `experimental` / `candidate`, approved only as a fixture-level upstream for the next C2 slice.
ledger_updates: TASK_REGISTRY, TASK_LOG, PR_LEDGER, TEST_EVIDENCE, CAPABILITY_REGISTRY, COMPONENT_REGISTRY, INTERFACE_REGISTRY, OSS_REUSE_LEDGER, LEGACY_REUSE_LEDGER.
stop_conditions: stop if implementation performs network calls, MCP/tool execution, live provider retrieval, file/store writes beyond fixtures and ledgers, runner submission, TaskGraph/final input generation, claim release, capability promotion, or treats literature metadata/tool availability/legacy templates as final parameter authority.
