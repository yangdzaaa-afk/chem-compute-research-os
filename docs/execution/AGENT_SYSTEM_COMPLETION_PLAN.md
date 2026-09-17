# Agent System Completion Plan

This is the human-curated production completion plan. It is not a mechanical split of the 4,398 design sections. The old `AGENT_EXECUTION_PLAN.md` remains a design coverage index: it proves source documents and section anchors are assigned, but it is not proof that the Research OS is production-complete.

Use this file when the goal is to finish the actual system. Each row is a real capability delivery package with dependencies, source design anchors, acceptance evidence, and claim fields for multi-agent work.

The detailed claim queue is `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md` / `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json`. Agents claim `SYS-T####` tasks from that queue. The `SYS-P###` rows below are continuous task packages, not the smallest work unit.

## Current Position

- Design coverage index: `docs/execution/AGENT_EXECUTION_PLAN.md` covers `224` documents and `4,398` section anchors.
- Current implementation evidence: all `86` detailed `SYS-T####` tasks and all `20` `SYS-P###` packages in the system-completion queue are completed with linked evidence and commits through `INIT-0285`.
- Production completion status: complete for the human-curated system-completion queue; bounded evidence ceilings and non-promoted scientific chains remain recorded in the ledgers.
- Main gap: no open `AGENT_SYSTEM_COMPLETION_QUEUE` tasks; blocked scientific-production and release surfaces remain explicitly non-promoted rather than silently upgraded.
- Detailed queue: `86` `SYS-T####` tasks across `20` continuous `SYS-P###` packages.

## How Agents Use This Plan

1. Claim the first `available` or dependency-ready `SYS-T####` task in `AGENT_SYSTEM_COMPLETION_QUEUE` by setting `claimed_by`, `claimed_at`, and status.
2. Read the listed source design anchors before editing.
3. Implement the deliverables as one capability batch unless a hard gate forces a split.
4. Do not mark a batch complete for preview, mock, fixture-only, or ledger-only work unless the acceptance explicitly says that is sufficient.
5. Record validation evidence and update status, completion commit, and remaining risk.

Hard gates still split work: real compute, SSH/SLURM, object-store/database/vector-store writes, public contract changes, dependency adoption, scientific defaults, security/authorization behavior, or capability promotion.

## Status Vocabulary

- `available`: ready for a new agent now.
- `blocked`: waiting for dependencies or authorization.
- `claimed`: actively owned by one agent.
- `completed`: acceptance evidence exists and is linked.
- `split_required`: scope crossed a hard gate and must be split before implementation.

## Human-Curated Batches

