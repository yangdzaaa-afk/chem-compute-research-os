# Agent System Completion Queue

This is the detailed claim queue for finishing the production system. It is human-curated by real capability delivery, not mechanically split from design headings.

- Generated: `2026-07-12T21:35:14+08:00`
- Claim unit: `SYS-T####`
- Packages: `20`
- Tasks: `86`
- Available now: `SYS-T0086`

## Claim Rules

- Claim a `SYS-T####` task, not a design section.
- Continue within the same `SYS-P###` package when the next task depends only on the task you just completed and no hard gate is crossed.
- Split immediately at real compute, remote mutation, public contract, scientific default, dependency adoption, authorization/security, or capability promotion gates.
- Do not mark fixture, dry-run, preview, or ledger-only evidence as production completion unless the task acceptance says it is sufficient.

## Package Flow

| Package | Status | Depends On | Parallel With | Owner | Tasks | Source Anchors |
|---|---|---|---|---|---|---|
| SYS-P001 | completed | none | none | cross_package | SYS-T0001<br>SYS-T0002<br>SYS-T0003<br>SYS-T0004 | 01_总系统/01_总系统主骨架.md:15<br>08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml<br>07_附录/18_典型端到端场景详链.md:5 |
| SYS-P002 | completed | SYS-P001 | SYS-P003 | chem_compute_core | SYS-T0005<br>SYS-T0006<br>SYS-T0007<br>SYS-T0008 | 01_总系统/04_核心对象字段字典.md:14<br>01_总系统/06_核心对象合法引用关系矩阵.md:13<br>07_附录/16_核心对象最小字段模板.md:3 |
| SYS-P003 | completed | SYS-P001 | SYS-P002 | chem_compute_core,chem_compute_ops | SYS-T0009<br>SYS-T0010<br>SYS-T0011<br>SYS-T0012 | 03_执行与数据/03_审批_门禁_权限_人工接管.md:14<br>07_附录/08_授权与副作用票据模板.md:3<br>03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3 |
| SYS-P004 | completed | SYS-P002<br>SYS-P003 | SYS-P005 | chem_compute_core,chem_compute_ops | SYS-T0013<br>SYS-T0014<br>SYS-T0015<br>SYS-T0016 | 03_执行与数据/02_结果_证据_历史层.md:14<br>03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3<br>07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3 |
| SYS-P005 | completed | SYS-P002<br>SYS-P003 | SYS-P004 | chem_compute_ops | SYS-T0017<br>SYS-T0018<br>SYS-T0019<br>SYS-T0020 | 03_执行与数据/10_事件总线_队列主题_重放策略.md:14<br>02_控制与编排/07_正式状态机与状态转移规则.md:3<br>07_附录/06_状态转移矩阵.md:3 |
| SYS-P006 | completed | SYS-P004<br>SYS-P005 | SYS-P007 | chem_compute_campaign,chem_compute_knowledge | SYS-T0021<br>SYS-T0022<br>SYS-T0023<br>SYS-T0024 | 02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22<br>02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13<br>01_总系统/07_科研决策核心对象字段字典.md:3 |
| SYS-P007 | completed | SYS-P004 | SYS-P006<br>SYS-P008 | chem_compute_lit,chem_compute_knowledge | SYS-T0025<br>SYS-T0026<br>SYS-T0027<br>SYS-T0028 | 04_共性子程序/01_文献_外部源_知识子程序.md:14<br>04_共性子程序/08_文献_外部源_知识完整任务链.md:3<br>07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3 |
| SYS-P008 | completed | SYS-P004 | SYS-P007 | chem_compute_core | SYS-T0029<br>SYS-T0030<br>SYS-T0031<br>SYS-T0032 | 04_共性子程序/02_结构准备与结构转换子程序.md:14<br>04_共性子程序/03_跨程序组合与参考态校准.md:13<br>04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3 |
| SYS-P009 | completed | SYS-P003<br>SYS-P004<br>SYS-P005 | none | chem_compute_core,chem_compute_ops | SYS-T0033<br>SYS-T0034<br>SYS-T0035<br>SYS-T0036<br>SYS-T0037 | 03_执行与数据/01_执行层.md:14<br>01_总系统/02_长期运行后台系统总流程.md:21<br>03_执行与数据/03_审批_门禁_权限_人工接管.md:14 |
| SYS-P010 | completed | SYS-P008<br>SYS-P009 | SYS-P011<br>SYS-P012<br>SYS-P013 | chem_compute_vasp | SYS-T0038<br>SYS-T0039<br>SYS-T0040<br>SYS-T0041<br>SYS-T0042 | 05_领域子程序/VASP子程序/00_VASP子程序总设计.md:14<br>05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md:5<br>05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md:5<br>07_附录/35_VASP吸附能端到端样例包.md:5 |
| SYS-P011 | completed | SYS-P008<br>SYS-P009 | SYS-P010<br>SYS-P012<br>SYS-P013 | chem_compute_gaussian | SYS-T0043<br>SYS-T0044<br>SYS-T0045<br>SYS-T0046<br>SYS-T0047 | 05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md:9<br>05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md:5<br>05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md:5<br>07_附录/36_Gaussian机理端到端样例包.md:5 |
| SYS-P012 | completed | SYS-P008<br>SYS-P009 | SYS-P010<br>SYS-P011<br>SYS-P013 | chem_compute_md | SYS-T0048<br>SYS-T0049<br>SYS-T0050<br>SYS-T0051<br>SYS-T0052 | 05_领域子程序/MD子程序/00_MD子程序总设计.md:9<br>05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md:5<br>05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md:3<br>07_附录/37_MD扩散系数端到端样例包.md:5 |
| SYS-P013 | completed | SYS-P006<br>SYS-P007<br>SYS-P009 | SYS-P010<br>SYS-P011<br>SYS-P012 | chem_compute_ml | SYS-T0053<br>SYS-T0054<br>SYS-T0055<br>SYS-T0056<br>SYS-T0057 | 05_领域子程序/ML子程序/00_ML子程序总设计.md:13<br>05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md:5<br>07_附录/38_ML筛选与外部评估端到端样例包.md:13 |
| SYS-P014 | completed | SYS-P006<br>SYS-P010<br>SYS-P011<br>SYS-P012<br>SYS-P013 | SYS-P015 | chem_compute_campaign | SYS-T0058<br>SYS-T0059<br>SYS-T0060<br>SYS-T0061 | 01_总系统/01_总系统主骨架.md:15<br>02_控制与编排/06_修复与优化中心.md:3<br>07_附录/18_典型端到端场景详链.md:5 |
| SYS-P015 | completed | SYS-P004<br>SYS-P005 | SYS-P014 | chem_compute_core,chem_compute_ops | SYS-T0062<br>SYS-T0063<br>SYS-T0064<br>SYS-T0065 | 03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md:5<br>docs/14_REAL_COMPUTE_AUTHORIZATION.md<br>03_执行与数据/10_事件总线_队列主题_重放策略.md:14 |
| SYS-P016 | completed | SYS-P010<br>SYS-P011<br>SYS-P012<br>SYS-P013<br>SYS-P015 | SYS-P017 | chem_compute_cli,cross_package | SYS-T0066<br>SYS-T0067<br>SYS-T0068<br>SYS-T0069 | 03_执行与数据/13_chem-compute命令族目标映射.md:14<br>03_执行与数据/04_网页与服务接口层.md:3<br>03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md:3 |
| SYS-P017 | completed | SYS-P004<br>SYS-P016 | SYS-P018 | chem_compute_ops,chem_compute_knowledge | SYS-T0070<br>SYS-T0071<br>SYS-T0072<br>SYS-T0073 | 03_执行与数据/05_报告_展示_结果资格边界.md:3<br>07_附录/39_结果文案等级与禁止措辞模板.md:3<br>07_附录/41_negative_result文案与结构模板.md:3 |
| SYS-P018 | completed | SYS-P010<br>SYS-P011<br>SYS-P012<br>SYS-P013<br>SYS-P017 | SYS-P019 | cross_package | SYS-T0074<br>SYS-T0075<br>SYS-T0076<br>SYS-T0077 | 08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml<br>07_附录/19_示例payload库索引.md:3<br>07_附录/40_合法引用关系示例.md:3 |
| SYS-P019 | completed | SYS-P018 | none | cross_package | SYS-T0078<br>SYS-T0079<br>SYS-T0080<br>SYS-T0081<br>SYS-T0082 | docs/14_REAL_COMPUTE_AUTHORIZATION.md<br>07_附录/35_VASP吸附能端到端样例包.md:5<br>07_附录/36_Gaussian机理端到端样例包.md:5<br>07_附录/37_MD扩散系数端到端样例包.md:5<br>07_附录/38_ML筛选与外部评估端到端样例包.md:13 |
| SYS-P020 | available | SYS-P019 | none | cross_package | SYS-T0083<br>SYS-T0084<br>SYS-T0085<br>SYS-T0086 | docs/execution/CAPABILITY_REGISTRY.md<br>docs/execution/TEST_EVIDENCE.md<br>07_附录/03_证据等级_结果等级_发布资格矩阵.md:3 |

