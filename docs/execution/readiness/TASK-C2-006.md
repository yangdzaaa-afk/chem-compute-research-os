# Task Readiness Report

task_id: TASK-C2-006
task_title: Compile ResearchDecisionPackage to CampaignSpec and TaskGraph
requested_change: Add fixture-level ResearchDecisionPackage, CampaignSpec, and TaskGraph compiler entrypoints that require the full C2 decision chain before any executable workflow graph is produced.
task_type: L2_capability_slice
affected_packages:
- chem_compute_campaign
candidate_capabilities:
- capability.research.decision_package_to_taskgraph
required_upstream_capabilities:
- capability.research.question_intake: candidate/fixture-level usable, validated by TASK-C2-001.
- capability.research.context_package: candidate/fixture-level usable, validated by TASK-C2-002.
- capability.research.candidate_workflows: candidate/fixture-level usable, validated by TASK-C2-003.
- capability.research.workflow_score_matrix: candidate/fixture-level usable, validated by TASK-C2-004.
- capability.research.method_modeling_parameter_decisions: candidate/fixture-level usable, validated by TASK-C2-005.
downstream_consumers:
- future campaign TaskCenter, authorization gate, artifact/provenance, and engine input compilation slices.
dependency_gate: pass for fixture-level implementation only; no upstream is promoted for production or real compute use.
closure_gate: advances C2 chain from method/modeling/parameter decisions to ResearchDecisionPackage-gated CampaignSpec and inspectable WorkflowGraph; does not render final domain inputs, approve execution, submit runners, or produce real artifacts.
mock_dry_run_debt_gate: explicit fixture-only debt remains; compiled nodes are planning records with decision refs and gates, not executable compute proof or scientific evidence.
mainline_eligible: yes; implements the next missing research-decision capability on the critical path and blocks Mission/direct template bypass to TaskGraph.
allowed_action_mode: implementation_allowed
closure_level_before: MethodDecision, ModelingDecision, and ParameterDecisionSet exist, but no ResearchDecisionPackage or gated compiler exists.
closure_level_after_expected: ResearchDecisionPackage can compile to CampaignSpec and core WorkflowGraph only through package-owned APIs carrying decision refs, approval/preflight refs, artifact/evidence expectations, and no-execution boundaries.
closed_loop_distance_effect: reduces UserGoal-to-TaskGraph distance while preserving the mandatory ResearchDecisionPackage boundary before executable DAG planning.
required_validation:
- uv run pytest packages/chem_compute_campaign/tests/test_research_decision.py -q
- uv run pytest packages/chem_compute_campaign -q
- uv run python tools/verify_repo_contracts.py
- uv run pre-commit run --all-files
promotion_target: create capability.research.decision_package_to_taskgraph as experimental/candidate with unit validation only; no production promotion.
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
- TaskGraph compilation can consume Mission, CLI spec, web form, MCP output, fixed template, selected workflow, or method/parameter decisions without ResearchDecisionPackage.
- Compiled nodes imply real compute, final VASP/Gaussian/MD/ML input materialization, accepted claim, capability promotion, or execution approval.
- Core WorkflowGraph is replaced by a duplicate campaign DAG infrastructure.

Design retrieval note:
- `tools/design_kb.py verify` returned a ready index with 222 documents and 4515 chunks.
- `tools/design_kb.py query "TASK-C2-006 ResearchDecisionPackage CampaignSpec TaskGraph compile 方法 建模 参数 决策包"` returned the C2-006 checklist, field dictionary, and method/parameter decision layer as top hits.
- Required original documents read: `docs/07_WORKFLOW_DAG_CONTRACT.md`, `docs/08_ARTIFACT_PROVENANCE_CONTRACT.md`, `docs/12_VALIDATION_AND_GATE_CONTRACT.md`, `docs/14_REAL_COMPUTE_AUTHORIZATION.md`, `01_总系统/07_科研决策核心对象字段字典.md`, and `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md`.

OSS reuse decision:
- Considered jobflow, atomate2, FireWorks, AiiDA, Prefect/Dagster/Temporal-class orchestration references, and existing Chem Compute core `WorkflowGraph`.
- Selected existing core workflow contracts plus narrow campaign-owned compiler models for this fixture-level gate.
- No new workflow engine dependency is added because durable scheduling, external orchestration, and real execution are outside this slice.