| Batch | Status | Depends On | Parallel With | Owner | Real Deliverable | Source Anchors | Acceptance Evidence | Claim |
|---|---|---|---|---|---|---|---|---|
| SYS-P001 | completed | none | none | cross_package | Reality audit that classifies every closed `PLAN-B###` as preview, contract, fixture, local implementation, or production-ready. Produces the gap ledger that prevents false completion claims. | `01_总系统/01_总系统主骨架.md:15`; `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml`; `07_附录/18_典型端到端场景详链.md:5` | New audit file maps all completed batches to maturity levels; contract check fails if production plan is absent. | INIT-0205 |
| SYS-P002 | completed | SYS-P001 | SYS-P003 | chem_compute_core | Production-grade authoritative models, schema/version registry, validation gates, and compatibility rules used by all packages. | `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3` | Model contract tests, invalid-reference tests, migration/version tests, and `tools/verify_repo_contracts.py`. | INIT-0209 |
| SYS-P003 | completed | SYS-P001 | SYS-P002 | chem_compute_core,chem_compute_ops | Enforced authorization, approval, side-effect ticket, and manual-takeover gates across CLI/API/runner entry points. | `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3` | Negative tests prove real side effects are blocked without authorization; approved dry-run path records tickets. | INIT-0213 |
| SYS-P004 | completed | SYS-P002,SYS-P003 | SYS-P005 | chem_compute_core,chem_compute_ops | Durable artifact store, provenance graph, evidence package, and content-addressed artifact references. | `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3` | Round-trip artifact/evidence tests, tamper/lineage tests, and receipt schema checks. | INIT-0217 |
| SYS-P005 | completed | SYS-P002,SYS-P003 | SYS-P004 | chem_compute_ops | Durable event bus, queue topics, lifecycle replay, retry, cancellation, and recovery state transitions. | `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3` | Replay test reconstructs lifecycle from events; failed/retry/cancel paths preserve state invariants. | INIT-0221 |
| SYS-P006 | completed | SYS-P004,SYS-P005 | SYS-P007 | chem_compute_campaign,chem_compute_knowledge | Research question to decision package to TaskGraph path with explicit method/model/parameter decisions. | `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3` | End-to-end local test creates ResearchDecisionPackage and TaskGraph without hand-written shortcuts. | INIT-0225 |
| SYS-P007 | completed | SYS-P004 | SYS-P006,SYS-P008 | chem_compute_lit,chem_compute_knowledge | Real source retrieval adapter, source quality gate, claim binding, citation/evidence persistence, and rejection policy. | `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3` | Provider-backed or recorded-fixture-backed retrieval test; rejected source classes cannot release claims. | INIT-0229 |
| SYS-P008 | completed | SYS-P004 | SYS-P007 | chem_compute_core | Structure preparation, conversion receipts, topology checks, reference-state calibration, units, and consistency checks. | `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3` | Cross-format structure conversion tests, reference-state consistency tests, and invalid topology rejection. | INIT-0233 |
| SYS-P009 | completed | SYS-P003,SYS-P004,SYS-P005 | none | chem_compute_core,chem_compute_ops | Production remote runner abstraction with SSH/SLURM adapter, queue status normalization, log capture, cancellation, and authorization integration. | `03_执行与数据/01_执行层.md:14`; `01_总系统/02_长期运行后台系统总流程.md:21`; `03_执行与数据/03_审批_门禁_权限_人工接管.md:14` | Local fake-runner contract tests plus authorized remote smoke only when compute authorization exists. | INIT-0239 |
| SYS-P010 | completed | SYS-P008,SYS-P009 | SYS-P011,SYS-P012,SYS-P013 | chem_compute_vasp | VASP production chain: task intake, input rendering, preflight, submit package, parser, post-processing, recovery, and result qualification. | `05_领域子程序/VASP子程序/00_VASP子程序总设计.md:14`; `05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md:5`; `05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md:5`; `07_附录/35_VASP吸附能端到端样例包.md:5` | Fixture replay plus authorized VASP smoke or documented blocker; parser and recovery tests use real output shapes. | INIT-0245 |
| SYS-P011 | completed | SYS-P008,SYS-P009 | SYS-P010,SYS-P012,SYS-P013 | chem_compute_gaussian | Gaussian production chain: molecule prep, route compile, input rendering, submit package, parser, thermochemistry, recovery, and qualification. | `05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md:9`; `05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md:5`; `05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md:5`; `07_附录/36_Gaussian机理端到端样例包.md:5` | Fixture replay plus authorized Gaussian smoke or documented blocker; thermochemistry and failure parsing validated. | INIT-0249 |
| SYS-P012 | completed | SYS-P008,SYS-P009 | SYS-P010,SYS-P011,SYS-P013 | chem_compute_md | MD production chain: system prep, backend selection, protocol compile, trajectory ingest, analysis, recovery, and qualification. | `05_领域子程序/MD子程序/00_MD子程序总设计.md:9`; `05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md:5`; `05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md:3`; `07_附录/37_MD扩散系数端到端样例包.md:5` | Trajectory fixture replay plus authorized backend smoke or documented blocker; diffusion/analysis output is evidence-bound. | INIT-0253 |
| SYS-P013 | completed | SYS-P006,SYS-P007,SYS-P009 | SYS-P010,SYS-P011,SYS-P012 | chem_compute_ml | ML production chain: dataset freeze, feature generation, training/evaluation job, model registry, active learning bridge, and external evaluation. | `05_领域子程序/ML子程序/00_ML子程序总设计.md:13`; `05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md:5`; `07_附录/38_ML筛选与外部评估端到端样例包.md:13` | Deterministic dataset/model tests plus authorized training or small local training smoke; model card/evidence package emitted. | INIT-0257 |
| SYS-P014 | completed | SYS-P006,SYS-P010,SYS-P011,SYS-P012,SYS-P013 | SYS-P015 | chem_compute_campaign | Cross-engine campaign orchestration: DAG scheduling, active learning loop, hypothesis routing, repair branches, and re-entry to mainline. | `01_总系统/01_总系统主骨架.md:15`; `02_控制与编排/06_修复与优化中心.md:3`; `07_附录/18_典型端到端场景详链.md:5` | End-to-end campaign dry-run traverses multiple engine task nodes with recovery and evidence links. | INIT-0261 |
| SYS-P015 | completed | SYS-P004,SYS-P005 | SYS-P014 | chem_compute_core,chem_compute_ops | Durable storage profiles for metadata database, object store, and vector index with migration/rollback and local dev profile. | `03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md:5`; `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; `03_执行与数据/10_事件总线_队列主题_重放策略.md:14` | Local migration/rollback tests; no production/shared store write without explicit authorization. | INIT-0264 |
| SYS-P016 | completed | SYS-P010,SYS-P011,SYS-P012,SYS-P013,SYS-P015 | SYS-P017 | chem_compute_cli,cross_package | Operator-facing CLI/API workflows for mission creation, decision review, run submit, monitor, evidence inspect, report, and recovery. | `03_执行与数据/13_chem-compute命令族目标映射.md:14`; `03_执行与数据/04_网页与服务接口层.md:3`; `03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md:3` | CLI/API smoke tests cover happy path and denied side-effect path; outputs cite authoritative refs, not local preview objects. | INIT-0268 |
| SYS-P017 | completed | SYS-P004,SYS-P016 | SYS-P018 | chem_compute_ops,chem_compute_knowledge | Report, projection, result wording, release decision, negative result, and claim qualification surface. | `03_执行与数据/05_报告_展示_结果资格边界.md:3`; `07_附录/39_结果文案等级与禁止措辞模板.md:3`; `07_附录/41_negative_result文案与结构模板.md:3` | Report tests prove weak evidence cannot become strong claim; negative result path is first-class. | INIT-0272 |
| SYS-P018 | completed | SYS-P010,SYS-P011,SYS-P012,SYS-P013,SYS-P017 | SYS-P019 | cross_package | Acceptance matrix implementation: replayable fixture packs, e2e payload library, and regression selectors for every production chain. | `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml`; `07_附录/19_示例payload库索引.md:3`; `07_附录/40_合法引用关系示例.md:3` | One command runs production acceptance selectors; fixture-only pass is recorded as fixture evidence, not production promotion. | INIT-0276 |
| SYS-P019 | completed | SYS-P018 | none | cross_package | Authorized real-compute validation wave for VASP, Gaussian, MD, and ML with recorded compute authorizations, job IDs, artifacts, and outcomes. | `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; `07_附录/35_VASP吸附能端到端样例包.md:5`; `07_附录/36_Gaussian机理端到端样例包.md:5`; `07_附录/37_MD扩散系数端到端样例包.md:5`; `07_附录/38_ML筛选与外部评估端到端样例包.md:13` | Compute registry contains authorization, commands, run IDs, artifact IDs, resource usage, failures, and stop conditions. | INIT-0281 |
| SYS-P020 | completed | SYS-P019 | none | cross_package | Capability promotion and production readiness closeout: capability registry, ledgers, docs, release notes, and next-operation runbook. | `docs/execution/CAPABILITY_REGISTRY.md`; `docs/execution/TEST_EVIDENCE.md`; `07_附录/03_证据等级_结果等级_发布资格矩阵.md:3` | Capabilities promoted only with evidence; repository contracts and selected production acceptance commands pass. | INIT-0285 |

## Parallelization Map

- After `SYS-P001`, `SYS-P002` and `SYS-P003` can proceed in parallel.
- After `SYS-P004`, `SYS-P006`, `SYS-P007`, and `SYS-P008` can be split across agents.
- After `SYS-P009`, engine production chains `SYS-P010` to `SYS-P013` can run in parallel with separate package ownership.
- `SYS-P014` and `SYS-P015` can run in parallel after their dependencies.
- `SYS-P016` to `SYS-P020` are integration and production-readiness closure stages; split only at hard gates.

## Completion Rule

The system is not complete when this plan is merely marked completed. It is complete only when:

- every `SYS-P###` batch has acceptance evidence;
- real side effects have compute/authorization records;
- production acceptance selectors pass or blockers are explicitly recorded;
- capability promotion evidence exists for downstream use;
- reports and claims cannot exceed evidence level.