## Detailed Claim Queue

### SYS-P001 - Reality audit and production gap ledger

- Depends on: `none`
- Parallel with: `none`
- Source anchors: `01_总系统/01_总系统主骨架.md:15; 08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml; 07_附录/18_典型端到端场景详链.md:5`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0001 Inventory completed PLAN-B evidence | completed | none | cross_package | Read every completed PLAN-B ledger/test entry and classify its evidence as preview, contract, fixture, local implementation, real validation, or promotion. | docs/execution/TASK_LOG.md<br>docs/execution/TEST_EVIDENCE.md<br>docs/execution/PR_LEDGER.md | Every PLAN-B001..PLAN-B016 row has a maturity classification and evidence link. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0002 Create production gap ledger | completed | SYS-T0001 | cross_package | Write the remaining production gaps by capability, explicitly separating system completion work from design coverage closure. | docs/execution/PRODUCTION_GAP_LEDGER.md | Gap ledger lists owner, current maturity, missing production behavior, and next SYS task. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_text_files.py docs\execution\PRODUCTION_GAP_LEDGER.md | none |
| SYS-T0003 Add false-completion guard | completed | SYS-T0002 | cross_package | Extend repository checks so completed PLAN-B batches cannot be used as production-complete evidence. | tools/verify_repo_contracts.py<br>docs/execution/README.md | Contract check fails if system completion plan or queue is absent. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0004 Promote first production task window | completed | SYS-T0003 | cross_package | Open SYS-P002 and SYS-P003 by marking dependency readiness after the production gap ledger is committed. | docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json<br>docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md | Queue has SYS-P002 and SYS-P003 first tasks available, with SYS-P001 completed and linked to commit. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_structured_files.py docs\execution\AGENT_SYSTEM_COMPLETION_QUEUE.json | none |

### SYS-P002 - Production authoritative models and schema governance

