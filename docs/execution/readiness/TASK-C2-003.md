# Task Readiness Report

task_id: TASK-C2-003
task_title: Implement CandidateWorkflowSet generation
requested_change: Add fixture-level campaign research-decision models and a pure generator that produces multiple route candidates from a ResearchQuestion and ResearchContextPackage.
task_type: L2_capability_slice
affected_packages:
- chem_compute_campaign
candidate_capabilities:
- capability.research.candidate_workflows
required_upstream_capabilities:
- capability.research.question_intake: candidate/fixture-level usable, validated by TASK-C2-001.
- capability.lit.source_route_and_quality: candidate/fixture-level usable, validated by TASK-LIT-001.
- capability.research.context_package: candidate/fixture-level usable, validated by TASK-C2-002.
downstream_consumers:
- capability.research.workflow_score_matrix
- capability.research.method_modeling_parameter_decisions
- capability.research.decision_package_to_taskgraph
dependency_gate: pass for fixture-level implementation only; no upstream is promoted for production or real compute use.
closure_gate: advances C2 chain from ResearchContextPackage to CandidateWorkflowSet; does not select, execute, authorize, or compile TaskGraph nodes.
mock_dry_run_debt_gate: explicit fixture-only debt remains; route candidates are planning records, not execution evidence or scientific conclusions.
mainline_eligible: yes; implements the next missing research-decision capability on the critical path.
allowed_action_mode: implementation_allowed
closure_level_before: C2 research context exists with method/parameter evidence gate but no candidate route set.
closure_level_after_expected: C2 candidate workflow set exists for adsorption, diffusion, and thermochemistry fixture scenarios.
closed_loop_distance_effect: reduces UserGoal-to-ResearchDecisionPackage distance by adding the route generation object required before scoring and method/modeling/parameter decisions.
required_validation:
- uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q
- uv run pytest packages/chem_compute_campaign -q
- uv run python tools/verify_repo_contracts.py
- uv run pre-commit run --all-files
promotion_target: create capability.research.candidate_workflows as experimental/candidate with unit validation only; no production promotion.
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
- A normal automatic research task emits a single fixed route.
- Candidate output is treated as selected route, final method/parameter decision, executable TaskGraph, approval, accepted claim, or scientific conclusion.
- Context evidence blockers are bypassed.
- Real compute, SSH, SLURM, queue, database, or object-store actions become necessary.

Design retrieval note:
- design_kb_verify passed on 2026-06-24 with 222 documents and 4515 chunks.
- design_kb_slice_gate returned unknown slice for TASK-C2-003, so implementation proceeds from the task registry reading pack and bounded original design documents.
- A semantic design_kb_query timed out and closed the MCP transport; no production behavior depends on the design KB runtime.

OSS reuse decision:
- Considered Pydantic, jobflow, atomate2, FireWorks, and AiiDA.
- Selected existing Pydantic model pattern already used by chem_compute_campaign.
- Rejected new workflow-engine dependency for this slice because CandidateWorkflowSet is pre-execution research-decision data, not an executable workflow DAG.
