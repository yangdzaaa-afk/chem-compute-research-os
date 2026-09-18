# Agent Full Implementation Tasks

This generated file decomposes the target design document tree into an agent-facing implementation backlog. It is generated from `DOC_INDEX.yaml`, the design-tree filesystem, and the precision implementation queue.

- Generated: `2026-09-17T13:46:41+00:00`
- Design root: `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树`
- DOC_INDEX: `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\DOC_INDEX.yaml`
- Precision implementation tasks: `21`
- Document tasks: `228`
- Section tasks: `4464`
- Indexed documents: `228`
- Filesystem documents: `201`
- Indexed present: `201`
- Filesystem only: `0`
- Indexed missing: `27`

## Precision Implementation Queue

| Order | Group | Task | Capability | Owner | Status | Targets | Tests |
|---|---:|---|---|---|---|---|---|
| 1 | 1 | TASK-001-core-001 | capability.core.authoritative_state_models | chem_compute_core | fixture_validated_local_implementation | packages/chem_compute_core/src/chem_compute_core/models_state.py<br>packages/chem_compute_campaign/src/chem_compute_campaign/models.py<br>packages/chem_compu... | packages/chem_compute_core/tests/test_authoritative_state_models.py |
| 2 | 1 | TASK-002-core-002 | capability.core.authorization_ticket | chem_compute_core | fixture_validated_local_implementation | packages/chem_compute_core/src/chem_compute_core/authorization.py | packages/chem_compute_core/tests/test_authorization_ticket.py |
| 3 | 2 | TASK-003-core-003 | capability.core.artifact_provenance_receipt | chem_compute_core | fixture_validated_local_implementation | packages/chem_compute_core/src/chem_compute_core/artifact_provenance.py<br>packages/chem_compute_core/src/chem_compute_core/provenance_events.py | packages/chem_compute_core/tests/test_artifact_provenance_receipt.py |
| 4 | 2 | TASK-004-campaign-001 | capability.campaign.mission_service | chem_compute_campaign | fixture_validated_local_implementation | packages/chem_compute_campaign/src/chem_compute_campaign/mission_service.py<br>packages/chem_compute_campaign/src/chem_compute_campaign/models.py<br>packages... | packages/chem_compute_campaign/tests/test_mission_service.py |
| 5 | 2 | TASK-005-lit-001 | capability.lit.source_route_and_quality | chem_compute_lit | fixture_validated_local_implementation | packages/chem_compute_lit/src/chem_compute_lit/source_route.py<br>packages/chem_compute_lit/src/chem_compute_lit/source_quality.py | packages/chem_compute_lit/tests/test_source_route.py |
| 6 | 2 | TASK-006-ops-001 | capability.ops.repair_admission_and_reentry | chem_compute_ops | fixture_validated_local_implementation | packages/chem_compute_ops/src/chem_compute_ops/repair_ops.py<br>packages/chem_compute_core/src/chem_compute_core/repair_contracts.py | packages/chem_compute_ops/tests/test_repair_admission.py |
| 7 | 3 | TASK-007-know-001 | capability.knowledge.evidence_and_claim_basics | chem_compute_knowledge | fixture_validated_local_implementation | packages/chem_compute_knowledge/src/chem_compute_knowledge/evidence_service.py<br>packages/chem_compute_knowledge/src/chem_compute_knowledge/claim_service.py | packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py |
| 8 | 4 | TASK-C2-001-research-question | capability.research.question_intake | chem_compute_campaign | fixture_validated_local_implementation | packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py | packages/chem_compute_campaign/tests/test_research_decision.py |
| 9 | 4 | TASK-C2-002-research-context | capability.research.context_package | chem_compute_campaign | fixture_validated_local_implementation | packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py | packages/chem_compute_campaign/tests/test_research_decision.py |
| 10 | 4 | TASK-C2-003-candidate-workflows | capability.research.candidate_workflows | chem_compute_campaign | fixture_validated_local_implementation | packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py | packages/chem_compute_campaign/tests/test_research_decision.py |
| 11 | 4 | TASK-C2-004-workflow-scoring | capability.research.workflow_scoring | chem_compute_campaign | fixture_validated_local_implementation | packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py | packages/chem_compute_campaign/tests/test_research_decision.py |
| 12 | 4 | TASK-C2-005-method-modeling-parameter | capability.research.method_modeling_parameter_decision | chem_compute_campaign | fixture_validated_local_implementation | packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py | packages/chem_compute_campaign/tests/test_research_decision.py |
| 13 | 4 | TASK-C2-006-decision-to-taskgraph | capability.research.decision_package_to_taskgraph | chem_compute_campaign | fixture_validated_local_implementation | packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py<br>packages/chem_compute_campaign/src/chem_compute_campaign/task_graph.py | packages/chem_compute_campaign/tests/test_research_decision.py |
| 14 | 5 | TASK-011-ml-001 | capability.ml.dataset_freeze | chem_compute_ml | fixture_validated_local_implementation | packages/chem_compute_ml/src/chem_compute_ml/dataset_ops.py | packages/chem_compute_ml/tests/test_dataset_freeze.py |
| 15 | 5 | TASK-008-vasp-001 | capability.vasp.task_family_intake | chem_compute_vasp | fixture_validated_local_implementation | packages/chem_compute_vasp/src/chem_compute_vasp/task_families.py | packages/chem_compute_vasp/tests/test_task_family_intake.py |
| 16 | 5 | TASK-009-gaussian-001 | capability.gaussian.route_preview | chem_compute_gaussian | fixture_validated_local_implementation | packages/chem_compute_gaussian/src/chem_compute_gaussian/route_compile.py | packages/chem_compute_gaussian/tests/test_route_preview.py |
| 17 | 5 | TASK-010-md-001 | capability.md.backend_preview | chem_compute_md | fixture_validated_local_implementation | packages/chem_compute_md/src/chem_compute_md/backend_select.py<br>packages/chem_compute_md/src/chem_compute_md/protocol_compile.py | packages/chem_compute_md/tests/test_backend_preview.py |
| 18 | 6 | TASK-012-vasp-002 | capability.vasp.input_preview_compile | chem_compute_vasp | fixture_validated_local_implementation | packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py | packages/chem_compute_vasp/tests/test_input_preview_compile.py |
| 19 | 7 | TASK-013-core-004 | capability.core.structure_review_contract | chem_compute_core | fixture_validated_local_implementation | packages/chem_compute_core/src/chem_compute_core/structure_review.py<br>packages/chem_compute_core/src/chem_compute_core/evidence_resolution.py<br>packages/c... | packages/chem_compute_core/tests/test_structure_review.py<br>packages/chem_compute_core/tests/test_structure_review_evidence_resolution.py |
| 20 | 8 | TASK-014-vasp-003 | capability.vasp.periodic_structure_dual_render_review | chem_compute_vasp | fixture_validated_local_implementation | packages/chem_compute_vasp/src/chem_compute_vasp/structure_review.py<br>packages/chem_compute_vasp/src/chem_compute_vasp/structure_review_profiles.py<br>pack... | packages/chem_compute_vasp/tests/test_structure_review_service.py<br>packages/chem_compute_vasp/tests/test_structure_review_render_backen... |
| 21 | 9 | TASK-015-vasp-004 | capability.vasp.submission_control_v3 | chem_compute_vasp | blocked | packages/chem_compute_core/src/chem_compute_core/final_input_approval.py<br>packages/chem_compute_core/src/chem_compute_core/submission_gate.py<br>packages/c... | packages/chem_compute_core/tests/test_final_input_approval_v2.py<br>packages/chem_compute_core/tests/test_submission_gate_v3.py<br>packag... |

## Document Implementation Backlog

| Task | Source State | Layer | Source | Owner | Action | Priority | Related Precision Tasks | Sections | Acceptance |
|---|---|---|---|---|---|---|---|---:|---|
| DESIGN-DOC-0001 | indexed_present | 00_总览 | 00_总览/00_总目录与阅读顺序.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0002 | indexed_present | 00_总览 | 00_总览/01_已查阅资料清单.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0003 | indexed_present | 00_总览 | 00_总览/02_关键坑与关键禁忌.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0004 | indexed_present | 00_总览 | 00_总览/03_完整文档树.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 25 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0005 | indexed_present | 00_总览 | 00_总览/04_当前母本完成度与薄弱层审计.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0006 | indexed_present | 00_总览 | 00_总览/06_后续Codex实施起手顺序.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 28 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0007 | indexed_present | 00_总览 | 00_总览/07_实施规格封口审计.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 14 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0008 | indexed_present | 00_总览 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 32 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0009 | indexed_present | 01_总系统 | 01_总系统/01_总系统主骨架.md | cross_package_core | implement_or_verify_design_contract_in_owner_package | P1 |  | 28 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0010 | indexed_present | 01_总系统 | 01_总系统/02_长期运行后台系统总流程.md | cross_package_core | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0011 | indexed_present | 01_总系统 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | cross_package_core | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0012 | indexed_present | 01_总系统 | 01_总系统/04_核心对象字段字典.md | cross_package_core | implement_or_verify_schema_models_and_projection_fields | P1 |  | 33 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0013 | indexed_present | 01_总系统 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | cross_package_core | implement_or_verify_design_contract_in_owner_package | P1 |  | 31 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0014 | indexed_present | 01_总系统 | 01_总系统/06_核心对象合法引用关系矩阵.md | cross_package_core | implement_or_verify_schema_models_and_projection_fields | P1 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0015 | indexed_present | 01_总系统 | 01_总系统/07_科研决策核心对象字段字典.md | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | P0 |  | 7 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0016 | indexed_present | 02_控制与编排 | 02_控制与编排/01_常驻大脑层.md | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0017 | indexed_present | 02_控制与编排 | 02_控制与编排/02_任务中枢层.md | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0018 | indexed_present | 02_控制与编排 | 02_控制与编排/03_能力注册层.md | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0019 | indexed_present | 02_控制与编排 | 02_控制与编排/04_状态体系与状态解释体系.md | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0020 | indexed_present | 02_控制与编排 | 02_控制与编排/05_失败_恢复_重排_降级.md | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0021 | indexed_present | 02_控制与编排 | 02_控制与编排/06_修复与优化中心.md | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0022 | indexed_present | 02_控制与编排 | 02_控制与编排/07_正式状态机与状态转移规则.md | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | P1 |  | 32 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0023 | indexed_present | 02_控制与编排 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | P1 |  | 30 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0024 | indexed_present | 02_控制与编排 | 02_控制与编排/09_capability_slice编排顺序总表.md | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0025 | indexed_present | 02_控制与编排 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | P0 |  | 20 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0026 | indexed_present | 02_控制与编排 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | P0 |  | 15 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0027 | indexed_present | 03_执行与数据 | 03_执行与数据/01_执行层.md | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0028 | indexed_present | 03_执行与数据 | 03_执行与数据/02_结果_证据_历史层.md | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0029 | indexed_present | 03_执行与数据 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | P1 |  | 28 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0030 | indexed_present | 03_执行与数据 | 03_执行与数据/04_网页与服务接口层.md | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0031 | indexed_present | 03_执行与数据 | 03_执行与数据/05_报告_展示_结果资格边界.md | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0032 | indexed_present | 03_执行与数据 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | P1 |  | 28 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0033 | indexed_present | 03_执行与数据 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | P1 |  | 27 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0034 | indexed_present | 03_执行与数据 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | P1 |  | 30 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0035 | indexed_present | 03_执行与数据 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0036 | indexed_present | 03_执行与数据 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0037 | indexed_present | 03_执行与数据 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | P1 |  | 27 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0038 | indexed_present | 03_执行与数据 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | P1 |  | 27 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0039 | indexed_present | 03_执行与数据 | 03_执行与数据/13_chem-compute命令族目标映射.md | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0040 | indexed_present | 03_执行与数据 | 03_执行与数据/14_Web_API端点族目标映射.md | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0041 | indexed_present | 03_执行与数据 | 03_执行与数据/15_端到端对象生命周期总表.md | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | P1 |  | 24 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0042 | indexed_present | 03_执行与数据 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | P1 |  | 24 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0043 | indexed_present | 04_共性子程序 | 04_共性子程序/01_文献_外部源_知识子程序.md | cross_package_common | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0044 | indexed_present | 04_共性子程序 | 04_共性子程序/02_结构准备与结构转换子程序.md | cross_package_common | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0045 | indexed_present | 04_共性子程序 | 04_共性子程序/03_跨程序组合与参考态校准.md | cross_package_common | implement_or_verify_design_contract_in_owner_package | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0046 | indexed_present | 04_共性子程序 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 25 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0047 | indexed_present | 04_共性子程序 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | cross_package_common | implement_or_verify_schema_models_and_projection_fields | P1 |  | 26 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0048 | indexed_present | 04_共性子程序 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | cross_package_common | implement_or_verify_schema_models_and_projection_fields | P1 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0049 | indexed_present | 04_共性子程序 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | cross_package_common | implement_or_verify_schema_models_and_projection_fields | P1 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0050 | indexed_present | 04_共性子程序 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0051 | indexed_present | 04_共性子程序 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0052 | indexed_present | 04_共性子程序 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | cross_package_common | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0053 | indexed_present | 04_共性子程序 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | cross_package | implement_or_verify_end_to_end_workflow_nodes | P0 |  | 14 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0054 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0055 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0056 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0057 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0058 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0059 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0060 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0061 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0062 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | P1 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0063 | indexed_present | 05_领域子程序 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 25 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0064 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | chem_compute_md | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0065 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | chem_compute_md | implement_or_verify_design_contract_in_owner_package | P1 |  | 23 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0066 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | chem_compute_md | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0067 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | chem_compute_md | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0068 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0069 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0070 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0071 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | chem_compute_md | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0072 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | P1 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0073 | indexed_present | 05_领域子程序 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 25 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0074 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0075 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | P1 |  | 24 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0076 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0077 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0078 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | P1 |  | 23 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0079 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0080 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0081 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0082 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | P1 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0083 | indexed_present | 05_领域子程序 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 25 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0084 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0085 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0086 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0087 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P1 |  | 27 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0088 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0089 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0090 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | P1 |  | 23 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0091 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0092 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | P1 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0093 | indexed_present | 05_领域子程序 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 25 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0094 | indexed_present | 06_治理与参考 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 26 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0095 | indexed_present | 06_治理与参考 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | cross_package | record_or_verify_official_oss_reuse_decisions | P1 |  | 25 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0096 | indexed_present | 06_治理与参考 | 06_治理与参考/03_全局术语表与统一约束表.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0097 | indexed_present | 06_治理与参考 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | cross_package | record_or_verify_official_oss_reuse_decisions | P1 |  | 22 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0098 | indexed_present | 06_治理与参考 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 23 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0099 | indexed_present | 06_治理与参考 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 26 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0100 | indexed_present | 06_治理与参考 | 06_治理与参考/07_当前新仓库按包实施顺序.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 23 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0101 | indexed_present | 06_治理与参考 | 06_治理与参考/08_共性能力实施来源地图.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 23 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0102 | indexed_present | 06_治理与参考 | 06_治理与参考/09_VASP实施来源地图.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P1 |  | 31 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0103 | indexed_present | 06_治理与参考 | 06_治理与参考/10_Gaussian实施来源地图.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P1 |  | 31 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0104 | indexed_present | 06_治理与参考 | 06_治理与参考/11_MD实施来源地图.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 31 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0105 | indexed_present | 06_治理与参考 | 06_治理与参考/12_ML实施来源地图.md | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | P1 |  | 31 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0106 | indexed_present | 06_治理与参考 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 24 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0107 | indexed_present | 06_治理与参考 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0108 | indexed_present | 06_治理与参考 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P1 |  | 25 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0109 | indexed_present | 06_治理与参考 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P1 |  | 24 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0110 | indexed_present | 06_治理与参考 | 06_治理与参考/17_按包首个测试与fixture清单.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P1 |  | 24 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0111 | indexed_present | 06_治理与参考 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | cross_package | route_design_constraints_to_owned_capability_tasks | P0 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0112 | indexed_present | 06_治理与参考 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | P0 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0113 | indexed_present | 07_附录 | 07_附录/01_状态族总表.md | cross_package | implement_or_verify_state_machine_and_status_events | P2 |  | 22 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0114 | indexed_present | 07_附录 | 07_附录/02_高风险动作族总表.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 22 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0115 | indexed_present | 07_附录 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 22 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0116 | indexed_present | 07_附录 | 07_附录/04_跨程序组合任务模板.md | cross_package | route_design_constraints_to_owned_capability_tasks | P3 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0117 | indexed_present | 07_附录 | 07_附录/05_实施前必查清单.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 22 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0118 | indexed_present | 07_附录 | 07_附录/06_状态转移矩阵.md | cross_package | implement_or_verify_state_machine_and_status_events | P2 |  | 22 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0119 | indexed_present | 07_附录 | 07_附录/07_失败分类与恢复动作总表.md | cross_package | implement_or_verify_failure_recovery_and_reentry | P2 |  | 22 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0120 | indexed_present | 07_附录 | 07_附录/08_授权与副作用票据模板.md | cross_package | implement_or_verify_authorization_and_gate_contracts | P3 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0121 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-23.json | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0122 | indexed_present | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-23.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 1 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0123 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.json | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0124 | indexed_present | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 8 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0125 | indexed_present | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 13 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0126 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/chem-tools-bin.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0127 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/chem-tools-inventory.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0128 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/cluster-yzw-audit.txt | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0129 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-config-files.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0130 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-plugin-cache.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0131 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-roots.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0132 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-skills.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0133 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/language-runtime-versions.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0134 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-envs-summary.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0135 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-envs-summary.txt | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0136 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-freeze-main-python.txt | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0137 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-packages-main-python.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0138 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-app-paths.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0139 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-application-entrypoints-focused.json | cross_package | route_design_constraints_to_owned_capability_tasks | P3_raw_large |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0140 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-application-entrypoints-summary.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0141 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-application-entrypoints.json | cross_package | route_design_constraints_to_owned_capability_tasks | P3_raw_large |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0142 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-commands.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0143 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-commands.txt | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0144 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-directories.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0145 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-filesystem-app-candidates.json | cross_package | route_design_constraints_to_owned_capability_tasks | P3_raw_large |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0146 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-filesystem-focused-apps.json | cross_package | route_design_constraints_to_owned_capability_tasks | P3_raw_large |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0147 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-installed-apps.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0148 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-shortcuts-resolved.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0149 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/wsl-audit.json | cross_package | route_design_constraints_to_owned_capability_tasks | P2_raw |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0150 | indexed_missing | 07_附录 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/wsl-audit.txt | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0151 | indexed_present | 07_附录 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | P2 |  | 22 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0152 | indexed_present | 07_附录 | 07_附录/10_旧项目功能迁移总表.md | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P2 |  | 22 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0153 | indexed_present | 07_附录 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | cross_package | record_or_verify_official_oss_reuse_decisions | P2 |  | 22 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0154 | indexed_present | 07_附录 | 07_附录/12_字段模板_状态事件_回执命名规则.md | cross_package | implement_or_verify_schema_models_and_projection_fields | P3 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0155 | indexed_present | 07_附录 | 07_附录/13_人工接管触发总表.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 22 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0156 | indexed_present | 07_附录 | 07_附录/14_可选能力参与状态显示规范.md | cross_package | implement_or_verify_state_machine_and_status_events | P2 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0157 | indexed_present | 07_附录 | 07_附录/15_主线任务与修复任务分流模板.md | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | P3 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0158 | indexed_present | 07_附录 | 07_附录/16_核心对象最小字段模板.md | cross_package | implement_or_verify_schema_models_and_projection_fields | P3 |  | 25 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0159 | indexed_present | 07_附录 | 07_附录/17_API动作_请求_响应模板.md | chem_compute_cli | implement_or_verify_user_facing_interface_surface | P3 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0160 | indexed_present | 07_附录 | 07_附录/18_典型端到端场景详链.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0161 | indexed_present | 07_附录 | 07_附录/19_示例payload库索引.md | cross_package | implement_or_verify_schema_models_and_projection_fields | P3 |  | 24 | focused model/contract tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0162 | indexed_present | 07_附录 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 26 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0163 | indexed_present | 07_附录 | 07_附录/21_EvidencePackage_ReportPackage示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 26 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0164 | indexed_present | 07_附录 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 27 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0165 | indexed_present | 07_附录 | 07_附录/23_按包落地的最小文件先后顺序.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0166 | indexed_present | 07_附录 | 07_附录/24_状态事件示例库.md | cross_package | implement_or_verify_state_machine_and_status_events | P3 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0167 | indexed_present | 07_附录 | 07_附录/25_审批拒绝_降级_回主线样例库.md | cross_package | implement_or_verify_authorization_and_gate_contracts | P3 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0168 | indexed_present | 07_附录 | 07_附录/26_按任务族的典型实现切片库.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0169 | indexed_present | 07_附录 | 07_附录/27_实现前证据检查模板.md | cross_package | route_design_constraints_to_owned_capability_tasks | P3 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0170 | indexed_present | 07_附录 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 25 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0171 | indexed_present | 07_附录 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 25 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0172 | indexed_present | 07_附录 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 26 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0173 | indexed_present | 07_附录 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 25 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0174 | indexed_present | 07_附录 | 07_附录/32_任务选择与切片否决清单.md | cross_package | route_design_constraints_to_owned_capability_tasks | P2 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0175 | indexed_present | 07_附录 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 26 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0176 | indexed_present | 07_附录 | 07_附录/34_常见错误实现模式与纠偏样例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 24 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0177 | indexed_present | 07_附录 | 07_附录/35_VASP吸附能端到端样例包.md | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 30 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0178 | indexed_present | 07_附录 | 07_附录/36_Gaussian机理端到端样例包.md | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 29 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0179 | indexed_present | 07_附录 | 07_附录/37_MD扩散系数端到端样例包.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 28 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0180 | indexed_present | 07_附录 | 07_附录/38_ML筛选与外部评估端到端样例包.md | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 28 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0181 | indexed_present | 07_附录 | 07_附录/39_结果文案等级与禁止措辞模板.md | cross_package | route_design_constraints_to_owned_capability_tasks | P3 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0182 | indexed_present | 07_附录 | 07_附录/40_合法引用关系示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 25 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0183 | indexed_present | 07_附录 | 07_附录/41_negative_result文案与结构模板.md | cross_package | route_design_constraints_to_owned_capability_tasks | P3 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0184 | indexed_present | 07_附录 | 07_附录/42_projection样例与资格标签示例.md | cross_package | materialize_or_verify_fixtures_and_example_payloads | P3 |  | 25 | fixture replay or schema validation plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0185 | indexed_present | 08_实施规格 | 08_实施规格/00_SPEC_INDEX.yaml | cross_package | route_design_constraints_to_owned_capability_tasks | P0 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 0 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0186 | indexed_present | 08_实施规格 | 08_实施规格/01_CANONICAL_ENUMS.yaml | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0187 | indexed_present | 08_实施规格 | 08_实施规格/02B_MODEL_FIELD_SPEC.yaml | cross_package | route_design_constraints_to_owned_capability_tasks | P0 |  | 0 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0188 | indexed_present | 08_实施规格 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 24 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0189 | indexed_present | 08_实施规格 | 08_实施规格/03_CAPABILITY_REGISTRY_INITIAL.yaml | cross_package | route_design_constraints_to_owned_capability_tasks | P0 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 0 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0190 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | P0 | TASK-004-campaign-001 | 27 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q |
| DESIGN-DOC-0191 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | chem_compute_core | implement_or_verify_design_contract_in_owner_package | P0 | TASK-001-core-001 | 28 | uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q |
| DESIGN-DOC-0192 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | chem_compute_core | implement_or_verify_design_contract_in_owner_package | P0 | TASK-002-core-002 | 28 | uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q |
| DESIGN-DOC-0193 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | chem_compute_core | implement_or_verify_design_contract_in_owner_package | P0 | TASK-003-core-003 | 27 | uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q |
| DESIGN-DOC-0194 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | chem_compute_core | implement_or_verify_design_contract_in_owner_package | P0 | TASK-013-core-004 | 9 | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_structure_review.py packages/chem_compute_core/tests/test_structur... |
| DESIGN-DOC-0195 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P0 | TASK-009-gaussian-001 | 27 | uv run pytest packages/chem_compute_gaussian/tests/test_route_preview.py -q |
| DESIGN-DOC-0196 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | P0 | TASK-007-know-001 | 27 | uv run pytest packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q |
| DESIGN-DOC-0197 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | P0 | TASK-005-lit-001 | 27 | uv run pytest packages/chem_compute_lit/tests/test_source_route.py -q |
| DESIGN-DOC-0198 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | chem_compute_md | implement_or_verify_design_contract_in_owner_package | P0 | TASK-010-md-001 | 27 | uv run pytest packages/chem_compute_md/tests/test_backend_preview.py -q |
| DESIGN-DOC-0199 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | P0 | TASK-011-ml-001 | 27 | uv run pytest packages/chem_compute_ml/tests/test_dataset_freeze.py -q |
| DESIGN-DOC-0200 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | P0 | TASK-006-ops-001 | 27 | uv run pytest packages/chem_compute_ops/tests/test_repair_admission.py -q |
| DESIGN-DOC-0201 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 | TASK-008-vasp-001 | 27 | uv run pytest packages/chem_compute_vasp/tests/test_task_family_intake.py -q |
| DESIGN-DOC-0202 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 | TASK-012-vasp-002 | 27 | uv run pytest packages/chem_compute_vasp/tests/test_input_preview_compile.py -q |
| DESIGN-DOC-0203 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 | TASK-014-vasp-003 | 10 | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_structure_review_service.py packages/chem_compute_vasp/tests/test_... |
| DESIGN-DOC-0204 | indexed_present | 08_实施规格 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 | TASK-013-core-004<br>TASK-014-vasp-003<br>TASK-015-vasp-004 | 9 | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_final_input_approval_v2.py packages/chem_compute_core/tests/test_s... |
| DESIGN-DOC-0205 | indexed_present | 08_实施规格 | 08_实施规格/05_LEGACY_CODE_ANCHOR_MAP.yaml | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | P0 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 0 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0206 | indexed_present | 08_实施规格 | 08_实施规格/06_OSS_REFERENCE_MANIFEST.yaml | cross_package | record_or_verify_official_oss_reuse_decisions | P0 |  | 0 | ledger or source decision check plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0207 | indexed_present | 08_实施规格 | 08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml | cross_package | route_design_constraints_to_owned_capability_tasks | P0 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 0 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0208 | indexed_present | 08_实施规格 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | cross_package | route_design_constraints_to_owned_capability_tasks | P0 |  | 12 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0209 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | P0 | TASK-001-core-001<br>TASK-004-campaign-001 | 8 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q |
| DESIGN-DOC-0210 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | chem_compute_core | implement_or_verify_design_contract_in_owner_package | P0 | TASK-001-core-001 | 8 | uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q |
| DESIGN-DOC-0211 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | chem_compute_core | implement_or_verify_design_contract_in_owner_package | P0 | TASK-002-core-002 | 8 | uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q |
| DESIGN-DOC-0212 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | chem_compute_core | implement_or_verify_design_contract_in_owner_package | P0 | TASK-001-core-001<br>TASK-003-core-003 | 8 | uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q |
| DESIGN-DOC-0213 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | P0 | TASK-004-campaign-001<br>TASK-009-gaussian-001 | 8 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_gaussian/tests/test_route_preview.py -q |
| DESIGN-DOC-0214 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | P0 | TASK-003-core-003<br>TASK-007-know-001 | 8 | uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pytest packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q |
| DESIGN-DOC-0215 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | P0 | TASK-001-core-001<br>TASK-005-lit-001 | 8 | uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q; uv run pytest packages/chem_compute_lit/tests/test_source_route.py -q |
| DESIGN-DOC-0216 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | chem_compute_md | implement_or_verify_design_contract_in_owner_package | P0 | TASK-004-campaign-001<br>TASK-010-md-001 | 8 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_md/tests/test_backend_preview.py -q |
| DESIGN-DOC-0217 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | P0 | TASK-005-lit-001<br>TASK-011-ml-001 | 8 | uv run pytest packages/chem_compute_lit/tests/test_source_route.py -q; uv run pytest packages/chem_compute_ml/tests/test_dataset_freeze.py -q |
| DESIGN-DOC-0218 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | P0 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-006-ops-001 | 8 | uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q; uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q; uv run pyte... |
| DESIGN-DOC-0219 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 | TASK-004-campaign-001<br>TASK-008-vasp-001 | 8 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_vasp/tests/test_task_family_intake.py -q |
| DESIGN-DOC-0220 | indexed_present | 08_实施规格 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 | TASK-002-core-002<br>TASK-008-vasp-001<br>TASK-012-vasp-002 | 8 | uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q; uv run pytest packages/chem_compute_vasp/tests/test_input_preview_compile.py -q; uv run pytest pa... |
| DESIGN-DOC-0221 | indexed_present | 08_实施规格 | 08_实施规格/09_ENHANCEMENT_RANKING.md | cross_package | route_design_constraints_to_owned_capability_tasks | P0 |  | 6 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0222 | indexed_present | 08_实施规格 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 |  | 25 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0223 | indexed_present | 08_实施规格 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | P0 | TASK-013-core-004<br>TASK-014-vasp-003<br>TASK-015-vasp-004 | 11 | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_final_input_approval_v2.py packages/chem_compute_core/tests/test_s... |
| DESIGN-DOC-0224 | indexed_present | 08_实施规格 | 08_实施规格/IMPLEMENTATION_QUEUE.yaml | cross_package | route_design_constraints_to_owned_capability_tasks | P0 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 0 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0225 | indexed_present | 08_实施规格 | 08_实施规格/README_实施规格层说明.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 13 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0226 | indexed_present | 08_实施规格 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | cross_package | route_design_constraints_to_owned_capability_tasks | P0 |  | 10 | focused touched tests plus python tools/verify_repo_contracts.py |
| DESIGN-DOC-0227 | indexed_present | root | DOC_INDEX.yaml | cross_package | route_design_constraints_to_owned_capability_tasks | P0 | TASK-001-core-001<br>TASK-002-core-002<br>TASK-003-core-003<br>TASK-004-campaign-001<br>TASK-005-lit-001<br>TASK-006-... | 0 | uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q; uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q; uv run pyte... |
| DESIGN-DOC-0228 | indexed_present | root | README_从这里开始.md | cross_package | route_design_constraints_to_owned_capability_tasks | P1 |  | 26 | focused touched tests plus python tools/verify_repo_contracts.py |