- Depends on: `SYS-P001`
- Parallel with: `SYS-P003`
- Source anchors: `01_总系统/04_核心对象字段字典.md:14; 01_总系统/06_核心对象合法引用关系矩阵.md:13; 07_附录/16_核心对象最小字段模板.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0005 Audit current model coverage | completed | SYS-T0004 | chem_compute_core | Map existing model classes to Mission, Campaign, TaskGraph, TaskNode, ExecutionAttempt, Artifact, EvidencePackage, and ResultPackage requirements. | packages/chem_compute_core/src/chem_compute_core/<br>packages/chem_compute_core/tests/ | Audit identifies implemented, partial, and missing model fields without changing public behavior. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q | none |
| SYS-T0006 Implement schema version registry | completed | SYS-T0005 | chem_compute_core | Add versioned schema identifiers, compatibility metadata, and migration placeholders for shared DTOs. | packages/chem_compute_core/src/chem_compute_core/contracts.py | Tests reject unknown schema versions and accept current registered versions. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q | public_contract_change |
| SYS-T0007 Enforce authoritative reference graph | completed | SYS-T0006 | chem_compute_core | Validate legal references between core objects and reject orphan or cyclic authoritative refs. | packages/chem_compute_core/src/chem_compute_core/ | Invalid reference graph fixtures fail with actionable errors; valid graph round-trips. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q | none |
| SYS-T0008 Add projection-safe serialization | completed | SYS-T0007 | chem_compute_core | Expose stable serialization methods that downstream CLI/API/report surfaces can use without leaking internal objects. | packages/chem_compute_core/src/chem_compute_core/ | Serialization tests cover stable fields, hidden internal fields, and backwards-compatible defaults. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q | public_contract_change |

### SYS-P003 - Authorization and side-effect gate enforcement

- Depends on: `SYS-P001`
- Parallel with: `SYS-P002`
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14; 07_附录/08_授权与副作用票据模板.md:3; 03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0009 Audit side-effect entry points | completed | SYS-T0004 | chem_compute_core,chem_compute_ops | Find every CLI, runner, queue, storage, and compute path that can mutate state or consume real resources. | packages/<br>tools/ | Audit lists every side-effect path and its current gate status. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0010 Implement authorization ticket validator | completed | SYS-T0009 | chem_compute_core,chem_compute_ops | Validate purpose, operator, scope, resource budget, allowed commands, expiry, and stop condition before side effects. | packages/chem_compute_core/src/chem_compute_core/authorization.py | Negative tests block missing, expired, wrong-scope, and over-budget tickets. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_authorization_ticket.py -q | authorization_behavior |
| SYS-T0011 Wire gates into runner and storage ports | completed | SYS-T0010 | chem_compute_core,chem_compute_ops | Require authorization before remote runner, queue consumer, database migration, object-store write, or vector-store write. | packages/chem_compute_core/src/chem_compute_core/<br>packages/chem_compute_ops/src/chem_compute_ops/ | Dry-run paths pass; real side-effect paths fail without approved ticket. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests packages/chem_compute_ops/tests -q | authorization_behavior |
| SYS-T0012 Record authorization evidence | completed | SYS-T0011 | chem_compute_core,chem_compute_ops | Emit approval receipts and refusal receipts that downstream reports can cite. | packages/chem_compute_core/src/chem_compute_core/<br>docs/execution/COMPUTE_RUN_REGISTRY.md | Tests assert receipts contain ticket id, denied reason, and authoritative refs. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_authorization_ticket.py -q | none |

### SYS-P004 - Artifact, provenance, and evidence spine

- Depends on: `SYS-P002, SYS-P003`
- Parallel with: `SYS-P005`
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14; 03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3; 07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0013 Audit existing provenance contracts | completed | SYS-T0008<br>SYS-T0012 | chem_compute_core,chem_compute_ops | Map current artifact/provenance/evidence code to required package fields and lineage semantics. | packages/chem_compute_core/src/chem_compute_core/<br>packages/chem_compute_core/tests/ | Audit identifies missing artifact ids, content hashes, lineage links, and evidence levels. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q | none |
| SYS-T0014 Implement content-addressed artifact references | completed | SYS-T0013 | chem_compute_core,chem_compute_ops | Add stable artifact reference objects with hash, media type, logical role, storage location, and producing node. | packages/chem_compute_core/src/chem_compute_core/artifact_provenance.py | Artifact reference tests reject tampered content and missing producer links. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q | public_contract_change |
| SYS-T0015 Build evidence package assembler | completed | SYS-T0014 | chem_compute_core,chem_compute_ops | Assemble inputs, outputs, logs, validation results, source citations, and authorization receipts into evidence packages. | packages/chem_compute_core/src/chem_compute_core/ | Evidence package tests prove every result has traceable inputs and validation status. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q | none |
| SYS-T0016 Expose provenance query helpers | completed | SYS-T0015 | chem_compute_core,chem_compute_ops | Add read-only helpers for CLI/API/report layers to inspect lineage without mutating stores. | packages/chem_compute_core/src/chem_compute_core/<br>packages/chem_compute_ops/src/chem_compute_ops/ | Query tests return lineage graph, missing evidence warnings, and no write side effects. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests packages/chem_compute_ops/tests -q | none |

### SYS-P005 - Lifecycle event bus, replay, and recovery state machine

- Depends on: `SYS-P002, SYS-P003`
- Parallel with: `SYS-P004`
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14; 02_控制与编排/07_正式状态机与状态转移规则.md:3; 07_附录/06_状态转移矩阵.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0017 Audit lifecycle states and events | completed | SYS-T0008<br>SYS-T0012 | chem_compute_ops | Map existing lifecycle events to official state families, failure classes, retry, cancel, and reentry semantics. | packages/chem_compute_core/src/chem_compute_core/lifecycle_events.py<br>packages/chem_compute_ops/src/chem_compute_ops/ | Audit identifies state/event gaps and illegal transitions. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_lifecycle_events.py -q | none |
| SYS-T0018 Implement event envelope and topic policy | completed | SYS-T0017 | chem_compute_ops | Add typed event envelopes, topic names, ordering keys, idempotency keys, and replay metadata. | packages/chem_compute_core/src/chem_compute_core/lifecycle_events.py | Envelope tests reject duplicate, out-of-order, and wrong-topic events. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_lifecycle_events.py -q | public_contract_change |
| SYS-T0019 Implement replay reducer | completed | SYS-T0018 | chem_compute_ops | Rebuild mission/task/attempt state from event streams and detect divergence. | packages/chem_compute_ops/src/chem_compute_ops/event_replay.py | Replay tests reconstruct successful, failed, retried, cancelled, and reentered lifecycles. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ops/tests/test_event_replay.py -q | none |
| SYS-T0020 Wire recovery admission events | completed | SYS-T0019 | chem_compute_ops | Connect failure classification to repair admission, sandbox branch creation, verification, and mainline reentry events. | packages/chem_compute_ops/src/chem_compute_ops/<br>packages/chem_compute_core/src/chem_compute_core/repair_contracts.py | Recovery tests prove failed branches cannot silently become success. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ops/tests packages/chem_compute_core/tests -q | none |

### SYS-P006 - Research decision and TaskGraph compiler

- Depends on: `SYS-P004, SYS-P005`
- Parallel with: `SYS-P007`
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22; 02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13; 01_总系统/07_科研决策核心对象字段字典.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0021 Audit research decision objects | completed | SYS-T0016<br>SYS-T0020 | chem_compute_campaign,chem_compute_knowledge | Compare current ResearchQuestion, ResearchContextPackage, CandidateWorkflowSet, scoring, method, model, and parameter objects against design. | packages/chem_compute_campaign/src/chem_compute_campaign/ | Audit lists missing decision fields, provenance links, and downstream TaskGraph inputs. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests/test_research_decision.py -q | none |
| SYS-T0022 Implement candidate workflow scoring | completed | SYS-T0021 | chem_compute_campaign,chem_compute_knowledge | Produce ranked workflow candidates with explicit scoring factors, evidence references, and rejection reasons. | packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py | Tests prove ranking is deterministic and cites evidence for accepted and rejected routes. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests/test_research_decision.py -q | none |
| SYS-T0023 Compile ResearchDecisionPackage to TaskGraph | completed | SYS-T0022 | chem_compute_campaign,chem_compute_knowledge | Convert selected decisions into executable TaskGraph nodes without bypassing method/model/parameter decisions. | packages/chem_compute_campaign/src/chem_compute_campaign/task_graph.py | TaskGraph compiler tests reject missing decisions and emit typed engine nodes. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests/test_research_decision.py -q | public_contract_change |
| SYS-T0024 Bind research decision evidence | completed | SYS-T0023 | chem_compute_campaign,chem_compute_knowledge | Attach source routes, evidence packages, and claim qualification to the decision package. | packages/chem_compute_campaign/src/chem_compute_campaign/<br>packages/chem_compute_knowledge/src/chem_compute_knowledge/ | Evidence binding tests prove decisions cannot cite uncaptured sources. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests packages/chem_compute_knowledge/tests -q | none |

### SYS-P007 - Knowledge retrieval, source quality, and claim binding

- Depends on: `SYS-P004`
- Parallel with: `SYS-P006, SYS-P008`
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14; 04_共性子程序/08_文献_外部源_知识完整任务链.md:3; 07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0025 Audit provider and source policies | completed | SYS-T0016 | chem_compute_lit,chem_compute_knowledge | Map current literature/source code to primary-source rules, provider auth, source classes, and rejection policy. | packages/chem_compute_lit/src/chem_compute_lit/<br>docs/execution/SOURCE_REGISTRY.md | Audit separates provider gaps from claim-binding gaps. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_lit/tests/test_source_route.py -q | none |
| SYS-T0026 Implement source route package | completed | SYS-T0025 | chem_compute_lit,chem_compute_knowledge | Create source route objects with provider, query, source class, access limits, evidence level, and rejection reason. | packages/chem_compute_lit/src/chem_compute_lit/source_route.py | Tests reject editorials/news as claim evidence unless explicitly scoped as context. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_lit/tests/test_source_route.py -q | none |
| SYS-T0027 Add provider-backed retrieval adapter | completed | SYS-T0026 | chem_compute_lit,chem_compute_knowledge | Add a production-ready retrieval adapter or recorded-fixture adapter with auth-safe configuration and stable result contracts. | packages/chem_compute_lit/src/chem_compute_lit/<br>docs/execution/SOURCE_REGISTRY.md | Provider smoke or recorded-fixture replay returns normalized source records and no secrets. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_lit/tests -q | dependency_or_provider_adoption |
| SYS-T0028 Bind claims to evidence | completed | SYS-T0027 | chem_compute_lit,chem_compute_knowledge | Persist claim drafts, evidence bindings, release eligibility, and negative evidence without overstating result strength. | packages/chem_compute_knowledge/src/chem_compute_knowledge/ | Claim tests prove weak or rejected sources cannot produce publishable claims. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q | none |

### SYS-P008 - Structure preparation, conversion, and reference states

- Depends on: `SYS-P004`
- Parallel with: `SYS-P007`
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14; 04_共性子程序/03_跨程序组合与参考态校准.md:13; 04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0029 Audit structure data flow | completed | SYS-T0016 | chem_compute_core | Map structure object, conversion receipt, topology check, reference state, units, and condition fields to current packages. | packages/chem_compute_core/src/chem_compute_core/<br>packages/chem_compute_vasp/src/chem_compute_vasp/structure_ops.py | Audit lists owner package for each common structure capability. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0030 Implement shared structure model | completed | SYS-T0029 | chem_compute_core | Add shared structure, molecule, topology, unit, and condition objects used by all engine packages. | packages/chem_compute_core/src/chem_compute_core/ | Structure tests cover valid structures, missing coordinates, unit conversion, and serialization. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests -q | public_contract_change |
| SYS-T0031 Implement conversion receipts | completed | SYS-T0030 | chem_compute_core | Create conversion receipts that record input format, output format, tool/profile, warnings, and topology changes. | packages/chem_compute_core/src/chem_compute_core/ | Conversion tests prove warnings are preserved and topology-changing conversions are not silent. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests -q | none |
| SYS-T0032 Implement reference-state consistency checks | completed | SYS-T0031 | chem_compute_core | Validate reference states, units, thermodynamic conditions, and cross-engine consistency before result comparison. | packages/chem_compute_core/src/chem_compute_core/ | Consistency tests reject incompatible units, missing reference states, and mixed-condition comparisons. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests -q | scientific_default_or_method_profile |

### SYS-P009 - Production runner and remote execution ports

- Depends on: `SYS-P003, SYS-P004, SYS-P005`
- Parallel with: `none`
- Source anchors: `03_执行与数据/01_执行层.md:14; 01_总系统/02_长期运行后台系统总流程.md:21; 03_执行与数据/03_审批_门禁_权限_人工接管.md:14`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0033 Audit runner gaps | completed | SYS-T0012<br>SYS-T0016<br>SYS-T0020 | chem_compute_core,chem_compute_ops | Compare local preview execution with required runner ports, SSH/SLURM adapter, queue status, logs, cancellation, and recovery. | packages/chem_compute_core/src/chem_compute_core/<br>packages/chem_compute_ops/src/chem_compute_ops/ | Audit separates fake/local runner gaps from remote execution gaps. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0034 Define runner port contracts | completed | SYS-T0033 | chem_compute_core,chem_compute_ops | Add shared runner request, submit result, queue status, log stream, cancel request, and artifact collection contracts. | packages/chem_compute_core/src/chem_compute_core/ | Runner contract tests cover submit, poll, collect, cancel, timeout, and failure classification. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests -q | public_contract_change |
| SYS-T0035 Implement local fake runner | completed | SYS-T0034 | chem_compute_core,chem_compute_ops | Build deterministic local runner adapter for contract tests and no-side-effect workflows. | packages/chem_compute_ops/src/chem_compute_ops/ | Fake runner tests exercise queue status transitions and log/artifact capture. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ops/tests -q | none |
| SYS-T0036 Implement SSH/SLURM adapter skeleton | completed | SYS-T0035 | chem_compute_core,chem_compute_ops | Add authorized adapter boundary for SSH/SLURM submit, poll, cancel, log collection, and stop condition enforcement. | packages/chem_compute_ops/src/chem_compute_ops/ | Adapter dry-run tests prove no remote command executes without authorization. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ops/tests -q | real_compute_or_remote_mutation |
| SYS-T0037 Record authorized remote smoke path | completed | SYS-T0036 | chem_compute_core,chem_compute_ops | Add compute authorization template and smoke workflow for later real cluster validation without running it unless authorized. | examples/compute_authorizations/<br>docs/execution/COMPUTE_RUN_REGISTRY.md | Smoke plan records purpose, operator, commands, budget, rollback, and expected artifacts. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_text_files.py docs\execution\COMPUTE_RUN_REGISTRY.md | real_compute_or_remote_mutation |

### SYS-P010 - VASP production chain

- Depends on: `SYS-P008, SYS-P009`
- Parallel with: `SYS-P011, SYS-P012, SYS-P013`
- Source anchors: `05_领域子程序/VASP子程序/00_VASP子程序总设计.md:14; 05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md:5; 05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md:5; 07_附录/35_VASP吸附能端到端样例包.md:5`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0038 Audit VASP preview versus production | completed | SYS-T0032<br>SYS-T0037 | chem_compute_vasp | Classify existing VASP task families, structure ops, input preview, parser, recovery, and analysis as preview or production-ready. | packages/chem_compute_vasp/src/chem_compute_vasp/<br>packages/chem_compute_vasp/tests/ | Audit links each VASP gap to a following SYS-T task. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests -q | none |
| SYS-T0039 Implement VASP input renderer | completed | SYS-T0038 | chem_compute_vasp | Render POSCAR/INCAR/KPOINTS/POTCAR manifest from shared structure/reference objects and method profile. | packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py | Renderer tests cover deterministic files, missing POTCAR policy, and scientific profile traceability. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_input_preview_compile.py -q | scientific_default_or_method_profile |
| SYS-T0040 Implement VASP preflight and submit package | completed | SYS-T0039 | chem_compute_vasp | Create preflight checks and runner submit package with resource profile, expected artifacts, and stop conditions. | packages/chem_compute_vasp/src/chem_compute_vasp/preflight.py<br>packages/chem_compute_vasp/src/chem_compute_vasp/execution_preview.py | Preflight rejects incomplete inputs and emits runner-ready package. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_domain_chain_preview.py -q | none |
| SYS-T0041 Implement VASP parser and post-processing | completed | SYS-T0040 | chem_compute_vasp | Parse real OUTCAR/vasprun/CONTCAR-like fixtures, energies, forces, convergence, and adsorption-energy evidence. | packages/chem_compute_vasp/src/chem_compute_vasp/parse.py<br>packages/chem_compute_vasp/src/chem_compute_vasp/analyze.py | Parser tests use realistic output fixtures and bind parsed values to evidence packages. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests -q | none |
| SYS-T0042 Implement VASP recovery policy | completed | SYS-T0041 | chem_compute_vasp | Classify VASP failures and produce safe recovery, restart, static-from-relax, or negative-result decisions. | packages/chem_compute_vasp/src/chem_compute_vasp/recovery.py | Recovery tests cover unconverged, stale static, missing artifact, and queue failure cases. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests -q | none |

### SYS-P011 - Gaussian production chain

- Depends on: `SYS-P008, SYS-P009`
- Parallel with: `SYS-P010, SYS-P012, SYS-P013`
- Source anchors: `05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md:9; 05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md:5; 05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md:5; 07_附录/36_Gaussian机理端到端样例包.md:5`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0043 Audit Gaussian preview versus production | completed | SYS-T0032<br>SYS-T0037 | chem_compute_gaussian | Classify current molecule ops, route compile, input preview, parsing, thermochemistry, and recovery maturity. | packages/chem_compute_gaussian/src/chem_compute_gaussian/<br>packages/chem_compute_gaussian/tests/ | Audit links each Gaussian production gap to a following SYS-T task. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests -q | none |
| SYS-T0044 Implement Gaussian route and input renderer | completed | SYS-T0043 | chem_compute_gaussian | Render route section, charge/multiplicity, constraints, solvent/model chemistry, and resource directives from method profile. | packages/chem_compute_gaussian/src/chem_compute_gaussian/route_compile.py<br>packages/chem_compute_gaussian/src/chem_compute_gaussian/input_preview.py | Renderer tests cover deterministic input files and explicit method profile traceability. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests/test_route_preview.py -q | scientific_default_or_method_profile |
| SYS-T0045 Implement Gaussian preflight and submit package | completed | SYS-T0044 | chem_compute_gaussian | Create preflight checks and runner package for Gaussian jobs with resources, expected logs, checkpoint files, and stop conditions. | packages/chem_compute_gaussian/src/chem_compute_gaussian/preflight.py<br>packages/chem_compute_gaussian/src/chem_compute_gaussian/execution_preview.py | Preflight rejects incomplete molecule/route/resource profiles and emits runner-ready package. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests/test_domain_chain_preview.py -q | none |
| SYS-T0046 Implement Gaussian parser and thermochemistry | completed | SYS-T0045 | chem_compute_gaussian | Parse realistic Gaussian logs, normal termination, frequencies, thermochemistry, imaginary modes, and route metadata. | packages/chem_compute_gaussian/src/chem_compute_gaussian/parse.py<br>packages/chem_compute_gaussian/src/chem_compute_gaussian/thermochemistry.py | Parser tests bind thermochemistry and failure state to evidence packages. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests -q | none |
| SYS-T0047 Implement Gaussian recovery policy | completed | SYS-T0046 | chem_compute_gaussian | Classify SCF, optimization, frequency, memory, walltime, and malformed-output failures into safe recovery or negative-result actions. | packages/chem_compute_gaussian/src/chem_compute_gaussian/recovery.py | Recovery tests cover retryable and non-retryable Gaussian failures. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_gaussian/tests -q | none |

### SYS-P012 - MD production chain

- Depends on: `SYS-P008, SYS-P009`
- Parallel with: `SYS-P010, SYS-P011, SYS-P013`
- Source anchors: `05_领域子程序/MD子程序/00_MD子程序总设计.md:9; 05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md:5; 05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md:3; 07_附录/37_MD扩散系数端到端样例包.md:5`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0048 Audit MD preview versus production | completed | SYS-T0032<br>SYS-T0037 | chem_compute_md | Classify current MD task families, system prep, backend selection, protocol compile, trajectory index, analysis, and recovery maturity. | packages/chem_compute_md/src/chem_compute_md/<br>packages/chem_compute_md/tests/ | Audit links each MD production gap to a following SYS-T task. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_md/tests -q | none |
| SYS-T0049 Implement MD system preparation | completed | SYS-T0048 | chem_compute_md | Prepare topology, coordinates, force-field references, solvent/box, constraints, and validation receipts. | packages/chem_compute_md/src/chem_compute_md/system_prepare.py | System prep tests reject missing topology, incompatible force field, and unsafe defaults. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_md/tests/test_domain_chain_preview.py -q | scientific_default_or_method_profile |
| SYS-T0050 Implement MD protocol and backend package | completed | SYS-T0049 | chem_compute_md | Compile backend-specific protocol and runner package with resources, trajectory expectations, and stop conditions. | packages/chem_compute_md/src/chem_compute_md/backend_select.py<br>packages/chem_compute_md/src/chem_compute_md/protocol_compile.py | Protocol tests emit deterministic backend packages and reject unsupported combinations. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_md/tests/test_backend_preview.py packages/chem_compute_md/tests/test_domain_chain_preview.py -q | none |
| SYS-T0051 Implement trajectory ingest and analysis | completed | SYS-T0050 | chem_compute_md | Ingest trajectory fixtures, compute diffusion/summary metrics, and bind analysis output to evidence. | packages/chem_compute_md/src/chem_compute_md/trajectory_index.py<br>packages/chem_compute_md/src/chem_compute_md/analyze.py | Trajectory fixture tests validate metrics, units, and evidence binding. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_md/tests -q | none |
| SYS-T0052 Implement MD recovery policy | completed | SYS-T0051 | chem_compute_md | Classify unstable simulations, missing trajectory, backend failure, and analysis failure into recovery or negative-result actions. | packages/chem_compute_md/src/chem_compute_md/recovery.py | Recovery tests cover retryable and non-retryable MD failures. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_md/tests -q | none |

### SYS-P013 - ML production chain

- Depends on: `SYS-P006, SYS-P007, SYS-P009`
- Parallel with: `SYS-P010, SYS-P011, SYS-P012`
- Source anchors: `05_领域子程序/ML子程序/00_ML子程序总设计.md:13; 05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md:5; 07_附录/38_ML筛选与外部评估端到端样例包.md:13`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0053 Audit ML preview versus production | completed | SYS-T0024<br>SYS-T0028<br>SYS-T0037 | chem_compute_ml | Classify current dataset, input object, training preview, active learning, analysis, and recovery maturity. | packages/chem_compute_ml/src/chem_compute_ml/<br>packages/chem_compute_ml/tests/ | Audit links each ML production gap to a following SYS-T task. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests -q | none |
| SYS-T0054 Implement dataset and feature freeze | completed | SYS-T0053 | chem_compute_ml | Freeze datasets with source hashes, split strategy, feature recipe, leakage checks, and reproducibility metadata. | packages/chem_compute_ml/src/chem_compute_ml/dataset_ops.py<br>packages/chem_compute_ml/src/chem_compute_ml/input_objects.py | Dataset tests reject leakage, mutable inputs, and missing source evidence. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests/test_dataset_freeze.py -q | scientific_default_or_method_profile |
| SYS-T0055 Implement training and evaluation package | completed | SYS-T0054 | chem_compute_ml | Compile training job, evaluation metrics, resource profile, model output contract, and stop conditions. | packages/chem_compute_ml/src/chem_compute_ml/training_preview.py<br>packages/chem_compute_ml/src/chem_compute_ml/analyze.py | Training package tests produce deterministic small-run contracts and metric evidence. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests/test_domain_chain_preview.py -q | none |
| SYS-T0056 Implement model registry and active learning bridge | completed | SYS-T0055 | chem_compute_ml | Register model cards, training evidence, uncertainty/selection criteria, and active learning task generation. | packages/chem_compute_ml/src/chem_compute_ml/active_learning.py | Active learning tests emit campaign tasks with evidence-bound selection rationale. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests -q | none |
| SYS-T0057 Implement ML recovery policy | completed | SYS-T0056 | chem_compute_ml | Classify failed training, bad metrics, external evaluation failure, and dataset drift into recovery or rejection. | packages/chem_compute_ml/src/chem_compute_ml/recovery.py | Recovery tests cover retryable and non-retryable ML failures. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests -q | none |

### SYS-P014 - Cross-engine campaign orchestration

- Depends on: `SYS-P006, SYS-P010, SYS-P011, SYS-P012, SYS-P013`
- Parallel with: `SYS-P015`
- Source anchors: `01_总系统/01_总系统主骨架.md:15; 02_控制与编排/06_修复与优化中心.md:3; 07_附录/18_典型端到端场景详链.md:5`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0058 Audit campaign orchestration gaps | completed | SYS-T0024<br>SYS-T0042<br>SYS-T0047<br>SYS-T0052<br>SYS-T0057 | chem_compute_campaign | Map current mission service and task graph code to required DAG scheduling, active learning, repair branches, and hypothesis routing. | packages/chem_compute_campaign/src/chem_compute_campaign/<br>packages/chem_compute_campaign/tests/ | Audit links each orchestration gap to a following SYS-T task. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests -q | none |
| SYS-T0059 Implement multi-engine DAG scheduler | completed | SYS-T0058 | chem_compute_campaign | Schedule VASP/Gaussian/MD/ML nodes with dependencies, resource hints, state transitions, and evidence outputs. | packages/chem_compute_campaign/src/chem_compute_campaign/task_graph.py | Scheduler tests prove nodes run only after dependencies and propagate failure states. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests -q | none |
| SYS-T0060 Implement repair branch orchestration | completed | SYS-T0059 | chem_compute_campaign | Create repair branch admission, sandbox execution, verification, and mainline reentry orchestration. | packages/chem_compute_campaign/src/chem_compute_campaign/<br>packages/chem_compute_ops/src/chem_compute_ops/ | Repair orchestration tests prevent unverified branch results from replacing mainline state. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests packages/chem_compute_ops/tests -q | none |
| SYS-T0061 Implement campaign dry-run e2e | completed | SYS-T0060 | chem_compute_campaign | Run a multi-engine campaign dry-run from research decision to engine packages to reportable evidence. | packages/chem_compute_campaign/tests/<br>packages/chem_compute_core/tests/ | End-to-end dry-run test traverses at least two engine families and emits evidence refs. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_campaign/tests -q | none |

### SYS-P015 - Durable storage profiles and migrations

- Depends on: `SYS-P004, SYS-P005`
- Parallel with: `SYS-P014`
- Source anchors: `03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md:5; docs/14_REAL_COMPUTE_AUTHORIZATION.md; 03_执行与数据/10_事件总线_队列主题_重放策略.md:14`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0062 Audit storage boundaries | completed | SYS-T0016<br>SYS-T0020 | chem_compute_core,chem_compute_ops | Map metadata DB, object store, vector index, local dev store, migration, rollback, and authorization boundaries. | docs/execution/SOURCE_REGISTRY.md<br>packages/chem_compute_core/src/chem_compute_core/ | Audit records which storage actions are local-only and which need authorization. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0063 Implement local metadata store profile | completed | SYS-T0062 | chem_compute_core,chem_compute_ops | Add local profile for metadata persistence with migrations, rollback, and replay-safe transaction boundaries. | packages/chem_compute_core/src/chem_compute_core/<br>packages/chem_compute_ops/src/chem_compute_ops/ | Local migration/rollback tests pass without touching shared infrastructure. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests packages/chem_compute_ops/tests -q | database_or_storage_write |
| SYS-T0064 Implement object store abstraction | completed | SYS-T0063 | chem_compute_core,chem_compute_ops | Add object store port for artifact bytes with content hashes, namespace policy, and authorization gate. | packages/chem_compute_core/src/chem_compute_core/ | Object store fake tests prove content hash integrity and denied write behavior. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests -q | database_or_storage_write |
| SYS-T0065 Implement vector index persistence boundary | completed | SYS-T0064 | chem_compute_core,chem_compute_ops | Add vector index write/read boundary for knowledge artifacts with provider registry and no-secret config. | packages/chem_compute_knowledge/src/chem_compute_knowledge/<br>docs/execution/SOURCE_REGISTRY.md | Vector index fake tests prove writes require configured local profile or authorization. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_knowledge/tests -q | database_or_storage_write |

### SYS-P016 - Operator CLI/API workflows

- Depends on: `SYS-P010, SYS-P011, SYS-P012, SYS-P013, SYS-P015`
- Parallel with: `SYS-P017`
- Source anchors: `03_执行与数据/13_chem-compute命令族目标映射.md:14; 03_执行与数据/04_网页与服务接口层.md:3; 03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0066 Audit CLI/API workflow gaps | completed | SYS-T0042<br>SYS-T0047<br>SYS-T0052<br>SYS-T0057<br>SYS-T0065 | chem_compute_cli,cross_package | Map current CLI commands to mission creation, decision review, submit, monitor, evidence inspect, report, and recovery workflows. | packages/chem_compute_cli/src/chem_compute_cli/<br>packages/chem_compute_cli/tests/ | Audit lists missing commands, unsafe shortcuts, and output contract gaps. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_cli/tests -q | none |
| SYS-T0067 Implement mission and decision commands | completed | SYS-T0066 | chem_compute_cli,cross_package | Add CLI/API surfaces for creating missions, reviewing research decisions, and compiling TaskGraphs. | packages/chem_compute_cli/src/chem_compute_cli/main.py | CLI tests cover mission creation and decision review without side effects. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_cli/tests -q | public_contract_change |
| SYS-T0068 Implement submit, monitor, and cancel commands | completed | SYS-T0067 | chem_compute_cli,cross_package | Expose authorized submit, queue monitor, log inspect, cancel, and artifact collect commands. | packages/chem_compute_cli/src/chem_compute_cli/main.py | CLI tests prove submit is denied without authorization and monitor works on fake runner. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_cli/tests -q | authorization_behavior |
| SYS-T0069 Implement evidence and recovery commands | completed | SYS-T0068 | chem_compute_cli,cross_package | Expose evidence inspect, report preview, repair admission, repair verify, and reentry commands. | packages/chem_compute_cli/src/chem_compute_cli/main.py | CLI tests cover evidence refs, negative result, and repair path outputs. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_cli/tests -q | none |

