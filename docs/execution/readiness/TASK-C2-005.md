# Task Readiness Report

task_id: TASK-C2-005
task_title: Implement MethodDecision ModelingDecision ParameterDecisionSet
requested_change: Add fixture-level method, modeling, and parameter decision records for the selected workflow, with explicit per-parameter provenance and blockers for missing parameter authority.
task_type: L2_capability_slice
affected_packages:
- chem_compute_campaign
candidate_capabilities:
- capability.research.method_modeling_parameter_decisions
required_upstream_capabilities:
- capability.research.question_intake: candidate/fixture-level usable, validated by TASK-C2-001.
- capability.research.context_package: candidate/fixture-level usable, validated by TASK-C2-002.
- capability.research.candidate_workflows: candidate/fixture-level usable, validated by TASK-C2-003.
- capability.research.workflow_score_matrix: candidate/fixture-level usable for this slice only, validated by TASK-C2-004.
downstream_consumers:
- capability.research.decision_package_to_taskgraph
dependency_gate: pass for fixture-level implementation only; no upstream is promoted for production or real compute use.
closure_gate: advances C2 chain from selected workflow rationale to MethodDecision, ModelingDecision, and ParameterDecisionSet; does not create ResearchDecisionPackage, CampaignSpec, TaskGraph nodes, final domain inputs, authorization, or execution.
mock_dry_run_debt_gate: explicit fixture-only debt remains; parameter values are decision records with source/rule/default/manual provenance, not proof of scientific correctness or execution readiness.
mainline_eligible: yes; implements the next missing research-decision capability on the critical path.
allowed_action_mode: implementation_allowed
closure_level_before: WorkflowScoreMatrix and selected/rejected route rationale exist, but final method/modeling/parameter decisions are missing.
closure_level_after_expected: selected workflow can produce method/modeling/parameter decision records with per-parameter provenance gates and ML proposal-only boundaries.
closed_loop_distance_effect: reduces UserGoal-to-ResearchDecisionPackage distance by adding the decision objects required before package compilation.
required_validation:
- uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q
- uv run pytest packages/chem_compute_campaign -q
- uv run python tools/verify_repo_contracts.py
- uv run pre-commit run --all-files
promotion_target: create capability.research.method_modeling_parameter_decisions as experimental/candidate with unit validation only; no production promotion.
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
- A parameter default is accepted without source, rule, default-profile, or human-decision provenance.
- The selector approves execution, emits final domain input, compiles TaskGraph nodes, or claims scientific success.
- ML prediction replaces VASP/Gaussian/MD validation instead of proposing downstream validation nodes only.
- Engine packages or domain-specific code own route or parameter decision authority for this slice.

Design retrieval note:
- `tools/design_kb.py verify` returned a ready index with 222 documents and 4515 chunks.
- `tools/design_kb.py query "TASK-C2-005 MethodDecision ModelingDecision ParameterDecisionSet 方法 建模 参数 决策"` returned the C2-005 execution checklist and `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md` as top hits.
- The `chem-design-kb` MCP transport closed, so this slice uses the project CLI retrieval path.

OSS reuse decision:
- Considered pymatgen/materialsproject VASP I/O and validation docs, cclib Gaussian/QC parser docs, MDAnalysis/MDTraj/OpenMM-class MD tooling, and scikit-learn/MLflow/Optuna ML parameter/tracking tooling.
- Selected a narrow Chem Compute Pydantic decision contract for this fixture-level selector and adapter-plan mature OSS tools for later commodity input semantics.
- No new dependency is added in this slice because it does not render final domain inputs or parse engine outputs.

Legacy reuse decision:
- Legacy VASP/Gaussian/MD/ML workflows are considered candidate behavior references only through existing context refs.
- No legacy code is imported or copied for this fixture-level decision-contract slice.