## Section Implementation Backlog

| Task | Parent | Source | Line | Level | Owner | Action | Section |
|---|---|---|---:|---:|---|---|---|
| DESIGN-SEC-00001 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-00002 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 本文档是什么 |
| DESIGN-SEC-00003 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-00004 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 15 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 如何阅读 |
| DESIGN-SEC-00005 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 36 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 阅读原则 |
| DESIGN-SEC-00006 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 43 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 对后续实现的使用方式 |
| DESIGN-SEC-00007 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 51 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-00008 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 56 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-00009 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 61 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-00010 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 65 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-00011 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 70 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00012 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 74 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00013 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 79 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00014 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 83 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00015 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 87 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-00016 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 92 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-00017 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 96 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-00018 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 100 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-00019 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 104 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00020 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 108 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00021 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 112 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00022 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 116 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00023 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 120 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-00024 | DESIGN-DOC-0001 | 00_总览/00_总目录与阅读顺序.md | 127 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-00025 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-00026 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 当前新项目资料 |
| DESIGN-SEC-00027 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 60 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 旧项目权威文档 |
| DESIGN-SEC-00028 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 83 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 旧项目关键实现锚点 |
| DESIGN-SEC-00029 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 124 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 4. 官方 OSS / 官方技术资料 |
| DESIGN-SEC-00030 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 167 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 使用原则 |
| DESIGN-SEC-00031 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 173 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-00032 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 177 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-00033 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 181 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-00034 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 186 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-00035 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 191 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输入 |
| DESIGN-SEC-00036 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 196 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-00037 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 200 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-00038 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 205 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00039 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 209 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00040 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 214 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00041 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 218 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00042 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 222 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-00043 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 227 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-00044 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 231 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-00045 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 235 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-00046 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 239 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00047 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 243 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00048 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 247 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00049 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 251 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00050 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 255 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-00051 | DESIGN-DOC-0002 | 00_总览/01_已查阅资料清单.md | 261 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-00052 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-00053 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 从新旧资料抽出的关键坑 |
| DESIGN-SEC-00054 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 28 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 新系统骨架禁忌 |
| DESIGN-SEC-00055 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 41 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 必须长期保持的底线 |
| DESIGN-SEC-00056 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 50 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-00057 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 54 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-00058 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 58 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-00059 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 63 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-00060 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 68 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输入 |
| DESIGN-SEC-00061 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 73 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-00062 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 77 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-00063 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 82 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00064 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 86 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00065 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 91 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00066 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 95 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00067 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 99 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-00068 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 104 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-00069 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 108 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-00070 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 112 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-00071 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 116 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00072 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 120 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00073 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 124 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00074 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 128 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00075 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 132 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-00076 | DESIGN-DOC-0003 | 00_总览/02_关键坑与关键禁忌.md | 138 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-00077 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-00078 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-00079 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-00080 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 15 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-00081 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 21 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-00082 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 27 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-00083 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 34 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-00084 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 40 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-00085 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 46 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-00086 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 50 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9. 当前完整文档树 |
| DESIGN-SEC-00087 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 259 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 10. 当前规模 |
| DESIGN-SEC-00088 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 276 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 11. 每层文档的职责 |
| DESIGN-SEC-00089 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 288 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 12. 常见失败面 |
| DESIGN-SEC-00090 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 294 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 13. 恢复面 |
| DESIGN-SEC-00091 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 299 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 14. 审批点 |
| DESIGN-SEC-00092 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 303 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 自动推进边界 |
| DESIGN-SEC-00093 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 308 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 人工接管点 |
| DESIGN-SEC-00094 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 313 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 17. 与其他层如何协作 |
| DESIGN-SEC-00095 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 319 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 18. 哪些只是局部结果 |
| DESIGN-SEC-00096 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 325 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-00097 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 331 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 20. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00098 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 335 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 21. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00099 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 339 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 22. 哪些地方必须重新设计 |
| DESIGN-SEC-00100 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 343 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-00101 | DESIGN-DOC-0004 | 00_总览/03_完整文档树.md | 354 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-00102 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-00103 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-00104 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-00105 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 审计口径 |
| DESIGN-SEC-00106 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 21 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 当前审计结论 |
| DESIGN-SEC-00107 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 34 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 仍偏薄的点 |
| DESIGN-SEC-00108 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 40 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 已经足够支撑后续实现的部分 |
| DESIGN-SEC-00109 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 51 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. 哪些只是局部结果 |
| DESIGN-SEC-00110 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 55 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 8. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-00111 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 59 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-00112 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 63 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-00113 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 68 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-00114 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 73 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-00115 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 77 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-00116 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 82 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00117 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 86 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00118 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 91 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00119 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 95 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00120 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 99 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-00121 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 104 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-00122 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 108 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-00123 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 112 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00124 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 116 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00125 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 120 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00126 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 124 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-00127 | DESIGN-DOC-0005 | 00_总览/04_当前母本完成度与薄弱层审计.md | 128 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-00128 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-00129 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-00130 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-00131 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 14 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 实施起手顺序 |
| DESIGN-SEC-00132 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 32 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 第一个 slice 如何选 |
| DESIGN-SEC-00133 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 42 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 明确不要这样开工 |
| DESIGN-SEC-00134 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 49 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 首批推进边界 |
| DESIGN-SEC-00135 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 55 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. 负责什么 |
| DESIGN-SEC-00136 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 59 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 8. 不负责什么 |
| DESIGN-SEC-00137 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 63 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9. 输入 |
| DESIGN-SEC-00138 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 69 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 10. 输出 |
| DESIGN-SEC-00139 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 73 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 11. authoritative state / refs |
| DESIGN-SEC-00140 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 77 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 12. 正式状态族 |
| DESIGN-SEC-00141 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 81 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 13. 常见失败面 |
| DESIGN-SEC-00142 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 86 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 14. 恢复面 |
| DESIGN-SEC-00143 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 90 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 15. 审批点 |
| DESIGN-SEC-00144 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 94 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 自动推进边界 |
| DESIGN-SEC-00145 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 98 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 17. 人工接管点 |
| DESIGN-SEC-00146 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 102 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 18. 哪些只是局部结果 |
| DESIGN-SEC-00147 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 106 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-00148 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 110 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 20. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-00149 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 114 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-00150 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 118 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00151 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 122 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00152 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 126 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00153 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 130 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-00154 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 134 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-00155 | DESIGN-DOC-0006 | 00_总览/06_后续Codex实施起手顺序.md | 140 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 21. 2026-07-06 修订 |
| DESIGN-SEC-00156 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-00157 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-00158 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 实际检查的文件数 |
| DESIGN-SEC-00159 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 17 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 实际读取/使用的关键文件清单 |
| DESIGN-SEC-00160 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 54 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 新增文件清单 |
| DESIGN-SEC-00161 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 59 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 修改文件清单 |
| DESIGN-SEC-00162 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 80 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 覆盖率审计 |
| DESIGN-SEC-00163 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 88 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. YAML parse status |
| DESIGN-SEC-00164 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 108 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 8. 仍需本地 Codex 验证的点 |
| DESIGN-SEC-00165 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 117 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9. 仍不能宣称完成的点 |
| DESIGN-SEC-00166 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 126 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 10. 当前完成度判断 |
| DESIGN-SEC-00167 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 132 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-00168 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 145 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-00169 | DESIGN-DOC-0007 | 00_总览/07_实施规格封口审计.md | 153 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 2026-07-06 规划封口修复记录 |
| DESIGN-SEC-00170 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 3 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-00171 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-00172 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 9 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-00173 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 14 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 负责什么 |
| DESIGN-SEC-00174 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 20 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 不负责什么 |
| DESIGN-SEC-00175 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 26 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 输入 |
| DESIGN-SEC-00176 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 36 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输出 |
| DESIGN-SEC-00177 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 43 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 7. authoritative state / refs |
| DESIGN-SEC-00178 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 50 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-00179 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 55 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 路径状态摘要 |
| DESIGN-SEC-00180 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 62 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 10. 当前已存在 target files |
| DESIGN-SEC-00181 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 66 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 11. future-new target files |
| DESIGN-SEC-00182 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 91 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 12. future-new test files |
| DESIGN-SEC-00183 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 123 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. future-new fixture files |
| DESIGN-SEC-00184 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 138 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 已确认存在的旧项目文件 |
| DESIGN-SEC-00185 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 158 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 仍未定位的旧项目文件 |
| DESIGN-SEC-00186 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 162 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-00187 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 168 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-00188 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 174 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-00189 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 179 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 19. 自动推进边界 |
| DESIGN-SEC-00190 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 185 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 20. 人工接管点 |
| DESIGN-SEC-00191 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 191 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 21. 与其他层如何协作 |
| DESIGN-SEC-00192 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 197 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 22. 哪些只是局部结果 |
| DESIGN-SEC-00193 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 203 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-00194 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 210 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 24. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00195 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 214 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 25. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00196 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 219 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 26. 哪些地方必须重新设计 |
| DESIGN-SEC-00197 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 223 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-00198 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 230 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-00199 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 236 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2026-06-21 本地封口记录 |
| DESIGN-SEC-00200 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 251 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2026-06-21 封口边界 |
| DESIGN-SEC-00201 | DESIGN-DOC-0008 | 00_总览/08_本地路径与旧项目锚点归一化审计.md | 258 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2026-07-06 规划封口补充记录 |
| DESIGN-SEC-00202 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 3 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00203 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 5 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00204 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 9 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00205 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 15 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 3. 顶层骨架 |
| DESIGN-SEC-00206 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 44 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 4. 负责什么 |
| DESIGN-SEC-00207 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 51 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 5. 不负责什么 |
| DESIGN-SEC-00208 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 58 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 6. 正式真相链 |
| DESIGN-SEC-00209 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 68 | 3 | cross_package_core | implement_or_verify_state_machine_and_status_events | 7. 单一正式状态中心 |
| DESIGN-SEC-00210 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 84 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 8. 与新仓库包边界的映射 |
| DESIGN-SEC-00211 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 94 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 9. 外部参考采用边界 |
| DESIGN-SEC-00212 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 102 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 10. 局部结果与不可升级结果 |
| DESIGN-SEC-00213 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 121 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-00214 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 126 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-00215 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 130 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00216 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 135 | 3 | cross_package_core | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00217 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 139 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00218 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 144 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00219 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 148 | 3 | cross_package_core | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00220 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 152 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-00221 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 157 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-00222 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 161 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00223 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 165 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00224 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 169 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00225 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 173 | 3 | cross_package_core | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00226 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 177 | 3 | cross_package_core | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00227 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 181 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00228 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 185 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00229 | DESIGN-DOC-0009 | 01_总系统/01_总系统主骨架.md | 191 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00230 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 3 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00231 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 5 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 1. 系统运行方式 |
| DESIGN-SEC-00232 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 21 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 2. 核心后台进程族 |
| DESIGN-SEC-00233 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 34 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 3. 长期运行特性 |
| DESIGN-SEC-00234 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 41 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 4. 本地与远端的分工 |
| DESIGN-SEC-00235 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 63 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 5. 后台与前台的分离 |
| DESIGN-SEC-00236 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 81 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 6. 持久化原则 |
| DESIGN-SEC-00237 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 88 | 3 | cross_package_core | record_or_verify_official_oss_reuse_decisions | 7. 适合查 OSS 的部位 |
| DESIGN-SEC-00238 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 96 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 8. 必须重设计的部位 |
| DESIGN-SEC-00239 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 103 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-00240 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 107 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-00241 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 111 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-00242 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 116 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-00243 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 121 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00244 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 126 | 3 | cross_package_core | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00245 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 130 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00246 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 135 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00247 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 139 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-00248 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 144 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-00249 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 148 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00250 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 152 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00251 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 156 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00252 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 160 | 3 | cross_package_core | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00253 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 164 | 3 | cross_package_core | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00254 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 168 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00255 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 172 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00256 | DESIGN-DOC-0010 | 01_总系统/02_长期运行后台系统总流程.md | 177 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00257 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 3 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00258 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 5 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00259 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 9 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00260 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 14 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 3. 顶层组件映射表 |
| DESIGN-SEC-00261 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 33 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 4. Worker映射表 |
| DESIGN-SEC-00262 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 57 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 5. 常见错误分配模式 |
| DESIGN-SEC-00263 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 66 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 6. 局部结果与不可升级结果 |
| DESIGN-SEC-00264 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 71 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-00265 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 76 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-00266 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 81 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00267 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 86 | 3 | cross_package_core | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00268 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 90 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00269 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 95 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00270 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 99 | 3 | cross_package_core | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00271 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 103 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-00272 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 108 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-00273 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 112 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00274 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 116 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00275 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 120 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00276 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 124 | 3 | cross_package_core | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00277 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 128 | 3 | cross_package_core | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00278 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 132 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00279 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 136 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00280 | DESIGN-DOC-0011 | 01_总系统/03_目标组件_服务_Worker_Owner映射.md | 141 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00281 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 3 | 2 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00282 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 5 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-00283 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 9 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 2. 为什么存在 |
| DESIGN-SEC-00284 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 14 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 3. Mission |
| DESIGN-SEC-00285 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 31 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 4. Campaign |
| DESIGN-SEC-00286 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 43 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 5. TaskGraph |
| DESIGN-SEC-00287 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 55 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 6. TaskNode |
| DESIGN-SEC-00288 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 71 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 7. ExecutionAttempt |
| DESIGN-SEC-00289 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 87 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 8. Artifact |
| DESIGN-SEC-00290 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 100 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 9. EvidenceRecord |
| DESIGN-SEC-00291 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 115 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 10. Claim |
| DESIGN-SEC-00292 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 127 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 11. FailureEvent |
| DESIGN-SEC-00293 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 140 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 12. RecoveryProposal |
| DESIGN-SEC-00294 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 151 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 13. RepairAttempt |
| DESIGN-SEC-00295 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 163 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 14. ReferenceState |
| DESIGN-SEC-00296 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 175 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 15. 局部结果与不可升级结果 |
| DESIGN-SEC-00297 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 180 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-00298 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 185 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-00299 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 190 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-00300 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 195 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-00301 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 199 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-00302 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 204 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-00303 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 208 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-00304 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 212 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-00305 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 217 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-00306 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 221 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-00307 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 225 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-00308 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 229 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00309 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 233 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00310 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 237 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00311 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 241 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00312 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 245 | 2 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00313 | DESIGN-DOC-0012 | 01_总系统/04_核心对象字段字典.md | 249 | 2 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00314 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 3 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00315 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 5 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00316 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 9 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00317 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 14 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 3. 根级约束 |
| DESIGN-SEC-00318 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 23 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 4. `chem_compute_core` 目标文件骨架 |
| DESIGN-SEC-00319 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 34 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 5. `chem_compute_campaign` 目标文件骨架 |
| DESIGN-SEC-00320 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 45 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 6. `chem_compute_knowledge` 目标文件骨架 |
| DESIGN-SEC-00321 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 55 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 7. `chem_compute_lit` 目标文件骨架 |
| DESIGN-SEC-00322 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 65 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 8. `chem_compute_ops` 目标文件骨架 |
| DESIGN-SEC-00323 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 76 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 9. 引擎包目标文件骨架 |
| DESIGN-SEC-00324 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 118 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 10. 不建议的模块布局 |
| DESIGN-SEC-00325 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 125 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 11. 局部结果与不可升级结果 |
| DESIGN-SEC-00326 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 130 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-00327 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 135 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-00328 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 140 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-00329 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 145 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-00330 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 149 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00331 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 154 | 3 | cross_package_core | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00332 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 158 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00333 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 163 | 3 | cross_package_core | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00334 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 167 | 3 | cross_package_core | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00335 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 171 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-00336 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 176 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-00337 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 180 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00338 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 184 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00339 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 188 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00340 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 192 | 3 | cross_package_core | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00341 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 196 | 3 | cross_package_core | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00342 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 200 | 3 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00343 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 204 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00344 | DESIGN-DOC-0013 | 01_总系统/05_当前新仓库目标模块_文件骨架.md | 208 | 2 | cross_package_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00345 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 3 | 2 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00346 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 5 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-00347 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 9 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 2. 为什么存在 |
| DESIGN-SEC-00348 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 13 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 3. 负责什么 |
| DESIGN-SEC-00349 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 17 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 4. 不负责什么 |
| DESIGN-SEC-00350 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 21 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 5. 输入 |
| DESIGN-SEC-00351 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 26 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 6. 输出 |
| DESIGN-SEC-00352 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 30 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 7. authoritative state / refs |
| DESIGN-SEC-00353 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 34 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 8. 正式状态族 |
| DESIGN-SEC-00354 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 38 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 9. 合法引用 |
| DESIGN-SEC-00355 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 52 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 10. 非法引用 |
| DESIGN-SEC-00356 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 61 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 11. 常见失败面 |
| DESIGN-SEC-00357 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 66 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 12. 恢复面 |
| DESIGN-SEC-00358 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 70 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 13. 审批点 |
| DESIGN-SEC-00359 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 74 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 14. 自动推进边界 |
| DESIGN-SEC-00360 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 78 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 15. 人工接管点 |
| DESIGN-SEC-00361 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 82 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 16. 哪些只是局部结果 |
| DESIGN-SEC-00362 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 86 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 17. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-00363 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 90 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 18. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-00364 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 94 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-00365 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 98 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00366 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 102 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00367 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 106 | 3 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00368 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 110 | 2 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00369 | DESIGN-DOC-0014 | 01_总系统/06_核心对象合法引用关系矩阵.md | 114 | 2 | cross_package_core | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00370 | DESIGN-DOC-0015 | 01_总系统/07_科研决策核心对象字段字典.md | 3 | 2 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00371 | DESIGN-DOC-0015 | 01_总系统/07_科研决策核心对象字段字典.md | 5 | 3 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-00372 | DESIGN-DOC-0015 | 01_总系统/07_科研决策核心对象字段字典.md | 9 | 3 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 2. 为什么存在 |
| DESIGN-SEC-00373 | DESIGN-DOC-0015 | 01_总系统/07_科研决策核心对象字段字典.md | 13 | 3 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 3. 核心对象 |
| DESIGN-SEC-00374 | DESIGN-DOC-0015 | 01_总系统/07_科研决策核心对象字段字典.md | 127 | 3 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 4. 禁止项 |
| DESIGN-SEC-00375 | DESIGN-DOC-0015 | 01_总系统/07_科研决策核心对象字段字典.md | 135 | 2 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00376 | DESIGN-DOC-0015 | 01_总系统/07_科研决策核心对象字段字典.md | 142 | 2 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00377 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 3 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00378 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 5 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00379 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 9 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00380 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 15 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-00381 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 30 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-00382 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 37 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-00383 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 45 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-00384 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 62 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 7. 正式状态 |
| DESIGN-SEC-00385 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 72 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-00386 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 80 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-00387 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 88 | 3 | cross_package_orchestration | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-00388 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 95 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-00389 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 116 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-00390 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 123 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 13. 与其他层协作 |
| DESIGN-SEC-00391 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 133 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00392 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 137 | 3 | cross_package_orchestration | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00393 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 143 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00394 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 148 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00395 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 152 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00396 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 157 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00397 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 161 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00398 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 165 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00399 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 169 | 3 | cross_package_orchestration | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00400 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 173 | 3 | cross_package_orchestration | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00401 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 177 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00402 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 181 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00403 | DESIGN-DOC-0016 | 02_控制与编排/01_常驻大脑层.md | 187 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00404 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 3 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00405 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 5 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00406 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 9 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00407 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 14 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-00408 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 21 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-00409 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 29 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-00410 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 42 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-00411 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 51 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 7. 正式状态 |
| DESIGN-SEC-00412 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 64 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-00413 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 73 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-00414 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 81 | 3 | cross_package_orchestration | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-00415 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 86 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-00416 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 94 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-00417 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 99 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 13. 与其他层协作 |
| DESIGN-SEC-00418 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 105 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00419 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 110 | 3 | cross_package_orchestration | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00420 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 116 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00421 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 121 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00422 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 125 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00423 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 130 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00424 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 134 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00425 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 138 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00426 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 142 | 3 | cross_package_orchestration | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00427 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 146 | 3 | cross_package_orchestration | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00428 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 150 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00429 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 154 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00430 | DESIGN-DOC-0017 | 02_控制与编排/02_任务中枢层.md | 160 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00431 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 3 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00432 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 5 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00433 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 9 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00434 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 14 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-00435 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 20 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-00436 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 26 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-00437 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 34 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-00438 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 41 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 7. 正式状态族 |
| DESIGN-SEC-00439 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 53 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-00440 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 60 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-00441 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 67 | 3 | cross_package_orchestration | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-00442 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 72 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-00443 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 78 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-00444 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 84 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 13. 与其他层协作 |
| DESIGN-SEC-00445 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 90 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00446 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 96 | 3 | cross_package_orchestration | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00447 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 101 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00448 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 106 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00449 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 111 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00450 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 115 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00451 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 119 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00452 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 123 | 3 | cross_package_orchestration | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00453 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 127 | 3 | cross_package_orchestration | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00454 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 131 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00455 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 135 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00456 | DESIGN-DOC-0018 | 02_控制与编排/03_能力注册层.md | 141 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00457 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 3 | 2 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 设计 |
| DESIGN-SEC-00458 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 5 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 1. 是什么 |
| DESIGN-SEC-00459 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 9 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 2. 为什么存在 |
| DESIGN-SEC-00460 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 14 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 3. 正式状态族 |
| DESIGN-SEC-00461 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 37 | 3 | cross_package_orchestration | implement_or_verify_schema_models_and_projection_fields | 4. 状态解释对象必须包含 |
| DESIGN-SEC-00462 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 51 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 5. 负责什么 |
| DESIGN-SEC-00463 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 57 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 6. 不负责什么 |
| DESIGN-SEC-00464 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 63 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 7. 失败面 |
| DESIGN-SEC-00465 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 69 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 8. 恢复面 |
| DESIGN-SEC-00466 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 75 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 9. 审批点 |
| DESIGN-SEC-00467 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 79 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 10. 自动推进边界 |
| DESIGN-SEC-00468 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 84 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 11. 人工接管点 |
| DESIGN-SEC-00469 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 89 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 12. 与其他层协作 |
| DESIGN-SEC-00470 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 94 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 13. 局部结果与不可升级结果 |
| DESIGN-SEC-00471 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 100 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 14. 适合查 OSS 的部位 |
| DESIGN-SEC-00472 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 106 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：输入 |
| DESIGN-SEC-00473 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 111 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：输出 |
| DESIGN-SEC-00474 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 115 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：authoritative state / refs |
| DESIGN-SEC-00475 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 120 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：常见失败面 |
| DESIGN-SEC-00476 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 125 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：与其他层如何协作 |
| DESIGN-SEC-00477 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 129 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些只是局部结果 |
| DESIGN-SEC-00478 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 133 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00479 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 137 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00480 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 141 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00481 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 145 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00482 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 149 | 2 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 执行清单 |
| DESIGN-SEC-00483 | DESIGN-DOC-0019 | 02_控制与编排/04_状态体系与状态解释体系.md | 155 | 2 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 验收记录 |
| DESIGN-SEC-00484 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 3 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-00485 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 5 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 1. 是什么 |
| DESIGN-SEC-00486 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 9 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 2. 为什么存在 |
| DESIGN-SEC-00487 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 14 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 3. 负责什么 |
| DESIGN-SEC-00488 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 22 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 4. 不负责什么 |
| DESIGN-SEC-00489 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 27 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 5. 失败族 |
| DESIGN-SEC-00490 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 41 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 6. 恢复族 |
| DESIGN-SEC-00491 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 52 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 7. 正式状态 |
| DESIGN-SEC-00492 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 61 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 8. 审批点 |
| DESIGN-SEC-00493 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 66 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 9. 自动推进边界 |
| DESIGN-SEC-00494 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 72 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 10. 人工接管点 |
| DESIGN-SEC-00495 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 78 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 11. 与其他层协作 |
| DESIGN-SEC-00496 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 84 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 12. 局部结果与不可升级结果 |
| DESIGN-SEC-00497 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 89 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 13. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00498 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 95 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：输出 |
| DESIGN-SEC-00499 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 99 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-00500 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 104 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00501 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 108 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00502 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 113 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00503 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 117 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-00504 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 121 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-00505 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 125 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00506 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 129 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00507 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 133 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00508 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 137 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00509 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 141 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-00510 | DESIGN-DOC-0020 | 02_控制与编排/05_失败_恢复_重排_降级.md | 146 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-00511 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 3 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-00512 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 5 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 1. 是什么 |
| DESIGN-SEC-00513 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 9 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 2. 为什么存在 |
| DESIGN-SEC-00514 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 14 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 3. 负责什么 |
| DESIGN-SEC-00515 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 22 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 4. 不负责什么 |
| DESIGN-SEC-00516 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 28 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 5. 输入 |
| DESIGN-SEC-00517 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 36 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 6. 输出 |
| DESIGN-SEC-00518 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 45 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 7. 正式状态 |
| DESIGN-SEC-00519 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 55 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-00520 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 62 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-00521 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 69 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 10. 审批点 |
| DESIGN-SEC-00522 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 74 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 11. 自动推进边界 |
| DESIGN-SEC-00523 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 79 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 12. 人工接管点 |
| DESIGN-SEC-00524 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 85 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 13. 与其他层协作 |
| DESIGN-SEC-00525 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 91 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00526 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 95 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00527 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 101 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-00528 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 106 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00529 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 110 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00530 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 115 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-00531 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 119 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-00532 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 123 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00533 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 127 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00534 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 131 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00535 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 135 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00536 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 139 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-00537 | DESIGN-DOC-0021 | 02_控制与编排/06_修复与优化中心.md | 144 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-00538 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 3 | 2 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 设计 |
| DESIGN-SEC-00539 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 5 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 1. 是什么 |
| DESIGN-SEC-00540 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 9 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 2. 总原则 |
| DESIGN-SEC-00541 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 16 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 3. MissionState 状态机 |
| DESIGN-SEC-00542 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 42 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 4. TaskGraphState 状态机 |
| DESIGN-SEC-00543 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 60 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 5. NodeExecutionState 状态机 |
| DESIGN-SEC-00544 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 83 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 6. CapabilityState 与 PromotionState |
| DESIGN-SEC-00545 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 100 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 7. ApprovalState |
| DESIGN-SEC-00546 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 109 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 8. EvidenceQualificationState |
| DESIGN-SEC-00547 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 118 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 9. ClaimState |
| DESIGN-SEC-00548 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 132 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 10. RepairState |
| DESIGN-SEC-00549 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 147 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 11. 常见非法转移 |
| DESIGN-SEC-00550 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 157 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 12. 与实现层映射 |
| DESIGN-SEC-00551 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 164 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：为什么存在 |
| DESIGN-SEC-00552 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 168 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：负责什么 |
| DESIGN-SEC-00553 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 173 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：不负责什么 |
| DESIGN-SEC-00554 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 178 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：输出 |
| DESIGN-SEC-00555 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 182 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：authoritative state / refs |
| DESIGN-SEC-00556 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 187 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00557 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 191 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：常见失败面 |
| DESIGN-SEC-00558 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 196 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：恢复面 |
| DESIGN-SEC-00559 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 200 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：审批点 |
| DESIGN-SEC-00560 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 204 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：自动推进边界 |
| DESIGN-SEC-00561 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 209 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：人工接管点 |
| DESIGN-SEC-00562 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 213 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：与其他层如何协作 |
| DESIGN-SEC-00563 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 217 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些只是局部结果 |
| DESIGN-SEC-00564 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 221 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00565 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 225 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00566 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 229 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00567 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 233 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00568 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 237 | 2 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 执行清单 |
| DESIGN-SEC-00569 | DESIGN-DOC-0022 | 02_控制与编排/07_正式状态机与状态转移规则.md | 242 | 2 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 验收记录 |
| DESIGN-SEC-00570 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 3 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-00571 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 5 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 1. 是什么 |
| DESIGN-SEC-00572 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 9 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 2. RepairAdmission 输入 |
| DESIGN-SEC-00573 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 17 | 3 | cross_package_orchestration | implement_or_verify_schema_models_and_projection_fields | 3. RepairAdmission 最小字段 |
| DESIGN-SEC-00574 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 32 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 4. 修复执行链 |
| DESIGN-SEC-00575 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 49 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 5. reproduce 阶段要求 |
| DESIGN-SEC-00576 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 59 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 6. patch 阶段要求 |
| DESIGN-SEC-00577 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 68 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 7. 验证分层 |
| DESIGN-SEC-00578 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 78 | 3 | cross_package_orchestration | implement_or_verify_schema_models_and_projection_fields | 8. CapabilityRestoreDecision 最小字段 |
| DESIGN-SEC-00579 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 90 | 3 | cross_package_orchestration | implement_or_verify_schema_models_and_projection_fields | 9. ReentryDecision 最小字段 |
| DESIGN-SEC-00580 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 102 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 10. 不允许的伪闭环 |
| DESIGN-SEC-00581 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 109 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 11. owner 映射 |
| DESIGN-SEC-00582 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 116 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-00583 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 120 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：负责什么 |
| DESIGN-SEC-00584 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 125 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-00585 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 130 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-00586 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 135 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00587 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 139 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00588 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 144 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00589 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 148 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-00590 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 152 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-00591 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 157 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：人工接管点 |
| DESIGN-SEC-00592 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 161 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-00593 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 165 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-00594 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 169 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00595 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 173 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00596 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 177 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00597 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 181 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00598 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 185 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-00599 | DESIGN-DOC-0023 | 02_控制与编排/08_修复支线准入_沙箱_验证_回主线.md | 190 | 2 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-00600 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 3 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00601 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 5 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00602 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 9 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 2. 全局切片优先级 |
| DESIGN-SEC-00603 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 20 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 3. 单领域切片顺序模板 |
| DESIGN-SEC-00604 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 38 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 4. 明确不要先做 |
| DESIGN-SEC-00605 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 45 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 5. 何时允许插队 |
| DESIGN-SEC-00606 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 51 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-00607 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 55 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-00608 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 60 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-00609 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 65 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-00610 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 69 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00611 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 74 | 3 | cross_package_orchestration | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00612 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 78 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00613 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 83 | 3 | cross_package_orchestration | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00614 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 87 | 3 | cross_package_orchestration | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00615 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 91 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-00616 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 96 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-00617 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 100 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00618 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 104 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00619 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 108 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00620 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 112 | 3 | cross_package_orchestration | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00621 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 116 | 3 | cross_package_orchestration | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00622 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 120 | 3 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00623 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 124 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00624 | DESIGN-DOC-0024 | 02_控制与编排/09_capability_slice编排顺序总表.md | 128 | 2 | cross_package_orchestration | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00625 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 3 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00626 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 5 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00627 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 15 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00628 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 22 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-00629 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 35 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-00630 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 43 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-00631 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 55 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-00632 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 69 | 3 | chem_compute_campaign | implement_or_verify_state_machine_and_status_events | 7. 正式状态 |
| DESIGN-SEC-00633 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 84 | 3 | chem_compute_campaign | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-00634 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 94 | 3 | chem_compute_campaign | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-00635 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 104 | 3 | chem_compute_campaign | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-00636 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 113 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-00637 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 133 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-00638 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 141 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 13. 与其他层如何协作 |
| DESIGN-SEC-00639 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 151 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00640 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 159 | 3 | chem_compute_campaign | record_or_verify_official_oss_reuse_decisions | 15. 适合直接依赖 OSS |
| DESIGN-SEC-00641 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 166 | 3 | chem_compute_campaign | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-00642 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 175 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 17. 必须重新设计 |
| DESIGN-SEC-00643 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 183 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00644 | DESIGN-DOC-0025 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md | 195 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00645 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 3 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00646 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 5 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00647 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 9 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00648 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 13 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-00649 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 21 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-00650 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 27 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-00651 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 37 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-00652 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 45 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 7. 候选路线类型 |
| DESIGN-SEC-00653 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 60 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 8. 评分维度 |
| DESIGN-SEC-00654 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 74 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 9. 选择规则 |
| DESIGN-SEC-00655 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 82 | 3 | chem_compute_campaign | implement_or_verify_schema_models_and_projection_fields | 10. 输出字段最低要求 |
| DESIGN-SEC-00656 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 100 | 3 | chem_compute_campaign | implement_or_verify_failure_recovery_and_reentry | 11. 失败面 |
| DESIGN-SEC-00657 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 108 | 3 | chem_compute_campaign | implement_or_verify_failure_recovery_and_reentry | 12. 恢复面 |
| DESIGN-SEC-00658 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 116 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00659 | DESIGN-DOC-0026 | 02_控制与编排/11_候选科研路线生成_评分_选择规则.md | 123 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00660 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 3 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00661 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 5 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00662 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 9 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00663 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 14 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-00664 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 23 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-00665 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 29 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-00666 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 36 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-00667 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 43 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 7. 本地/远端分工 |
| DESIGN-SEC-00668 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 49 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 8. 正式状态 |
| DESIGN-SEC-00669 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 61 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 9. 失败面 |
| DESIGN-SEC-00670 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 69 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-00671 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 76 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-00672 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 81 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 12. 自动推进边界 |
| DESIGN-SEC-00673 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 86 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 13. 人工接管点 |
| DESIGN-SEC-00674 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 92 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00675 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 97 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00676 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 103 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00677 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 108 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00678 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 112 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00679 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 117 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00680 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 121 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00681 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 125 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00682 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 129 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00683 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 133 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00684 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 137 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00685 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 141 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00686 | DESIGN-DOC-0027 | 03_执行与数据/01_执行层.md | 146 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00687 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 3 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00688 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 5 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00689 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 9 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00690 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 14 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-00691 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 23 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-00692 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 29 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-00693 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 37 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-00694 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 48 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 7. 正式状态 |
| DESIGN-SEC-00695 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 60 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-00696 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 68 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-00697 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 75 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-00698 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 81 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-00699 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 86 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-00700 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 91 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 13. 与其他层协作 |
| DESIGN-SEC-00701 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 97 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00702 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 103 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00703 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 109 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00704 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 114 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00705 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 118 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00706 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 123 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00707 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 127 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00708 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 131 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00709 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 135 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00710 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 139 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00711 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 143 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00712 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 147 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00713 | DESIGN-DOC-0028 | 03_执行与数据/02_结果_证据_历史层.md | 152 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00714 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 3 | 2 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 设计 |
| DESIGN-SEC-00715 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 5 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 1. 是什么 |
| DESIGN-SEC-00716 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 9 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 2. 为什么存在 |
| DESIGN-SEC-00717 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 14 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 3. 动作等级 |
| DESIGN-SEC-00718 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 24 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 4. 负责什么 |
| DESIGN-SEC-00719 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 32 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 5. 不负责什么 |
| DESIGN-SEC-00720 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 37 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 6. 输入 |
| DESIGN-SEC-00721 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 45 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 7. 输出 |
| DESIGN-SEC-00722 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 53 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 8. 正式状态 |
| DESIGN-SEC-00723 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 63 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 9. 失败面 |
| DESIGN-SEC-00724 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 69 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-00725 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 75 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 11. 自动推进边界 |
| DESIGN-SEC-00726 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 82 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 12. 人工接管点 |
| DESIGN-SEC-00727 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 89 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 13. 与其他层协作 |
| DESIGN-SEC-00728 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 96 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00729 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 101 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00730 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 106 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：authoritative state / refs |
| DESIGN-SEC-00731 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 111 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00732 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 115 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00733 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 120 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00734 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 124 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：与其他层如何协作 |
| DESIGN-SEC-00735 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 128 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：哪些只是局部结果 |
| DESIGN-SEC-00736 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 132 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00737 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 136 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00738 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 140 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00739 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 144 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00740 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 148 | 2 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 执行清单 |
| DESIGN-SEC-00741 | DESIGN-DOC-0029 | 03_执行与数据/03_审批_门禁_权限_人工接管.md | 153 | 2 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 验收记录 |
| DESIGN-SEC-00742 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 3 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 设计 |
| DESIGN-SEC-00743 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 5 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 1. 是什么 |
| DESIGN-SEC-00744 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 9 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 2. 为什么存在 |
| DESIGN-SEC-00745 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 14 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 3. 负责什么 |
| DESIGN-SEC-00746 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 22 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 4. 不负责什么 |
| DESIGN-SEC-00747 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 28 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 5. 输入 |
| DESIGN-SEC-00748 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 35 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 6. 输出 |
| DESIGN-SEC-00749 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 43 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 7. 接口分层 |
| DESIGN-SEC-00750 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 50 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 8. 正式状态 |
| DESIGN-SEC-00751 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 58 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 9. 失败面 |
| DESIGN-SEC-00752 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 64 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-00753 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 70 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-00754 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 75 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 12. 自动推进边界 |
| DESIGN-SEC-00755 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 80 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 13. 人工接管点 |
| DESIGN-SEC-00756 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 85 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00757 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 90 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00758 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 96 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：authoritative state / refs |
| DESIGN-SEC-00759 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 101 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00760 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 105 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00761 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 110 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：与其他层如何协作 |
| DESIGN-SEC-00762 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 114 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些只是局部结果 |
| DESIGN-SEC-00763 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 118 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00764 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 122 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00765 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 126 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00766 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 130 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00767 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 134 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 执行清单 |
| DESIGN-SEC-00768 | DESIGN-DOC-0030 | 03_执行与数据/04_网页与服务接口层.md | 139 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 验收记录 |
| DESIGN-SEC-00769 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 3 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00770 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 5 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00771 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 9 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00772 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 14 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 3. 报告类型 |
| DESIGN-SEC-00773 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 24 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 4. 负责什么 |
| DESIGN-SEC-00774 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 31 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 5. 不负责什么 |
| DESIGN-SEC-00775 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 36 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 6. 输入 |
| DESIGN-SEC-00776 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 44 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 7. 输出 |
| DESIGN-SEC-00777 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 51 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 8. 正式状态 |
| DESIGN-SEC-00778 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 58 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 9. 失败面 |
| DESIGN-SEC-00779 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 64 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-00780 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 70 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-00781 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 75 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 12. 自动推进边界 |
| DESIGN-SEC-00782 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 80 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 13. 人工接管点 |
| DESIGN-SEC-00783 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 84 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-00784 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 92 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-00785 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 97 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00786 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 102 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00787 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 107 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00788 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 111 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00789 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 115 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00790 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 119 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00791 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 123 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00792 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 127 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00793 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 131 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00794 | DESIGN-DOC-0031 | 03_执行与数据/05_报告_展示_结果资格边界.md | 136 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00795 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 3 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00796 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 5 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 1. SideEffectClass 基础枚举 |
| DESIGN-SEC-00797 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 17 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 2. ApprovalRequest 最小字段 |
| DESIGN-SEC-00798 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 31 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 3. ApprovalDecision 最小字段 |
| DESIGN-SEC-00799 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 44 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 4. AuthorizationTicket 最小字段 |
| DESIGN-SEC-00800 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 58 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 5. ResourceEnvelope 最小字段 |
| DESIGN-SEC-00801 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 72 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 6. 副作用记录最小字段 |
| DESIGN-SEC-00802 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 88 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 7. 字段级禁止项 |
| DESIGN-SEC-00803 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 95 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 8. 与实现映射 |
| DESIGN-SEC-00804 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 101 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-00805 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 105 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-00806 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 109 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-00807 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 114 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-00808 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 119 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-00809 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 124 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-00810 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 128 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-00811 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 133 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-00812 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 137 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-00813 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 141 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-00814 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 146 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-00815 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 150 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-00816 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 154 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-00817 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 158 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00818 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 162 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00819 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 166 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00820 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 170 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00821 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 174 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00822 | DESIGN-DOC-0032 | 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md | 178 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00823 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 3 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00824 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 5 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 1. ExecutionPackage 最小字段 |
| DESIGN-SEC-00825 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 23 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 2. CollectionPackage 最小字段 |
| DESIGN-SEC-00826 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 36 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 3. EvidencePackage 最小字段 |
| DESIGN-SEC-00827 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 51 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 4. ReportPackage 最小字段 |
| DESIGN-SEC-00828 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 65 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 5. 包级禁止项 |
| DESIGN-SEC-00829 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 71 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 6. Owner 映射 |
| DESIGN-SEC-00830 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 78 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-00831 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 82 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-00832 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 86 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-00833 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 91 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-00834 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 96 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-00835 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 100 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-00836 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 105 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-00837 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 109 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-00838 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 114 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-00839 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 118 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-00840 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 122 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-00841 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 127 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-00842 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 131 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-00843 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 135 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-00844 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 139 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00845 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 143 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00846 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 147 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00847 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 151 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00848 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 155 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00849 | DESIGN-DOC-0033 | 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md | 159 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00850 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 3 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00851 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 5 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 1. `MissionProjectionDTO` |
| DESIGN-SEC-00852 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 19 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 2. `NodeProjectionDTO` |
| DESIGN-SEC-00853 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 32 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 3. `ApprovalRequestDTO` |
| DESIGN-SEC-00854 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 43 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 4. `ActionSubmissionDTO` |
| DESIGN-SEC-00855 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 52 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 5. `ReportProjectionDTO` |
| DESIGN-SEC-00856 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 63 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 6. DTO级显示规则 |
| DESIGN-SEC-00857 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 69 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 7. 入口层禁止项 |
| DESIGN-SEC-00858 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 75 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 8. Owner 映射 |
| DESIGN-SEC-00859 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 82 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-00860 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 86 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-00861 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 90 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-00862 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 95 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-00863 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 100 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-00864 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 105 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-00865 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 109 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-00866 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 114 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-00867 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 118 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-00868 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 123 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-00869 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 127 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-00870 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 131 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-00871 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 136 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-00872 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 140 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-00873 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 144 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-00874 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 148 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00875 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 152 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00876 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 156 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00877 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 160 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00878 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 164 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00879 | DESIGN-DOC-0034 | 03_执行与数据/08_统一接口DTO与投影字段规范.md | 168 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00880 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 3 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 设计 |
| DESIGN-SEC-00881 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 5 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 1. 是什么 |
| DESIGN-SEC-00882 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 9 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 2. 统一动作表 |
| DESIGN-SEC-00883 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 21 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 3. 入口层禁止动作 |
| DESIGN-SEC-00884 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 28 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 4. 请求模板映射 |
| DESIGN-SEC-00885 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 34 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 5. 结果资格边界 |
| DESIGN-SEC-00886 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 39 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：为什么存在 |
| DESIGN-SEC-00887 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 43 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：负责什么 |
| DESIGN-SEC-00888 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 48 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：不负责什么 |
| DESIGN-SEC-00889 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 53 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：输入 |
| DESIGN-SEC-00890 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 58 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：输出 |
| DESIGN-SEC-00891 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 62 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：authoritative state / refs |
| DESIGN-SEC-00892 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 67 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00893 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 71 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00894 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 76 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00895 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 80 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00896 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 84 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：自动推进边界 |
| DESIGN-SEC-00897 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 89 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：人工接管点 |
| DESIGN-SEC-00898 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 93 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：与其他层如何协作 |
| DESIGN-SEC-00899 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 97 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些只是局部结果 |
| DESIGN-SEC-00900 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 101 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00901 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 105 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00902 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 109 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00903 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 113 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00904 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 117 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 执行清单 |
| DESIGN-SEC-00905 | DESIGN-DOC-0035 | 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md | 121 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 验收记录 |
| DESIGN-SEC-00906 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 3 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00907 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 5 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00908 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 9 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00909 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 14 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 3. Stream / Topic 建议 |
| DESIGN-SEC-00910 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 28 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 4. Consumer 建议 |
| DESIGN-SEC-00911 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 41 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 5. 重放策略 |
| DESIGN-SEC-00912 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 47 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 6. 禁止项 |
| DESIGN-SEC-00913 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 52 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 7. Owner 映射 |
| DESIGN-SEC-00914 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 57 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-00915 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 62 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-00916 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 67 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-00917 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 72 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00918 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 77 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00919 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 81 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00920 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 86 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00921 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 90 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-00922 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 94 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-00923 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 99 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-00924 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 103 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-00925 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 107 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-00926 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 111 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00927 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 115 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00928 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 119 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00929 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 123 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00930 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 127 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-00931 | DESIGN-DOC-0036 | 03_执行与数据/10_事件总线_队列主题_重放策略.md | 131 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-00932 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 3 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00933 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 5 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 1. PostgreSQL 必须存什么 |
| DESIGN-SEC-00934 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 14 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 2. MinIO/S3 必须存什么 |
| DESIGN-SEC-00935 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 25 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 3. Qdrant 必须存什么 |
| DESIGN-SEC-00936 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 31 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 4. 明确不该放错层的内容 |
| DESIGN-SEC-00937 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 37 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 5. 回建原则 |
| DESIGN-SEC-00938 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 43 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-00939 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 47 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-00940 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 51 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-00941 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 56 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-00942 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 61 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-00943 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 66 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-00944 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 70 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-00945 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 75 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-00946 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 79 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-00947 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 84 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-00948 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 88 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-00949 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 92 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-00950 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 97 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-00951 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 101 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-00952 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 105 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-00953 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 109 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00954 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 113 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00955 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 117 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00956 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 121 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00957 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 125 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00958 | DESIGN-DOC-0037 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md | 129 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00959 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 3 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-00960 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 5 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-00961 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 9 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 2. HandoffPackage |
| DESIGN-SEC-00962 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 29 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 3. ReviewPackage |
| DESIGN-SEC-00963 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 48 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 4. NegativeResultPackage |
| DESIGN-SEC-00964 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 67 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 5. 禁止项 |
| DESIGN-SEC-00965 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 73 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 6. Owner 映射 |
| DESIGN-SEC-00966 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 80 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-00967 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 84 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-00968 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 89 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-00969 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 94 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-00970 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 99 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-00971 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 103 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-00972 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 108 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-00973 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 112 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-00974 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 117 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-00975 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 121 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-00976 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 125 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-00977 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 130 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-00978 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 134 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-00979 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 138 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-00980 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 142 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-00981 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 146 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-00982 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 150 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-00983 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 154 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-00984 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 158 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-00985 | DESIGN-DOC-0038 | 03_执行与数据/12_handoff包_review包_negative_result包字段规范.md | 162 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-00986 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 3 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-00987 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 5 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-00988 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 9 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-00989 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 14 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 3. 命令族映射表 |
| DESIGN-SEC-00990 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 26 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 4. 禁止项 |
| DESIGN-SEC-00991 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 31 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-00992 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 36 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-00993 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 41 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-00994 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 46 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-00995 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 50 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-00996 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 55 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-00997 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 59 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-00998 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 64 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-00999 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 68 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01000 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 72 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01001 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 77 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01002 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 81 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01003 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 85 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01004 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 89 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01005 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 93 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01006 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 97 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01007 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 101 | 3 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01008 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 105 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01009 | DESIGN-DOC-0039 | 03_执行与数据/13_chem-compute命令族目标映射.md | 109 | 2 | cross_package_execution_data | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01010 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 3 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 设计 |
| DESIGN-SEC-01011 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 5 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 1. 是什么 |
| DESIGN-SEC-01012 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 9 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 2. 端点族映射表 |
| DESIGN-SEC-01013 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 20 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 3. 禁止项 |
| DESIGN-SEC-01014 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 25 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：为什么存在 |
| DESIGN-SEC-01015 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 29 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：负责什么 |
| DESIGN-SEC-01016 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 34 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：不负责什么 |
| DESIGN-SEC-01017 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 39 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：输入 |
| DESIGN-SEC-01018 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 44 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：输出 |
| DESIGN-SEC-01019 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 48 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：authoritative state / refs |
| DESIGN-SEC-01020 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 53 | 3 | cross_package_execution_data | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01021 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 57 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01022 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 62 | 3 | cross_package_execution_data | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01023 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 66 | 3 | cross_package_execution_data | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01024 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 70 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：自动推进边界 |
| DESIGN-SEC-01025 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 75 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：人工接管点 |
| DESIGN-SEC-01026 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 79 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：与其他层如何协作 |
| DESIGN-SEC-01027 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 83 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些只是局部结果 |
| DESIGN-SEC-01028 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 87 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01029 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 91 | 3 | cross_package_execution_data | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01030 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 95 | 3 | cross_package_execution_data | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01031 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 99 | 3 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01032 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 103 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 执行清单 |
| DESIGN-SEC-01033 | DESIGN-DOC-0040 | 03_执行与数据/14_Web_API端点族目标映射.md | 107 | 2 | cross_package_execution_data | implement_or_verify_user_facing_interface_surface | 验收记录 |
| DESIGN-SEC-01034 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 3 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01035 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 5 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-01036 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 9 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 2. 生命周期总表 |
| DESIGN-SEC-01037 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 21 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 3. 负责什么 |
| DESIGN-SEC-01038 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 25 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 4. 不负责什么 |
| DESIGN-SEC-01039 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 29 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 5. 输入 |
| DESIGN-SEC-01040 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 33 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 6. 输出 |
| DESIGN-SEC-01041 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 37 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 7. authoritative state / refs |
| DESIGN-SEC-01042 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 41 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 8. 正式状态族 |
| DESIGN-SEC-01043 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 45 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 9. 常见失败面 |
| DESIGN-SEC-01044 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 50 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 10. 恢复面 |
| DESIGN-SEC-01045 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 54 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 11. 审批点 |
| DESIGN-SEC-01046 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 60 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 12. 自动推进边界 |
| DESIGN-SEC-01047 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 64 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 13. 人工接管点 |
| DESIGN-SEC-01048 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 68 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 14. 哪些只是局部结果 |
| DESIGN-SEC-01049 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 72 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-01050 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 76 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-01051 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 81 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-01052 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 85 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01053 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 89 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01054 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 93 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01055 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 97 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01056 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 101 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01057 | DESIGN-DOC-0041 | 03_执行与数据/15_端到端对象生命周期总表.md | 105 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01058 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 3 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01059 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 5 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-01060 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 9 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 2. 为什么存在 |
| DESIGN-SEC-01061 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 13 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 3. 负责什么 |
| DESIGN-SEC-01062 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 17 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 4. 不负责什么 |
| DESIGN-SEC-01063 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 22 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 5. 输入 |
| DESIGN-SEC-01064 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 27 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 6. 输出 |
| DESIGN-SEC-01065 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 31 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 7. authoritative state / refs |
| DESIGN-SEC-01066 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 37 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 8. 正式状态族 |
| DESIGN-SEC-01067 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 41 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 9. 字段映射表 |
| DESIGN-SEC-01068 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 56 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 10. 常见失败面 |
| DESIGN-SEC-01069 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 61 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 11. 恢复面 |
| DESIGN-SEC-01070 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 65 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 12. 审批点 |
| DESIGN-SEC-01071 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 69 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 13. 自动推进边界 |
| DESIGN-SEC-01072 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 73 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 14. 人工接管点 |
| DESIGN-SEC-01073 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 77 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 15. 哪些只是局部结果 |
| DESIGN-SEC-01074 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 81 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-01075 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 85 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-01076 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 90 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01077 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 94 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01078 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 98 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01079 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 102 | 3 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01080 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 106 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01081 | DESIGN-DOC-0042 | 03_执行与数据/16_Projection字段到authoritative_refs映射.md | 110 | 2 | cross_package_execution_data | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01082 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 3 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01083 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 5 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-01084 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 9 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-01085 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 14 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-01086 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 24 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-01087 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 30 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-01088 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 37 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-01089 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 46 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 7. 状态 |
| DESIGN-SEC-01090 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 56 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-01091 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 64 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-01092 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 71 | 3 | cross_package_common | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-01093 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 77 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-01094 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 83 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-01095 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 88 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 13. 与其他层协作 |
| DESIGN-SEC-01096 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 94 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-01097 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 100 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-01098 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 106 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01099 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 111 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01100 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 115 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01101 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 120 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01102 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 124 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01103 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 128 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01104 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 132 | 3 | cross_package_common | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01105 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 136 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01106 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 140 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01107 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 144 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01108 | DESIGN-DOC-0043 | 04_共性子程序/01_文献_外部源_知识子程序.md | 149 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01109 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 3 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01110 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 5 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-01111 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 9 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-01112 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 14 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-01113 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 23 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-01114 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 28 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-01115 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 33 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-01116 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 41 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 7. 状态 |
| DESIGN-SEC-01117 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 50 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-01118 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 58 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-01119 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 65 | 3 | cross_package_common | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-01120 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 69 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-01121 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 74 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-01122 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 79 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 13. 与其他层协作 |
| DESIGN-SEC-01123 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 84 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 14. 局部结果与不可升级结果 |
| DESIGN-SEC-01124 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 89 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 开源/旧项目/重设计策略 |
| DESIGN-SEC-01125 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 96 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01126 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 101 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01127 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 105 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01128 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 110 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01129 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 114 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01130 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 118 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01131 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 122 | 3 | cross_package_common | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01132 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 126 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01133 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 130 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01134 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 134 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01135 | DESIGN-DOC-0044 | 04_共性子程序/02_结构准备与结构转换子程序.md | 139 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01136 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 3 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01137 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 5 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-01138 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 9 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-01139 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 13 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-01140 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 21 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-01141 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 26 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-01142 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 32 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-01143 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 38 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 7. 状态 |
| DESIGN-SEC-01144 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 45 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-01145 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 52 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-01146 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 58 | 3 | cross_package_common | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-01147 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 62 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-01148 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 67 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-01149 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 71 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 开源/旧项目/重设计策略 |
| DESIGN-SEC-01150 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 76 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01151 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 81 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01152 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 85 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01153 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 90 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01154 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 94 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01155 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 98 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01156 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 102 | 3 | cross_package_common | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01157 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 106 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01158 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 110 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01159 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 114 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01160 | DESIGN-DOC-0045 | 04_共性子程序/03_跨程序组合与参考态校准.md | 119 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01161 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 3 | 2 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-01162 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 5 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 映射总表 |
| DESIGN-SEC-01163 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 20 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 明确禁止原样搬运 |
| DESIGN-SEC-01164 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 27 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 迁移判定规则 |
| DESIGN-SEC-01165 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 36 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：是什么 |
| DESIGN-SEC-01166 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 40 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：为什么存在 |
| DESIGN-SEC-01167 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 44 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：负责什么 |
| DESIGN-SEC-01168 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 49 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：不负责什么 |
| DESIGN-SEC-01169 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 54 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：输入 |
| DESIGN-SEC-01170 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 59 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：输出 |
| DESIGN-SEC-01171 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 63 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：authoritative state / refs |
| DESIGN-SEC-01172 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 68 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01173 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 72 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01174 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 77 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01175 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 81 | 3 | cross_package_common | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01176 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 85 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：自动推进边界 |
| DESIGN-SEC-01177 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 90 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：人工接管点 |
| DESIGN-SEC-01178 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 94 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-01179 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 98 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些只是局部结果 |
| DESIGN-SEC-01180 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 102 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01181 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 106 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01182 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 110 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01183 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 114 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01184 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 118 | 2 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-01185 | DESIGN-DOC-0046 | 04_共性子程序/04_旧项目功能到新系统Owner映射表.md | 122 | 2 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-01186 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 3 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01187 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 5 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 1. SourceRoutePackage |
| DESIGN-SEC-01188 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 17 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 2. KnowledgeBindingPackage |
| DESIGN-SEC-01189 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 29 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 3. 资格边界字段 |
| DESIGN-SEC-01190 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 40 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 4. 禁止项 |
| DESIGN-SEC-01191 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 46 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-01192 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 50 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-01193 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 54 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-01194 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 59 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-01195 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 64 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-01196 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 69 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-01197 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 73 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-01198 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 78 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-01199 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 82 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-01200 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 87 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-01201 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 91 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-01202 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 95 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-01203 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 100 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-01204 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 104 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01205 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 108 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-01206 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 112 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01207 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 116 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01208 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 120 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01209 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 124 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01210 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 128 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01211 | DESIGN-DOC-0047 | 04_共性子程序/05_来源包_知识包_资格边界字段规范.md | 132 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01212 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 3 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01213 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 5 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 1. CanonicalStructure / CanonicalMolecule 最小字段 |
| DESIGN-SEC-01214 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 19 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 2. ConversionReceipt 最小字段 |
| DESIGN-SEC-01215 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 31 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 3. TopologyReviewPacket 最小字段 |
| DESIGN-SEC-01216 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 43 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 3A. StructureReviewReceipt 独立合同边界 |
| DESIGN-SEC-01217 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 50 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 4. 禁止项 |
| DESIGN-SEC-01218 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 56 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-01219 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 60 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-01220 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 64 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-01221 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 69 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-01222 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 74 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-01223 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 80 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-01224 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 84 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-01225 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 89 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-01226 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 93 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-01227 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 97 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-01228 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 102 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-01229 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 106 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01230 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 110 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-01231 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 114 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01232 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 118 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01233 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 122 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01234 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 126 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01235 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 130 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01236 | DESIGN-DOC-0048 | 04_共性子程序/06_结构对象_转换回执_拓扑审查字段规范.md | 135 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01237 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 3 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01238 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 5 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-01239 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 9 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 2. ReferenceState 最小字段 |
| DESIGN-SEC-01240 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 22 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 3. ConsistencyCheck 最小字段 |
| DESIGN-SEC-01241 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 33 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 4. 禁止项 |
| DESIGN-SEC-01242 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 39 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-01243 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 43 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-01244 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 48 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-01245 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 53 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-01246 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 58 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-01247 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 62 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-01248 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 67 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-01249 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 71 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-01250 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 76 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-01251 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 80 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-01252 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 84 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-01253 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 89 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-01254 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 93 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01255 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 97 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-01256 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 101 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01257 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 105 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01258 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 109 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01259 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 113 | 3 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01260 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 117 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01261 | DESIGN-DOC-0049 | 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md | 121 | 2 | cross_package_common | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01262 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 3 | 2 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 设计 |
| DESIGN-SEC-01263 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 5 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 1. 完整任务链 |
| DESIGN-SEC-01264 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 24 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 2. 节点级表 |
| DESIGN-SEC-01265 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 39 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 3. 失败分类 |
| DESIGN-SEC-01266 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 49 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 4. 恢复动作 |
| DESIGN-SEC-01267 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 58 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 5. 结果资格边界 |
| DESIGN-SEC-01268 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 64 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 6. Owner 映射 |
| DESIGN-SEC-01269 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 71 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：是什么 |
| DESIGN-SEC-01270 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 75 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：为什么存在 |
| DESIGN-SEC-01271 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 79 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：负责什么 |
| DESIGN-SEC-01272 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 84 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：不负责什么 |
| DESIGN-SEC-01273 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 89 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：authoritative state / refs |
| DESIGN-SEC-01274 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 94 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01275 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 98 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：常见失败面 |
| DESIGN-SEC-01276 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 103 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：恢复面 |
| DESIGN-SEC-01277 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 107 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：审批点 |
| DESIGN-SEC-01278 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 111 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：自动推进边界 |
| DESIGN-SEC-01279 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 116 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：人工接管点 |
| DESIGN-SEC-01280 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 120 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：与其他层如何协作 |
| DESIGN-SEC-01281 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 124 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些只是局部结果 |
| DESIGN-SEC-01282 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 128 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01283 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 132 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01284 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 136 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01285 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 140 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01286 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 144 | 2 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 执行清单 |
| DESIGN-SEC-01287 | DESIGN-DOC-0050 | 04_共性子程序/08_文献_外部源_知识完整任务链.md | 148 | 2 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 验收记录 |
| DESIGN-SEC-01288 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 3 | 2 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 设计 |
| DESIGN-SEC-01289 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 5 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 1. 完整任务链 |
| DESIGN-SEC-01290 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 19 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 2. 节点级表 |
| DESIGN-SEC-01291 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 31 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 3. 失败分类 |
| DESIGN-SEC-01292 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 40 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 4. 恢复动作 |
| DESIGN-SEC-01293 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 49 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 5. Owner 映射 |
| DESIGN-SEC-01294 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 57 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 6. 结果资格边界 |
| DESIGN-SEC-01295 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 62 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：是什么 |
| DESIGN-SEC-01296 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 66 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：为什么存在 |
| DESIGN-SEC-01297 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 70 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：负责什么 |
| DESIGN-SEC-01298 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 75 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：不负责什么 |
| DESIGN-SEC-01299 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 80 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：authoritative state / refs |
| DESIGN-SEC-01300 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 85 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01301 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 89 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：常见失败面 |
| DESIGN-SEC-01302 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 94 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：恢复面 |
| DESIGN-SEC-01303 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 98 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：审批点 |
| DESIGN-SEC-01304 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 102 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：自动推进边界 |
| DESIGN-SEC-01305 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 107 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：人工接管点 |
| DESIGN-SEC-01306 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 111 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：与其他层如何协作 |
| DESIGN-SEC-01307 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 115 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些只是局部结果 |
| DESIGN-SEC-01308 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 119 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01309 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 123 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01310 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 127 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01311 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 131 | 3 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01312 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 135 | 2 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 执行清单 |
| DESIGN-SEC-01313 | DESIGN-DOC-0051 | 04_共性子程序/09_结构准备_结构转换完整任务链.md | 139 | 2 | cross_package_common | implement_or_verify_end_to_end_workflow_nodes | 验收记录 |
| DESIGN-SEC-01314 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 3 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01315 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 5 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-01316 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 9 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 2. 推荐顺序 |
| DESIGN-SEC-01317 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 17 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 3. 明确不要先做 |
| DESIGN-SEC-01318 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 24 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01319 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 28 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-01320 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 33 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01321 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 38 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-01322 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 43 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-01323 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 47 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01324 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 52 | 3 | cross_package_common | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01325 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 56 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01326 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 61 | 3 | cross_package_common | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01327 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 65 | 3 | cross_package_common | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01328 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 69 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01329 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 74 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01330 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 78 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01331 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 82 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01332 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 86 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01333 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 90 | 3 | cross_package_common | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01334 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 94 | 3 | cross_package_common | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01335 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 98 | 3 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01336 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 102 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01337 | DESIGN-DOC-0052 | 04_共性子程序/10_共性子程序capability_slice落地顺序.md | 106 | 2 | cross_package_common | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01338 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 3 | 2 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 设计 |
| DESIGN-SEC-01339 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 5 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 1. 是什么 |
| DESIGN-SEC-01340 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 9 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 2. 为什么存在 |
| DESIGN-SEC-01341 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 13 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 3. 负责什么 |
| DESIGN-SEC-01342 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 25 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 4. 不负责什么 |
| DESIGN-SEC-01343 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 32 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 5. 输入 |
| DESIGN-SEC-01344 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 41 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 6. 输出 |
| DESIGN-SEC-01345 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 51 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 7. 调研链步骤 |
| DESIGN-SEC-01346 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 64 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 8. 自动推进边界 |
| DESIGN-SEC-01347 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 80 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 9. 失败面 |
| DESIGN-SEC-01348 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 89 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 10. 恢复面 |
| DESIGN-SEC-01349 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 97 | 3 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 11. 与科研决策层协作 |
| DESIGN-SEC-01350 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 109 | 2 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 执行清单 |
| DESIGN-SEC-01351 | DESIGN-DOC-0053 | 04_共性子程序/11_任务驱动调研检索完整任务链.md | 117 | 2 | cross_package | implement_or_verify_end_to_end_workflow_nodes | 验收记录 |
| DESIGN-SEC-01352 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01353 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-01354 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 9 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 负责什么 |
| DESIGN-SEC-01355 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 18 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 不负责什么 |
| DESIGN-SEC-01356 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 23 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 4. 正式状态 |
| DESIGN-SEC-01357 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 32 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 5. 关键输入/输出 |
| DESIGN-SEC-01358 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 37 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 5B. 方法、建模、参数决策边界 |
| DESIGN-SEC-01359 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 46 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 6. 关键资格边界 |
| DESIGN-SEC-01360 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 52 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 7. 旧项目与 OSS |
| DESIGN-SEC-01361 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 57 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01362 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 61 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01363 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 66 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01364 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 70 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01365 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 75 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01366 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 79 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01367 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 83 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01368 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 88 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01369 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 92 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01370 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 96 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01371 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 100 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01372 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 104 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01373 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 108 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01374 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 112 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01375 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 116 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01376 | DESIGN-DOC-0054 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md | 120 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01377 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01378 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 可识别任务族 |
| DESIGN-SEC-01379 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 17 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 任务入口负责什么 |
| DESIGN-SEC-01380 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 23 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 输入/输出 |
| DESIGN-SEC-01381 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 28 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 4. 失败与恢复 |
| DESIGN-SEC-01382 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 33 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 5. 局部结果与不可升级结果 |
| DESIGN-SEC-01383 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 37 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01384 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 41 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01385 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 45 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01386 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 50 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01387 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 55 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01388 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 59 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01389 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 64 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01390 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 68 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01391 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 72 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01392 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 77 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01393 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 81 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01394 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 85 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01395 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 89 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01396 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 93 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01397 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 97 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01398 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 101 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01399 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 105 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01400 | DESIGN-DOC-0055 | 05_领域子程序/Gaussian子程序/01_Gaussian任务族与任务入口.md | 109 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01401 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01402 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-01403 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 14 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-01404 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 21 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-01405 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 28 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 4. 本地 / 远端分工 |
| DESIGN-SEC-01406 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 33 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 5. 失败面 |
| DESIGN-SEC-01407 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 39 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 6. 恢复面 |
| DESIGN-SEC-01408 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 45 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 7. 资格边界 |
| DESIGN-SEC-01409 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 50 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 8. 旧项目与 OSS |
| DESIGN-SEC-01410 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 55 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01411 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 59 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01412 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 63 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01413 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 68 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01414 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 73 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01415 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 77 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01416 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 82 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01417 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 86 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01418 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 91 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01419 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 95 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01420 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 99 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01421 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 103 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01422 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 107 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01423 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 111 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01424 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 115 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01425 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 119 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01426 | DESIGN-DOC-0056 | 05_领域子程序/Gaussian子程序/02_Gaussian分子准备_路由_输入编译.md | 123 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01427 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01428 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-01429 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 12 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-01430 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 18 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-01431 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 25 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 4. 状态流 |
| DESIGN-SEC-01432 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 29 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 5. 失败面 |
| DESIGN-SEC-01433 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 36 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 6. 恢复面 |
| DESIGN-SEC-01434 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 43 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 7. 资格边界 |
| DESIGN-SEC-01435 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 48 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 8. 旧项目与 OSS |
| DESIGN-SEC-01436 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 53 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01437 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 57 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01438 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 61 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01439 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 66 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01440 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 71 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01441 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 75 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01442 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 80 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01443 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 84 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01444 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 89 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01445 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 93 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01446 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 97 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01447 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 101 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01448 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 105 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01449 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 109 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01450 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 113 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01451 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 117 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01452 | DESIGN-DOC-0057 | 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md | 121 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01453 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01454 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-01455 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 13 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-01456 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 19 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-01457 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 27 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 4. 常见失败面 |
| DESIGN-SEC-01458 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 35 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 5. 恢复面 |
| DESIGN-SEC-01459 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 41 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 6. 资格边界 |
| DESIGN-SEC-01460 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 47 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 7. 人工接管点 |
| DESIGN-SEC-01461 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 52 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 8. 旧项目与 OSS |
| DESIGN-SEC-01462 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 57 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01463 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 61 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01464 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 65 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01465 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 70 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01466 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 75 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01467 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 79 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01468 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 83 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01469 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 88 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01470 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 92 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01471 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 96 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01472 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 100 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01473 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 104 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01474 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 108 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01475 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 112 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01476 | DESIGN-DOC-0058 | 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md | 116 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01477 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 设计 |
| DESIGN-SEC-01478 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 1. 完整任务链 |
| DESIGN-SEC-01479 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 27 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 2. 节点级表 |
| DESIGN-SEC-01480 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 42 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 3. 典型任务族细链 |
| DESIGN-SEC-01481 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 67 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 4. 失败分类 |
| DESIGN-SEC-01482 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 80 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 5. 结果资格边界 |
| DESIGN-SEC-01483 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 85 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：是什么 |
| DESIGN-SEC-01484 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 89 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：为什么存在 |
| DESIGN-SEC-01485 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 93 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：负责什么 |
| DESIGN-SEC-01486 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 98 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：不负责什么 |
| DESIGN-SEC-01487 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 103 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：authoritative state / refs |
| DESIGN-SEC-01488 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 108 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01489 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 112 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：常见失败面 |
| DESIGN-SEC-01490 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 117 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：恢复面 |
| DESIGN-SEC-01491 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 121 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：审批点 |
| DESIGN-SEC-01492 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 125 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：自动推进边界 |
| DESIGN-SEC-01493 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 130 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：人工接管点 |
| DESIGN-SEC-01494 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 134 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：与其他层如何协作 |
| DESIGN-SEC-01495 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 138 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些只是局部结果 |
| DESIGN-SEC-01496 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 142 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01497 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 146 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01498 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 150 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01499 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 154 | 3 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01500 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 158 | 2 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 执行清单 |
| DESIGN-SEC-01501 | DESIGN-DOC-0059 | 05_领域子程序/Gaussian子程序/05_Gaussian完整任务链_节点输出与Owner映射.md | 162 | 2 | chem_compute_gaussian | implement_or_verify_end_to_end_workflow_nodes | 验收记录 |
| DESIGN-SEC-01502 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-01503 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 1. 失败分类矩阵 |
| DESIGN-SEC-01504 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 19 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 2. 恢复动作矩阵 |
| DESIGN-SEC-01505 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 27 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 3. 结果资格矩阵 |
| DESIGN-SEC-01506 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 37 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-01507 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 41 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-01508 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 45 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：负责什么 |
| DESIGN-SEC-01509 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 50 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-01510 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 55 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：输入 |
| DESIGN-SEC-01511 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 60 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：输出 |
| DESIGN-SEC-01512 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 64 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-01513 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 69 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01514 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 73 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01515 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 78 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01516 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 82 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-01517 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 86 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-01518 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 91 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：人工接管点 |
| DESIGN-SEC-01519 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 95 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-01520 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 99 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-01521 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 103 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01522 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 107 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01523 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 111 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01524 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 115 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01525 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 119 | 2 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-01526 | DESIGN-DOC-0060 | 05_领域子程序/Gaussian子程序/06_Gaussian失败分类_恢复动作_结果资格矩阵.md | 123 | 2 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-01527 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01528 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 当前新仓库目标落点 |
| DESIGN-SEC-01529 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 17 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. capability slice 顺序 |
| DESIGN-SEC-01530 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 29 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01531 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 33 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01532 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 37 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-01533 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 42 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01534 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 47 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-01535 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 52 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-01536 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 56 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01537 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 61 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01538 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 65 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01539 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 70 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01540 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 74 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01541 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 78 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01542 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 83 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01543 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 87 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01544 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 91 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01545 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 95 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01546 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 99 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01547 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 103 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01548 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 107 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01549 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 111 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01550 | DESIGN-DOC-0061 | 05_领域子程序/Gaussian子程序/07_Gaussian在当前新仓库的实施落点与切片顺序.md | 115 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01551 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01552 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 1. Mission -> Gaussian task family 示例 |
| DESIGN-SEC-01553 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 13 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 2. ExecutionPackage 示例 |
| DESIGN-SEC-01554 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 27 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 3. ReviewPackage 示例 |
| DESIGN-SEC-01555 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 38 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-01556 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 42 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-01557 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 46 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-01558 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 51 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-01559 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 56 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-01560 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 61 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-01561 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 65 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-01562 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 70 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-01563 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 74 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-01564 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 79 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-01565 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 83 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-01566 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 87 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-01567 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 92 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-01568 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 96 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01569 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 100 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-01570 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 104 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01571 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 108 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01572 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 112 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01573 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 116 | 3 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01574 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 120 | 2 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01575 | DESIGN-DOC-0062 | 05_领域子程序/Gaussian子程序/08_Gaussian示例payload_票据_回执.md | 124 | 2 | chem_compute_gaussian | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01576 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 3 | 2 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-01577 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 5 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-01578 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 9 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-01579 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 13 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 负责什么 |
| DESIGN-SEC-01580 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 17 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 不负责什么 |
| DESIGN-SEC-01581 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 21 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 输入 |
| DESIGN-SEC-01582 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 26 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输出 |
| DESIGN-SEC-01583 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 30 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 7. authoritative state / refs |
| DESIGN-SEC-01584 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 34 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-01585 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 38 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 映射表 |
| DESIGN-SEC-01586 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 50 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-01587 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 55 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-01588 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 59 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-01589 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 63 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 自动推进边界 |
| DESIGN-SEC-01590 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 67 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 人工接管点 |
| DESIGN-SEC-01591 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 71 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 哪些只是局部结果 |
| DESIGN-SEC-01592 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 75 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-01593 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 79 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 适合直接依赖 OSS |
| DESIGN-SEC-01594 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 83 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-01595 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 87 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-01596 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 91 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-01597 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 95 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01598 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 99 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01599 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 103 | 2 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-01600 | DESIGN-DOC-0063 | 05_领域子程序/Gaussian子程序/09_Gaussian旧功能到新模块逐项迁移表.md | 107 | 2 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-01601 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 3 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01602 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 5 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-01603 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 9 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 2. 负责什么 |
| DESIGN-SEC-01604 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 18 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 3. 不负责什么 |
| DESIGN-SEC-01605 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 23 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 4. 输入/输出 |
| DESIGN-SEC-01606 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 28 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 4B. 方法、建模、参数决策边界 |
| DESIGN-SEC-01607 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 37 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 5. 状态 |
| DESIGN-SEC-01608 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 47 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 旧项目与 OSS |
| DESIGN-SEC-01609 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 52 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01610 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 56 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01611 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 61 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01612 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 65 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01613 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 70 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01614 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 74 | 3 | chem_compute_md | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01615 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 78 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01616 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 83 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01617 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 87 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01618 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 91 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01619 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 95 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01620 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 99 | 3 | chem_compute_md | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01621 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 103 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01622 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 107 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01623 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 111 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01624 | DESIGN-DOC-0064 | 05_领域子程序/MD子程序/00_MD子程序总设计.md | 115 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01625 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 3 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01626 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 5 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 1. 可识别任务族 |
| DESIGN-SEC-01627 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 16 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 2. 系统准备负责什么 |
| DESIGN-SEC-01628 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 22 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 3. 失败与恢复 |
| DESIGN-SEC-01629 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 28 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 4. 局部结果与不可升级结果 |
| DESIGN-SEC-01630 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 32 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01631 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 36 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01632 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 40 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01633 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 45 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01634 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 50 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01635 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 54 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01636 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 59 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01637 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 63 | 3 | chem_compute_md | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01638 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 67 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01639 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 72 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01640 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 76 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01641 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 80 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01642 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 84 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01643 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 88 | 3 | chem_compute_md | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01644 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 92 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01645 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 96 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01646 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 100 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01647 | DESIGN-DOC-0065 | 05_领域子程序/MD子程序/01_MD任务族与系统准备.md | 104 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01648 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 3 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01649 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 5 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-01650 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 12 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-01651 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 18 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-01652 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 25 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 4. 本地 / 远端分工 |
| DESIGN-SEC-01653 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 30 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 5. 状态 |
| DESIGN-SEC-01654 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 37 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 6. 失败面 |
| DESIGN-SEC-01655 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 43 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 7. 恢复面 |
| DESIGN-SEC-01656 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 49 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 8. 资格边界 |
| DESIGN-SEC-01657 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 54 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 旧项目与 OSS |
| DESIGN-SEC-01658 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 59 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01659 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 63 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01660 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 67 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01661 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 72 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01662 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 77 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01663 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 81 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01664 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 86 | 3 | chem_compute_md | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01665 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 90 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01666 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 95 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01667 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 99 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01668 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 103 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01669 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 107 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01670 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 111 | 3 | chem_compute_md | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01671 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 115 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01672 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 119 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01673 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 123 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01674 | DESIGN-DOC-0066 | 05_领域子程序/MD子程序/02_MD后端选择_输入编译.md | 127 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01675 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 3 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01676 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 5 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-01677 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 12 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-01678 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 17 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-01679 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 24 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 4. 状态流 |
| DESIGN-SEC-01680 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 28 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 5. 失败面 |
| DESIGN-SEC-01681 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 34 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 6. 恢复面 |
| DESIGN-SEC-01682 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 40 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 7. 资格边界 |
| DESIGN-SEC-01683 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 45 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 8. 人工接管点 |
| DESIGN-SEC-01684 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 50 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 旧项目与 OSS |
| DESIGN-SEC-01685 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 55 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01686 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 59 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01687 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 63 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01688 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 68 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01689 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 73 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01690 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 77 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01691 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 82 | 3 | chem_compute_md | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01692 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 86 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01693 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 91 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01694 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 95 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01695 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 99 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01696 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 103 | 3 | chem_compute_md | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01697 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 107 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01698 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 111 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01699 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 115 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01700 | DESIGN-DOC-0067 | 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md | 119 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01701 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 3 | 2 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-01702 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 5 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 1. 负责什么 |
| DESIGN-SEC-01703 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 11 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 2. 常见失败面 |
| DESIGN-SEC-01704 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 19 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 3. 恢复面 |
| DESIGN-SEC-01705 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 27 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 4. 资格边界 |
| DESIGN-SEC-01706 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 33 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 5. 人工接管点 |
| DESIGN-SEC-01707 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 38 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 6. 旧项目与 OSS |
| DESIGN-SEC-01708 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 43 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-01709 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 47 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-01710 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 51 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-01711 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 56 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：输入 |
| DESIGN-SEC-01712 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 61 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：输出 |
| DESIGN-SEC-01713 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 65 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-01714 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 70 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01715 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 74 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-01716 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 78 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-01717 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 83 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-01718 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 87 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-01719 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 91 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01720 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 95 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01721 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 99 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01722 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 103 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01723 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 107 | 2 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-01724 | DESIGN-DOC-0068 | 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md | 111 | 2 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-01725 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 3 | 2 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 设计 |
| DESIGN-SEC-01726 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 5 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 1. 完整任务链 |
| DESIGN-SEC-01727 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 25 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 2. 节点级表 |
| DESIGN-SEC-01728 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 41 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 3. 失败分类 |
| DESIGN-SEC-01729 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 53 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 4. 结果资格边界 |
| DESIGN-SEC-01730 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 59 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：是什么 |
| DESIGN-SEC-01731 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 63 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：为什么存在 |
| DESIGN-SEC-01732 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 67 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：负责什么 |
| DESIGN-SEC-01733 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 72 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：不负责什么 |
| DESIGN-SEC-01734 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 77 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：authoritative state / refs |
| DESIGN-SEC-01735 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 82 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01736 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 86 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：常见失败面 |
| DESIGN-SEC-01737 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 91 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：恢复面 |
| DESIGN-SEC-01738 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 95 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：审批点 |
| DESIGN-SEC-01739 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 99 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：自动推进边界 |
| DESIGN-SEC-01740 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 104 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：人工接管点 |
| DESIGN-SEC-01741 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 108 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：与其他层如何协作 |
| DESIGN-SEC-01742 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 112 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些只是局部结果 |
| DESIGN-SEC-01743 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 116 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01744 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 120 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01745 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 124 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01746 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 128 | 3 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01747 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 132 | 2 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 执行清单 |
| DESIGN-SEC-01748 | DESIGN-DOC-0069 | 05_领域子程序/MD子程序/05_MD完整任务链_节点输出与Owner映射.md | 136 | 2 | chem_compute_md | implement_or_verify_end_to_end_workflow_nodes | 验收记录 |
| DESIGN-SEC-01749 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 3 | 2 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-01750 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 5 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 1. 失败分类矩阵 |
| DESIGN-SEC-01751 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 17 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 2. 恢复动作矩阵 |
| DESIGN-SEC-01752 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 25 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 3. 结果资格矩阵 |
| DESIGN-SEC-01753 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 35 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-01754 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 39 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-01755 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 43 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：负责什么 |
| DESIGN-SEC-01756 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 48 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-01757 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 53 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：输入 |
| DESIGN-SEC-01758 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 58 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-01759 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 63 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01760 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 67 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01761 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 72 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01762 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 76 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-01763 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 80 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-01764 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 85 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：人工接管点 |
| DESIGN-SEC-01765 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 89 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-01766 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 93 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-01767 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 97 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01768 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 101 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01769 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 105 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01770 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 109 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01771 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 113 | 2 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-01772 | DESIGN-DOC-0070 | 05_领域子程序/MD子程序/06_MD失败分类_恢复动作_结果资格矩阵.md | 117 | 2 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-01773 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 3 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01774 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 5 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 1. 当前新仓库目标落点 |
| DESIGN-SEC-01775 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 17 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 2. capability slice 顺序 |
| DESIGN-SEC-01776 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 28 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01777 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 32 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01778 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 36 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-01779 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 41 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01780 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 46 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-01781 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 51 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-01782 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 55 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01783 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 60 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01784 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 64 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01785 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 69 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01786 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 73 | 3 | chem_compute_md | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01787 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 77 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01788 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 82 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01789 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 86 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01790 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 90 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01791 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 94 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01792 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 98 | 3 | chem_compute_md | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01793 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 102 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01794 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 106 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01795 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 110 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01796 | DESIGN-DOC-0071 | 05_领域子程序/MD子程序/07_MD在当前新仓库的实施落点与切片顺序.md | 114 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01797 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 3 | 2 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01798 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 5 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 1. Mission -> MD task family 示例 |
| DESIGN-SEC-01799 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 13 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 2. AuthorizationTicket 示例 |
| DESIGN-SEC-01800 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 26 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 3. NegativeResultPackage 示例 |
| DESIGN-SEC-01801 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 38 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-01802 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 42 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-01803 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 46 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-01804 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 51 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-01805 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 56 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-01806 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 61 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-01807 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 65 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-01808 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 70 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-01809 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 74 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-01810 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 79 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-01811 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 83 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-01812 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 87 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-01813 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 92 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-01814 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 96 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01815 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 100 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-01816 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 104 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01817 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 108 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01818 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 112 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01819 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 116 | 3 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01820 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 120 | 2 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01821 | DESIGN-DOC-0072 | 05_领域子程序/MD子程序/08_MD示例payload_票据_回执.md | 124 | 2 | chem_compute_md | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01822 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 3 | 2 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-01823 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 5 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-01824 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 9 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-01825 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 13 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 负责什么 |
| DESIGN-SEC-01826 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 17 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 不负责什么 |
| DESIGN-SEC-01827 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 21 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 输入 |
| DESIGN-SEC-01828 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 26 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输出 |
| DESIGN-SEC-01829 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 30 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 7. authoritative state / refs |
| DESIGN-SEC-01830 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 34 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-01831 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 38 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 映射表 |
| DESIGN-SEC-01832 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 51 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-01833 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 56 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-01834 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 60 | 3 | chem_compute_md | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-01835 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 64 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 自动推进边界 |
| DESIGN-SEC-01836 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 68 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 人工接管点 |
| DESIGN-SEC-01837 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 72 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 哪些只是局部结果 |
| DESIGN-SEC-01838 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 76 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-01839 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 80 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 适合直接依赖 OSS |
| DESIGN-SEC-01840 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 84 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-01841 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 88 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-01842 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 92 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-01843 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 96 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01844 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 100 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01845 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 104 | 2 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-01846 | DESIGN-DOC-0073 | 05_领域子程序/MD子程序/09_MD旧功能到新模块逐项迁移表.md | 108 | 2 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-01847 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 3 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01848 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 5 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-01849 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 9 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-01850 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 13 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-01851 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 22 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-01852 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 27 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 5. 输入/输出 |
| DESIGN-SEC-01853 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 32 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 5B. 方法、建模、参数决策边界 |
| DESIGN-SEC-01854 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 41 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 6. 状态 |
| DESIGN-SEC-01855 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 50 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 7. 旧项目与 OSS |
| DESIGN-SEC-01856 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 55 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01857 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 60 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01858 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 64 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01859 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 69 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-01860 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 73 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01861 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 77 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01862 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 82 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01863 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 86 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01864 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 90 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01865 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 94 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01866 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 98 | 3 | chem_compute_ml | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01867 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 102 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01868 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 106 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01869 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 110 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01870 | DESIGN-DOC-0074 | 05_领域子程序/ML子程序/00_ML子程序总设计.md | 114 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01871 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 3 | 2 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-01872 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 5 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 1. 可识别任务族 |
| DESIGN-SEC-01873 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 17 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 2. 正式输入对象 |
| DESIGN-SEC-01874 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 27 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 3. 失败与恢复 |
| DESIGN-SEC-01875 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 33 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 4. 局部结果与不可升级结果 |
| DESIGN-SEC-01876 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 38 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-01877 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 42 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-01878 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 46 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-01879 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 51 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-01880 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 56 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-01881 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 61 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-01882 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 65 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-01883 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 70 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-01884 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 74 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-01885 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 78 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-01886 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 83 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-01887 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 87 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-01888 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 91 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-01889 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 95 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01890 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 99 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01891 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 103 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01892 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 107 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01893 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 111 | 2 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-01894 | DESIGN-DOC-0075 | 05_领域子程序/ML子程序/01_ML任务族与输入对象.md | 115 | 2 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-01895 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 3 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01896 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 5 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-01897 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 13 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-01898 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 21 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-01899 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 29 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 4. 状态 |
| DESIGN-SEC-01900 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 37 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 5. 失败面 |
| DESIGN-SEC-01901 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 44 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 6. 恢复面 |
| DESIGN-SEC-01902 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 50 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 7. 资格边界 |
| DESIGN-SEC-01903 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 55 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 8. 旧项目与 OSS |
| DESIGN-SEC-01904 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 60 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01905 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 64 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01906 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 68 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01907 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 73 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01908 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 78 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01909 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 82 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01910 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 87 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01911 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 91 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01912 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 96 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01913 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 100 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01914 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 104 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01915 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 108 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01916 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 112 | 3 | chem_compute_ml | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01917 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 116 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01918 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 120 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01919 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 124 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01920 | DESIGN-DOC-0076 | 05_领域子程序/ML子程序/02_ML数据_特征_训练评估编译.md | 128 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01921 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 3 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-01922 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 5 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-01923 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 12 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-01924 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 19 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-01925 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 26 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 4. 状态 |
| DESIGN-SEC-01926 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 34 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 5. 失败面 |
| DESIGN-SEC-01927 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 40 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 6. 恢复面 |
| DESIGN-SEC-01928 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 46 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 7. 资格边界 |
| DESIGN-SEC-01929 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 52 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 8. 旧项目与 OSS |
| DESIGN-SEC-01930 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 57 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-01931 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 61 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-01932 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 65 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-01933 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 70 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-01934 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 75 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01935 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 79 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-01936 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 84 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-01937 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 88 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-01938 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 93 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-01939 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 97 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-01940 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 101 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-01941 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 105 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01942 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 109 | 3 | chem_compute_ml | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01943 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 113 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01944 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 117 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01945 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 121 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-01946 | DESIGN-DOC-0077 | 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md | 125 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-01947 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 3 | 2 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-01948 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 5 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 1. 负责什么 |
| DESIGN-SEC-01949 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 10 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 2. 资格边界 |
| DESIGN-SEC-01950 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 18 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 3. 常见失败面 |
| DESIGN-SEC-01951 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 26 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 4. 恢复面 |
| DESIGN-SEC-01952 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 33 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 5. 人工接管点 |
| DESIGN-SEC-01953 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 38 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 6. 旧项目与 OSS |
| DESIGN-SEC-01954 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 43 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-01955 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 47 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-01956 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 51 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-01957 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 56 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：输入 |
| DESIGN-SEC-01958 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 61 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-01959 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 66 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01960 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 70 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-01961 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 74 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-01962 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 79 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-01963 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 83 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-01964 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 87 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01965 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 91 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01966 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 95 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01967 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 99 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01968 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 103 | 2 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-01969 | DESIGN-DOC-0078 | 05_领域子程序/ML子程序/04_ML结果资格边界_失败恢复.md | 107 | 2 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-01970 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 3 | 2 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 设计 |
| DESIGN-SEC-01971 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 5 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 1. 完整任务链 |
| DESIGN-SEC-01972 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 23 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 2. 节点级表 |
| DESIGN-SEC-01973 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 38 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 3. 失败分类 |
| DESIGN-SEC-01974 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 50 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 4. 结果资格边界 |
| DESIGN-SEC-01975 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 57 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：是什么 |
| DESIGN-SEC-01976 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 61 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：为什么存在 |
| DESIGN-SEC-01977 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 65 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：负责什么 |
| DESIGN-SEC-01978 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 70 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：不负责什么 |
| DESIGN-SEC-01979 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 75 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：authoritative state / refs |
| DESIGN-SEC-01980 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 80 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-01981 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 84 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：常见失败面 |
| DESIGN-SEC-01982 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 89 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：恢复面 |
| DESIGN-SEC-01983 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 93 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：审批点 |
| DESIGN-SEC-01984 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 97 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：自动推进边界 |
| DESIGN-SEC-01985 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 102 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：人工接管点 |
| DESIGN-SEC-01986 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 106 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：与其他层如何协作 |
| DESIGN-SEC-01987 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 110 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些只是局部结果 |
| DESIGN-SEC-01988 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 114 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-01989 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 118 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-01990 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 122 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-01991 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 126 | 3 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-01992 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 130 | 2 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 执行清单 |
| DESIGN-SEC-01993 | DESIGN-DOC-0079 | 05_领域子程序/ML子程序/05_ML完整任务链_节点输出与Owner映射.md | 134 | 2 | chem_compute_ml | implement_or_verify_end_to_end_workflow_nodes | 验收记录 |
| DESIGN-SEC-01994 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 3 | 2 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-01995 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 5 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 1. 失败分类矩阵 |
| DESIGN-SEC-01996 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 19 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 2. 恢复动作矩阵 |
| DESIGN-SEC-01997 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 27 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 3. 结果资格矩阵 |
| DESIGN-SEC-01998 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 38 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-01999 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 42 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-02000 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 46 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：负责什么 |
| DESIGN-SEC-02001 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 51 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-02002 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 56 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：输入 |
| DESIGN-SEC-02003 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 61 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-02004 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 66 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02005 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 70 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02006 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 75 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02007 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 79 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-02008 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 83 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-02009 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 88 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：人工接管点 |
| DESIGN-SEC-02010 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 92 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-02011 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 96 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-02012 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 100 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02013 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 104 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02014 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 108 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02015 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 112 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02016 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 116 | 2 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-02017 | DESIGN-DOC-0080 | 05_领域子程序/ML子程序/06_ML失败分类_恢复动作_结果资格矩阵.md | 120 | 2 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-02018 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 3 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02019 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 5 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 1. 当前新仓库目标落点 |
| DESIGN-SEC-02020 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 17 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 2. capability slice 顺序 |
| DESIGN-SEC-02021 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 28 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-02022 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 32 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-02023 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 36 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-02024 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 41 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-02025 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 46 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-02026 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 51 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-02027 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 55 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02028 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 60 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02029 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 64 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02030 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 69 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02031 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 73 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02032 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 77 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-02033 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 82 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-02034 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 86 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02035 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 90 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02036 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 94 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02037 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 98 | 3 | chem_compute_ml | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02038 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 102 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02039 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 106 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02040 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 110 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02041 | DESIGN-DOC-0081 | 05_领域子程序/ML子程序/07_ML在当前新仓库的实施落点与切片顺序.md | 114 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02042 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 3 | 2 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-02043 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 5 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 1. ResearchQuestion -> ML task family 示例 |
| DESIGN-SEC-02044 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 13 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 2. EvidencePackage 示例 |
| DESIGN-SEC-02045 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 27 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 3. ActionProposal 示例 |
| DESIGN-SEC-02046 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 36 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-02047 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 40 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-02048 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 44 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-02049 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 49 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-02050 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 54 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-02051 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 59 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-02052 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 63 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-02053 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 68 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-02054 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 72 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-02055 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 77 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-02056 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 81 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-02057 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 85 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-02058 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 90 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-02059 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 94 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-02060 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 98 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-02061 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 102 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02062 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 106 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02063 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 110 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02064 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 114 | 3 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02065 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 118 | 2 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-02066 | DESIGN-DOC-0082 | 05_领域子程序/ML子程序/08_ML示例payload_票据_回执.md | 122 | 2 | chem_compute_ml | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-02067 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 3 | 2 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-02068 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 5 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-02069 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 9 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-02070 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 13 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 负责什么 |
| DESIGN-SEC-02071 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 17 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 不负责什么 |
| DESIGN-SEC-02072 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 21 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 输入 |
| DESIGN-SEC-02073 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 26 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输出 |
| DESIGN-SEC-02074 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 30 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 7. authoritative state / refs |
| DESIGN-SEC-02075 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 34 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02076 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 38 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 映射表 |
| DESIGN-SEC-02077 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 50 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-02078 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 55 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-02079 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 59 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-02080 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 64 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 自动推进边界 |
| DESIGN-SEC-02081 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 68 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 人工接管点 |
| DESIGN-SEC-02082 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 72 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 哪些只是局部结果 |
| DESIGN-SEC-02083 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 76 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02084 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 80 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 适合直接依赖 OSS |
| DESIGN-SEC-02085 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 84 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-02086 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 88 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02087 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 93 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-02088 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 97 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02089 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 101 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02090 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 105 | 2 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-02091 | DESIGN-DOC-0083 | 05_领域子程序/ML子程序/09_ML旧功能到新模块逐项迁移表.md | 109 | 2 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-02092 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02093 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-02094 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 9 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-02095 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 14 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-02096 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 24 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-02097 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 30 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-02098 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 41 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-02099 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 50 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6B. 方法、建模、参数决策边界 |
| DESIGN-SEC-02100 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 59 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 7. 正式状态 |
| DESIGN-SEC-02101 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 72 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 8. 失败面 |
| DESIGN-SEC-02102 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 81 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-02103 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 88 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-02104 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 94 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 11. 自动推进边界 |
| DESIGN-SEC-02105 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 99 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 12. 人工接管点 |
| DESIGN-SEC-02106 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 104 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 旧项目与 OSS 策略 |
| DESIGN-SEC-02107 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 110 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02108 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 115 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02109 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 119 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02110 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 124 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02111 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 128 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02112 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 132 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02113 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 136 | 3 | chem_compute_vasp | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02114 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 140 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02115 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 144 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02116 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 148 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02117 | DESIGN-DOC-0084 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md | 152 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02118 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02119 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 可识别任务族 |
| DESIGN-SEC-02120 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 18 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 任务入口负责什么 |
| DESIGN-SEC-02121 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 25 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 任务入口不负责什么 |
| DESIGN-SEC-02122 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 31 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 输入 |
| DESIGN-SEC-02123 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 38 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 输出 |
| DESIGN-SEC-02124 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 45 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 6. 状态 |
| DESIGN-SEC-02125 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 52 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 7. 常见失败与恢复 |
| DESIGN-SEC-02126 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 58 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 8. 局部结果与不可升级结果 |
| DESIGN-SEC-02127 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 63 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 适合查旧项目 / OSS |
| DESIGN-SEC-02128 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 68 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-02129 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 72 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-02130 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 76 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02131 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 81 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02132 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 85 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02133 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 90 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02134 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 94 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02135 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 98 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-02136 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 103 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-02137 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 107 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02138 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 111 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02139 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 115 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02140 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 119 | 3 | chem_compute_vasp | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02141 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 123 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02142 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 127 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02143 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 131 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02144 | DESIGN-DOC-0085 | 05_领域子程序/VASP子程序/01_VASP任务族与任务入口.md | 135 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02145 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02146 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-02147 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 13 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 不负责什么 |
| DESIGN-SEC-02148 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 18 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 输入 |
| DESIGN-SEC-02149 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 25 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 输出 |
| DESIGN-SEC-02150 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 36 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 本地 / 远端分工 |
| DESIGN-SEC-02151 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 41 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 6. 状态 |
| DESIGN-SEC-02152 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 49 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 7. 常见失败面 |
| DESIGN-SEC-02153 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 60 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 8. 恢复面 |
| DESIGN-SEC-02154 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 67 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 9. 审批点 |
| DESIGN-SEC-02155 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 72 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 10. 局部结果与不可升级结果 |
| DESIGN-SEC-02156 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 77 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目与 OSS |
| DESIGN-SEC-02157 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 82 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-02158 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 86 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-02159 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 90 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02160 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 96 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02161 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 100 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-02162 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 105 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-02163 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 109 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02164 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 113 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02165 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 117 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02166 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 121 | 3 | chem_compute_vasp | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02167 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 125 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02168 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 129 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02169 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 133 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02170 | DESIGN-DOC-0086 | 05_领域子程序/VASP子程序/02_VASP结构准备_输入编译.md | 138 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02171 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02172 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 负责什么 |
| DESIGN-SEC-02173 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 12 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 输入 |
| DESIGN-SEC-02174 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 18 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 输出 |
| DESIGN-SEC-02175 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 25 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 4. 状态流 |
| DESIGN-SEC-02176 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 29 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 本地 / 远端分工 |
| DESIGN-SEC-02177 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 34 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 6. 失败面 |
| DESIGN-SEC-02178 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 42 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 7. 恢复面 |
| DESIGN-SEC-02179 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 49 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 8. 审批点 |
| DESIGN-SEC-02180 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 53 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 9. 局部结果与不可升级结果 |
| DESIGN-SEC-02181 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 59 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 10. 旧项目与 OSS |
| DESIGN-SEC-02182 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 64 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-02183 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 68 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-02184 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 72 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-02185 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 77 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02186 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 82 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02187 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 86 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02188 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 91 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-02189 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 96 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-02190 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 100 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02191 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 104 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02192 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 108 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02193 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 112 | 3 | chem_compute_vasp | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02194 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 116 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02195 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 120 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02196 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 124 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02197 | DESIGN-DOC-0087 | 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md | 128 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02198 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 3 | 2 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-02199 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 5 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 1. 负责什么 |
| DESIGN-SEC-02200 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 12 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 2. 输入 |
| DESIGN-SEC-02201 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 19 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 3. 输出 |
| DESIGN-SEC-02202 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 27 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 4. 状态 |
| DESIGN-SEC-02203 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 36 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 5. 资格边界 |
| DESIGN-SEC-02204 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 42 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 6. 常见失败面 |
| DESIGN-SEC-02205 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 50 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 7. 恢复面 |
| DESIGN-SEC-02206 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 57 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 8. 人工接管点 |
| DESIGN-SEC-02207 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 62 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 9. 旧项目与 OSS |
| DESIGN-SEC-02208 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 67 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-02209 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 71 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-02210 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 75 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-02211 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 80 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-02212 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 85 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02213 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 89 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-02214 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 93 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-02215 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 98 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-02216 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 102 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-02217 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 106 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02218 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 110 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02219 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 114 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02220 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 118 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02221 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 122 | 2 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-02222 | DESIGN-DOC-0088 | 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md | 126 | 2 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-02223 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 3 | 2 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 设计 |
| DESIGN-SEC-02224 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 5 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 1. 完整任务链 |
| DESIGN-SEC-02225 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 30 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 2. 节点级表 |
| DESIGN-SEC-02226 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 46 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 3. 典型任务族细链 |
| DESIGN-SEC-02227 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 74 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 4. 失败分类 |
| DESIGN-SEC-02228 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 86 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 5. 结果资格边界 |
| DESIGN-SEC-02229 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 90 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：是什么 |
| DESIGN-SEC-02230 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 94 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：为什么存在 |
| DESIGN-SEC-02231 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 98 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：负责什么 |
| DESIGN-SEC-02232 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 103 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：不负责什么 |
| DESIGN-SEC-02233 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 108 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：authoritative state / refs |
| DESIGN-SEC-02234 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 113 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02235 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 117 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：常见失败面 |
| DESIGN-SEC-02236 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 122 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：恢复面 |
| DESIGN-SEC-02237 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 126 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：审批点 |
| DESIGN-SEC-02238 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 130 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：自动推进边界 |
| DESIGN-SEC-02239 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 135 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：人工接管点 |
| DESIGN-SEC-02240 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 139 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：与其他层如何协作 |
| DESIGN-SEC-02241 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 143 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些只是局部结果 |
| DESIGN-SEC-02242 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 147 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02243 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 151 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02244 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 155 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02245 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 159 | 3 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02246 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 163 | 2 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 执行清单 |
| DESIGN-SEC-02247 | DESIGN-DOC-0089 | 05_领域子程序/VASP子程序/05_VASP完整任务链_节点输出与Owner映射.md | 167 | 2 | chem_compute_vasp | implement_or_verify_end_to_end_workflow_nodes | 验收记录 |
| DESIGN-SEC-02248 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 3 | 2 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-02249 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 5 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 1. 失败分类矩阵 |
| DESIGN-SEC-02250 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 19 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 2. 恢复动作矩阵 |
| DESIGN-SEC-02251 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 27 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 3. 结果资格矩阵 |
| DESIGN-SEC-02252 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 37 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-02253 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 41 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-02254 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 45 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：负责什么 |
| DESIGN-SEC-02255 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 50 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-02256 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 55 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-02257 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 60 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02258 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 64 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02259 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 69 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02260 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 73 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-02261 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 77 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-02262 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 82 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：人工接管点 |
| DESIGN-SEC-02263 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 86 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-02264 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 90 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-02265 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 94 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02266 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 98 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02267 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 102 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02268 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 106 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02269 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 110 | 2 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-02270 | DESIGN-DOC-0090 | 05_领域子程序/VASP子程序/06_VASP失败分类_恢复动作_结果资格矩阵.md | 114 | 2 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-02271 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02272 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 当前新仓库目标落点 |
| DESIGN-SEC-02273 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 20 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. capability slice 顺序 |
| DESIGN-SEC-02274 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 37 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：是什么 |
| DESIGN-SEC-02275 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 41 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：为什么存在 |
| DESIGN-SEC-02276 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 45 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：负责什么 |
| DESIGN-SEC-02277 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 50 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：不负责什么 |
| DESIGN-SEC-02278 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 55 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：输入 |
| DESIGN-SEC-02279 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 60 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：输出 |
| DESIGN-SEC-02280 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 64 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02281 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 70 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02282 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 74 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02283 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 79 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02284 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 83 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02285 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 87 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：自动推进边界 |
| DESIGN-SEC-02286 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 92 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：人工接管点 |
| DESIGN-SEC-02287 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 96 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02288 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 100 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02289 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 104 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02290 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 108 | 3 | chem_compute_vasp | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02291 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 112 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02292 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 116 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02293 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 120 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02294 | DESIGN-DOC-0091 | 05_领域子程序/VASP子程序/07_VASP在当前新仓库的实施落点与切片顺序.md | 124 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02295 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 3 | 2 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-02296 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 5 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 1. Mission -> VASP task family 示例 |
| DESIGN-SEC-02297 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 15 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 2. ExecutionPackage 示例 |
| DESIGN-SEC-02298 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 30 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 3. NegativeResultPackage 示例 |
| DESIGN-SEC-02299 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 44 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-02300 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 48 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-02301 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 52 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-02302 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 57 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-02303 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 62 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-02304 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 67 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-02305 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 71 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-02306 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 76 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-02307 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 80 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-02308 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 85 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-02309 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 89 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-02310 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 93 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-02311 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 98 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-02312 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 102 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-02313 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 106 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-02314 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 110 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02315 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 114 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02316 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 118 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02317 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 122 | 3 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02318 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 126 | 2 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-02319 | DESIGN-DOC-0092 | 05_领域子程序/VASP子程序/08_VASP示例payload_票据_回执.md | 130 | 2 | chem_compute_vasp | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-02320 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 3 | 2 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-02321 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 5 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-02322 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 9 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-02323 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 13 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 负责什么 |
| DESIGN-SEC-02324 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 17 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 不负责什么 |
| DESIGN-SEC-02325 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 22 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 输入 |
| DESIGN-SEC-02326 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 27 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输出 |
| DESIGN-SEC-02327 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 31 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 7. authoritative state / refs |
| DESIGN-SEC-02328 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 36 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02329 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 40 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 映射表 |
| DESIGN-SEC-02330 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 53 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-02331 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 58 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-02332 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 62 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-02333 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 66 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 自动推进边界 |
| DESIGN-SEC-02334 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 70 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 人工接管点 |
| DESIGN-SEC-02335 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 74 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 哪些只是局部结果 |
| DESIGN-SEC-02336 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 78 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02337 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 82 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 适合直接依赖 OSS |
| DESIGN-SEC-02338 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 86 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-02339 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 90 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02340 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 94 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-02341 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 98 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02342 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 102 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02343 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 106 | 2 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-02344 | DESIGN-DOC-0093 | 05_领域子程序/VASP子程序/09_VASP旧功能到新模块逐项迁移表.md | 110 | 2 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-02345 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 3 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-02346 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 旧项目给出的结构性教训 |
| DESIGN-SEC-02347 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 12 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 新系统必须硬性避免 |
| DESIGN-SEC-02348 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 19 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 可安全吸收的东西 |
| DESIGN-SEC-02349 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 29 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 必须重写的东西 |
| DESIGN-SEC-02350 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 37 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：是什么 |
| DESIGN-SEC-02351 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 41 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：为什么存在 |
| DESIGN-SEC-02352 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 45 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：负责什么 |
| DESIGN-SEC-02353 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 50 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：不负责什么 |
| DESIGN-SEC-02354 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 55 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：输入 |
| DESIGN-SEC-02355 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 60 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：输出 |
| DESIGN-SEC-02356 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 64 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：authoritative state / refs |
| DESIGN-SEC-02357 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 69 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02358 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 73 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02359 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 78 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02360 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 82 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02361 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 86 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：自动推进边界 |
| DESIGN-SEC-02362 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 91 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：人工接管点 |
| DESIGN-SEC-02363 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 95 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-02364 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 99 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些只是局部结果 |
| DESIGN-SEC-02365 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 103 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02366 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 107 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02367 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 111 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02368 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 115 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02369 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 119 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-02370 | DESIGN-DOC-0094 | 06_治理与参考/01_旧项目踩坑与新系统骨架禁忌.md | 123 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-02371 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 3 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 设计 |
| DESIGN-SEC-02372 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 5 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 1. 直接采用或优先依赖 |
| DESIGN-SEC-02373 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 17 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 2. 采纳其模式，但不整体接管 |
| DESIGN-SEC-02374 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 29 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 3. 拒绝整体搬运的原因总表 |
| DESIGN-SEC-02375 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 36 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：是什么 |
| DESIGN-SEC-02376 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 40 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：为什么存在 |
| DESIGN-SEC-02377 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 44 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：负责什么 |
| DESIGN-SEC-02378 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 49 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：不负责什么 |
| DESIGN-SEC-02379 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 54 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：输入 |
| DESIGN-SEC-02380 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 59 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：输出 |
| DESIGN-SEC-02381 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 63 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：authoritative state / refs |
| DESIGN-SEC-02382 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 68 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02383 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 72 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02384 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 77 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02385 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 81 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02386 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 85 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：自动推进边界 |
| DESIGN-SEC-02387 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 90 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：人工接管点 |
| DESIGN-SEC-02388 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 94 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：与其他层如何协作 |
| DESIGN-SEC-02389 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 98 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些只是局部结果 |
| DESIGN-SEC-02390 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 102 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02391 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 106 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02392 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 110 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02393 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 114 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02394 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 118 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 执行清单 |
| DESIGN-SEC-02395 | DESIGN-DOC-0095 | 06_治理与参考/02_开源参考架构与采用_拒绝理由.md | 122 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 验收记录 |
| DESIGN-SEC-02396 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02397 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 术语表 |
| DESIGN-SEC-02398 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 23 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 全局统一约束 |
| DESIGN-SEC-02399 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 37 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 统一禁止项 |
| DESIGN-SEC-02400 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 46 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-02401 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 50 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-02402 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 54 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-02403 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 59 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-02404 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 64 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输入 |
| DESIGN-SEC-02405 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 69 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-02406 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 73 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-02407 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 78 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02408 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 82 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02409 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 87 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02410 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 91 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02411 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 95 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-02412 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 100 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-02413 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 104 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-02414 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 108 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-02415 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 112 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02416 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 116 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02417 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 120 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02418 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 124 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02419 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 128 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02420 | DESIGN-DOC-0096 | 06_治理与参考/03_全局术语表与统一约束表.md | 132 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02421 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 3 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 设计 |
| DESIGN-SEC-02422 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 20 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 1B. 不重复造轮子的硬规则 |
| DESIGN-SEC-02423 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 37 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：是什么 |
| DESIGN-SEC-02424 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 41 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：为什么存在 |
| DESIGN-SEC-02425 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 45 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：负责什么 |
| DESIGN-SEC-02426 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 50 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：不负责什么 |
| DESIGN-SEC-02427 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 55 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：输入 |
| DESIGN-SEC-02428 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 60 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：authoritative state / refs |
| DESIGN-SEC-02429 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 65 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02430 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 69 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02431 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 74 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02432 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 78 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02433 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 82 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：自动推进边界 |
| DESIGN-SEC-02434 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 87 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：人工接管点 |
| DESIGN-SEC-02435 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 91 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：与其他层如何协作 |
| DESIGN-SEC-02436 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 95 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些只是局部结果 |
| DESIGN-SEC-02437 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 99 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02438 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 103 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02439 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 107 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02440 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 111 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02441 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 115 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 执行清单 |
| DESIGN-SEC-02442 | DESIGN-DOC-0097 | 06_治理与参考/04_OSS能力对照_采用方式_Owner矩阵.md | 119 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 验收记录 |
| DESIGN-SEC-02443 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 3 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-02444 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-02445 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 9 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 对照表 |
| DESIGN-SEC-02446 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 26 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 使用方式 |
| DESIGN-SEC-02447 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 30 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：为什么存在 |
| DESIGN-SEC-02448 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 34 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：负责什么 |
| DESIGN-SEC-02449 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 39 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：不负责什么 |
| DESIGN-SEC-02450 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 44 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：输入 |
| DESIGN-SEC-02451 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 49 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：authoritative state / refs |
| DESIGN-SEC-02452 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 54 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02453 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 58 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02454 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 63 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02455 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 67 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02456 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 71 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：自动推进边界 |
| DESIGN-SEC-02457 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 76 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：人工接管点 |
| DESIGN-SEC-02458 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 80 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-02459 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 84 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些只是局部结果 |
| DESIGN-SEC-02460 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 88 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02461 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 92 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02462 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 96 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02463 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 100 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02464 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 104 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-02465 | DESIGN-DOC-0098 | 06_治理与参考/05_旧实现锚点到新设计文档对照表.md | 108 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-02466 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 3 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-02467 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-02468 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 9 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 通用顺序 |
| DESIGN-SEC-02469 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 27 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. VASP 能力查阅顺序 |
| DESIGN-SEC-02470 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 35 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 4. Gaussian 能力查阅顺序 |
| DESIGN-SEC-02471 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 43 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 5. MD 能力查阅顺序 |
| DESIGN-SEC-02472 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 51 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 6. ML 能力查阅顺序 |
| DESIGN-SEC-02473 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 59 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：为什么存在 |
| DESIGN-SEC-02474 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 63 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：负责什么 |
| DESIGN-SEC-02475 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 68 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：不负责什么 |
| DESIGN-SEC-02476 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 73 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：输入 |
| DESIGN-SEC-02477 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 78 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：authoritative state / refs |
| DESIGN-SEC-02478 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 83 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02479 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 87 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02480 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 92 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02481 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 96 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02482 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 100 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：自动推进边界 |
| DESIGN-SEC-02483 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 105 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：人工接管点 |
| DESIGN-SEC-02484 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 109 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-02485 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 113 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些只是局部结果 |
| DESIGN-SEC-02486 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 117 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02487 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 121 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02488 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 125 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02489 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 129 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02490 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 133 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-02491 | DESIGN-DOC-0099 | 06_治理与参考/06_当前新仓库_旧项目_OSS三方查阅顺序.md | 137 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-02492 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02493 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 推荐顺序 |
| DESIGN-SEC-02494 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 15 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么是这个顺序 |
| DESIGN-SEC-02495 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 23 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-02496 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 27 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-02497 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 31 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-02498 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 36 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-02499 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 41 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-02500 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 45 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-02501 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 50 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02502 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 54 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02503 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 59 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02504 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 63 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02505 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 67 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-02506 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 72 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-02507 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 76 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-02508 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 80 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-02509 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 84 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02510 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 88 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02511 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 92 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02512 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 96 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02513 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 100 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02514 | DESIGN-DOC-0100 | 06_治理与参考/07_当前新仓库按包实施顺序.md | 104 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02515 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02516 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-02517 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-02518 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 14 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-02519 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 18 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-02520 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 23 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-02521 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 29 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-02522 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 33 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-02523 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 38 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02524 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 45 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02525 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 51 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02526 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 57 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02527 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 61 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-02528 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 66 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-02529 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 71 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 与其他层如何协作 |
| DESIGN-SEC-02530 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 77 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些只是局部结果 |
| DESIGN-SEC-02531 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 81 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02532 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 85 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02533 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 91 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02534 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 98 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02535 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 104 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 20. 共性能力四联表 |
| DESIGN-SEC-02536 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 114 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02537 | DESIGN-DOC-0101 | 06_治理与参考/08_共性能力实施来源地图.md | 118 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02538 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02539 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-02540 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 9 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-02541 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 14 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-02542 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 18 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-02543 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 22 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-02544 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 28 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-02545 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 32 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 7. authoritative refs |
| DESIGN-SEC-02546 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 37 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 8. 状态族 |
| DESIGN-SEC-02547 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 44 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02548 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 49 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02549 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 53 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02550 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 57 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 12. 自动推进边界 |
| DESIGN-SEC-02551 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 62 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 13. 人工接管点 |
| DESIGN-SEC-02552 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 66 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 14. 与其他层协作 |
| DESIGN-SEC-02553 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 71 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 15. 局部结果 |
| DESIGN-SEC-02554 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 75 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 16. 不可升级结果 |
| DESIGN-SEC-02555 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 79 | 3 | chem_compute_vasp | record_or_verify_official_oss_reuse_decisions | 17. 适合直接依赖 OSS |
| DESIGN-SEC-02556 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 85 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-02557 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 91 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 19. 必须重新设计 |
| DESIGN-SEC-02558 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 97 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 20. 实施来源表 |
| DESIGN-SEC-02559 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 108 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02560 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 113 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02561 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 117 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02562 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 121 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02563 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 125 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02564 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 129 | 3 | chem_compute_vasp | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02565 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 133 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02566 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 137 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02567 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 141 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02568 | DESIGN-DOC-0102 | 06_治理与参考/09_VASP实施来源地图.md | 145 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02569 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02570 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-02571 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 9 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-02572 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 13 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-02573 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 17 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-02574 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 21 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-02575 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 27 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-02576 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 31 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 7. authoritative refs |
| DESIGN-SEC-02577 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 36 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 8. 状态族 |
| DESIGN-SEC-02578 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 43 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02579 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 48 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02580 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 52 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02581 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 56 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 12. 自动推进边界 |
| DESIGN-SEC-02582 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 61 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 13. 人工接管点 |
| DESIGN-SEC-02583 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 65 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 14. 与其他层协作 |
| DESIGN-SEC-02584 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 69 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 15. 局部结果 |
| DESIGN-SEC-02585 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 73 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 16. 不可升级结果 |
| DESIGN-SEC-02586 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 77 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 17. 适合直接依赖 OSS |
| DESIGN-SEC-02587 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 82 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-02588 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 88 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 19. 必须重新设计 |
| DESIGN-SEC-02589 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 93 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 20. 实施来源表 |
| DESIGN-SEC-02590 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 104 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02591 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 109 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02592 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 113 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02593 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 117 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02594 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 121 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02595 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 125 | 3 | chem_compute_gaussian | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02596 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 129 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02597 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 133 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02598 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 137 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02599 | DESIGN-DOC-0103 | 06_治理与参考/10_Gaussian实施来源地图.md | 141 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02600 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02601 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-02602 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-02603 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-02604 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 17 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-02605 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 21 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-02606 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 27 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-02607 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 31 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative refs |
| DESIGN-SEC-02608 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 36 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 状态族 |
| DESIGN-SEC-02609 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 43 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02610 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 48 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02611 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 52 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02612 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 57 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-02613 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 62 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-02614 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 66 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 与其他层协作 |
| DESIGN-SEC-02615 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 70 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 局部结果 |
| DESIGN-SEC-02616 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 74 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 不可升级结果 |
| DESIGN-SEC-02617 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 78 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 17. 适合直接依赖 OSS |
| DESIGN-SEC-02618 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 84 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-02619 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 91 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 必须重新设计 |
| DESIGN-SEC-02620 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 96 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 20. 实施来源表 |
| DESIGN-SEC-02621 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 107 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-02622 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 112 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02623 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 116 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-02624 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 120 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-02625 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 124 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02626 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 128 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02627 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 132 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02628 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 136 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02629 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 140 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02630 | DESIGN-DOC-0104 | 06_治理与参考/11_MD实施来源地图.md | 144 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02631 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 3 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02632 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 5 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-02633 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 9 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-02634 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 13 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-02635 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 17 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-02636 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 21 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-02637 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 27 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-02638 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 31 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 7. authoritative refs |
| DESIGN-SEC-02639 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 36 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 8. 状态族 |
| DESIGN-SEC-02640 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 43 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02641 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 48 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02642 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 52 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02643 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 58 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 12. 自动推进边界 |
| DESIGN-SEC-02644 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 63 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 13. 人工接管点 |
| DESIGN-SEC-02645 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 67 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 14. 与其他层协作 |
| DESIGN-SEC-02646 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 71 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 15. 局部结果 |
| DESIGN-SEC-02647 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 75 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 16. 不可升级结果 |
| DESIGN-SEC-02648 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 79 | 3 | chem_compute_ml | record_or_verify_official_oss_reuse_decisions | 17. 适合直接依赖 OSS |
| DESIGN-SEC-02649 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 86 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-02650 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 93 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 19. 必须重新设计 |
| DESIGN-SEC-02651 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 98 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 20. 实施来源表 |
| DESIGN-SEC-02652 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 108 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：authoritative state / refs |
| DESIGN-SEC-02653 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 113 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02654 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 117 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：与其他层如何协作 |
| DESIGN-SEC-02655 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 121 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些只是局部结果 |
| DESIGN-SEC-02656 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 125 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02657 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 129 | 3 | chem_compute_ml | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02658 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 133 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02659 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 137 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02660 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 141 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02661 | DESIGN-DOC-0105 | 06_治理与参考/12_ML实施来源地图.md | 145 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02662 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 3 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-02663 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-02664 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 9 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-02665 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 13 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 对照矩阵 |
| DESIGN-SEC-02666 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 28 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 负责什么 |
| DESIGN-SEC-02667 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 32 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 不负责什么 |
| DESIGN-SEC-02668 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 36 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输入 |
| DESIGN-SEC-02669 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 42 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 7. 输出 |
| DESIGN-SEC-02670 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 46 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 8. authoritative state / refs |
| DESIGN-SEC-02671 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 50 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 正式状态族 |
| DESIGN-SEC-02672 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 55 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-02673 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 60 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-02674 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 64 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-02675 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 68 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 自动推进边界 |
| DESIGN-SEC-02676 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 72 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 人工接管点 |
| DESIGN-SEC-02677 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 76 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 哪些只是局部结果 |
| DESIGN-SEC-02678 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 80 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02679 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 84 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-02680 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 88 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-02681 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 92 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02682 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 96 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02683 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 100 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02684 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 104 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-02685 | DESIGN-DOC-0106 | 06_治理与参考/13_新仓库与旧项目capability-slice对照矩阵.md | 108 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-02686 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02687 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-02688 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-02689 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 矩阵 |
| DESIGN-SEC-02690 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 29 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 禁止项 |
| DESIGN-SEC-02691 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 35 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 负责什么 |
| DESIGN-SEC-02692 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 39 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 不负责什么 |
| DESIGN-SEC-02693 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 43 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. 输入 |
| DESIGN-SEC-02694 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 47 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 8. 输出 |
| DESIGN-SEC-02695 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 51 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9. authoritative state / refs |
| DESIGN-SEC-02696 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 56 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 10. 正式状态族 |
| DESIGN-SEC-02697 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 60 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 常见失败面 |
| DESIGN-SEC-02698 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 65 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 12. 恢复面 |
| DESIGN-SEC-02699 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 69 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 13. 审批点 |
| DESIGN-SEC-02700 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 73 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 自动推进边界 |
| DESIGN-SEC-02701 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 77 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 人工接管点 |
| DESIGN-SEC-02702 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 81 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 哪些只是局部结果 |
| DESIGN-SEC-02703 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 85 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 17. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02704 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 89 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-02705 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 94 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-02706 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 98 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02707 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 102 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02708 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 106 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02709 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 110 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02710 | DESIGN-DOC-0107 | 06_治理与参考/14_gate_to_owner_实施矩阵.md | 114 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02711 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-02712 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-02713 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 9 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-02714 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 13 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 矩阵 |
| DESIGN-SEC-02715 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 27 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 禁止项 |
| DESIGN-SEC-02716 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 32 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 负责什么 |
| DESIGN-SEC-02717 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 36 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 不负责什么 |
| DESIGN-SEC-02718 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 40 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. 输入 |
| DESIGN-SEC-02719 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 44 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 8. 输出 |
| DESIGN-SEC-02720 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 48 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 9. authoritative state / refs |
| DESIGN-SEC-02721 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 53 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 10. 正式状态族 |
| DESIGN-SEC-02722 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 57 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 常见失败面 |
| DESIGN-SEC-02723 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 62 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 12. 恢复面 |
| DESIGN-SEC-02724 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 66 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 13. 审批点 |
| DESIGN-SEC-02725 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 70 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 自动推进边界 |
| DESIGN-SEC-02726 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 74 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 人工接管点 |
| DESIGN-SEC-02727 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 78 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些只是局部结果 |
| DESIGN-SEC-02728 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 82 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 17. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02729 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 86 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 18. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-02730 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 91 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-02731 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 95 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02732 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 99 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02733 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 103 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02734 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 107 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-02735 | DESIGN-DOC-0108 | 06_治理与参考/15_test_fixture_evidence落地矩阵.md | 111 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-02736 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 3 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-02737 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-02738 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 9 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-02739 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 13 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 负责什么 |
| DESIGN-SEC-02740 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 17 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 不负责什么 |
| DESIGN-SEC-02741 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 21 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 输入 |
| DESIGN-SEC-02742 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 26 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输出 |
| DESIGN-SEC-02743 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 30 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 7. authoritative state / refs |
| DESIGN-SEC-02744 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 35 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02745 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 39 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 9. 对照表 |
| DESIGN-SEC-02746 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 51 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-02747 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 55 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-02748 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 59 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-02749 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 63 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 自动推进边界 |
| DESIGN-SEC-02750 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 67 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 人工接管点 |
| DESIGN-SEC-02751 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 71 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 哪些只是局部结果 |
| DESIGN-SEC-02752 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 75 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02753 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 79 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-02754 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 83 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：与其他层如何协作 |
| DESIGN-SEC-02755 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 87 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02756 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 91 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02757 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 95 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02758 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 99 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-02759 | DESIGN-DOC-0109 | 06_治理与参考/16_旧项目权威文档到新母本章节映射.md | 103 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-02760 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-02761 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-02762 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 9 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-02763 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 13 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 清单 |
| DESIGN-SEC-02764 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 28 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 负责什么 |
| DESIGN-SEC-02765 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 32 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 不负责什么 |
| DESIGN-SEC-02766 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 36 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输入 |
| DESIGN-SEC-02767 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 40 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. 输出 |
| DESIGN-SEC-02768 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 44 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 8. authoritative state / refs |
| DESIGN-SEC-02769 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 48 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 正式状态族 |
| DESIGN-SEC-02770 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 52 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-02771 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 56 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-02772 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 60 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-02773 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 64 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 自动推进边界 |
| DESIGN-SEC-02774 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 68 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 人工接管点 |
| DESIGN-SEC-02775 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 72 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些只是局部结果 |
| DESIGN-SEC-02776 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 76 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02777 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 80 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-02778 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 84 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-02779 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 88 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02780 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 92 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02781 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 96 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02782 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 100 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-02783 | DESIGN-DOC-0110 | 06_治理与参考/17_按包首个测试与fixture清单.md | 104 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-02784 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02785 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-02786 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-02787 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 19 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-02788 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 27 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-02789 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 34 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-02790 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 40 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-02791 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 46 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-02792 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 57 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02793 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 62 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9. 可用性解释规则 |
| DESIGN-SEC-02794 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 69 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 10. 后续 Codex 查询顺序 |
| DESIGN-SEC-02795 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 79 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 11. 关键能力摘要 |
| DESIGN-SEC-02796 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 89 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 与其他层如何协作 |
| DESIGN-SEC-02797 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 96 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 13. 常见失败面 |
| DESIGN-SEC-02798 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 104 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 14. 恢复面 |
| DESIGN-SEC-02799 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 112 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 15. 审批点 |
| DESIGN-SEC-02800 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 118 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 自动推进边界 |
| DESIGN-SEC-02801 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 124 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 17. 人工接管点 |
| DESIGN-SEC-02802 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 130 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 18. 哪些只是局部结果 |
| DESIGN-SEC-02803 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 139 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02804 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 147 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 20. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02805 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 151 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 21. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02806 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 155 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 22. 哪些地方必须重新设计 |
| DESIGN-SEC-02807 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 159 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02808 | DESIGN-DOC-0111 | 06_治理与参考/18_本机远端工具能力底图_2026-06-22.md | 167 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02809 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 3 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-02810 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 5 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-02811 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 14 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-02812 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 20 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-02813 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 27 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-02814 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 34 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-02815 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 41 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-02816 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 47 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-02817 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 54 | 3 | chem_compute_knowledge | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02818 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 59 | 3 | chem_compute_knowledge | implement_or_verify_user_facing_interface_surface | 9. API 配置 |
| DESIGN-SEC-02819 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 91 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 10. 输入类型边界 |
| DESIGN-SEC-02820 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 100 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 11. Chunk 策略 |
| DESIGN-SEC-02821 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 108 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 12. 检索策略 |
| DESIGN-SEC-02822 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 117 | 3 | chem_compute_knowledge | implement_or_verify_failure_recovery_and_reentry | 13. 常见失败面 |
| DESIGN-SEC-02823 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 126 | 3 | chem_compute_knowledge | implement_or_verify_failure_recovery_and_reentry | 14. 恢复面 |
| DESIGN-SEC-02824 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 133 | 3 | chem_compute_knowledge | implement_or_verify_authorization_and_gate_contracts | 15. 审批点 |
| DESIGN-SEC-02825 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 139 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 16. 自动推进边界 |
| DESIGN-SEC-02826 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 145 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 17. 人工接管点 |
| DESIGN-SEC-02827 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 152 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 18. 哪些只是局部结果 |
| DESIGN-SEC-02828 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 159 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 19. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02829 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 166 | 3 | chem_compute_knowledge | record_or_verify_official_oss_reuse_decisions | 20. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02830 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 171 | 3 | chem_compute_knowledge | map_legacy_behavior_to_current_owner_without_import_bridge | 21. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02831 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 176 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 22. 哪些地方必须重新设计 |
| DESIGN-SEC-02832 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 180 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-02833 | DESIGN-DOC-0112 | 06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md | 189 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-02834 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 3 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 设计 |
| DESIGN-SEC-02835 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 5 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 1. 是什么 |
| DESIGN-SEC-02836 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 9 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 2. 为什么存在 |
| DESIGN-SEC-02837 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 14 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 3. 负责什么 |
| DESIGN-SEC-02838 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 19 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 4. 不负责什么 |
| DESIGN-SEC-02839 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 24 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 5. 输入 |
| DESIGN-SEC-02840 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 28 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 6. 输出 |
| DESIGN-SEC-02841 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 32 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 7. authoritative state / refs |
| DESIGN-SEC-02842 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 36 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02843 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 49 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 常见失败面 |
| DESIGN-SEC-02844 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 54 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 10. 恢复面 |
| DESIGN-SEC-02845 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 58 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 11. 审批点 |
| DESIGN-SEC-02846 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 62 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 12. 自动推进边界 |
| DESIGN-SEC-02847 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 66 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 13. 人工接管点 |
| DESIGN-SEC-02848 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 70 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 14. 与其他层如何协作 |
| DESIGN-SEC-02849 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 76 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 15. 哪些只是局部结果 |
| DESIGN-SEC-02850 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 80 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02851 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 84 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02852 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 88 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02853 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 92 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02854 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 96 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 执行清单 |
| DESIGN-SEC-02855 | DESIGN-DOC-0113 | 07_附录/01_状态族总表.md | 100 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 验收记录 |
| DESIGN-SEC-02856 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02857 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-02858 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-02859 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 14 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-02860 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 19 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-02861 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 24 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-02862 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 30 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-02863 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 35 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-02864 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 39 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02865 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 53 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02866 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 58 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02867 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 63 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02868 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 67 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-02869 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 72 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-02870 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 77 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 与其他层如何协作 |
| DESIGN-SEC-02871 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 83 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些只是局部结果 |
| DESIGN-SEC-02872 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 87 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02873 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 91 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02874 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 95 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02875 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 99 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02876 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 103 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02877 | DESIGN-DOC-0114 | 07_附录/02_高风险动作族总表.md | 107 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02878 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02879 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-02880 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-02881 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 14 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-02882 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 19 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-02883 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 23 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-02884 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 29 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-02885 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 34 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-02886 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 39 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02887 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 54 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02888 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 59 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02889 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 64 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02890 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 69 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-02891 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 74 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-02892 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 78 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 与其他层如何协作 |
| DESIGN-SEC-02893 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 84 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些只是局部结果 |
| DESIGN-SEC-02894 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 88 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02895 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 92 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02896 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 96 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02897 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 100 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02898 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 104 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02899 | DESIGN-DOC-0115 | 07_附录/03_证据等级_结果等级_发布资格矩阵.md | 108 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02900 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02901 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. VASP + Gaussian |
| DESIGN-SEC-02902 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 10 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. VASP + MD |
| DESIGN-SEC-02903 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 15 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. Gaussian + MD |
| DESIGN-SEC-02904 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 20 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. ML + 任意计算 |
| DESIGN-SEC-02905 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 25 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-02906 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 29 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-02907 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 33 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-02908 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 38 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-02909 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 43 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-02910 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 48 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-02911 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 52 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-02912 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 57 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-02913 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 61 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-02914 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 65 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-02915 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 70 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-02916 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 74 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-02917 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 78 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-02918 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 82 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-02919 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 86 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02920 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 90 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02921 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 94 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-02922 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 98 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02923 | DESIGN-DOC-0116 | 07_附录/04_跨程序组合任务模板.md | 102 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02924 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-02925 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-02926 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-02927 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-02928 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 18 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-02929 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 22 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-02930 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 28 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-02931 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 32 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-02932 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 37 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02933 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 52 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02934 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 57 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02935 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 61 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-02936 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 65 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-02937 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 69 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-02938 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 74 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 与其他层如何协作 |
| DESIGN-SEC-02939 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 80 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些只是局部结果 |
| DESIGN-SEC-02940 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 84 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02941 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 88 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02942 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 92 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02943 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 96 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02944 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 100 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-02945 | DESIGN-DOC-0117 | 07_附录/05_实施前必查清单.md | 104 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-02946 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 3 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 设计 |
| DESIGN-SEC-02947 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 5 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 1. 是什么 |
| DESIGN-SEC-02948 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 9 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 2. 为什么存在 |
| DESIGN-SEC-02949 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 13 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 3. 负责什么 |
| DESIGN-SEC-02950 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 17 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 4. 不负责什么 |
| DESIGN-SEC-02951 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 21 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 5. 输入 |
| DESIGN-SEC-02952 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 25 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 6. 输出 |
| DESIGN-SEC-02953 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 29 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 7. authoritative state / refs |
| DESIGN-SEC-02954 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 33 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02955 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 46 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 常见失败面 |
| DESIGN-SEC-02956 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 51 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 10. 恢复面 |
| DESIGN-SEC-02957 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 55 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 11. 审批点 |
| DESIGN-SEC-02958 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 59 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 12. 自动推进边界 |
| DESIGN-SEC-02959 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 63 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 13. 人工接管点 |
| DESIGN-SEC-02960 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 67 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 14. 与其他层如何协作 |
| DESIGN-SEC-02961 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 73 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 15. 哪些只是局部结果 |
| DESIGN-SEC-02962 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 77 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02963 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 81 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02964 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 85 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02965 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 89 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02966 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 93 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 执行清单 |
| DESIGN-SEC-02967 | DESIGN-DOC-0118 | 07_附录/06_状态转移矩阵.md | 97 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 验收记录 |
| DESIGN-SEC-02968 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 3 | 2 | cross_package | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-02969 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 5 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 1. 是什么 |
| DESIGN-SEC-02970 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 9 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 2. 为什么存在 |
| DESIGN-SEC-02971 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 13 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 3. 负责什么 |
| DESIGN-SEC-02972 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 18 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 4. 不负责什么 |
| DESIGN-SEC-02973 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 22 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 5. 输入 |
| DESIGN-SEC-02974 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 27 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 6. 输出 |
| DESIGN-SEC-02975 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 32 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 7. authoritative state / refs |
| DESIGN-SEC-02976 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 36 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-02977 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 50 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-02978 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 55 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-02979 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 59 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 审批点 |
| DESIGN-SEC-02980 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 64 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 12. 自动推进边界 |
| DESIGN-SEC-02981 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 68 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 13. 人工接管点 |
| DESIGN-SEC-02982 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 72 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 14. 与其他层如何协作 |
| DESIGN-SEC-02983 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 78 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 15. 哪些只是局部结果 |
| DESIGN-SEC-02984 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 82 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-02985 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 86 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-02986 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 90 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-02987 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 94 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-02988 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 98 | 2 | cross_package | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-02989 | DESIGN-DOC-0119 | 07_附录/07_失败分类与恢复动作总表.md | 102 | 2 | cross_package | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-02990 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 3 | 2 | cross_package | implement_or_verify_authorization_and_gate_contracts | 设计 |
| DESIGN-SEC-02991 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 5 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | ApprovalRequest 模板 |
| DESIGN-SEC-02992 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 20 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | AuthorizationTicket 模板 |
| DESIGN-SEC-02993 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 43 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：是什么 |
| DESIGN-SEC-02994 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 47 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：为什么存在 |
| DESIGN-SEC-02995 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 51 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：负责什么 |
| DESIGN-SEC-02996 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 56 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：不负责什么 |
| DESIGN-SEC-02997 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 61 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：输入 |
| DESIGN-SEC-02998 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 66 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：输出 |
| DESIGN-SEC-02999 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 70 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：authoritative state / refs |
| DESIGN-SEC-03000 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 75 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03001 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 79 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-03002 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 84 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-03003 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 88 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-03004 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 92 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：自动推进边界 |
| DESIGN-SEC-03005 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 97 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：人工接管点 |
| DESIGN-SEC-03006 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 101 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：与其他层如何协作 |
| DESIGN-SEC-03007 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 105 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些只是局部结果 |
| DESIGN-SEC-03008 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 109 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-03009 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 113 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03010 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 117 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03011 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 121 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03012 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 125 | 2 | cross_package | implement_or_verify_authorization_and_gate_contracts | 执行清单 |
| DESIGN-SEC-03013 | DESIGN-DOC-0120 | 07_附录/08_授权与副作用票据模板.md | 129 | 2 | cross_package | implement_or_verify_authorization_and_gate_contracts | 验收记录 |
| DESIGN-SEC-03014 | DESIGN-DOC-0122 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-23.md | 5 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | lmdb 2.2.1 |
| DESIGN-SEC-03015 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 5 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | pyprocar dedicated env |
| DESIGN-SEC-03016 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 13 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | main-python note |
| DESIGN-SEC-03017 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 21 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | MiKTeX |
| DESIGN-SEC-03018 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 27 | 2 | cross_package | implement_or_verify_user_facing_interface_surface | main-python cclib |
| DESIGN-SEC-03019 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 35 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | main-python Open Babel Python binding |
| DESIGN-SEC-03020 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 44 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | yzw-cluster Gaussian utility smoke |
| DESIGN-SEC-03021 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 52 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | main-python Gaussian/QC light helpers |
| DESIGN-SEC-03022 | DESIGN-DOC-0124 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md | 60 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | optking dedicated QC env |
| DESIGN-SEC-03023 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 8 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | How To Use This Document |
| DESIGN-SEC-03024 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 12 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | High-Level Summary |
| DESIGN-SEC-03025 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 25 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Command Entry Points |
| DESIGN-SEC-03026 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 70 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | D Drive Chemistry Tools |
| DESIGN-SEC-03027 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 105 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Python Environments |
| DESIGN-SEC-03028 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 132 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Language Runtimes |
| DESIGN-SEC-03029 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 148 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | WSL Ubuntu |
| DESIGN-SEC-03030 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 171 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Codex Skills, Plugins, MCP, Apps |
| DESIGN-SEC-03031 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 252 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Remote Cluster: yzw-cluster |
| DESIGN-SEC-03032 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 336 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Windows Installed Applications |
| DESIGN-SEC-03033 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 340 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Windows Applications And Non-Registry Entrypoints |
| DESIGN-SEC-03034 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 466 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Known Gaps / Follow-Up Candidates |
| DESIGN-SEC-03035 | DESIGN-DOC-0125 | 07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md | 484 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | Appendix Files |
| DESIGN-SEC-03036 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 3 | 2 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-03037 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 5 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-03038 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 9 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 2. 为什么存在 |
| DESIGN-SEC-03039 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 13 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 3. 负责什么 |
| DESIGN-SEC-03040 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 17 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 4. 不负责什么 |
| DESIGN-SEC-03041 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 21 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 5. 输入 |
| DESIGN-SEC-03042 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 25 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 6. 输出 |
| DESIGN-SEC-03043 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 29 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 7. authoritative state / refs |
| DESIGN-SEC-03044 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 33 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 8. 正式状态族 |
| DESIGN-SEC-03045 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 45 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 9. 常见失败面 |
| DESIGN-SEC-03046 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 49 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 10. 恢复面 |
| DESIGN-SEC-03047 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 53 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 11. 审批点 |
| DESIGN-SEC-03048 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 57 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 12. 自动推进边界 |
| DESIGN-SEC-03049 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 61 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 13. 人工接管点 |
| DESIGN-SEC-03050 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 65 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 14. 与其他层如何协作 |
| DESIGN-SEC-03051 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 69 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 15. 哪些只是局部结果 |
| DESIGN-SEC-03052 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 73 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03053 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 77 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03054 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 81 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03055 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 85 | 3 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-03056 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 89 | 2 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-03057 | DESIGN-DOC-0151 | 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md | 93 | 2 | chem_compute_ops | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-03058 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 3 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 设计 |
| DESIGN-SEC-03059 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 5 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 1. 是什么 |
| DESIGN-SEC-03060 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 9 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 2. 为什么存在 |
| DESIGN-SEC-03061 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 13 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 3. 负责什么 |
| DESIGN-SEC-03062 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 17 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 4. 不负责什么 |
| DESIGN-SEC-03063 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 21 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 5. 输入 |
| DESIGN-SEC-03064 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 25 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 6. 输出 |
| DESIGN-SEC-03065 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 29 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 7. authoritative state / refs |
| DESIGN-SEC-03066 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 33 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03067 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 44 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03068 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 48 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03069 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 52 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03070 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 56 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 12. 自动推进边界 |
| DESIGN-SEC-03071 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 60 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 13. 人工接管点 |
| DESIGN-SEC-03072 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 64 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 14. 与其他层如何协作 |
| DESIGN-SEC-03073 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 68 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 哪些只是局部结果 |
| DESIGN-SEC-03074 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 72 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03075 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 76 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03076 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 80 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03077 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 84 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-03078 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 88 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 执行清单 |
| DESIGN-SEC-03079 | DESIGN-DOC-0152 | 07_附录/10_旧项目功能迁移总表.md | 92 | 2 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 验收记录 |
| DESIGN-SEC-03080 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 3 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 设计 |
| DESIGN-SEC-03081 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 5 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 1. 是什么 |
| DESIGN-SEC-03082 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 9 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 2. 为什么存在 |
| DESIGN-SEC-03083 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 13 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 3. 负责什么 |
| DESIGN-SEC-03084 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 17 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 4. 不负责什么 |
| DESIGN-SEC-03085 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 21 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 5. 输入 |
| DESIGN-SEC-03086 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 25 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 6. 输出 |
| DESIGN-SEC-03087 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 29 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 7. authoritative state / refs |
| DESIGN-SEC-03088 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 33 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03089 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 48 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03090 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 52 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03091 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 56 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03092 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 60 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 12. 自动推进边界 |
| DESIGN-SEC-03093 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 64 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 13. 人工接管点 |
| DESIGN-SEC-03094 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 68 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 14. 与其他层如何协作 |
| DESIGN-SEC-03095 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 73 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 15. 哪些只是局部结果 |
| DESIGN-SEC-03096 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 77 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03097 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 81 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03098 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 85 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03099 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 89 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-03100 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 93 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 执行清单 |
| DESIGN-SEC-03101 | DESIGN-DOC-0153 | 07_附录/11_OSS采用_拒绝_Owner映射矩阵.md | 97 | 2 | cross_package | record_or_verify_official_oss_reuse_decisions | 验收记录 |
| DESIGN-SEC-03102 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 3 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-03103 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 5 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 1. ID 命名规则 |
| DESIGN-SEC-03104 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 23 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 2. 事件命名规则 |
| DESIGN-SEC-03105 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 39 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 3. 回执命名规则 |
| DESIGN-SEC-03106 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 47 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-03107 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 51 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-03108 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 55 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-03109 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 60 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-03110 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 65 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-03111 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 70 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-03112 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 74 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-03113 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 79 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-03114 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 83 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-03115 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 88 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-03116 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 92 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-03117 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 96 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-03118 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 101 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-03119 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 105 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-03120 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 109 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-03121 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 113 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-03122 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 117 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03123 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 121 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03124 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 125 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03125 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 129 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-03126 | DESIGN-DOC-0154 | 07_附录/12_字段模板_状态事件_回执命名规则.md | 133 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-03127 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03128 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 14 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-03129 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 18 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-03130 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 22 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-03131 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 27 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-03132 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 32 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输入 |
| DESIGN-SEC-03133 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 37 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-03134 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 41 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-03135 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 46 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03136 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 50 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-03137 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 55 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-03138 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 59 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-03139 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 63 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-03140 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 68 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-03141 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 72 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03142 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 76 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-03143 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 80 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-03144 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 84 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03145 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 88 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03146 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 92 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03147 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 96 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03148 | DESIGN-DOC-0155 | 07_附录/13_人工接管触发总表.md | 100 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03149 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 3 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 设计 |
| DESIGN-SEC-03150 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 5 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 1. 是什么 |
| DESIGN-SEC-03151 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 9 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 2. 为什么存在 |
| DESIGN-SEC-03152 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 14 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 3. 负责什么 |
| DESIGN-SEC-03153 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 19 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 4. 不负责什么 |
| DESIGN-SEC-03154 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 24 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 5. 输入 |
| DESIGN-SEC-03155 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 29 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 6. 输出 |
| DESIGN-SEC-03156 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 33 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 7. authoritative state / refs |
| DESIGN-SEC-03157 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 37 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03158 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 41 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 状态值 |
| DESIGN-SEC-03159 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 50 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 10. 显示规则 |
| DESIGN-SEC-03160 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 56 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 11. 常见失败面 |
| DESIGN-SEC-03161 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 61 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 12. 恢复面 |
| DESIGN-SEC-03162 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 65 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 13. 审批点 |
| DESIGN-SEC-03163 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 69 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 14. 自动推进边界 |
| DESIGN-SEC-03164 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 73 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 15. 人工接管点 |
| DESIGN-SEC-03165 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 77 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 16. 与其他层如何协作 |
| DESIGN-SEC-03166 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 82 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 17. 哪些只是局部结果 |
| DESIGN-SEC-03167 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 86 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 18. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03168 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 90 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 19. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03169 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 94 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 20. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03170 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 98 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 21. 哪些地方必须重新设计 |
| DESIGN-SEC-03171 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 102 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 执行清单 |
| DESIGN-SEC-03172 | DESIGN-DOC-0156 | 07_附录/14_可选能力参与状态显示规范.md | 106 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 验收记录 |
| DESIGN-SEC-03173 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 3 | 2 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 设计 |
| DESIGN-SEC-03174 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 5 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 主线任务模板 |
| DESIGN-SEC-03175 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 15 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 修复任务模板 |
| DESIGN-SEC-03176 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 29 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：是什么 |
| DESIGN-SEC-03177 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 33 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：为什么存在 |
| DESIGN-SEC-03178 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 37 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：负责什么 |
| DESIGN-SEC-03179 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 42 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：不负责什么 |
| DESIGN-SEC-03180 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 47 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：输入 |
| DESIGN-SEC-03181 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 52 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：输出 |
| DESIGN-SEC-03182 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 56 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：authoritative state / refs |
| DESIGN-SEC-03183 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 61 | 3 | chem_compute_ops | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03184 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 65 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-03185 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 70 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-03186 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 74 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：审批点 |
| DESIGN-SEC-03187 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 78 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：自动推进边界 |
| DESIGN-SEC-03188 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 83 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：人工接管点 |
| DESIGN-SEC-03189 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 87 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：与其他层如何协作 |
| DESIGN-SEC-03190 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 91 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：哪些只是局部结果 |
| DESIGN-SEC-03191 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 95 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-03192 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 99 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03193 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 103 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03194 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 107 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03195 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 111 | 2 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 执行清单 |
| DESIGN-SEC-03196 | DESIGN-DOC-0157 | 07_附录/15_主线任务与修复任务分流模板.md | 115 | 2 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 验收记录 |
| DESIGN-SEC-03197 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 3 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-03198 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 5 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | Mission 模板 |
| DESIGN-SEC-03199 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 15 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | TaskNode 模板 |
| DESIGN-SEC-03200 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 25 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | EvidenceRecord 模板 |
| DESIGN-SEC-03201 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 37 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：是什么 |
| DESIGN-SEC-03202 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 41 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：为什么存在 |
| DESIGN-SEC-03203 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 45 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：负责什么 |
| DESIGN-SEC-03204 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 50 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：不负责什么 |
| DESIGN-SEC-03205 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 55 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：输入 |
| DESIGN-SEC-03206 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 60 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：输出 |
| DESIGN-SEC-03207 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 64 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：authoritative state / refs |
| DESIGN-SEC-03208 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 69 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：正式状态族 |
| DESIGN-SEC-03209 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 73 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：常见失败面 |
| DESIGN-SEC-03210 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 78 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：恢复面 |
| DESIGN-SEC-03211 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 82 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：审批点 |
| DESIGN-SEC-03212 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 86 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：自动推进边界 |
| DESIGN-SEC-03213 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 91 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：人工接管点 |
| DESIGN-SEC-03214 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 95 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-03215 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 99 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些只是局部结果 |
| DESIGN-SEC-03216 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 103 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-03217 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 107 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03218 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 111 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03219 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 115 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03220 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 119 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-03221 | DESIGN-DOC-0158 | 07_附录/16_核心对象最小字段模板.md | 123 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-03222 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 3 | 2 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 设计 |
| DESIGN-SEC-03223 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 5 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 1. Mission 创建请求 |
| DESIGN-SEC-03224 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 17 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 2. Approval 提交请求 |
| DESIGN-SEC-03225 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 27 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 3. Status Projection 响应 |
| DESIGN-SEC-03226 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 38 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：是什么 |
| DESIGN-SEC-03227 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 42 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：为什么存在 |
| DESIGN-SEC-03228 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 46 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：负责什么 |
| DESIGN-SEC-03229 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 51 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：不负责什么 |
| DESIGN-SEC-03230 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 56 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：输入 |
| DESIGN-SEC-03231 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 61 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：输出 |
| DESIGN-SEC-03232 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 65 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：authoritative state / refs |
| DESIGN-SEC-03233 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 70 | 3 | chem_compute_cli | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03234 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 74 | 3 | chem_compute_cli | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-03235 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 79 | 3 | chem_compute_cli | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-03236 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 83 | 3 | chem_compute_cli | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-03237 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 87 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：自动推进边界 |
| DESIGN-SEC-03238 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 92 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：人工接管点 |
| DESIGN-SEC-03239 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 96 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：与其他层如何协作 |
| DESIGN-SEC-03240 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 100 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：哪些只是局部结果 |
| DESIGN-SEC-03241 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 104 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-03242 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 108 | 3 | chem_compute_cli | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03243 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 112 | 3 | chem_compute_cli | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03244 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 116 | 3 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03245 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 120 | 2 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 执行清单 |
| DESIGN-SEC-03246 | DESIGN-DOC-0159 | 07_附录/17_API动作_请求_响应模板.md | 124 | 2 | chem_compute_cli | implement_or_verify_user_facing_interface_surface | 验收记录 |
| DESIGN-SEC-03247 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03248 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. VASP 吸附能场景 |
| DESIGN-SEC-03249 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 21 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. Gaussian 机理场景 |
| DESIGN-SEC-03250 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 37 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. MD 扩散系数场景 |
| DESIGN-SEC-03251 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 51 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. ML 高通量筛选场景 |
| DESIGN-SEC-03252 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 64 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-03253 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 68 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-03254 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 72 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：负责什么 |
| DESIGN-SEC-03255 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 77 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：不负责什么 |
| DESIGN-SEC-03256 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 82 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输入 |
| DESIGN-SEC-03257 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 87 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：输出 |
| DESIGN-SEC-03258 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 91 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-03259 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 96 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03260 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 100 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：常见失败面 |
| DESIGN-SEC-03261 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 105 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 补充：恢复面 |
| DESIGN-SEC-03262 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 109 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：审批点 |
| DESIGN-SEC-03263 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 113 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：自动推进边界 |
| DESIGN-SEC-03264 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 118 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：人工接管点 |
| DESIGN-SEC-03265 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 122 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03266 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 126 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些只是局部结果 |
| DESIGN-SEC-03267 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 130 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些绝不能升级为最终成功 |
| DESIGN-SEC-03268 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 134 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03269 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 138 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03270 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 142 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03271 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 146 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03272 | DESIGN-DOC-0160 | 07_附录/18_典型端到端场景详链.md | 150 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03273 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 3 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 设计 |
| DESIGN-SEC-03274 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 5 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 1. 是什么 |
| DESIGN-SEC-03275 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 9 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 2. 为什么存在 |
| DESIGN-SEC-03276 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 13 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 3. 负责什么 |
| DESIGN-SEC-03277 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 17 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 4. 不负责什么 |
| DESIGN-SEC-03278 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 21 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 5. 输入 |
| DESIGN-SEC-03279 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 25 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 6. 输出 |
| DESIGN-SEC-03280 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 29 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 7. authoritative state / refs |
| DESIGN-SEC-03281 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 33 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 8. 正式状态族 |
| DESIGN-SEC-03282 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 37 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 9. 已有示例 |
| DESIGN-SEC-03283 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 57 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 10. 用途 |
| DESIGN-SEC-03284 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 65 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 11. 常见失败面 |
| DESIGN-SEC-03285 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 69 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 12. 恢复面 |
| DESIGN-SEC-03286 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 73 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 13. 审批点 |
| DESIGN-SEC-03287 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 77 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 14. 自动推进边界 |
| DESIGN-SEC-03288 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 81 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 15. 人工接管点 |
| DESIGN-SEC-03289 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 85 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 16. 哪些只是局部结果 |
| DESIGN-SEC-03290 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 89 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 17. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03291 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 93 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 18. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03292 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 97 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 19. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03293 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 101 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 20. 哪些地方必须重新设计 |
| DESIGN-SEC-03294 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 105 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 补充：与其他层如何协作 |
| DESIGN-SEC-03295 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 109 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 执行清单 |
| DESIGN-SEC-03296 | DESIGN-DOC-0161 | 07_附录/19_示例payload库索引.md | 113 | 2 | cross_package | implement_or_verify_schema_models_and_projection_fields | 验收记录 |
| DESIGN-SEC-03297 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03298 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-03299 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 9 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-03300 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 13 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. ExecutionPackage 示例 |
| DESIGN-SEC-03301 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 41 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. CollectionPackage 示例 |
| DESIGN-SEC-03302 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 64 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 负责什么 |
| DESIGN-SEC-03303 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 68 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 不负责什么 |
| DESIGN-SEC-03304 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 72 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. 输入 |
| DESIGN-SEC-03305 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 76 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 8. 输出 |
| DESIGN-SEC-03306 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 80 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 9. authoritative refs |
| DESIGN-SEC-03307 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 84 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 10. 正式状态族 |
| DESIGN-SEC-03308 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 88 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 常见失败面 |
| DESIGN-SEC-03309 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 92 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 12. 恢复面 |
| DESIGN-SEC-03310 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 96 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 13. 审批点 |
| DESIGN-SEC-03311 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 100 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 自动推进边界 |
| DESIGN-SEC-03312 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 104 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 人工接管点 |
| DESIGN-SEC-03313 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 108 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些只是局部结果 |
| DESIGN-SEC-03314 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 112 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 17. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03315 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 116 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 18. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03316 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 121 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：authoritative state / refs |
| DESIGN-SEC-03317 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 126 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03318 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 130 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03319 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 134 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03320 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 138 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03321 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 142 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03322 | DESIGN-DOC-0162 | 07_附录/20_ExecutionPackage_CollectionPackage示例.md | 146 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03323 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03324 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. EvidencePackage 示例 |
| DESIGN-SEC-03325 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 27 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. ReportPackage 示例 |
| DESIGN-SEC-03326 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 47 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 负责什么 |
| DESIGN-SEC-03327 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 51 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 不负责什么 |
| DESIGN-SEC-03328 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 55 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 输入 |
| DESIGN-SEC-03329 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 59 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输出 |
| DESIGN-SEC-03330 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 63 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. authoritative refs |
| DESIGN-SEC-03331 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 67 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03332 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 71 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03333 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 76 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03334 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 80 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03335 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 84 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 12. 自动推进边界 |
| DESIGN-SEC-03336 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 88 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 人工接管点 |
| DESIGN-SEC-03337 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 92 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 哪些只是局部结果 |
| DESIGN-SEC-03338 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 96 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03339 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 100 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03340 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 105 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03341 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 109 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03342 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 113 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：authoritative state / refs |
| DESIGN-SEC-03343 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 118 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03344 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 122 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03345 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 126 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03346 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 130 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03347 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 134 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03348 | DESIGN-DOC-0163 | 07_附录/21_EvidencePackage_ReportPackage示例.md | 138 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03349 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03350 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. HandoffPackage 示例 |
| DESIGN-SEC-03351 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 24 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. ReviewPackage 示例 |
| DESIGN-SEC-03352 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 43 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. NegativeResultPackage 示例 |
| DESIGN-SEC-03353 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 62 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 负责什么 |
| DESIGN-SEC-03354 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 66 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 不负责什么 |
| DESIGN-SEC-03355 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 70 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输入 |
| DESIGN-SEC-03356 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 74 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. 输出 |
| DESIGN-SEC-03357 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 78 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 8. authoritative refs |
| DESIGN-SEC-03358 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 82 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 正式状态族 |
| DESIGN-SEC-03359 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 86 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-03360 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 92 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-03361 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 96 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-03362 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 100 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 自动推进边界 |
| DESIGN-SEC-03363 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 104 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 人工接管点 |
| DESIGN-SEC-03364 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 108 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些只是局部结果 |
| DESIGN-SEC-03365 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 112 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03366 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 116 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03367 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 121 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03368 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 125 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03369 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 129 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：authoritative state / refs |
| DESIGN-SEC-03370 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 134 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03371 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 138 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03372 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 142 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03373 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 146 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03374 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 150 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03375 | DESIGN-DOC-0164 | 07_附录/22_HandoffPackage_ReviewPackage_NegativeResultPackage示例.md | 154 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03376 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03377 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-03378 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 顺序 |
| DESIGN-SEC-03379 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 29 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-03380 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 33 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-03381 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 37 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-03382 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 42 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-03383 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 46 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative refs |
| DESIGN-SEC-03384 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 51 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03385 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 55 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03386 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 60 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03387 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 64 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03388 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 68 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-03389 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 72 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-03390 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 76 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 哪些只是局部结果 |
| DESIGN-SEC-03391 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 80 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03392 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 84 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03393 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 88 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-03394 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 92 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：authoritative state / refs |
| DESIGN-SEC-03395 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 97 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03396 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 101 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03397 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 105 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03398 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 109 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03399 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 113 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03400 | DESIGN-DOC-0165 | 07_附录/23_按包落地的最小文件先后顺序.md | 117 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03401 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 3 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 设计 |
| DESIGN-SEC-03402 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 5 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 1. 是什么 |
| DESIGN-SEC-03403 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 9 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 2. `mission.planned` 示例 |
| DESIGN-SEC-03404 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 23 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 3. `node.submitted` 示例 |
| DESIGN-SEC-03405 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 38 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 4. `repair.reentry_approved` 示例 |
| DESIGN-SEC-03406 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 53 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 5. 负责什么 |
| DESIGN-SEC-03407 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 57 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 6. 不负责什么 |
| DESIGN-SEC-03408 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 61 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 7. 输入 |
| DESIGN-SEC-03409 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 65 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 输出 |
| DESIGN-SEC-03410 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 69 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. authoritative state / refs |
| DESIGN-SEC-03411 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 73 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 10. 正式状态族 |
| DESIGN-SEC-03412 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 77 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 11. 常见失败面 |
| DESIGN-SEC-03413 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 82 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 12. 恢复面 |
| DESIGN-SEC-03414 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 86 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 13. 审批点 |
| DESIGN-SEC-03415 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 90 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 14. 自动推进边界 |
| DESIGN-SEC-03416 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 94 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 15. 人工接管点 |
| DESIGN-SEC-03417 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 98 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 16. 哪些只是局部结果 |
| DESIGN-SEC-03418 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 102 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 17. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03419 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 106 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 18. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03420 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 111 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：为什么存在 |
| DESIGN-SEC-03421 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 115 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：与其他层如何协作 |
| DESIGN-SEC-03422 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 119 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03423 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 123 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03424 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 127 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03425 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 131 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 执行清单 |
| DESIGN-SEC-03426 | DESIGN-DOC-0166 | 07_附录/24_状态事件示例库.md | 135 | 2 | cross_package | implement_or_verify_state_machine_and_status_events | 验收记录 |
| DESIGN-SEC-03427 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 3 | 2 | cross_package | implement_or_verify_authorization_and_gate_contracts | 设计 |
| DESIGN-SEC-03428 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 5 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 1. `approval denied -> degrade to preview` 示例 |
| DESIGN-SEC-03429 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 18 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 2. `repair reentry approved` 示例 |
| DESIGN-SEC-03430 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 28 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 3. 负责什么 |
| DESIGN-SEC-03431 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 32 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 4. 不负责什么 |
| DESIGN-SEC-03432 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 36 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 5. 输入 |
| DESIGN-SEC-03433 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 40 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 6. 输出 |
| DESIGN-SEC-03434 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 44 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 7. authoritative state / refs |
| DESIGN-SEC-03435 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 49 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03436 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 53 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03437 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 58 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03438 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 62 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03439 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 66 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 自动推进边界 |
| DESIGN-SEC-03440 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 70 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 13. 人工接管点 |
| DESIGN-SEC-03441 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 74 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 14. 哪些只是局部结果 |
| DESIGN-SEC-03442 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 78 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03443 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 82 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03444 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 87 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：是什么 |
| DESIGN-SEC-03445 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 91 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：为什么存在 |
| DESIGN-SEC-03446 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 95 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：与其他层如何协作 |
| DESIGN-SEC-03447 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 99 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03448 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 103 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03449 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 107 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03450 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 111 | 2 | cross_package | implement_or_verify_authorization_and_gate_contracts | 执行清单 |
| DESIGN-SEC-03451 | DESIGN-DOC-0167 | 07_附录/25_审批拒绝_降级_回主线样例库.md | 115 | 2 | cross_package | implement_or_verify_authorization_and_gate_contracts | 验收记录 |
| DESIGN-SEC-03452 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03453 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-03454 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 切片库 |
| DESIGN-SEC-03455 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 18 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-03456 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 22 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-03457 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 26 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-03458 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 30 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-03459 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 34 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-03460 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 38 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03461 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 42 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03462 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 47 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03463 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 51 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03464 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 55 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-03465 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 59 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-03466 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 63 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 哪些只是局部结果 |
| DESIGN-SEC-03467 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 67 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03468 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 71 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03469 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 75 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-03470 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 79 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03471 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 83 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03472 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 87 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03473 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 91 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03474 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 95 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03475 | DESIGN-DOC-0168 | 07_附录/26_按任务族的典型实现切片库.md | 99 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03476 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03477 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-03478 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 模板 |
| DESIGN-SEC-03479 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 26 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-03480 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 30 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-03481 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 34 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-03482 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 41 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-03483 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 45 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-03484 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 49 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03485 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 53 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03486 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 59 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03487 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 63 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03488 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 67 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-03489 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 71 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-03490 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 75 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 哪些只是局部结果 |
| DESIGN-SEC-03491 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 79 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03492 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 83 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03493 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 87 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-03494 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 91 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03495 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 95 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03496 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 99 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03497 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 103 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03498 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 107 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03499 | DESIGN-DOC-0169 | 07_附录/27_实现前证据检查模板.md | 111 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03500 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03501 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. ApprovalDecision 示例 |
| DESIGN-SEC-03502 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 22 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. AuthorizationTicket 示例 |
| DESIGN-SEC-03503 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 46 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 负责什么 |
| DESIGN-SEC-03504 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 50 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 不负责什么 |
| DESIGN-SEC-03505 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 54 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 输入 |
| DESIGN-SEC-03506 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 58 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输出 |
| DESIGN-SEC-03507 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 62 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. authoritative state / refs |
| DESIGN-SEC-03508 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 66 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03509 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 70 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03510 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 75 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03511 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 79 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03512 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 83 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 12. 自动推进边界 |
| DESIGN-SEC-03513 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 87 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 人工接管点 |
| DESIGN-SEC-03514 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 91 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 哪些只是局部结果 |
| DESIGN-SEC-03515 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 95 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03516 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 99 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03517 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 104 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03518 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 108 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03519 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 112 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03520 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 116 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03521 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 120 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03522 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 124 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03523 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 128 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03524 | DESIGN-DOC-0170 | 07_附录/28_ApprovalDecision_AuthorizationTicket示例.md | 132 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03525 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 3 | 2 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03526 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 5 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 1. SourceRoutePackage 示例 |
| DESIGN-SEC-03527 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 19 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 2. KnowledgeBindingPackage 示例 |
| DESIGN-SEC-03528 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 36 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 3. 负责什么 |
| DESIGN-SEC-03529 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 40 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 4. 不负责什么 |
| DESIGN-SEC-03530 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 44 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 5. 输入 |
| DESIGN-SEC-03531 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 48 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 6. 输出 |
| DESIGN-SEC-03532 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 52 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 7. authoritative state / refs |
| DESIGN-SEC-03533 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 56 | 3 | chem_compute_lit/chem_compute_knowledge | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03534 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 60 | 3 | chem_compute_lit/chem_compute_knowledge | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03535 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 65 | 3 | chem_compute_lit/chem_compute_knowledge | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03536 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 69 | 3 | chem_compute_lit/chem_compute_knowledge | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03537 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 73 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 12. 自动推进边界 |
| DESIGN-SEC-03538 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 77 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 13. 人工接管点 |
| DESIGN-SEC-03539 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 81 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 14. 哪些只是局部结果 |
| DESIGN-SEC-03540 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 85 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03541 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 89 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03542 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 94 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03543 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 98 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03544 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 102 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03545 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 106 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03546 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 110 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03547 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 114 | 3 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03548 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 118 | 2 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03549 | DESIGN-DOC-0171 | 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md | 122 | 2 | chem_compute_lit/chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03550 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03551 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. ConversionReceipt 示例 |
| DESIGN-SEC-03552 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 18 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. ReferenceState 示例 |
| DESIGN-SEC-03553 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 34 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. ConsistencyCheck 示例 |
| DESIGN-SEC-03554 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 48 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 负责什么 |
| DESIGN-SEC-03555 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 52 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 不负责什么 |
| DESIGN-SEC-03556 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 56 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输入 |
| DESIGN-SEC-03557 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 60 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. 输出 |
| DESIGN-SEC-03558 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 64 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 8. authoritative state / refs |
| DESIGN-SEC-03559 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 69 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 正式状态族 |
| DESIGN-SEC-03560 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 73 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-03561 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 78 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-03562 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 82 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-03563 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 86 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 自动推进边界 |
| DESIGN-SEC-03564 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 90 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 人工接管点 |
| DESIGN-SEC-03565 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 94 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些只是局部结果 |
| DESIGN-SEC-03566 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 98 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03567 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 102 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03568 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 107 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03569 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 111 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03570 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 115 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03571 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 119 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03572 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 123 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03573 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 127 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03574 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 131 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03575 | DESIGN-DOC-0172 | 07_附录/30_ConversionReceipt_ReferenceState_ConsistencyCheck示例.md | 135 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03576 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03577 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. ReviewDecision 示例 |
| DESIGN-SEC-03578 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 18 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. ReleaseDecision 示例 |
| DESIGN-SEC-03579 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 31 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 负责什么 |
| DESIGN-SEC-03580 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 35 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 不负责什么 |
| DESIGN-SEC-03581 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 39 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 输入 |
| DESIGN-SEC-03582 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 43 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输出 |
| DESIGN-SEC-03583 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 47 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. authoritative state / refs |
| DESIGN-SEC-03584 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 51 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03585 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 55 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03586 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 60 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03587 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 64 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03588 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 68 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 12. 自动推进边界 |
| DESIGN-SEC-03589 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 72 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 人工接管点 |
| DESIGN-SEC-03590 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 76 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 哪些只是局部结果 |
| DESIGN-SEC-03591 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 80 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03592 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 84 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03593 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 89 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03594 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 93 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03595 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 97 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03596 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 101 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03597 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 105 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03598 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 109 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03599 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 113 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03600 | DESIGN-DOC-0173 | 07_附录/31_ReviewDecision_ReleaseDecision示例.md | 117 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03601 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03602 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-03603 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 否决清单 |
| DESIGN-SEC-03604 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 18 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-03605 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 22 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-03606 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 26 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-03607 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 30 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-03608 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 34 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-03609 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 39 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03610 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 43 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03611 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 47 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03612 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 51 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03613 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 55 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-03614 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 59 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-03615 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 63 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 哪些只是局部结果 |
| DESIGN-SEC-03616 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 67 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03617 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 71 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03618 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 75 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-03619 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 79 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03620 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 83 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03621 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 87 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03622 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 91 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03623 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 95 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03624 | DESIGN-DOC-0174 | 07_附录/32_任务选择与切片否决清单.md | 99 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03625 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03626 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. RepairAdmissionRecord 示例 |
| DESIGN-SEC-03627 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 25 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. CapabilityRestoreDecision 示例 |
| DESIGN-SEC-03628 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 40 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. ReentryDecision 示例 |
| DESIGN-SEC-03629 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 52 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 负责什么 |
| DESIGN-SEC-03630 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 56 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 不负责什么 |
| DESIGN-SEC-03631 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 60 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输入 |
| DESIGN-SEC-03632 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 64 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. 输出 |
| DESIGN-SEC-03633 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 68 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 8. authoritative state / refs |
| DESIGN-SEC-03634 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 72 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 正式状态族 |
| DESIGN-SEC-03635 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 76 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-03636 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 81 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-03637 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 85 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-03638 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 89 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 自动推进边界 |
| DESIGN-SEC-03639 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 93 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 人工接管点 |
| DESIGN-SEC-03640 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 97 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些只是局部结果 |
| DESIGN-SEC-03641 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 101 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03642 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 105 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03643 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 110 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03644 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 114 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03645 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 118 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03646 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 122 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03647 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 126 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03648 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 130 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03649 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 134 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03650 | DESIGN-DOC-0175 | 07_附录/33_RepairAdmission_Reentry_CapabilityRestore示例.md | 138 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03651 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03652 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-03653 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 9 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-03654 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 13 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 反模式与纠偏 |
| DESIGN-SEC-03655 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 24 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 负责什么 |
| DESIGN-SEC-03656 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 28 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 不负责什么 |
| DESIGN-SEC-03657 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 32 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输入 |
| DESIGN-SEC-03658 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 36 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. 输出 |
| DESIGN-SEC-03659 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 40 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 8. authoritative state / refs |
| DESIGN-SEC-03660 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 44 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 正式状态族 |
| DESIGN-SEC-03661 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 48 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-03662 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 52 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-03663 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 56 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-03664 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 60 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 自动推进边界 |
| DESIGN-SEC-03665 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 64 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 人工接管点 |
| DESIGN-SEC-03666 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 68 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些只是局部结果 |
| DESIGN-SEC-03667 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 72 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03668 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 76 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03669 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 80 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03670 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 84 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03671 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 88 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03672 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 92 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03673 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 96 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03674 | DESIGN-DOC-0176 | 07_附录/34_常见错误实现模式与纠偏样例.md | 100 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03675 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 3 | 2 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03676 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 5 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-03677 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 9 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-03678 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 13 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 3. 负责什么 |
| DESIGN-SEC-03679 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 17 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 4. 不负责什么 |
| DESIGN-SEC-03680 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 21 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 5. 输入 |
| DESIGN-SEC-03681 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 25 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 6. 输出 |
| DESIGN-SEC-03682 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 29 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 7. authoritative state / refs |
| DESIGN-SEC-03683 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 33 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03684 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 37 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 9. Mission 示例 |
| DESIGN-SEC-03685 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 48 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 10. TaskGraph / Node 示例 |
| DESIGN-SEC-03686 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 60 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 11. ExecutionPackage 示例 |
| DESIGN-SEC-03687 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 76 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 12. EvidencePackage 示例 |
| DESIGN-SEC-03688 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 98 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 13. ReportPackage 示例 |
| DESIGN-SEC-03689 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 118 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 14. NegativeResult 变体 |
| DESIGN-SEC-03690 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 129 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 15. 常见失败面 |
| DESIGN-SEC-03691 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 134 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 16. 恢复面 |
| DESIGN-SEC-03692 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 139 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 17. 审批点 |
| DESIGN-SEC-03693 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 144 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 18. 自动推进边界 |
| DESIGN-SEC-03694 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 148 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 19. 人工接管点 |
| DESIGN-SEC-03695 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 152 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 20. 哪些只是局部结果 |
| DESIGN-SEC-03696 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 156 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 21. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03697 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 160 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 22. 适合直接依赖 OSS |
| DESIGN-SEC-03698 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 164 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 23. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-03699 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 168 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 24. 哪些地方必须重新设计 |
| DESIGN-SEC-03700 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 172 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03701 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 176 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03702 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 180 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03703 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 184 | 2 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03704 | DESIGN-DOC-0177 | 07_附录/35_VASP吸附能端到端样例包.md | 188 | 2 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03705 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 3 | 2 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03706 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 5 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-03707 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 9 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-03708 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 13 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 3. Mission 示例 |
| DESIGN-SEC-03709 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 24 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 4. TaskGraph / Node 示例 |
| DESIGN-SEC-03710 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 36 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 5. ExecutionPackage 示例 |
| DESIGN-SEC-03711 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 50 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 6. ReviewPackage 示例 |
| DESIGN-SEC-03712 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 71 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 7. ReleaseDecision 变体 |
| DESIGN-SEC-03713 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 84 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 8. 常见失败面 |
| DESIGN-SEC-03714 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 89 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-03715 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 94 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-03716 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 99 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 11. 自动推进边界 |
| DESIGN-SEC-03717 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 103 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 12. 人工接管点 |
| DESIGN-SEC-03718 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 107 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 13. 哪些只是局部结果 |
| DESIGN-SEC-03719 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 111 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 14. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03720 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 115 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 15. 适合直接依赖 OSS |
| DESIGN-SEC-03721 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 119 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 16. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-03722 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 123 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 17. 哪些地方必须重新设计 |
| DESIGN-SEC-03723 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 127 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：负责什么 |
| DESIGN-SEC-03724 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 132 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：不负责什么 |
| DESIGN-SEC-03725 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 137 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：输入 |
| DESIGN-SEC-03726 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 142 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：输出 |
| DESIGN-SEC-03727 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 146 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：authoritative state / refs |
| DESIGN-SEC-03728 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 151 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03729 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 155 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03730 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 159 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03731 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 163 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03732 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 167 | 2 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03733 | DESIGN-DOC-0178 | 07_附录/36_Gaussian机理端到端样例包.md | 171 | 2 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03734 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03735 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-03736 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 9 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-03737 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 13 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. Mission 示例 |
| DESIGN-SEC-03738 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 24 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. ExecutionPackage 示例 |
| DESIGN-SEC-03739 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 38 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. EvidencePackage 示例 |
| DESIGN-SEC-03740 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 56 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. NegativeResult 变体 |
| DESIGN-SEC-03741 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 67 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 7. 常见失败面 |
| DESIGN-SEC-03742 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 72 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 8. 恢复面 |
| DESIGN-SEC-03743 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 77 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 9. 审批点 |
| DESIGN-SEC-03744 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 82 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 10. 自动推进边界 |
| DESIGN-SEC-03745 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 86 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 11. 人工接管点 |
| DESIGN-SEC-03746 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 90 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 12. 哪些只是局部结果 |
| DESIGN-SEC-03747 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 94 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03748 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 98 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 适合直接依赖 OSS |
| DESIGN-SEC-03749 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 102 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-03750 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 106 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些地方必须重新设计 |
| DESIGN-SEC-03751 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 110 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：负责什么 |
| DESIGN-SEC-03752 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 115 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：不负责什么 |
| DESIGN-SEC-03753 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 120 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：输入 |
| DESIGN-SEC-03754 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 125 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：输出 |
| DESIGN-SEC-03755 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 129 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：authoritative state / refs |
| DESIGN-SEC-03756 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 134 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03757 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 138 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03758 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 142 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03759 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 146 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03760 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 150 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03761 | DESIGN-DOC-0179 | 07_附录/37_MD扩散系数端到端样例包.md | 154 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03762 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 3 | 2 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03763 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 5 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 1. 是什么 |
| DESIGN-SEC-03764 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 9 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 2. 为什么存在 |
| DESIGN-SEC-03765 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 13 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 3. ResearchQuestion 示例 |
| DESIGN-SEC-03766 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 20 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 4. EvidencePackage 示例 |
| DESIGN-SEC-03767 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 38 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 5. ActionProposal 示例 |
| DESIGN-SEC-03768 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 47 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 6. HandoffPackage 示例 |
| DESIGN-SEC-03769 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 65 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 7. 常见失败面 |
| DESIGN-SEC-03770 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 70 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 8. 恢复面 |
| DESIGN-SEC-03771 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 75 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 9. 审批点 |
| DESIGN-SEC-03772 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 80 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 10. 自动推进边界 |
| DESIGN-SEC-03773 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 84 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 11. 人工接管点 |
| DESIGN-SEC-03774 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 88 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 12. 哪些只是局部结果 |
| DESIGN-SEC-03775 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 92 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 13. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03776 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 96 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 14. 适合直接依赖 OSS |
| DESIGN-SEC-03777 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 100 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 15. 适合参考旧项目搬运/改写 |
| DESIGN-SEC-03778 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 104 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 16. 哪些地方必须重新设计 |
| DESIGN-SEC-03779 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 108 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：负责什么 |
| DESIGN-SEC-03780 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 113 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：不负责什么 |
| DESIGN-SEC-03781 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 118 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：输入 |
| DESIGN-SEC-03782 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 123 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：输出 |
| DESIGN-SEC-03783 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 127 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：authoritative state / refs |
| DESIGN-SEC-03784 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 132 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 补充：正式状态族 |
| DESIGN-SEC-03785 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 136 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03786 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 140 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03787 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 144 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03788 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 148 | 2 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03789 | DESIGN-DOC-0180 | 07_附录/38_ML筛选与外部评估端到端样例包.md | 152 | 2 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03790 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03791 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-03792 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-03793 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 等级模板 |
| DESIGN-SEC-03794 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 24 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 负责什么 |
| DESIGN-SEC-03795 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 28 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 不负责什么 |
| DESIGN-SEC-03796 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 32 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输入 |
| DESIGN-SEC-03797 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 36 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. 输出 |
| DESIGN-SEC-03798 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 40 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 8. authoritative state / refs |
| DESIGN-SEC-03799 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 44 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 9. 正式状态族 |
| DESIGN-SEC-03800 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 48 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 常见失败面 |
| DESIGN-SEC-03801 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 52 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 恢复面 |
| DESIGN-SEC-03802 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 56 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 12. 审批点 |
| DESIGN-SEC-03803 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 60 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 自动推进边界 |
| DESIGN-SEC-03804 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 64 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 人工接管点 |
| DESIGN-SEC-03805 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 68 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些只是局部结果 |
| DESIGN-SEC-03806 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 72 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03807 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 76 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 17. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03808 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 80 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03809 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 84 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03810 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 88 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03811 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 92 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03812 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 96 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03813 | DESIGN-DOC-0181 | 07_附录/39_结果文案等级与禁止措辞模板.md | 100 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03814 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03815 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 5 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 1. Mission -> Campaign -> TaskGraph 示例 |
| DESIGN-SEC-03816 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 21 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 2. Evidence -> Claim 示例 |
| DESIGN-SEC-03817 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 35 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 负责什么 |
| DESIGN-SEC-03818 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 39 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 不负责什么 |
| DESIGN-SEC-03819 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 43 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 输入 |
| DESIGN-SEC-03820 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 47 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输出 |
| DESIGN-SEC-03821 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 51 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. authoritative state / refs |
| DESIGN-SEC-03822 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 55 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03823 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 59 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03824 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 63 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03825 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 67 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03826 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 71 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 12. 自动推进边界 |
| DESIGN-SEC-03827 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 75 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 人工接管点 |
| DESIGN-SEC-03828 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 79 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 哪些只是局部结果 |
| DESIGN-SEC-03829 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 83 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03830 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 87 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03831 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 91 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03832 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 95 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03833 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 99 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03834 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 103 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03835 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 107 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03836 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 111 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03837 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 115 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03838 | DESIGN-DOC-0182 | 07_附录/40_合法引用关系示例.md | 119 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03839 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03840 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 模板 |
| DESIGN-SEC-03841 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 17 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 负责什么 |
| DESIGN-SEC-03842 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 21 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 不负责什么 |
| DESIGN-SEC-03843 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 25 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 输入 |
| DESIGN-SEC-03844 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 29 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输出 |
| DESIGN-SEC-03845 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 33 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. authoritative state / refs |
| DESIGN-SEC-03846 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 37 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 7. 正式状态族 |
| DESIGN-SEC-03847 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 41 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 8. 常见失败面 |
| DESIGN-SEC-03848 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 45 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 恢复面 |
| DESIGN-SEC-03849 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 49 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 10. 审批点 |
| DESIGN-SEC-03850 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 53 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 11. 自动推进边界 |
| DESIGN-SEC-03851 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 57 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 人工接管点 |
| DESIGN-SEC-03852 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 61 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 哪些只是局部结果 |
| DESIGN-SEC-03853 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 65 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03854 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 69 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 15. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03855 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 74 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：是什么 |
| DESIGN-SEC-03856 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 78 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：为什么存在 |
| DESIGN-SEC-03857 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 82 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：与其他层如何协作 |
| DESIGN-SEC-03858 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 86 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03859 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 90 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03860 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 94 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03861 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 98 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03862 | DESIGN-DOC-0183 | 07_附录/41_negative_result文案与结构模板.md | 102 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03863 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 3 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 设计 |
| DESIGN-SEC-03864 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 5 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 1. MissionProjectionDTO 示例 |
| DESIGN-SEC-03865 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 20 | 3 | cross_package | implement_or_verify_schema_models_and_projection_fields | 2. ReportProjectionDTO 示例 |
| DESIGN-SEC-03866 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 34 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 3. 负责什么 |
| DESIGN-SEC-03867 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 38 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 4. 不负责什么 |
| DESIGN-SEC-03868 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 42 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 5. 输入 |
| DESIGN-SEC-03869 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 47 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 6. 输出 |
| DESIGN-SEC-03870 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 51 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 7. authoritative state / refs |
| DESIGN-SEC-03871 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 56 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03872 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 60 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03873 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 65 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03874 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 69 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03875 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 73 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 12. 自动推进边界 |
| DESIGN-SEC-03876 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 77 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 13. 人工接管点 |
| DESIGN-SEC-03877 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 81 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 14. 哪些只是局部结果 |
| DESIGN-SEC-03878 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 85 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 15. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03879 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 89 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 16. 适合直接依赖 OSS / 旧项目 / 必须重设计 |
| DESIGN-SEC-03880 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 94 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：是什么 |
| DESIGN-SEC-03881 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 98 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：为什么存在 |
| DESIGN-SEC-03882 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 102 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：与其他层如何协作 |
| DESIGN-SEC-03883 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 106 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03884 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 110 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03885 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 114 | 3 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 补充：哪些地方必须重新设计 |
| DESIGN-SEC-03886 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 118 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 执行清单 |
| DESIGN-SEC-03887 | DESIGN-DOC-0184 | 07_附录/42_projection样例与资格标签示例.md | 122 | 2 | cross_package | materialize_or_verify_fixtures_and_example_payloads | 验收记录 |
| DESIGN-SEC-03888 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-03889 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-03890 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-03891 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-03892 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 18 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-03893 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 22 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-03894 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 27 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-03895 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 31 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-03896 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 36 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03897 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 40 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 9. 常见失败面 |
| DESIGN-SEC-03898 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 45 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 10. 恢复面 |
| DESIGN-SEC-03899 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 49 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 11. 审批点 |
| DESIGN-SEC-03900 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 53 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 12. 自动推进边界 |
| DESIGN-SEC-03901 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 57 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 13. 人工接管点 |
| DESIGN-SEC-03902 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 61 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 与其他层如何协作 |
| DESIGN-SEC-03903 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 67 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 哪些只是局部结果 |
| DESIGN-SEC-03904 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 71 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03905 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 75 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 17. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-03906 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 79 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 18. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-03907 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 83 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 19. 哪些地方必须重新设计 |
| DESIGN-SEC-03908 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 87 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 20. 模型映射表 |
| DESIGN-SEC-03909 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 124 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 20B. 科研决策模型硬门禁 |
| DESIGN-SEC-03910 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 131 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-03911 | DESIGN-DOC-0188 | 08_实施规格/02_PYDANTIC_MODEL_MANIFEST.md | 136 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-03912 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 3 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-03913 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 5 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-03914 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 9 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-03915 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 13 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-03916 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 18 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-03917 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 22 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-03918 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 27 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-03919 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 32 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-03920 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 36 | 3 | chem_compute_campaign | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03921 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 41 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-03922 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 46 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-03923 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 230 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-03924 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 234 | 3 | chem_compute_campaign | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-03925 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 238 | 3 | chem_compute_campaign | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-03926 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 242 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-03927 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 246 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-03928 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 250 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-03929 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 254 | 3 | chem_compute_campaign | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-03930 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 258 | 3 | chem_compute_campaign | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-03931 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 262 | 3 | chem_compute_campaign | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-03932 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 266 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-03933 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 270 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-03934 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 274 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-03935 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 280 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-03936 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 284 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03937 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 288 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-03938 | DESIGN-DOC-0190 | 08_实施规格/04_SLICE_CARDS/SLICE-CAMPAIGN-001-mission-service.md | 292 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-03939 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 3 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-03940 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 5 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-03941 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 9 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-03942 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 13 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-03943 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 18 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-03944 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 23 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-03945 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 28 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-03946 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 35 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-03947 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 39 | 3 | chem_compute_core | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03948 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 45 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-03949 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 54 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-03950 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 349 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-03951 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 354 | 3 | chem_compute_core | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-03952 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 358 | 3 | chem_compute_core | record_or_verify_official_oss_reuse_decisions | 12. OSS 参考 |
| DESIGN-SEC-03953 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 362 | 3 | chem_compute_core | materialize_or_verify_fixtures_and_example_payloads | 13. fixture 与测试 |
| DESIGN-SEC-03954 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 367 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 14. 验收命令 |
| DESIGN-SEC-03955 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 371 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 15. 完成定义 |
| DESIGN-SEC-03956 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 377 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 16. 不能升级为什么 |
| DESIGN-SEC-03957 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 381 | 3 | chem_compute_core | implement_or_verify_failure_recovery_and_reentry | 17. 常见失败面 |
| DESIGN-SEC-03958 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 385 | 3 | chem_compute_core | implement_or_verify_failure_recovery_and_reentry | 18. 恢复面 |
| DESIGN-SEC-03959 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 389 | 3 | chem_compute_core | implement_or_verify_authorization_and_gate_contracts | 19. 审批点 |
| DESIGN-SEC-03960 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 393 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 20. 自动推进边界 |
| DESIGN-SEC-03961 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 397 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 21. 人工接管点 |
| DESIGN-SEC-03962 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 401 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 22. 与其他层如何协作 |
| DESIGN-SEC-03963 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 407 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 23. 哪些只是局部结果 |
| DESIGN-SEC-03964 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 411 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 24. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03965 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 415 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-03966 | DESIGN-DOC-0191 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-001-authoritative-state-models.md | 419 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-03967 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 3 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-03968 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 5 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-03969 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 9 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-03970 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 13 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-03971 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 17 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-03972 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 21 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-03973 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 26 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-03974 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 30 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-03975 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 34 | 3 | chem_compute_core | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-03976 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 41 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-03977 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 48 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-03978 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 282 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-03979 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 286 | 3 | chem_compute_core | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-03980 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 290 | 3 | chem_compute_core | record_or_verify_official_oss_reuse_decisions | 12. OSS 参考 |
| DESIGN-SEC-03981 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 294 | 3 | chem_compute_core | materialize_or_verify_fixtures_and_example_payloads | 13. fixture 与测试 |
| DESIGN-SEC-03982 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 299 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 14. 验收命令 |
| DESIGN-SEC-03983 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 303 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 15. 完成定义 |
| DESIGN-SEC-03984 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 309 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 16. 不能升级为什么 |
| DESIGN-SEC-03985 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 313 | 3 | chem_compute_core | implement_or_verify_failure_recovery_and_reentry | 17. 常见失败面 |
| DESIGN-SEC-03986 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 317 | 3 | chem_compute_core | implement_or_verify_failure_recovery_and_reentry | 18. 恢复面 |
| DESIGN-SEC-03987 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 321 | 3 | chem_compute_core | implement_or_verify_authorization_and_gate_contracts | 19. 审批点 |
| DESIGN-SEC-03988 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 325 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 20. 自动推进边界 |
| DESIGN-SEC-03989 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 329 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 21. 人工接管点 |
| DESIGN-SEC-03990 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 333 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 22. 与其他层如何协作 |
| DESIGN-SEC-03991 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 339 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 23. 哪些只是局部结果 |
| DESIGN-SEC-03992 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 343 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 24. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-03993 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 347 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-03994 | DESIGN-DOC-0192 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-002-authorization-ticket.md | 351 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-03995 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 3 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-03996 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 5 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-03997 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 9 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-03998 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 13 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-03999 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 17 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04000 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 21 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04001 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 26 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04002 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 30 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04003 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 34 | 3 | chem_compute_core | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04004 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 39 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04005 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 45 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04006 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 226 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04007 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 230 | 3 | chem_compute_core | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04008 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 234 | 3 | chem_compute_core | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04009 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 238 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04010 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 242 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04011 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 246 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04012 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 250 | 3 | chem_compute_core | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04013 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 254 | 3 | chem_compute_core | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04014 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 258 | 3 | chem_compute_core | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04015 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 262 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04016 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 266 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04017 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 270 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04018 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 276 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04019 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 280 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04020 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 284 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04021 | DESIGN-DOC-0193 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-003-artifact-provenance-receipt.md | 288 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04022 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 3 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04023 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 5 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 1. 目标与边界 |
| DESIGN-SEC-04024 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 9 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 2. capability 与依赖 |
| DESIGN-SEC-04025 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 17 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 3. 目标文件与符号 |
| DESIGN-SEC-04026 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 68 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 4. 强制裁决规则 |
| DESIGN-SEC-04027 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 78 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 5. 完成标准与验证 |
| DESIGN-SEC-04028 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 87 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 6. 停止条件 |
| DESIGN-SEC-04029 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 94 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04030 | DESIGN-DOC-0194 | 08_实施规格/04_SLICE_CARDS/SLICE-CORE-004-structure-review-contract.md | 101 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04031 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 3 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04032 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 5 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04033 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 9 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04034 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 13 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04035 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 17 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04036 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 21 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04037 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 27 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04038 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 31 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04039 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 35 | 3 | chem_compute_gaussian | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04040 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 39 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04041 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 43 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04042 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 171 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04043 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 175 | 3 | chem_compute_gaussian | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04044 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 178 | 3 | chem_compute_gaussian | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04045 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 182 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04046 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 186 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04047 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 190 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04048 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 194 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04049 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 198 | 3 | chem_compute_gaussian | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04050 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 202 | 3 | chem_compute_gaussian | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04051 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 206 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04052 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 210 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04053 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 214 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04054 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 220 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04055 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 224 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04056 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 228 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04057 | DESIGN-DOC-0195 | 08_实施规格/04_SLICE_CARDS/SLICE-GAUSSIAN-001-route-preview.md | 232 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04058 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 3 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04059 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 5 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04060 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 9 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04061 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 13 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04062 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 18 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04063 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 22 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04064 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 27 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04065 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 31 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04066 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 35 | 3 | chem_compute_knowledge | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04067 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 41 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04068 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 46 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04069 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 221 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04070 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 225 | 3 | chem_compute_knowledge | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04071 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 228 | 3 | chem_compute_knowledge | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04072 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 232 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04073 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 236 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04074 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 240 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04075 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 244 | 3 | chem_compute_knowledge | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04076 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 248 | 3 | chem_compute_knowledge | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04077 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 252 | 3 | chem_compute_knowledge | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04078 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 256 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04079 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 260 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04080 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 264 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04081 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 270 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04082 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 274 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04083 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 278 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04084 | DESIGN-DOC-0196 | 08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md | 282 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04085 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 3 | 2 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04086 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 5 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04087 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 9 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04088 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 13 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04089 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 18 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04090 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 22 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04091 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 27 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04092 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 32 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04093 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 36 | 3 | chem_compute_lit | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04094 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 41 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04095 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 46 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04096 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 225 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04097 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 229 | 3 | chem_compute_lit | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04098 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 233 | 3 | chem_compute_lit | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04099 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 237 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04100 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 241 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04101 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 245 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04102 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 249 | 3 | chem_compute_lit | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04103 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 253 | 3 | chem_compute_lit | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04104 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 257 | 3 | chem_compute_lit | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04105 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 261 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04106 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 265 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04107 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 269 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04108 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 275 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04109 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 279 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04110 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 283 | 2 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04111 | DESIGN-DOC-0197 | 08_实施规格/04_SLICE_CARDS/SLICE-LIT-001-source-route-and-quality-gate.md | 287 | 2 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04112 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 3 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04113 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 5 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04114 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 9 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04115 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 13 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04116 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 17 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04117 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 21 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04118 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 26 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04119 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 30 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04120 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 34 | 3 | chem_compute_md | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04121 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 38 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04122 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 42 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04123 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 168 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04124 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 172 | 3 | chem_compute_md | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04125 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 175 | 3 | chem_compute_md | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04126 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 179 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04127 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 183 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04128 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 187 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04129 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 191 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04130 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 195 | 3 | chem_compute_md | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04131 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 199 | 3 | chem_compute_md | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04132 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 203 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04133 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 207 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04134 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 211 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04135 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 217 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04136 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 221 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04137 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 225 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04138 | DESIGN-DOC-0198 | 08_实施规格/04_SLICE_CARDS/SLICE-MD-001-backend-preview.md | 229 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04139 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 3 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04140 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 5 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04141 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 9 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04142 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 13 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04143 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 17 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04144 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 21 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04145 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 26 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04146 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 30 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04147 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 34 | 3 | chem_compute_ml | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04148 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 38 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04149 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 42 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04150 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 165 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04151 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 169 | 3 | chem_compute_ml | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04152 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 172 | 3 | chem_compute_ml | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04153 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 176 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04154 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 180 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04155 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 184 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04156 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 188 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04157 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 192 | 3 | chem_compute_ml | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04158 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 196 | 3 | chem_compute_ml | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04159 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 200 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04160 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 204 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04161 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 208 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04162 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 214 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04163 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 218 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04164 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 222 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04165 | DESIGN-DOC-0199 | 08_实施规格/04_SLICE_CARDS/SLICE-ML-001-dataset-freeze.md | 226 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04166 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 3 | 2 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04167 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 5 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04168 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 9 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04169 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 13 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04170 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 18 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04171 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 22 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04172 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 27 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04173 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 31 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04174 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 35 | 3 | chem_compute_ops | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04175 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 40 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04176 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 44 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04177 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 282 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04178 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 286 | 3 | chem_compute_ops | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04179 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 290 | 3 | chem_compute_ops | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04180 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 294 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04181 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 298 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04182 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 302 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04183 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 306 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04184 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 310 | 3 | chem_compute_ops | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04185 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 314 | 3 | chem_compute_ops | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04186 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 318 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04187 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 322 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04188 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 326 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04189 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 332 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04190 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 336 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04191 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 340 | 2 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04192 | DESIGN-DOC-0200 | 08_实施规格/04_SLICE_CARDS/SLICE-OPS-001-repair-admission-and-reentry.md | 344 | 2 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04193 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04194 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04195 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 9 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04196 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 13 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04197 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 17 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04198 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 22 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04199 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 26 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04200 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 30 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04201 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 34 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04202 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 38 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04203 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 42 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04204 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 168 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04205 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 172 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04206 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 175 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04207 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 179 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04208 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 183 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04209 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 187 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04210 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 191 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04211 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 195 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04212 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 199 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04213 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 203 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04214 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 207 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04215 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 211 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04216 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 217 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04217 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 221 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04218 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 225 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04219 | DESIGN-DOC-0201 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-001-task-family-intake.md | 229 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04220 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04221 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04222 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 9 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04223 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 13 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04224 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 18 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04225 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 22 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 输入 |
| DESIGN-SEC-04226 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 28 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. 输出 |
| DESIGN-SEC-04227 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 32 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 7. authoritative state / refs |
| DESIGN-SEC-04228 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 36 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04229 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 40 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 9. 必须实现的文件与符号 |
| DESIGN-SEC-04230 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 44 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 9B. 函数签名级实施规格 |
| DESIGN-SEC-04231 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 170 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 10. 禁止动作 |
| DESIGN-SEC-04232 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 174 | 3 | chem_compute_vasp | map_legacy_behavior_to_current_owner_without_import_bridge | 11. 旧项目锚点 |
| DESIGN-SEC-04233 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 177 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 12. fixture 与测试 |
| DESIGN-SEC-04234 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 181 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 13. 验收命令 |
| DESIGN-SEC-04235 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 185 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 14. 完成定义 |
| DESIGN-SEC-04236 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 189 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 15. 不能升级为什么 |
| DESIGN-SEC-04237 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 193 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 16. 常见失败面 |
| DESIGN-SEC-04238 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 197 | 3 | chem_compute_vasp | implement_or_verify_failure_recovery_and_reentry | 17. 恢复面 |
| DESIGN-SEC-04239 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 201 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 18. 审批点 |
| DESIGN-SEC-04240 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 205 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 19. 自动推进边界 |
| DESIGN-SEC-04241 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 209 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 20. 人工接管点 |
| DESIGN-SEC-04242 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 213 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 21. 与其他层如何协作 |
| DESIGN-SEC-04243 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 219 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 22. 哪些只是局部结果 |
| DESIGN-SEC-04244 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 223 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 23. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04245 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 227 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04246 | DESIGN-DOC-0202 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-002-input-preview-compile.md | 231 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04247 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04248 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 目标与边界 |
| DESIGN-SEC-04249 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 9 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. capability 与依赖 |
| DESIGN-SEC-04250 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 18 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 目标文件与符号 |
| DESIGN-SEC-04251 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 58 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 独立性与像素规范 |
| DESIGN-SEC-04252 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 67 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. POTCAR 与手动入口边界 |
| DESIGN-SEC-04253 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 73 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. 完成标准与验证 |
| DESIGN-SEC-04254 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 83 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 7. 停止条件 |
| DESIGN-SEC-04255 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 91 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04256 | DESIGN-DOC-0203 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-003-periodic-structure-dual-render-review.md | 98 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04257 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 3 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04258 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 5 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 目标与边界 |
| DESIGN-SEC-04259 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 9 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. capability 与依赖 |
| DESIGN-SEC-04260 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 17 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 目标文件与符号 |
| DESIGN-SEC-04261 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 47 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 强制控制流 |
| DESIGN-SEC-04262 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 68 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 完成标准与验证 |
| DESIGN-SEC-04263 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 78 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. 停止条件 |
| DESIGN-SEC-04264 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 85 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04265 | DESIGN-DOC-0204 | 08_实施规格/04_SLICE_CARDS/SLICE-VASP-004-submission-control-v3.md | 92 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04266 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-04267 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 使用方式 |
| DESIGN-SEC-04268 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 必须先输出 Implementation Evidence Check |
| DESIGN-SEC-04269 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 32 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. dependency gate |
| DESIGN-SEC-04270 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 41 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. closure gate |
| DESIGN-SEC-04271 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 52 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. mock/dry-run debt gate |
| DESIGN-SEC-04272 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 65 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. forbidden outputs |
| DESIGN-SEC-04273 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 77 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. 目标文件与禁止修改范围 |
| DESIGN-SEC-04274 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 95 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 8. 实施步骤 |
| DESIGN-SEC-04275 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 108 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9. capability promotion 默认规则 |
| DESIGN-SEC-04276 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 112 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-04277 | DESIGN-DOC-0208 | 08_实施规格/08_CODEX_IMPLEMENTATION_PROMPT_TEMPLATE.md | 123 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-04278 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 5 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04279 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 7 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04280 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 11 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04281 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 16 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04282 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 21 | 3 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04283 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 26 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04284 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 32 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04285 | DESIGN-DOC-0209 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CAMPAIGN-001.md | 166 | 2 | chem_compute_campaign | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04286 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 5 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04287 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 7 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04288 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 11 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04289 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 16 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04290 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 21 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04291 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 26 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04292 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 32 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04293 | DESIGN-DOC-0210 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-001.md | 177 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04294 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 5 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04295 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 7 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04296 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 11 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04297 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 16 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04298 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 21 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04299 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 26 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04300 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 32 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04301 | DESIGN-DOC-0211 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-002.md | 166 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04302 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 5 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04303 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 7 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04304 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 11 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04305 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 16 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04306 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 21 | 3 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04307 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 26 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04308 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 32 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04309 | DESIGN-DOC-0212 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-CORE-003.md | 161 | 2 | chem_compute_core | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04310 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 5 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04311 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 7 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04312 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 11 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04313 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 16 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04314 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 21 | 3 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04315 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 26 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04316 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 32 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04317 | DESIGN-DOC-0213 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-GAUSSIAN-001.md | 154 | 2 | chem_compute_gaussian | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04318 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 5 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04319 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 7 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04320 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 11 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04321 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 16 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04322 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 21 | 3 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04323 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 26 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04324 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 32 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04325 | DESIGN-DOC-0214 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md | 160 | 2 | chem_compute_knowledge | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04326 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 5 | 2 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04327 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 7 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04328 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 11 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04329 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 16 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04330 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 21 | 3 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04331 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 26 | 2 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04332 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 32 | 2 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04333 | DESIGN-DOC-0215 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-LIT-001.md | 161 | 2 | chem_compute_lit | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04334 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 5 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04335 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 7 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04336 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 11 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04337 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 16 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04338 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 21 | 3 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04339 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 26 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04340 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 32 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04341 | DESIGN-DOC-0216 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-MD-001.md | 155 | 2 | chem_compute_md | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04342 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 5 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04343 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 7 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04344 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 11 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04345 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 16 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04346 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 21 | 3 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04347 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 26 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04348 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 32 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04349 | DESIGN-DOC-0217 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-ML-001.md | 152 | 2 | chem_compute_ml | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04350 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 5 | 2 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04351 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 7 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04352 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 11 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04353 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 16 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04354 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 21 | 3 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04355 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 26 | 2 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04356 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 32 | 2 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04357 | DESIGN-DOC-0218 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-OPS-001.md | 168 | 2 | chem_compute_ops | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04358 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 5 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04359 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 7 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04360 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 11 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04361 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 16 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04362 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 21 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04363 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 26 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04364 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 32 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04365 | DESIGN-DOC-0219 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md | 153 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04366 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 5 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04367 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 7 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 是什么 |
| DESIGN-SEC-04368 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 11 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 为什么存在 |
| DESIGN-SEC-04369 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 16 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 负责什么 |
| DESIGN-SEC-04370 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 21 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 不负责什么 |
| DESIGN-SEC-04371 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 26 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04372 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 32 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 可复制提示词 |
| DESIGN-SEC-04373 | DESIGN-DOC-0220 | 08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-002.md | 153 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04374 | DESIGN-DOC-0221 | 08_实施规格/09_ENHANCEMENT_RANKING.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-04375 | DESIGN-DOC-0221 | 08_实施规格/09_ENHANCEMENT_RANKING.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 收益排序 |
| DESIGN-SEC-04376 | DESIGN-DOC-0221 | 08_实施规格/09_ENHANCEMENT_RANKING.md | 12 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 新增文件 |
| DESIGN-SEC-04377 | DESIGN-DOC-0221 | 08_实施规格/09_ENHANCEMENT_RANKING.md | 19 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 使用顺序 |
| DESIGN-SEC-04378 | DESIGN-DOC-0221 | 08_实施规格/09_ENHANCEMENT_RANKING.md | 30 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-04379 | DESIGN-DOC-0221 | 08_实施规格/09_ENHANCEMENT_RANKING.md | 38 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-04380 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 17 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04381 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 19 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 问题与目标 |
| DESIGN-SEC-04382 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 31 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. 非目标和科学边界 |
| DESIGN-SEC-04383 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 43 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 已比较路线与正式选择 |
| DESIGN-SEC-04384 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 59 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 设计原则 |
| DESIGN-SEC-04385 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 71 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 总体架构 |
| DESIGN-SEC-04386 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 109 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. Core 通用合同 |
| DESIGN-SEC-04387 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 242 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 7. 哈希链与可重复性 |
| DESIGN-SEC-04388 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 270 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 8. 三解析器一致性协议 |
| DESIGN-SEC-04389 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 289 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 9. 固定双渲染协议 |
| DESIGN-SEC-04390 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 330 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 10. 任务族意图和强制证据 |
| DESIGN-SEC-04391 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 382 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 11. 独立审核代理编排 |
| DESIGN-SEC-04392 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 405 | 3 | chem_compute_vasp | implement_or_verify_state_machine_and_status_events | 12. 确定性 reducer 和失败状态 |
| DESIGN-SEC-04393 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 430 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 13. 手动 MCP 入口 |
| DESIGN-SEC-04394 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 444 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 14. 最终输入审批 V2 |
| DESIGN-SEC-04395 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 458 | 3 | chem_compute_vasp | implement_or_verify_authorization_and_gate_contracts | 15. 强制提交门禁与 TOCTOU |
| DESIGN-SEC-04396 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 495 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 16. 证据存储与运行时新鲜度 |
| DESIGN-SEC-04397 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 511 | 3 | chem_compute_vasp | materialize_or_verify_fixtures_and_example_payloads | 17. 对抗性 fixture 矩阵 |
| DESIGN-SEC-04398 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 575 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 18. 设计项登记表 |
| DESIGN-SEC-04399 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 596 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04400 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 625 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04401 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 627 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | A. 当前设计阶段记录 |
| DESIGN-SEC-04402 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 639 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | B. V1 最终接受条件 |
| DESIGN-SEC-04403 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 656 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | C. 必须保留的未验证风险 |
| DESIGN-SEC-04404 | DESIGN-DOC-0222 | 08_实施规格/10_VASP周期结构强制双渲染审核设计.md | 664 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 参考依据 |
| DESIGN-SEC-04405 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 13 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 设计 |
| DESIGN-SEC-04406 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 15 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 1. 当前事实基线 |
| DESIGN-SEC-04407 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 30 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 2. capability 与 slice 拆分 |
| DESIGN-SEC-04408 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 40 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 3. 依赖图与推进顺序 |
| DESIGN-SEC-04409 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 59 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 4. 预计修改文件 |
| DESIGN-SEC-04410 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 100 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 5. 分阶段详细执行计划 |
| DESIGN-SEC-04411 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 223 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 6. 聚焦测试矩阵 |
| DESIGN-SEC-04412 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 242 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 7. 尚未解决的 P0/P1 风险 |
| DESIGN-SEC-04413 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 260 | 3 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 8. 总停止条件 |
| DESIGN-SEC-04414 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 273 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 执行清单 |
| DESIGN-SEC-04415 | DESIGN-DOC-0223 | 08_实施规格/11_VASP周期结构强制双渲染审核V1详细实施计划.md | 285 | 2 | chem_compute_vasp | implement_or_verify_design_contract_in_owner_package | 验收记录 |
| DESIGN-SEC-04416 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-04417 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-04418 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-04419 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 已包含的封口件 |
| DESIGN-SEC-04420 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 27 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3C. 2026-07-06 规划封口口径 |
| DESIGN-SEC-04421 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 33 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3D. 2026-07-06 快速开工索引口径 |
| DESIGN-SEC-04422 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 42 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3E. VASP 双渲染长设计的查找与存放规则 |
| DESIGN-SEC-04423 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 49 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 3B. 开发前顶层硬门禁 |
| DESIGN-SEC-04424 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 59 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 负责什么 |
| DESIGN-SEC-04425 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 67 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 不负责什么 |
| DESIGN-SEC-04426 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 74 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 自动推进边界 |
| DESIGN-SEC-04427 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 78 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-04428 | DESIGN-DOC-0225 | 08_实施规格/README_实施规格层说明.md | 89 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-04429 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-04430 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-04431 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-04432 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 13 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 同步分级 |
| DESIGN-SEC-04433 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 21 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3A. 触发式维护文件 |
| DESIGN-SEC-04434 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 59 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 最小提交检查 |
| DESIGN-SEC-04435 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 89 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 更新顺序 |
| DESIGN-SEC-04436 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 103 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 禁止的维护写法 |
| DESIGN-SEC-04437 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 114 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-04438 | DESIGN-DOC-0226 | 08_实施规格/VERSION_DRIFT_MAINTENANCE.md | 126 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
| DESIGN-SEC-04439 | DESIGN-DOC-0228 | README_从这里开始.md | 3 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 设计 |
| DESIGN-SEC-04440 | DESIGN-DOC-0228 | README_从这里开始.md | 5 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 1. 是什么 |
| DESIGN-SEC-04441 | DESIGN-DOC-0228 | README_从这里开始.md | 9 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 2. 为什么存在 |
| DESIGN-SEC-04442 | DESIGN-DOC-0228 | README_从这里开始.md | 14 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 3. 负责什么 |
| DESIGN-SEC-04443 | DESIGN-DOC-0228 | README_从这里开始.md | 20 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 4. 不负责什么 |
| DESIGN-SEC-04444 | DESIGN-DOC-0228 | README_从这里开始.md | 26 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 5. 输入 |
| DESIGN-SEC-04445 | DESIGN-DOC-0228 | README_从这里开始.md | 32 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 6. 输出 |
| DESIGN-SEC-04446 | DESIGN-DOC-0228 | README_从这里开始.md | 37 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 7. authoritative state / refs |
| DESIGN-SEC-04447 | DESIGN-DOC-0228 | README_从这里开始.md | 45 | 3 | cross_package | implement_or_verify_state_machine_and_status_events | 8. 正式状态族 |
| DESIGN-SEC-04448 | DESIGN-DOC-0228 | README_从这里开始.md | 50 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9. 建议阅读顺序 |
| DESIGN-SEC-04449 | DESIGN-DOC-0228 | README_从这里开始.md | 72 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9C. 2026-07-06 规划封口优先规则 |
| DESIGN-SEC-04450 | DESIGN-DOC-0228 | README_从这里开始.md | 78 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 9B. 增强后的实施入口 |
| DESIGN-SEC-04451 | DESIGN-DOC-0228 | README_从这里开始.md | 92 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 10. 注意事项 |
| DESIGN-SEC-04452 | DESIGN-DOC-0228 | README_从这里开始.md | 101 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 11. 常见失败面 |
| DESIGN-SEC-04453 | DESIGN-DOC-0228 | README_从这里开始.md | 109 | 3 | cross_package | implement_or_verify_failure_recovery_and_reentry | 12. 恢复面 |
| DESIGN-SEC-04454 | DESIGN-DOC-0228 | README_从这里开始.md | 117 | 3 | cross_package | implement_or_verify_authorization_and_gate_contracts | 13. 审批点 |
| DESIGN-SEC-04455 | DESIGN-DOC-0228 | README_从这里开始.md | 122 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 14. 自动推进边界 |
| DESIGN-SEC-04456 | DESIGN-DOC-0228 | README_从这里开始.md | 131 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 15. 人工接管点 |
| DESIGN-SEC-04457 | DESIGN-DOC-0228 | README_从这里开始.md | 135 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 16. 与其他层如何协作 |
| DESIGN-SEC-04458 | DESIGN-DOC-0228 | README_从这里开始.md | 141 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 17. 哪些只是局部结果 |
| DESIGN-SEC-04459 | DESIGN-DOC-0228 | README_从这里开始.md | 154 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 18. 哪些绝不能升级为最终成功 |
| DESIGN-SEC-04460 | DESIGN-DOC-0228 | README_从这里开始.md | 164 | 3 | cross_package | record_or_verify_official_oss_reuse_decisions | 19. 哪些地方适合直接依赖 OSS |
| DESIGN-SEC-04461 | DESIGN-DOC-0228 | README_从这里开始.md | 168 | 3 | cross_package | map_legacy_behavior_to_current_owner_without_import_bridge | 20. 哪些地方适合参考旧项目搬运/改写 |
| DESIGN-SEC-04462 | DESIGN-DOC-0228 | README_从这里开始.md | 173 | 3 | cross_package | route_design_constraints_to_owned_capability_tasks | 21. 哪些地方必须重新设计 |
| DESIGN-SEC-04463 | DESIGN-DOC-0228 | README_从这里开始.md | 180 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 执行清单 |
| DESIGN-SEC-04464 | DESIGN-DOC-0228 | README_从这里开始.md | 187 | 2 | cross_package | route_design_constraints_to_owned_capability_tasks | 验收记录 |