### SYS-P017 - Reports, projections, release decisions, and negative results

- Depends on: `SYS-P004, SYS-P016`
- Parallel with: `SYS-P018`
- Source anchors: `03_执行与数据/05_报告_展示_结果资格边界.md:3; 07_附录/39_结果文案等级与禁止措辞模板.md:3; 07_附录/41_negative_result文案与结构模板.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0070 Audit projection and report gaps | completed | SYS-T0016<br>SYS-T0069 | chem_compute_ops,chem_compute_knowledge | Map current projection/report code to result levels, evidence levels, release decisions, and negative result structures. | packages/chem_compute_ops/src/chem_compute_ops/projection_surface.py<br>packages/chem_compute_knowledge/src/chem_compute_knowledge/ | Audit lists all overclaim risks and missing negative result paths. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ops/tests/test_ops_projection_cli.py -q | none |
| SYS-T0071 Implement release decision gate | completed | SYS-T0070 | chem_compute_ops,chem_compute_knowledge | Decide whether outputs can be draft, internal, publishable, rejected, or negative based on evidence package level. | packages/chem_compute_knowledge/src/chem_compute_knowledge/<br>packages/chem_compute_ops/src/chem_compute_ops/ | Tests prove weak evidence cannot become strong claims. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_knowledge/tests packages/chem_compute_ops/tests -q | none |
| SYS-T0072 Implement negative result surface | completed | SYS-T0071 | chem_compute_ops,chem_compute_knowledge | Represent failed, inconclusive, rejected, and non-promotable results as first-class reportable outputs. | packages/chem_compute_ops/src/chem_compute_ops/projection_surface.py | Negative result tests preserve reason, evidence, and next action. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ops/tests/test_ops_projection_cli.py -q | none |
| SYS-T0073 Implement final report projection | completed | SYS-T0072 | chem_compute_ops,chem_compute_knowledge | Generate report/projection objects with authoritative refs, result wording level, source citations, and prohibited-phrase guard. | packages/chem_compute_ops/src/chem_compute_ops/projection_surface.py | Report tests reject wording that exceeds evidence level. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ops/tests/test_ops_projection_cli.py -q | none |

### SYS-P018 - Production acceptance matrix and regression selectors

- Depends on: `SYS-P010, SYS-P011, SYS-P012, SYS-P013, SYS-P017`
- Parallel with: `SYS-P019`
- Source anchors: `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml; 07_附录/19_示例payload库索引.md:3; 07_附录/40_合法引用关系示例.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0074 Audit acceptance matrix gaps | completed | SYS-T0042<br>SYS-T0047<br>SYS-T0052<br>SYS-T0057<br>SYS-T0073 | cross_package | Map acceptance matrix rows to existing tests, missing selectors, fixture-only evidence, and production validation evidence. | docs/execution/TEST_EVIDENCE.md<br>packages/*/tests/ | Audit lists every missing production selector and every fixture-only selector. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0075 Build acceptance selector tool | completed | SYS-T0074 | cross_package | Add focused acceptance selector command for core, runner, VASP, Gaussian, MD, ML, campaign, CLI, and report paths. | tools/<br>docs/execution/TEST_EVIDENCE.md | Selector lists and executes the intended focused checks without full-suite default. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0076 Complete fixture payload library | completed | SYS-T0075 | cross_package | Ensure e2e payloads cover VASP, Gaussian, MD, ML, campaign, report, negative result, and authorization denial cases. | packages/chem_compute_core/tests/<br>packages/*/tests/fixtures/ | Payload index tests prove every fixture has owner, expected behavior, and evidence level. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_core/tests/test_payload_library_index.py -q | none |
| SYS-T0077 Record acceptance evidence policy | completed | SYS-T0076 | cross_package | Document which selectors are fixture evidence, local smoke, authorized remote smoke, and production promotion evidence. | docs/execution/TEST_EVIDENCE.md<br>docs/execution/CAPABILITY_REGISTRY.md | Ledgers distinguish fixture pass from production promotion. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_text_files.py docs\execution\TEST_EVIDENCE.md docs\execution\CAPABILITY_REGISTRY.md | none |

