# Task Readiness Report

task_id: TASK-C2-004
task_title: Implement WorkflowScoreMatrix and selected/rejected route rationale
requested_change: Add fixture-level scoring and selection records for CandidateWorkflowSet without converting scores into scientific conclusions or execution approval.
task_type: L2_capability_slice
affected_packages:
- chem_compute_campaign
candidate_capabilities:
- capability.research.workflow_score_matrix
required_upstream_capabilities:
- capability.research.question_intake: candidate/fixture-level usable, validated by TASK-C2-001.
- capability.research.context_package: candidate/fixture-level usable, validated by TASK-C2-002.
- capability.research.candidate_workflows: candidate/fixture-level usable, validated by TASK-C2-003.
downstream_consumers:
- capability.research.method_modeling_parameter_decisions
- capability.research.decision_package_to_taskgraph
dependency_gate: pass for fixture-level implementation only; no upstream is promoted for production or real compute use.
closure_gate: advances C2 chain from CandidateWorkflowSet to WorkflowScoreMatrix and selection rationale; does not authorize execution or compile TaskGraph nodes.
mock_dry_run_debt_gate: explicit fixture-only debt remains; scores are policy/explainability records, not evidence of scientific truth or execution readiness.
mainline_eligible: yes; implements the next missing research-decision capability on the critical path.
allowed_action_mode: implementation_allowed
closure_level_before: CandidateWorkflowSet exists with unscored candidate route records.
closure_level_after_expected: WorkflowScoreMatrix and selection/rejection rationale exist for fixture candidate route sets.
closed_loop_distance_effect: reduces UserGoal-to-ResearchDecisionPackage distance by adding route scoring required before method/modeling/parameter decisions.
required_validation:
- uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q
- uv run pytest packages/chem_compute_campaign -q
- uv run python tools/verify_repo_contracts.py
- uv run pre-commit run --all-files
promotion_target: create capability.research.workflow_score_matrix as experimental/candidate with unit validation only; no production promotion.
ledger_updates:
- docs/execution/TASK_REGISTRY.md
- docs/execution/TASK_LOG.md
- docs/execution/PR_LEDGER.md
- docs/execution/TEST_EVIDENCE.md
- docs/execution/CAPABILITY_REGISTRY.md
- docs/execution/COMPONENT_REGISTRY.md
- docs/execution/INTERFACE_REGISTRY.md
- docs/execution/OSS_REUSE_LEDGER.md
stop_conditions:
- Score or rank is treated as scientific conclusion, approval, authorization, execution success, or accepted claim.
- High-cost or scientific-scope-conflicting routes auto-execute or bypass human review.
- The scorer emits MethodDecision, ModelingDecision, ParameterDecisionSet, TaskGraph, final domain input, runner handle, or compute authorization.

Design retrieval note:
- The required candidate route/scoring original design document was read directly from the desktop design tree.
- The `chem-design-kb` MCP transport remained closed after an earlier timeout, so this slice does not depend on MCP retrieval health.

OSS reuse decision:
- Considered general MCDA/MCDM packages such as pyDecision and pymcdm, plus existing Pydantic models.
- Selected a narrow transparent scoring function using current Chem Compute models and Pydantic contracts.
- Rejected new MCDA dependency because this fixture slice needs explicit policy flags and dimensions, not opaque ranking algorithms or durable decision infrastructure.