### SYS-P019 - Authorized real-compute validation wave

- Depends on: `SYS-P018`
- Parallel with: `none`
- Source anchors: `docs/14_REAL_COMPUTE_AUTHORIZATION.md; 07_附录/35_VASP吸附能端到端样例包.md:5; 07_附录/36_Gaussian机理端到端样例包.md:5; 07_附录/37_MD扩散系数端到端样例包.md:5; 07_附录/38_ML筛选与外部评估端到端样例包.md:13`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0078 Prepare real-compute authorization packets | completed | SYS-T0077 | cross_package | Write separate authorization records for VASP, Gaussian, MD, and ML validation with budgets, commands, artifacts, and stop conditions. | examples/compute_authorizations/<br>docs/execution/COMPUTE_RUN_REGISTRY.md | Authorization packets are complete and do not execute jobs. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_text_files.py docs\execution\COMPUTE_RUN_REGISTRY.md | real_compute_or_remote_mutation |
| SYS-T0079 Run authorized VASP validation | completed | SYS-T0078 | cross_package | Submit or dry-run authorized VASP validation according to the authorization record and capture scheduler/artifact evidence. | docs/execution/COMPUTE_RUN_REGISTRY.md<br>packages/chem_compute_vasp/ | Registry records job id, commands, artifacts, outcome, resource usage, and stop condition. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | real_compute_or_remote_mutation |
| SYS-T0080 Run authorized Gaussian validation | completed | SYS-T0079 | cross_package | Submit or dry-run authorized Gaussian validation according to the authorization record and capture scheduler/artifact evidence. | docs/execution/COMPUTE_RUN_REGISTRY.md<br>packages/chem_compute_gaussian/ | Registry records job id, commands, artifacts, outcome, resource usage, and stop condition. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | real_compute_or_remote_mutation |
| SYS-T0081 Run authorized MD validation | completed | SYS-T0080 | cross_package | Submit or dry-run authorized MD validation according to the authorization record and capture scheduler/artifact evidence. | docs/execution/COMPUTE_RUN_REGISTRY.md<br>packages/chem_compute_md/ | Registry records job id, commands, artifacts, outcome, resource usage, and stop condition. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | real_compute_or_remote_mutation |
| SYS-T0082 Run authorized ML validation | completed | SYS-T0081 | cross_package | Run authorized local or remote ML training/evaluation validation and capture model/evidence artifacts. | docs/execution/COMPUTE_RUN_REGISTRY.md<br>packages/chem_compute_ml/ | Registry records run id, commands, artifacts, outcome, resource usage, and stop condition. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | real_compute_or_remote_mutation |

### SYS-P020 - Capability promotion and production readiness closeout

- Depends on: `SYS-P019`
- Parallel with: `none`
- Source anchors: `docs/execution/CAPABILITY_REGISTRY.md; docs/execution/TEST_EVIDENCE.md; 07_附录/03_证据等级_结果等级_发布资格矩阵.md:3`

| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |
|---|---|---|---|---|---|---|---|---|
| SYS-T0083 Audit promotion readiness | completed | SYS-T0082 | cross_package | Compare production validation evidence against capability registry promotion requirements and downstream usability claims. | docs/execution/CAPABILITY_REGISTRY.md<br>docs/execution/TEST_EVIDENCE.md | Audit identifies promotable, blocked, and fixture-only capabilities. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
| SYS-T0084 Promote eligible capabilities | completed | SYS-T0083 | cross_package | Update capability registry, interface/component registries, and ledgers only for capabilities with real evidence. | docs/execution/CAPABILITY_REGISTRY.md<br>docs/execution/INTERFACE_REGISTRY.md<br>docs/execution/COMPONENT_REGISTRY.md | No capability is marked dependable upstream without evidence link. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | capability_promotion |
| SYS-T0085 Write production runbook | completed | SYS-T0084 | cross_package | Document operator workflow for mission creation, authorization, submit, monitor, recovery, report, and shutdown. | docs/execution/PRODUCTION_RUNBOOK.md | Runbook has commands, expected evidence, stop conditions, and rollback notes. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\check_text_files.py docs\execution\PRODUCTION_RUNBOOK.md | none |
| SYS-T0086 Close system completion plan | available | SYS-T0085 | cross_package | Mark all SYS-P/SYS-T work complete only after evidence is recorded and repository contracts pass. | docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.md<br>docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md | Final plan shows no open production tasks and cites commit/evidence for every batch. | B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py | none |
