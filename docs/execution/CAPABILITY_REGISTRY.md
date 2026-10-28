# Capability Registry
## 工作台科学资格依据结构化解释 / TASK-0341 / 2026-10-27

`capability.ops.research_workbench_projection` 在既有 `result_explanation` 下增加版本化 `qualification_basis`（当前为 `chem_compute.ops.workbench-qualification-basis.v2`），统一展示当前资格上限、结果状态、evidence/authority refs，以及项目、任务、阶段和结果备注四级诊断。结构化诊断保留稳定 `diagnostic_id`、严重级别和来源身份，固定报告与浏览器工作台复用同一对象；旧的扁平 `diagnostics` 字段继续兼容。`blocked` 与 `partial` 只表达已记录事实，不执行新的科学门禁。

能力成熟度保持 `candidate` / `engineering_validation_only`。TEST-0942 的结构化依据聚焦 **47 项**、前端 **38 项**、完整 workbench ops **511 项通过/5 项未配置环境跳过**及静态/契约检查通过。该对象不是科学资格 authority、evaluator、claim release 或发布批准；共享持久化、通用科学资格和生产晋升仍未验证。

## 工作台统一结果边界解释 / TASK-0340 / 2026-10-27

`capability.ops.research_workbench_projection` 现在在同一 project-local projection 中派生版本化 `result_explanation`，并由固定 HTML 报告和浏览器工作台复用；解释包含结果状态、资格上限、允许用途、科学边界和下一步动作。旧投影缺字段时安全补齐，未知状态 fail-closed 到保守措辞。

能力新增 `capability.ops.result_wording_boundary`，成熟度保持 `candidate` / `engineering_validation_only`。TEST-0941 的投影/报告/import 聚焦 **59 项**、前端 **38 项**及静态/契约检查通过。该解释是用户理解层，不是科学资格 authority，不改变 parser、runner、queue、authorization、科学阈值或 claim release；共享持久化、通用科学资格和生产晋升仍未验证。

## 自治科研计划重规划保留表征观察 / TASK-0339 / 2026-10-27

`capability.campaign.autonomous_project_tool_orchestration` 现在在澄清答案驱动的父子计划重规划中保留父计划已有的来源标记 `ScientificObservation`；子计划使用深拷贝避免与父计划共享可变列表。材料答案仍只进入 `materials`，其他答案仍是规划上下文，重规划不执行项目工具、不发 `resume_token`、不创建科学决策或授权。

TEST-0940 通过 campaign 自治编排 **70 项**、MCP 重规划/信息响应/路线预览 **4 项**，并通过 Ruff/format/compile、仓库契约和 `git diff --check`。能力保持 `candidate` / `engineering_validation_only`；正式科研决策、TaskGraph、后台调度、科学资格、claim release 和生产晋升仍未验证。

## 自治科研计划澄清答案路线保持 / TASK-0338 / 2026-10-27

自治科研计划现在保存 caller-supplied `research_question`，澄清答案重新规划优先复用父计划原始问题，因此材料/结构来源答案可以恢复父计划的 `research_task_kind` 和已有只读 executable route，而不会把内部 `normalized_question` 再次当作用户问题解析为 `ambiguous`。旧计划缺少该字段时仅按已保存路线使用受限兼容模板。材料答案仍只进入 `materials`，其他答案仍是规划上下文；父计划不可变，重规划不执行项目工具、不发 `resume_token`、不创建科学决策或授权。

TEST-0939 通过 campaign 69 项、MCP 重规划 2 项及自治入口/量子/MD 相关 196 项回归，并通过 Ruff/format/compile/仓库契约/diff 检查。能力保持 `candidate` / `engineering_validation_only`；正式科研决策、TaskGraph、后台调度、科学资格、claim release 和生产晋升仍未验证。

## 自治科研计划的澄清答案安全重规划 / TASK-0329 / 2026-10-27

`capability.campaign.autonomous_project_tool_orchestration` 增加受限的答案闭环：独立 `chem_compute_research_replan` 校验已保存父计划的完整性、`request_id` 绑定、答案形状和 JSON 值，生成稳定新计划并保存 `parent_plan_id` 与答案摘要哈希。父计划不可变；材料/结构来源答案只进入 `materials`，其他答案不直接成为科学方法、模型、参数、授权或执行输入。重规划保留规划树、候选路线、结构化澄清请求和兼容信息字段，零项目工具调用且不发 `resume_token`。

TEST-0930 通过 campaign/MCP 重规划选择器 72 项及 ResearchPlanStore 20 项，另有 Ruff/format/compile/仓库契约/diff 检查。能力保持 `candidate` / `engineering_validation_only`；正式科研决策、TaskGraph、后台调度、共享权威、科学资格、claim release 和生产晋升仍未验证。

## TaskCenter authority chain 顺序持久化 / TASK-0326 / 2026-10-27

`capability.ops.persistent_task_authority_chain` 新增显式本地 P0 顺序入口：先验证已持久 ResearchDecisionPackage，再写入并读回 TaskCenter admission、匹配的 StateTransition/StateExplanation 和 authority snapshot；返回三份记录与四份回执，中途缺失、漂移或 CAS 冲突 fail-closed。能力保持 `candidate` / `engineering_validation_only`，不把顺序完成解释为跨记录原子事务、dispatch approval、共享生产 authority 或科学资格。

TEST-0927 通过 25 项 ops authority/TaskCenter 回归和 61 项 TaskCenter/campaign/MCP 相关选择器（181 项未选择）及 Ruff/format/compile/仓库契约/diff 检查。共享多用户存储、备份恢复、调度/runner 接管、科学资格、claim release 和生产晋升仍未验证。

## TaskCenter admission 持久化前状态解释 / TASK-0325 / 2026-10-27

`capability.ops.task_center_admission_explanation` 现在区分内存 admission 与已持久 authority：admitted 结果显示 `persistence_pending`，固定下一步为 `persist_taskcenter_admission_before_dispatch`，并指向现有 `PersistentTaskAuthority.write_task_center_admission()`；未写入 authority 前不表达可调度。能力保持 `candidate`，不授予执行、授权或科学资格。

TEST-0926 通过 57 项 TaskCenter/readiness/dry-run/persistent-authority/MCP 聚焦回归及 Ruff/format/compile/仓库契约/diff 检查。真实共享协调、自动调度、runner 接管、科学资格和生产晋升仍未验证。

## ResearchPlanStore 持久计划内容完整性 / TASK-0324 / 2026-10-27

`capability.campaign.research_plan_persistence_integrity` 对新写入的 `chem.compute.ops.research_plan.v2` 记录绑定 `plan_storage_sha256`，覆盖脱敏后的完整 payload、schema、元数据和最新回执；普通字段、回执或摘要被篡改时，继续读取和列表发现 fail-closed。原 `plan_content_sha256` 仍保留用于脱敏前语义冲突检测，v1/legacy 读取兼容边界明确不宣称字节已验证。

TEST-0925 通过 ResearchPlanStore 20 项、研究入口/项目 MCP/计划存储相关 54 项回归及 Ruff/format/compile/仓库契约/diff 检查。能力保持 `candidate`；旧记录迁移、共享存储、备份恢复、跨机器一致性、科学资格和生产晋升仍未验证。

## campaign checkpoint 持久文件完整性 / TASK-0323 / 2026-10-27

`capability.campaign.fault_recovery_checkpoint_integrity` 现在让 checkpoint 列表与恢复共享 fail-closed 读取边界：校验文件类型/大小、JSON envelope、`payload`/`sha256`、SHA-256 内容、`CampaignCheckpoint` 模型和 checkpoint ID 与哈希文件名映射。损坏或身份漂移的 checkpoint 不会被列为可用恢复对象。

TEST-0924 通过 13 项 fault recovery 聚焦回归及 Ruff/format/compile/仓库契约/diff 检查。能力保持 `candidate`；共享存储、备份恢复、跨机器一致性、恢复执行和科学资格仍未验证。

## 工作台结果身份漂移过期边界 / TASK-0322 / 2026-10-27

`capability.ops.workbench_result_currentness` 现在对同一 `calculation_id` 的 `input_identity` / `analysis_input_identity` 漂移 fail-closed：保留固定 stale 原因、工作台警告、历史版本和报告可读边界；无新身份的状态刷新或 authority rebuild 不会清掉过期标记，明确重新绑定当前身份的新分析可恢复。能力保持 `candidate`，不推断科学等价性、不自动重算、不改变调度或 claim release。

TEST-0923 通过 69 项 ops/core/report 聚焦回归及 Ruff/format/compile/仓库契约/diff 检查。真实文件身份、跨机器数据版本服务、多用户权威和科学资格仍未验证。


## 跨进程任务失败解释恢复 / TASK-0320 / 2026-10-27

`capability.ops.workbench_result_projection` 增加受限重启恢复边界：daily task authority 现在保存白名单阻塞/警告/下一步、受控资格上限和固定失败诊断观察，`rebuild_project_projection_from_authority` 可重建同一 `needs_attention`、阶段失败说明、人工介入下一步和资格上限。原始日志、秘密、路径和未白名单错误文本不持久化；重建不重新解析、不确认调度、不触发重试，也不提升科学资格。

TEST-0922 通过核心/ops 76项受影响回归及静态/契约检查。能力保持 `integration_validated` / `candidate`，真实远程日志绑定、调度恢复、科学资格和生产持久 authority 仍需独立验证。

## 科研入口失败与继续边界统一解释 / TASK-0319 / 2026-10-27

`capability.campaign.research_entry_status_explanation` 现在覆盖计划缺失、令牌失效、不可继续回执和最终回执保存失败等阻塞分支：返回 `plan_id`、`planning_status`、`execution_skipped_reason`、`failure_reason`、当前/等待阶段、失败/跳过步骤、`needs_user_intervention`、`qualification_ceiling` 和明确的 `resume_token=null`。最终保存失败保留已发生副作用和原有执行事实，不能被解释为未提交。TEST-0921 通过源码回归、静态检查和仓库契约；能力保持 `candidate`，不提升科学资格、执行路线或生产晋升。

## 科研入口信息不足状态解释 / TASK-0318 / 2026-10-27

`capability.campaign.research_entry_status_explanation` 为非执行科研入口返回增加统一顶层身份与边界：`plan_id`、`planning_status`、`execution_skipped_reason`、`next_action`，以及明确的 `resume_token=null`/`needs_continuation=false`。`needs_information` 计划继续持久化、保留候选路线与缺失信息，并在零项目工具调用的情况下要求调用方补充信息后重新规划。TEST-0920 通过源码回归、持久ID复核、静态检查和仓库契约；能力保持 `candidate`，不提升科学资格、执行路线或生产晋升。

## 工作台真实投影连接前 fail-closed / TASK-0317 / 2026-10-27

`capability.ops.workbench_result_projection` 增加首屏和读取失败的诚实边界：产品代码不再生成内置科研 demo；没有真实 `projection.json` 时只显示 `unavailable` 空状态，已有 `live/stale` 快照读取失败时保留旧数据并标记 `stale`。历史外部 `projection_state: demo` 只作为兼容标签。TEST-0919 的35项前端、语法/契约检查和Chrome loopback回放通过，能力保持 `candidate`，不提升科学资格或生产晋升。

## VASP电子自洽历史观察 / TASK-0316 / 2026-10-27

既有 `capability.vasp.output_analysis` 与工作台/报告增加受限电子历史观察边界：复用 `pymatgen.Oszicar.electronic_steps`，按循环保留原始 `N/E/dE/d eps`、源SHA-256、上游和解析版本；固定两图在首个离子汇总前即可更新，最近8循环/每循环末128条，断段和清空规则明确。输出分析契约升级为 `chem.compute.vasp.output.v2`，离子历史兼容保留。

TEST-0918验证独立源码包级回归、公开和既有集群输出逐点oracle、XML交叉误差、三路径源码恢复、报告/浏览器/下载及失败边界。能力保持 `candidate` 的受限工程集成状态，不提升通用VASP、科学资格或生产成熟度；完整力/电子历史、AIMD `T=`、多来源比较、其他物理量和自动科研闭环仍开放。电子图明确是观察，不是收敛判据。

## VASP同次输出联合观察 / TASK-0315 / 2026-10-27

既有科研自动编排与工作台投影增加受限可用范围：同次已有VASP DOS和收敛请求可复用一次联合分析，保留OSZICAR/诊断与同一来源快照；固定F/汇总d E离子步图直接消费已解析原值，来源hash/分析身份、报告/恢复保持一致，空点/重置断段/末128条标记与缺失新快照清空。

TEST-0917完成当前源码真实SSH只读同次开发输出、独立60步公开输出、逐点pymatgen对照、新进程防重、在线/独立报告/精确下载及浏览器验证。保持candidate/受限工程集成，不提升通用VASP、科学或生产成熟度；真实电子未收敛警告仍在。仅F=离子汇总，T= AIMD、完整电子/力曲线、多来源/其他独立物理量与科学资格仍开放。覆盖TASK-0313中部分多观察缺口，不表示全部多物理量已完成。

## 独立报告交互结构 / TASK-0314 / 2026-10-27

既有capability.ops.workbench_result_projection/固定阶段报告新增受限展示可用边界：在线及独立HTML共用官方固定3Dmol.js 2.5.5，报告内嵌查看器与许可、保留版本/hash，便携资源随包携带；XYZ分子和VASP周期晶胞可按任务/版本选择、旋转缩放，不依赖结构CDN。报告严格禁止网络连接，缺损资源拒绝导出。

TEST-0916验证独立源码测试、真实归档H2/Co结构/公开DOS投影、字节相同loopback报告交互及在线资源；本地展示集成已验证、保持candidate。报告快照与原始备份/收敛/科学资格/生产晋升分开；浏览器需WebGL，file协议/物理断网未实测。关闭TASK-0288/0313的“离线三维未打包”展示缺口，其他物理量、比较和整体目标仍开放。

## 已有量化输出的默认分析入口 / TASK-0313 / 2026-10-27

既有capability.campaign.autonomous_project_tool_orchestration增加受限可用边界：中英文已有VASP/Gaussian输出查看，无需materials/原输入/新计算预算即可生成一次已有project analyze；自动保留输出位置、解析/DOS选择、模式及任务/运行身份，来源冲突、多引擎/多观察和独立科学目标不被部分执行。明确新计算继续原输入/资源门槛，不增加日常研究对象/审批中心。

TEST-0915的真实公开VASP XML和既有Gaussian工程输出通过本地及实际SSH隔离副本收回、来源哈希/持久恢复、防重、固定科研图/报告。仅工程受限集成证据，保持candidate，不提升科学/通用量化/生产成熟度。TASK-0314/TEST-0916随后补齐独立HTML交互三维；独立多输出分析/比较、科学参考态与更多物理量仍开放。

## MSD候选拟合与可视诊断 / TASK-0312 / 2026-10-27

既有受限capability.md.gromacs_analysis现在可消费源文件绑定的md.msd.linear-fit-diagnostics.v1：完整原始区间至少3点数值拟合、显式单位/维数、实际选点/软件版本、候选cm²/s、残差与log-log科研图/中文报告/持久身份。原生2025.4 sub-ps拟合NaN不再被当作可用扩散数值，保留原文件并说明独立算法。直接工具契约要求显式单位、维数和区间，普通模式无新增研究/审批门槛。

TEST-0914完成受限本地后处理集成验证和真实已收回XVG/独立oracle/源码stdio/新进程/浏览器。此能力只增加工程诊断可用边界，仍candidate，不提升通用MD/科学/生产成熟度。不自动选择扩散区、不将R²或幂指数作合格阈值，不提供相关MSD的OLS置信区间；采样/重复协方差、分子COM/二维/动态选择、有限尺寸仍开放。

## MSD 的方法与软件边界 / TASK-0311 / 2026-10-27

已有MSD科研请求默认单分析入口和显式gromacs.msd.atom-3d.v1已实现，固定图/报告记录静态原子组、ps/nm²、绝对窗口与lag拟合区别，输入/方法/实际软件版本分别绑定。当前集群共享模块仍为GROMACS2022.2，真实短轨迹分析崩溃已确认；项目隔离验证目录已另行准备稳定2025.4而未修改共享模块。2025之前时间取整和参考分组问题使原“MSD已支持”的说法不足，现运行前要求稳定2025+，旧版明确拒绝并透出错误，不能凭图/拟合取得科学资格。

TEST-0912保留真实旧版拒绝与本机数值证据；TEST-0913已在项目范围内隔离稳定2025.4远端后端完成默认科研入口单分析、哈希收回、7点独立坐标核对、固定科研图/报告/浏览器和全新进程无副作用恢复。TASK-0311完成，执行设计按用户要求外存删除；capability.md.gromacs_analysis可消费此受限集成验证事实，不提升通用MD/生产或科学资格。runtime_prefix只允许项目内分析、规范化核对不得符号链接逃逸，与显式module互斥。仅静态原子3D、显式时间/拟合方法；源码允许XTC/TRR+TPR，真实样本只覆盖XTC，非COM/二维/动态/自动扩散资格。

## 采样证据的诚实资格边界 / TASK-0310 / 2026-10-27

MD摘要证据使用md.trajectory.sampling-qualification.v2：计数/有限时间/来源有效性单列，取消通用帧数与重复数即PASS；有效非真实结果统计不适用，真实/重复真实结果保持尚未评估，不能通过手填PASS或提高claim ceiling取得科学资格。修复真实等级包构建异常，日常分析/科研图继续可用（TEST-0911:225独立源码通过）。这是误判修复，不是统计科学评价器、MD能力或全程序成熟度晋升；正式绑定实际数据和目标物理量的采样资格仍开放。

## 已有 GROMACS 能量分析入口 / TASK-0309 / 2026-10-27

既有窄范围能力 `capability.md.gromacs_analysis` 现在可由明确的中英文已有能量/EDR科研请求直接进入：默认生成一次分析，无需新模拟TPR、材料列表或手写步骤，接通原有身份、统计、曲线和缓存；TEST-0910记录一次真实GROMACS2022.2执行、返回字节和两次新进程无副作用恢复。新模拟后分析仍保留完整链；RDF条件不变。该阶段的MSD默认入口未完事项现已由上方TASK-0311受限闭环关闭；正式统计资格仍开放。保持窄范围integration_validated/candidate，无全MD/全程序或科学晋升。

## 能量采样诊断的可用边界 / TASK-0308 / 2026-10-27

已核验GROMACS energy完整XVG自动附相关性/有效样本/相关修正SEM及条件分块区间, 与方法、库版本、输出、分析身份、恢复缓存和既有科研图/报告相连。TEST-0909的959包级测试、真实11点拒绝估计及新进程防重、IID/AR1数值oracle和浏览器实际误差棒验证该窄工程链; 最后对数轴22回归/32前端通过。MD仍是候选, 仅此窄链受限集成验证, 无通用MD或科学资格晋升。

不自动删平衡段/抽稀统计/检测平稳性/选择块平台, 不证明慢模或独立重复。未改正式采样资格, 也未补齐已有energy自然语言默认选路或其他MD专用统计。真实短序列没有产生已估统计, 正数值与界面使用明确统计夹具验收; 报告生成已核对, 下载URL浏览器预览未通过。开发依赖已安装, 无本机项目MCP安装注册。


## 分析实际输入绑定的可用边界 / TASK-0307 / 2026-10-27

GROMACS现有energy/MSD/RDF的受限工程链在TEST-0908补齐分析输入前后身份及实际参数绑定，收回输出与既有分析版本、任务权威和固定科研图/报告关联；不同输入分别保留，失败不借旧分析身份。仅该窄链受限集成验证（integration_validated）/候选（candidate），不提升通用MD或科学结论资格。

核验需要两次读取输入，受现有超时限制；不提供不可变快照，不证明轨迹来自某次调度作业。统计采样/有效样本/重复轨迹、界面方法适用性、配位数/RMSD等其他专用分析及全生产边界仍开放。无新增科学默认值、能力晋升、本机MCP安装注册。


## 归一化轨迹 RDF 的可用边界 / TASK-0306 / 2026-10-27

窄范围分析能力 `capability.md.gromacs_analysis` 为受限集成验证（`integration_validated`）、候选（`candidate`）：已有TPR/轨迹及显式分析条件可以从科研入口直接安排一次GROMACS RDF分析，核验收回字节后更新既有科研曲线和方法说明；不会为分析新提交模拟。原始距离直方图仍不叫归一化RDF。TEST-0907记录1162项包级/关联源测试通过、最后100直接回归、真实GROMACS2022.2/独立56配对归一化核对、浏览器和跨新进程不重算。

仅三维周期静态原子组、显式ps/nm条件、单XVG；本次真实数值验证只有8氩原子首帧，不能证明采样充分。界面/二维/质心/动态选择、CN/RMSD/完整输入来源绑定与统计资格未关闭。输出哈希不证明输入生效或作业生成关系；仍显示来源待核查。无通用MD科学或生产晋升，外部服务集成验收不计入此能力。

## TASK-0302 — 运行中观察的可用边界

`capability.ops.workbench_result_projection`继续保持候选/受限集成验证。TEST-0903补齐TASK-0301所述“远端中途自动收集”的一个明确范围：assist/reproducible单个已确认running的VASP/Gaussian作业，在活动会话状态查询中有界读取已写输出，更新临时能量/完整几何、字节与解析身份；调度状态和自动任务链终态门不变。默认同任务最新结构跟随、手动回看不被刷新覆盖，终态标量替换中途点，真正错误仍告警，临时结果不生成自由能台阶。

604包级/关联与最终独立源码102针对性/30前端通过；实际Slurm43776的分阶段Gaussian归档/VASP开发夹具、跨进程观察及终态/浏览器仅证明本工程范围。每文件8MB、每次远程调用15秒；文件不稳定/缺失/超限时保留旧观察并提示本次不可用。多作业合并、离线后台服务、MD/ML中途适配、离线3D、轨迹/密度/NEB以及科学/生产资格未晋升。另一次宽选中止的28失败在原HEAD逐项同样失败；不能据本批宣称全程序或原始审计已完成。

## TASK-0301 — 初始及输出结构的可查看边界

`capability.ops.workbench_result_projection`保持候选/受限集成验证；TEST-0902增加Gaussian分子准备的完整初始模型、Gaussian已观察最后几何及VASP核验快照CONTCAR自动展示。结构、结果链接和来源随任务/计算版本筛选，未绑定来源或不完整数据明确提示，新增选择器复用已有3Dmol并保留同数据视角。真实Gaussian归档及独立坐标/浏览器验证和周期开发夹具仅证明本范围展示，不是VASP/Gaussian通用科学资格或生产晋升。10,000原子/2MB的XYZ限额不允许静默截断；离线3D打包、轨迹/密度/NEB动画、远端中途自动收集仍未关闭。


## 分子来源到 Gaussian 日常计算准备 / TASK-0300 / 2026-10-27

原“分子建模后还须手工生成/上传Gaussian输入”的交接缺口已增加受限工程集成证据：科研自动入口识别SMILES和XYZ/MOL/SDF，显式已选科学条件下生成输入、审核、独占上传/回读并恢复既有执行链。TEST-0901含546项包级/关联通过、最后24项分子回归及真实43775正常结束、跨新进程收回/解析/工作台/固定报告和无重投重放。输入名、实际字节快照和方法设置保留；无日常research-object准入或逐步骤人工票据。

候选科学/生产成熟度保持。此处补齐已选方法下的输入交接，不证明自动质子化/自旋或方法适用性、全局构象、片段相对位置、特殊输入族、完整参考态或长期生产资格。TASK-0299历史记录中的4项结构预检/夹具问题已由后续9f43a803修复并经29项结构测试和真实只读快照验证；本次重测该文件通过。总目标及其他历史流程/静态问题继续开放。


## 分子初始结构工具可靠性 / TASK-0299 / 2026-10-27

现有RDKit结构生成/构象/优化工具增加受限本地集成证据（TEST-0900）：格式与二维/三维选项生效，原MOL/SDF或明确有序XYZ拓扑的几何不重新嵌入；同力场中只选择收敛的有限能量结果，失败不生成伪0能量/成功产物。真实库独立API和源码MCP6次调用核对，原文件/范围保护保留。缺少的外部库已补齐，不安装注册项目MCP。

只确认初始分子几何行为，候选科学/生产成熟度保持；质子化/自旋、全局构象、片段相对位置、Gaussian自动输入上传仍未闭环。相关检查中的3项快照预检误拦及1项项目范围夹具失败在独立HEAD复现，继续开放；其他连通性/原子映射检查未由本批验证，不得作为已可靠上游。

## Gaussian方法/温压/热化学观察 / TASK-0298 / 2026-10-27

日常解析和fixture回放共享有界计算说明、八项热化学及温压/电荷提取；科学计数正确解析，分阶段/温压块不混旧热化学值，工作台及固定报告显示具体观察且不替换原SCF能量。TEST-0899以645项通过、真实43771/43772归档日志和cclib独立对照验证。适合查看已返回输出及缺项；未晋升科学资格，自动选方法/建模、参考态/溶剂/低频修正、完整逐阶段资格和全生产仍开放。另17项历史流程测试在HEAD源码中同样失败，保持待修复。

## 逐输入量化配置与资源续接 / TASK-0297 / 2026-10-27

现有量化入口增加精确逐输入配置、独立本地/远端目录检查和计划内并发限制；无需用户组织工具图。分支设置独立，全部准备先持久化，后续由已有任务权威恢复。TEST-0898覆盖失败/不确定状态、资源名额、脱敏续接、防重投及414项包级/关联测试；真实Gaussian43772/43773跨新进程串行完成，独立结果/图/报告无串用。

仅补齐已选输入与方法下的受限工程集成证据，不改变科学或生产成熟度。当前真实后端验收是Gaussian短任务及并发1；VASP逐输入方案/并发2/失败分支是源码与持久化回归证据，本批未新做对应远端计算。自动建模、方法选择、完整参考态分析、跨项目调度、离线服务与长期生产资格仍开放。

## 科研入口量化阶段衔接 / TASK-0296 / 2026-10-27

已有自动项目工具链增加量化调用契约和运行设置恢复证据：VASP不再把结构准备参数传给提交，量化已选环境/输入生成/解析配置按阶段传递。准备后的远端范围由既有任务权威恢复，派生计划脱敏不阻碍已准备任务续接；嵌套设置独立复制，歧义多输入不会隐式共用目录。

TEST-0897验证公开schema、源码分派和本地持久恢复；真实Gaussian43771贯通准备/提交/等待/新进程续接/收回/解析及工作台，重复调用不重投。仅新增受限工程集成证据，不提升方法适用性或科学/生产资格；未验证本轮VASP新远端输入生成，不代表任意科研问题已能自动确定完整计算方案。

## 多项目查看入口 / TASK-0295 / 2026-10-27

现有只读科研工作台扩展到启动时明确配置的最多32个投影，安全摘要、任务/图/结构/来源/报告及事件按稳定项目编号隔离，URL可重开；单文件故障不影响其他项目，恢复后自动更新。TEST-0896覆盖同编号隔离、迟到响应/旧事件、负向接口、重启/重排、图形资源释放以及三个既有真实输出的当前源码浏览器重放。

仅增加受限本地展示集成证据，现有候选及科学/生产用途上限保持。项目自动发现、跨项目资源协调、常驻后台计算、多用户共享、长期生产和科学资格未由此验证；不晋升整个系统。

## 输出文件与解析绑定 / TASK-0294 / 2026-10-26

现有日常任务和结果投影保持候选及受限集成验证。TEST-0895验证VASP/Gaussian/MD解析仅消费本次确认文件的独立字节副本，拒绝残留、哈希不符及解析期间变化；稳定解析身份跨查询/重启保留并随计算换轮清空。网页、离线报告、CSV保留安全输入/输出身份，本地导入明确作业归属待核查。

三个既有真实文件的当前源码本地重放已验证，无新远端执行。仅晋补字节到展示的受限工程证据；没有科学或全生产晋升。哈希不证明作业生成关系、输入生效、收敛、方法适用或长期可靠性。

## TASK-0293 — 已登记计算版本的结果展示边界

`capability.ops.workbench_result_projection` 继续保持候选及受限集成验证；新增TEST-0894证明同一计算的操作身份分离、按确切事件关联、权威重建、历史数据保留与新旧曲线隔离。网页、离线报告及CSV共享计算来源标识，未绑定旧数据明确待核查。

已验证的是当前源码对既有真实XVG的本地重放和明确版本切换测试。未新增科学、共享生产或长期监控晋升；任意文件/软件环境漂移、完整输入输出一致性、长期归档与科学资格仍不由此保证。

## TASK-0292 bounded quantum status update / 2026-10-26

TEST-0893 extends truthful workbench status and fixed failure explanations to VASP/Gaussian using current monitor/accounting evidence. Exact allocation identity, unique records, coherent terminal/exit facts, mixed-job aggregation and historical Gaussian fallback are validated. Existing isolated VASP completion and Gaussian failure/completion were observed; Gaussian input-parse symptom reaches the workbench/report. VASP failure logs are fixture/local-reader evidence this round. Task-directory logs are not independently bound to a job; root-cause determination, automatic retry, full-engine scientific qualification and production promotion remain open. No capability maturity is promoted.

## 失败状态与GROMACS日志观察 / TASK-0291 / 2026-10-26

工程集成已验证（`integration_validated`），科学晋升仍为候选（`candidate`）。工作台区分查询和作业状态，终态须有匹配身份及明确证据；确认失败后自动读取固定日志尾部，保留读取元数据与已识别症状，并在既有说明中展示下一步。读取失败不改变终态、不重投，任意日志文本不进入投影。

TEST-0892：614项通过/5项独立服务验收未配置跳过，16项前端测试及既有真实失败/完成作业只读验证。日志当前仅绑定任务目录，未独立证明对应所查询作业；段错误不确认根因。仅GROMACS详细日志适配已验证，其他引擎诊断、自动恢复、方法/采样资格与全系统生产晋升仍开放。

## 多分支失败隔离与资源终止等待 / TASK-0290 / 2026-10-26

日常科研计划现在保留失败返回和因果跳过，同时继续独立分支；成功数据依赖与资源等待分别表达。只有调度器确认终止且作业身份一致，或本分支确实未提交且原通道已释放，才复用名额。提交/查询不确定不释放、不重投。持久等待可携带失败继续；最终混合结果返回 `partial_failed`，重复请求不重放。既有计划不自动改写。

工程集成已验证（`integration_validated`），科学晋升仍为候选（`candidate`）。TEST-0891：440项测试；最终源码真实失败1项、成功2项，并发峰值2；10文件哈希、2002个精确图点、独立新进程续接和重复请求验证。这补上TASK-0289计划内失败隔离边界；不证明失败计算自动恢复、科学方法选择、长采样资格、跨计划调度或后台服务，不释放科学结论。

## 多个已准备 MD 输入自动编排 / TASK-0289 / 2026-10-26

同一科研入口现可解析声明根目录下多个独立子目录的 `.tpr`，自动生成任务/运行编号并按计划内固定资源通道提交；默认1，显式 `max_concurrent_tasks` 控制上限。全部准备先保存任务上下文，后续提交与结果阶段从既有任务权威恢复目录，新进程可继续已等待和未提交分支。逐任务回收/分析即更新已有科研曲线；修复真实带句点序列标识引发的 Plotly 筛选清理异常。

工程集成已验证（`integration_validated`），科学晋升仍为候选（`candidate`）。TEST-0890 的三个真实短作业、15 文件哈希、33 点和浏览器验证这一受限链。不创建/搬运 MD 输入，不证明力场建模、长采样统计、副本交换、跨计划共享资源调度、失败分支隔离或常驻服务；不释放科学结论。

## 固定阶段审阅报告 / TASK-0288 / 2026-10-26

既有真实项目投影可以通过只读 HTTP 或 `chem-compute ops report` 保存为可离线打开的固定 HTML，复用任务筛选、科研图与结果说明，提供投影/CSV/来源/版本哈希。保留原数值、空点、误差、过期和资格边界；不重新连接计算，不回退示例，不覆盖旧文件。TEST-0889 对已验证真实 MD 的 11 点完成报告、CSV 和浏览器核对。

Status: `integration_validated` for local presentation snapshot; promotion level: `candidate`。报告不是 ArtifactStore/EvidenceStore 或完整科学报告发布；原始文件与完整方法不包含；离线三维查看器已由TASK-0314/TEST-0916补齐。已有共享存储、科学方法与正式发布的晋升限制保持；未据此提升其他计算族。

## 已准备 MD 输入的科研入口 / TASK-0287 / 2026-10-26

单个已准备 GROMACS `.tpr` 在明确项目/目标/目录/资源范围内，无手写内部步骤即可准备、提交、等待、跨进程续接并收回；显式完整能量/MSD 设置接入已有分析与科研曲线，未声明分析只收回，不猜科学选择。普通准备不要求研究对象链，受控模式保持；未完成脱敏步骤、预算、无覆盖与防重边界保持。空 accounting 等待，真实调度状态传给编排，避免提前回收。

Status: `integration_validated` for this prepared-input route; promotion level: `candidate`。TEST-0888 使用当前源码、新隔离作业 43755、独立继续进程、哈希核实的 4 文件和 1 XVG、11 点实际曲线及浏览器。其他科研任务族继续按原证据级别；不晋升科学方法、体系建模、统计可信性、生产服务或通用自动规划。暂限一个准备输入；多输入需独立任务/远端目录；推进需活动调用。

## VASP DOS/PDOS 科研曲线 / TASK-0286 / 2026-10-26

真实收回或本地 vasprun.xml 可通过项目 analyze 的 dos 分支展示总 DOS、全体系 spd 与最多四个元素 spd。SHA-256 绑定，E-E_F/eV 和 states/eV/cell 明确，原始自旋不镜像，按任务/投影稳定替换；失败保留有效图，多曲线宽幅及离线 SVG 可查看。XML-only 的未知方法/收敛是信息，已知错误仍复核；原始常规诊断保留。

解析到页面的本地集成已验证（`integration_validated`），科学晋升级别仍为候选（`candidate`）。TEST-0887 使用独立公开完整 VASP XML 和当前暂存源码，而非新 VASP 计算；不据此宣称方法/科学结果合格。输入须为未压缩 XML，最多128 MB、32系列、每系列10000点、每幅50000点；暂不解析非共线/SOC 曲线、站点/磁化方向投影，也不自动共享不同任务的绝对能量参考。旧摘要入口兼容。

## 结果证据可读展示 / TASK-0285 / 2026-10-26

已有分析输出可转为按任务归属的结果说明，分开操作状态、观察事实、后续核查及用途边界；详情保留诊断、来源和记录时间。已知统计未知不当作故障，未知诊断仍复核；新运行标注旧分析为历史，实际断线保留上次真实数据并提示过期。

展示状态：本地集成已验证（`integration_validated`）；晋升级别仍为候选（`candidate`）。TEST-0886 的真实数据覆盖已有 MD 输出的本地重放；VASP/Gaussian 说明及新运行由夹具验证，不据此声称这些引擎新增真实科学验收。此层仅解释已有字段，不设置收敛阈值或改变科学资格。

## 科研工作台便携交付 / TASK-0284 / 2026-10-26

便携快照包含四个科研网页运行文件并由同一哈希清单保护；--workbench 分派到现有只读本地服务，要求显式投影路径。安装接口返回参数数组，项目数据不打包，不自动启动/注册。Status: `fixture_validated`; promotion level: `candidate`。TEST-0885 使用隔离文件和合成启动器验证交付/分派，不宣称实际完整安装、跨系统部署或科学晋升。实际服务/图形证据沿用 TEST-0883。

## 真实 MD 分析曲线展示 / TASK-0283 / 2026-10-26

当前源码的 GROMACS 能量/MSD 分析保留 Grace 标题、坐标和图例；核实回收文件哈希后，将普通 XY/NXY 曲线交给既有工作台时间序列组件。单点展示、完整快照替换、不同任务/观察量/单位分离、异常不补值及大序列有界原始点展示已验证。可选 `point_update=replace` 用于完整快照，默认 `merge` 保持既有局部追加兼容。

Status: `integration_validated`; promotion level: `candidate`。TEST-0883 包含原作业 43750 的实际 EDR 分析→回收→解析→投影和浏览器子集更新验证。真实数值验证覆盖 Potential；MSD 命令/格式与异常路径由源码测试覆盖，不据此宣称真实扩散分析已验证。多数据集、误差列、其他专用分析、统计资格及科研结论保持原边界。最多 32 系列/每系列 10000 展示点，原始文件不裁剪、不平滑。

## 日常短 MD 项目入口 / TASK-0269 / 2026-10-26

日常单 `.tpr`、单节点、1–16 CPU、正数且最多 30 分钟的 GROMACS 提交无需用户准备逐步租约/票据；继续复用目标/路径/输入哈希、防覆盖和防重边界，自动保存项目隔离的外部记录。模式判定一致；调用作用域内 `controlled` 不能被参数降级，原严格授权链保留。超限、非法资源或提交前记录失败不访问远端；回执不确定不自动重提。

Status: `integration_validated`; promotion level: `candidate`。TEST-0882 包含当前源码项目入口的真实 GROMACS 2022.2 / Slurm 作业 43750、回收/能量分析、实际资源读回和重提拒绝。只证明这一受限使用链；不证明长程采样、统计收敛、通用 MD 系统建模、其他后端或科学资格。该任务未扩展展示能力；后续 TASK-0283 / TEST-0883 已单独验证真实能量 XVG 的工作台曲线链。

## 日常任务本地状态恢复 / TASK-0268 / 2026-10-26

日常任务将安全状态写入既有 SQLite，并以已提交状态选择详细恢复事件。新事件绑定字节哈希，同任务通过已有文件锁串行；旧事件无法覆盖新状态，失败提交不会成为最新记录。复用已有项目证据隔离，重建保留历史图、结构和结果并提示未重新解析。旧格式兼容读取，下次写入升级绑定。

Status: `integration_validated`; promotion level: `candidate`; closure: `L3 fixture_replay_validated`。TEST-0881 验证真实本地文件/数据库与独立进程，但使用合成任务。该边界不保证远端调度事实已对账、不替代资源许可、不建立共享生产高可用，不晋升科学结果。工作台仍为派生视图。

## 工作台任务范围与稳定刷新 / TASK-0282 / 2026-10-26

任务选择共同筛选科研图、结果和结构，兼容历史未归属数据；项目适配器按稳定任务身份分开绝对能量观察。局部结果更新保留当前任务、展开项、图形交互和未变结构视角，断连明确标记保留数据已过期。基础 SVG 支持分类轴对齐、缺失点留空和断线。

Status: `integration_validated`; promotion level: `candidate`; closure: `L3 fixture_replay_validated`。TEST-0879 包含实际临时服务和合成数据的浏览器点击/截图及源码测试。它只证明展示行为；不证明跨任务科学可比性、实时调度状态正确、真实专用曲线已接通、离线 Plotly 交互、科研结论或生产部署。

## 日常自动化使用边界 / TASK-0259--0261 / 2026-10-21

源码日常入口现支持同许可/运行环境的独立目录原生 Slurm 数组、有期限的会话外阶段推进，以及固定晶胞普通自旋方法的 WAVECAR/CHGCAR 电子续算。TEST-0867 的隔离集群实算覆盖数组、后台 static → frequency 提交、三种电子检查点读取和收敛，以及丢失回执后的精确子项对账。工作进程依赖宿主机开机联网和有效项目许可，不是远端系统服务。SOC、非共线、DFT+U、meta-GGA、变晶胞专用续算不在该路径内。零频工程模型未通过热化学验收；这些证据只扩展工程使用边界，不更改任何科学能力的晋升级别或历史晋升要求。

## 自治科研计划的可审查规划树 / TASK-0327 / 2026-10-27

没有 caller-supplied `steps` 时，`AutonomousResearchPlan` 现在持久化只读
`planning_steps`：问题识别、表征审查、候选路线、输入就绪和
ResearchDecision/授权门禁均有稳定身份和依赖。它与可执行 `steps` 分开，
`execution_ready=false`，信息不足、多主题和未接通路线继续零工具调用并
fail-closed。复用现有 route catalog、Pydantic 计划序列化和 ResearchPlanStore
完整性摘要；不引入工作流引擎、图数据库或后台调度器。

Status: `fixture_validated`; promotion level: `candidate`; closure: `L2 contract_validated`。
TEST-0928 覆盖 planner/MCP 规划节点、持久化读回和零工具调用。规划树不构成
ResearchDecisionPackage、可执行 TaskGraph、最终输入、授权、dispatch、科学
资格或 claim release；正式方法/模型/参数决策、后台调度、共享权威和生产晋升
仍需独立任务。

## 自治科研计划的可回答澄清请求 / TASK-0328 / 2026-10-27

自治入口现在把 `needs_information` 的内部原因代码转换为持久化的
`clarification_requests`：每项包含用户问题、答案形状、阻塞的规划阶段、
原因代码和禁止自动推断标记。MCP 非执行响应保留原有字符串兼容，同时暴露
结构化澄清请求；信息不足与未接通路线继续零工具调用并 fail-closed。

Status: `fixture_validated`; promotion level: `candidate`; closure: `L2 contract_validated`。
TEST-0929 覆盖材料缺失、任务路线不可执行、计划读回和旧字段兼容。该字段
不接收用户答案，不创建 ResearchDecisionPackage，不选择方法/参数，不授权、
提交或发布 claim；答案摄取、正式决策、后台调度和生产晋升仍需独立任务。

## Unified Research Entry / TASK-0270, TASK-0271, TASK-0273, TASK-0274, TASK-0276 / 2026-10-26

`capability.campaign.autonomous_project_tool_orchestration` 接收科研问题、表征、材料和明确资源范围，复用已有项目工具生成准备、提交、监控、收回与分析链。新增路线候选、假设、方法/参数主题与预期产物；电子结构、声子、弹性等未接通执行器的任务族仅预览，多主题不执行半个需求，不自动填充科学参数。

入口使用稳定逻辑计划 ID 和项目本地派生记录；先保存进行中标记，再调用工具；同计划加锁、当前等待令牌轮换、终态/错身份/保存失败/已脱敏上下文拒绝重放。只读继续和重复执行不再调用工具。进程中断或最终回执保存失败需要先对账；该入口在活动调用内按依赖推进独立材料分支，持久保存全部等待节点，先完成的分支先收回/分析，汇总等齐前置；不构成后台调度器。

Status: `fixture_validated`; promotion level: `candidate`; closure: `L2 contract_validated`。TEST-0873 与 TEST-0875 是真实本地文件和注入项目调用证据，未执行集群作业；没有晋升科学能力、自动方法决策、引擎就绪、论文结论或生产可用性声明。外部任务权威和操作授权继续由已有机制负责。

## Research Workbench Projection Runtime / TASK-0266 / 2026-10-25

`capability.ops.research_workbench_projection_runtime` provides a validated,
loopback-only read-only projection service for `/health`, `/projection.json`, `/events`,
and explicitly confined workbench static files. The projection model exposes stale state,
blockers, warnings, evidence/authoritative refs, next actions, and a qualification
ceiling; the browser refreshes when the selected file changes and labels missing service
data instead of presenting it as live science. Status: `fixture_validated`; promotion
level: `candidate`; closure: `L2 contract_validated`. The service is not authoritative
state, an engine runner, an offline daemon, a production web server, or a scientific
claim/release surface. TEST-0871 covers local schema, path, event, and frontend contract
behavior only.

## Project Result Projection / TASK-0267 / 2026-10-25

`capability.ops.workbench_result_projection` connects the existing project facade
operation result to the selected project-local workbench projection. It merges task,
stage, blocker, warning, source-reference, result-row and explicitly typed numeric
observations by stable IDs; protects malformed or symlinked projection locations; writes
atomically under a local lock; and leaves the original operation response unchanged when
projection writing fails. The frontend shows Chinese stage status and stage-specific
notices while reusing the existing Plotly figure templates. Status: `integration_validated`;
promotion level: `candidate`; closure: `L3 fixture_replay_validated`. This is a local,
non-authoritative presentation projection. It does not provide durable authority,
offline execution, engine-specific scientific analysis, qualification, claim release,
publication readiness or production deployment. TEST-0872 is temporary-project evidence
only.

## Extensible Figure Capability Registry / TASK-0272 / 2026-10-26

`capability.ops.workbench_figure_capabilities` provides a versioned registry for
energy profiles, adsorption/barrier comparisons, convergence, DOS/band,
phonon, RDF/coordination, MD time series, ML parity, spectra and custom XY
figures. `WorkbenchFigure` accepts future string identifiers, retains error
bounds and data status, and the local runtime exposes `/figure-capabilities`.
When Plotly is unavailable, the browser keeps the existing figure cards and
draws basic line/bar and free-energy figures with native SVG. Status:
`integration_validated`; promotion level: `candidate`; closure:
`L3 fixture_replay_validated`. The fallback is a presentation renderer only;
it does not calculate uncertainty, qualify results, provide interactive Plotly
controls, or establish a production visualization service.

## Daily-use Boundary / TASK-0246 / 2026-10-16

Ordinary `assist`/`reproducible` computation no longer depends on research-decision, TaskCenter/StateCenter or signed scientific-review capability promotion. Existing operation-level scope, input, budget, path and execution-record checks still apply. Current-source VASP/Gaussian fresh-task submit/status/collect/analyze is backed by two isolated real short jobs and TEST-0856. This is an engineering usability boundary, not a change to any capability promotion level. Scientific qualification, complex/restart workflows, other backend live acceptance and installed-copy freshness remain independently assessed; historical platform completion labels are not proof of those capabilities.

## Supported file adapters / TASK-0253 / 2026-10-20

The four unified engine plugins now materialize explicitly supplied local input files into new directories, verify output size/hash/source identity and parse supported Gaussian logs, GROMACS XVG/logs, finite ML metrics JSON and VASP text/XML output. Their nonempty analyses report file completeness or supplied metrics only. This replaces empty placeholder results for those file paths; it does not connect a generic real submitter, train ML models, qualify unsupported task families or grant scientific/internal production promotion. VASP execution remains owned by VaspSubmissionService; the daily MCP project path and installed CLI share existing operation checks.

## Purpose

This registry is the source of truth for capability maturity, dependency usability, closure level, mock and dry-run debt, and promotion readiness.

Task completion history lives in `TASK_REGISTRY.md`.
Capability maturity lives here.

## Capability Status Lifecycle

Use the following lifecycle when classifying capability state:

- `draft`
- `scaffold`
- `experimental`
- `fixture_validated`
- `integration_validated`
- `closed_loop_verified`
- `authorized_real_validated`
- `promoted_internal`
- `promoted_production`
- `deprecated`
- `retired`

## Promotion Levels

Use the runtime promotion levels already defined in `chem_compute_core.contracts.CapabilityPromotionLevel`:

- `experimental`
- `candidate`
- `internal`
- `production`

Capability status and promotion level are related but not identical.
A capability can be `fixture_validated` while still only `candidate` for downstream use.

## Closure Levels

Use these closure levels when evaluating readiness:

- `L0 schema_only`
- `L1 unit_test_validated`
- `L2 contract_validated`
- `L3 fixture_replay_validated`
- `L4 dry_run_integration_validated`
- `L5 local_real_execution_validated`
- `L6 authorized_external_or_hpc_validated`
- `L7 reproduced_real_compute_validated`

Rules:

- `L0` to `L2` are not closed-loop verification.
- `L3` proves fixture replay only.
- `L4` proves engineering dry-run integration only.
- `L5+` is required for stronger scientific or production claims.

## Mock And Dry-Run Debt Categories

Mock categories:

- `design_mock`
- `unit_test_mock`
- `contract_mock`

Dry-run and replay categories:

- `dry_run_preview`
- `fixture_replay`
- `parser_replay`
- `authorized_noop_run`
- `authorized_real_compute`

Every mainline mock or dry-run edge must declare:

- reason;
- allowed scope;
- `blocks_promotion_to`;
- `expires_when`;
- `replacement_capability`.

## Mainline Eligibility Rules

A task is mainline-eligible only if it:

1. Implements a missing upstream capability on the current critical path.
2. Replaces a mock edge with a real edge.
3. Replaces a dry-run-only edge with fixture replay, integration validation, or stronger evidence.
4. Connects already promoted upstream capabilities into a higher closure level.
5. Repairs a confirmed blocker in a promoted or integration-ready capability.
6. Promotes a capability after required validation evidence exists.

A task is not mainline-eligible if it:

- depends on missing or under-promoted upstream capabilities;
- only adds receipt fields or metadata without reducing closed-loop distance;
- only works against mocks without declared debt;
- only creates dry-run evidence and then implies closure;
- cannot state a before or after closure-path effect.

## Promotion Record Minimum

Each promotion record must include:

- `promotion_id`
- `capability_id`
- `from_status`
- `to_status`
- `required_validation_level`
- `actual_validation_level`
- `evidence_refs`
- `test_commands`
- `fixtures`
- `contracts_verified`
- `mock_debt_remaining`
- `dry_run_limitations`
- `rollback_plan`
- `decision_rationale`
- `approved_for_downstream_use`

Promotion is stricter than task completion.

## Capability Records

### capability.research.question_intake

- title: ResearchQuestion mission intake gate
- owner_package: `chem_compute_campaign`
- capability_type: research_decision
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: versioned `ResearchQuestionModel` construction that requires source/operator/intake-method/evidence refs, normalizes target system/property fields, and emits ambiguity flags that block TaskGraph compilation
- requires: mission-like local input mapping; full `capability.campaign.mission_service` remains incomplete
- consumes: user goal text, local mission metadata, and caller-supplied non-empty `source_refs`, `operator_ref`, `method_refs`, and `evidence_refs`
- downstream_consumers: `capability.research.context_package`, `capability.research.candidate_workflows`, `capability.research.decision_package_to_taskgraph`
- contracts: `ResearchQuestionModel`, `build_research_question_from_mission`
- fixtures: adsorption, diffusion, thermochemistry, defect stability, ML screening, ambiguous goal
- evidence_refs: task rows `TASK-C2-001`, `PROM-T0013`; `TEST-0701`; contract `chem_compute_campaign.research_input_provenance.v1`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - none
- real_dependencies:
  - full mission service, live/durable source and evidence resolution, policy-backed method/modeling/parameter decisions, and production-ready ResearchDecisionPackage compilation remain missing
- known_limitations:
  - local classifier and reference-shape validation only; refs are not resolved as literature, tool, scientific method, parameter, execution, or claim authority
  - no executable TaskGraph or final domain input may be compiled from this object alone
- promotion_policy:
  - usable as a provenance-bound local candidate upstream for context/candidate/scoring integration only
  - blocked from dependable-upstream or production promotion until live source authority, decision policy, TaskGraph compilation, and the complete C2 chain are validated
- rollback_policy:
  - remove `chem_compute_campaign.research_decision` exports and tests
- last_verified: `2026-07-16`

### capability.lit.source_route_and_quality

- title: Fixture-level source route and source-quality gate
- owner_package: `chem_compute_lit`
- capability_type: source_governance
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `unit`
- provides: local `SourceRoutePackage`, `SourceQualityGate`, source candidate routing, source-type rejection, parameter-evidence gap flags, and no-claim boundary
- requires: local source candidate fixtures and source/provider refs
- consumes: research question refs, provider candidates, source candidates, tool audit refs, legacy refs
- downstream_consumers: `capability.research.context_package`
- contracts: `SourceRouteRequest`, `SourceRoutePackage`, `SourceQualityGateRequest`, `SourceQualityGate`, `build_source_route_package`, `evaluate_source_quality_gate`
- fixtures: `fixtures/lit/source_route_minimal.json` with journal article, editorial, and official documentation records
- evidence_refs: task row `TASK-LIT-001`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - local fixture source candidates only
- real_dependencies:
  - live provider retrieval, source registry persistence, document artifacts, extraction, and durable source quality records remain missing
- known_limitations:
  - cannot support parameter authority, route selection, accepted claims, external release, or scientific conclusions
  - tool availability and legacy refs are context inputs only
- promotion_policy:
  - usable as a fixture-level upstream for `capability.research.context_package`
  - blocked from internal or production promotion until live provider/source ingestion and stronger evidence gates exist
- rollback_policy:
  - remove source route/source quality modules and exports
- last_verified: `2026-06-24`

### capability.research.context_package

- title: ResearchContextPackage source/tool evidence gate
- owner_package: `chem_compute_campaign`
- capability_type: research_decision
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: `SourceNeedSet` inference plus `ResearchContextPackageModel` construction that freshly validates the question, retains its source/operator/method/evidence refs, adds the source-quality gate ref, separates background/method/parameter evidence and tool availability, and exposes explicit evidence-gap blockers
- requires: `capability.research.question_intake` and `capability.lit.source_route_and_quality` at fixture-level candidate use only
- consumes: provenance-bound `ResearchQuestionModel`, `SourceQualityGate`, source refs, tool audit refs, and legacy refs
- downstream_consumers: `capability.research.candidate_workflows`
- contracts: `SourceNeedSet`, `ResearchContextPackageModel`, `infer_source_needs_for_research_question`, `build_research_context_package`
- fixtures: adsorption question with journal-article method evidence, editorial background evidence, official-documentation parameter evidence, and review-only parameter gap
- evidence_refs: task rows `TASK-C2-002`, `PROM-T0013`; `TEST-0701`; contract `chem_compute_campaign.research_input_provenance.v1`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - local fixture source-quality gate and tool refs only
- real_dependencies:
  - live provider retrieval, live tool audit refresh, source registry persistence, extraction, conflict resolution, and durable evidence records remain missing
- known_limitations:
  - cannot select routes, methods, modeling choices, parameters, TaskGraph nodes, final inputs, accepted claims, or scientific conclusions
  - tool availability refs are availability-only and never parameter authority
- promotion_policy:
  - usable as a provenance-bound local candidate upstream for `capability.research.candidate_workflows`
  - blocked from dependable-upstream or production promotion until live source/tool ingestion, durable evidence resolution, and downstream C2 decisions exist
- rollback_policy:
  - remove context package/source need models, exports, and tests
- last_verified: `2026-07-16`

### capability.research.candidate_workflows

- title: CandidateWorkflowSet generation
- owner_package: `chem_compute_campaign`
- capability_type: research_decision
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: `CandidateWorkflowSetModel` generation with multiple route candidates whose question/context IDs and source/operator/method/evidence refs exact-bind the validated context, alongside modeling assumptions, method/profile and parameter candidates, capabilities/tools/authorizations, artifacts, evidence ceilings, and score placeholders
- requires: `capability.research.question_intake` and `capability.research.context_package` at fixture-level candidate use only
- consumes: provenance-bound `ResearchQuestionModel`, `ResearchContextPackageModel`, method/parameter evidence records, tool availability refs, and local route type requests for explicit manual reproduction mode
- downstream_consumers: `capability.research.workflow_score_matrix`, `capability.research.method_modeling_parameter_decisions`, `capability.research.decision_package_to_taskgraph`
- contracts: `CandidateWorkflowModel`, `CandidateWorkflowSetModel`, `generate_candidate_workflows`
- fixtures: adsorption, diffusion, and thermochemistry route generation with at least three route candidates; evidence-gap blocker; manual reproduction single-route exception
- evidence_refs: task rows `TASK-C2-003`, `PROM-T0013`; `TEST-0701`; contract `chem_compute_campaign.research_input_provenance.v1`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - local fixture route specs and source/tool context only
- real_dependencies:
  - live capability registry, tool audit refresh, resource envelope, score matrix, method/modeling/parameter decisions, compute authorization, and ResearchDecisionPackage compilation remain missing
- known_limitations:
  - route candidates are planning records only and cannot select routes, methods, modeling choices, parameters, TaskGraph nodes, final inputs, accepted claims, or scientific conclusions
  - candidate score/rationale fields remain pre-score placeholders and cannot substitute for a matching `WorkflowScoreMatrixModel`
  - required authorizations are refs only and do not approve real compute
- promotion_policy:
  - usable as a provenance-bound local candidate upstream for `capability.research.workflow_score_matrix`
  - blocked from dependable-upstream or production promotion until policy-backed scientific decisions, executable compilation, and live evidence resolution exist
- rollback_policy:
  - remove candidate workflow models, generator, exports, tests, and registry rows
- last_verified: `2026-07-16`

### capability.research.workflow_score_matrix

- title: WorkflowScoreMatrix and route rationale
- owner_package: `chem_compute_campaign`
- capability_type: research_decision
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: workflow scoring across scientific fit, evidence strength, cost, risk, capability, source support, and user constraints only after fresh question/context/candidate validation; score citations use trusted evidence refs, and selected/rejected records preserve route-specific rationale plus human-review reasons
- requires: `capability.research.question_intake`, `capability.research.context_package`, and `capability.research.candidate_workflows` at local candidate use only
- consumes: matching `ResearchQuestionModel`, `ResearchContextPackageModel`, `CandidateWorkflowSetModel`, candidate route fields, user constraint hints, and explicit scientific scope conflict route types
- downstream_consumers: `capability.research.method_modeling_parameter_decisions`, `capability.research.decision_package_to_taskgraph`
- contracts: `WorkflowScoreRecordModel`, `WorkflowScoreMatrixModel`, `RejectedWorkflowRecordModel`, `SelectedWorkflowDecisionModel`, `score_candidate_workflows`, `select_candidate_workflow`
- fixtures: adsorption score matrix with all required dimensions, diffusion selected/rejected rationale, thermochemistry scope-conflict human-review gate
- evidence_refs: task rows `TASK-C2-004`, `PROM-T0013`; `TEST-0701`; contract `chem_compute_campaign.research_input_provenance.v1`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - local fixture candidate routes and transparent score policy only
- real_dependencies:
  - live capability registry, resource envelope, policy registry, approval workflow, method/modeling/parameter decisions, compute authorization, and ResearchDecisionPackage compilation remain missing
- known_limitations:
  - scores and ranks are policy/explainability records only and cannot approve execution, select final scientific methods, compile TaskGraph nodes, or support accepted claims
  - high-cost or scope-conflicting route flags require later approval/policy handling before real compute
- promotion_policy:
  - usable as a provenance-bound local candidate upstream for method/modeling/parameter decision work
  - blocked from dependable-upstream or production promotion until policy-backed scoring, scientific decisions, approval gates, executable compilation, and live evidence resolution exist
- rollback_policy:
  - remove score/decision models, scoring/selection functions, exports, tests, and registry rows
- last_verified: `2026-07-16`

### capability.research.method_modeling_parameter_decisions

- title: MethodDecision, ModelingDecision, and ParameterDecisionSet
- owner_package: `chem_compute_campaign`
- capability_type: research_decision
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: `chem_compute_campaign.scientific_decision.v1`; explicit and freshly revalidated method, modeling, and parameter decision admission for a selected workflow; versioned selected/rejected method profiles; system-model details and unresolved-choice blockers; per-domain parameter values/sources/confidence/preflight/approval/auto-upgrade boundaries; and ML proposal-only downstream validation boundaries
- requires: `capability.research.workflow_score_matrix` and `capability.research.input_provenance_chain` at local candidate use only
- consumes: provenance-bound `ResearchContextPackageModel`, `CandidateWorkflowSetModel`, `SelectedWorkflowDecisionModel`, and caller-supplied `MethodDecisionModel`, `ModelingDecisionModel`, and `ParameterDecisionSetModel`
- downstream_consumers: `capability.research.decision_package_to_taskgraph`
- contracts: `MethodDecisionModel`, `ModelingDecisionModel`, `ParameterDecisionSetModel`, `MethodModelingParameterDecisionModel`, `select_method_and_parameters`
- fixtures: explicit versioned adsorption method/modeling/parameter decisions; missing parameter provenance blocker; versioned adsorption/diffusion/scoring candidate fixtures; ML screening route that proposes VASP/Gaussian/MD validation instead of replacing it
- evidence_refs: task rows `TASK-C2-005`, `PROM-T0014`; `TEST-0702`; contract `chem_compute_campaign.scientific_decision.v1`; `INIT-0301`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - caller-authored local fixture decisions and context evidence refs only
- real_dependencies:
  - durable/live source and policy authority, approved method profiles, source registry persistence, resource envelopes, ResearchDecisionPackage-to-executable-TaskGraph compilation, compute authorization, final input rendering, and authorized validation remain missing
- known_limitations:
  - decisions are local integration records only and cannot establish live source authority, compile a durable executable TaskGraph mainline, render final VASP/Gaussian/MD/ML inputs, approve execution, promote capabilities, or support accepted claims
  - no automatic scientific decision provider exists; callers must supply the three explicit decision objects, and missing/ambiguous decisions block rather than fall back to templates
  - ML screening records can only propose downstream validation candidates and cannot replace VASP/Gaussian/MD validation
- promotion_policy:
  - usable as a local candidate input to the internally promoted compiler contract only; it is not itself promoted scientific authority
  - `PROM-T0016` reviewed and denied dependable-upstream promotion for this decision capability until approved method-profile policy, live source extraction, approval authority, authorization/final-input gates, and scientific validation exist
- rollback_policy:
  - revert `chem_compute_campaign.scientific_decision.v1`, restore the prior fixture contracts only for audit recovery, and return `PROM-T0014` plus `GAP-005` to the fixed-template-blocked state; never restore automatic parameter/default synthesis as accepted production behavior
- last_verified: `2026-07-17`

### capability.research.decision_package_to_taskgraph

- title: ResearchDecisionPackage-gated CampaignSpec and TaskGraph compiler
- owner_package: `chem_compute_campaign`
- capability_type: research_decision
- status: `promoted_internal`
- promotion_level: `internal`
- validation_level: `integration`
- provides: `chem_compute_campaign.research_decision_task_graph.v2`; canonical evidence-binding and graph digests; deterministic typed TaskGraph nodes and edges that retain complete decision/evidence/recovery/provenance refs plus ResearchDecisionPackage, MethodDecision, ModelingDecision, and ParameterDecisionSet authority refs, versions, and content digests, as well as edge role/readiness/invalidation semantics; source-backed TaskCenter and VASP-preview admission without a metadata-losing `WorkflowGraph` downgrade
- requires: `capability.research.input_provenance_chain` and `capability.research.method_modeling_parameter_decisions` at local candidate use only
- consumes: a freshly revalidated evidence-bound `ResearchDecisionPackageModel` and matching `CampaignSpecModel` from the full local C2 decision chain
- downstream_consumers: downstream structure/engine/model implementation and preflight tasks may depend on the typed compiler/admission contract; TaskCenter, VASP preview, and campaign observability remain no-side-effect consumers
- contracts: `RESEARCH_DECISION_TASK_GRAPH_CONTRACT_VERSION`, `ResearchDecisionPackageModel`, `CampaignSpecModel`, `ResearchDecisionTaskGraphModel`, `ResearchDecisionTaskNodeModel`, `ResearchDecisionTaskEdgeModel`, `bind_research_decision_evidence`, `compile_research_decision_task_graph`, `compile_task_graph_from_research_decision`
- fixtures: evidence-bound adsorption package and payload index; deterministic graph JSON round trip; missing/tampered ref, copied package, generic graph, handwritten request, non-engine executable-node, and package/graph mismatch refusals
- evidence_refs: `PROM-T0013` to `PROM-T0016`, `TEST-0701` to `TEST-0704`, `INIT-0300` to `INIT-0303`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - local fixture source/evidence/recovery/provenance refs and no-write TaskCenter/VASP-preview/campaign observability records
- real_dependencies:
  - live/durable source and policy authority, persistent TaskGraph/TaskCenter services, policy-backed approvals, authorization gates, resource budgets, artifact destinations, final input rendering, runner submission, provenance emission, and authorized scientific validation remain missing
- known_limitations:
  - the typed TaskGraph is a deterministic serializable local integration record, not a persisted authoritative graph or dispatch approval
  - direct Mission/CLI/Web/MCP/template to executable TaskGraph remains forbidden; engines cannot bypass this contract to render final inputs or invoke runners
  - internal promotion covers compiler/admission behavior only; local hashes and fixture refs do not establish live evidence authority, scientific acceptance, claim release, executable readiness, or production readiness
- promotion_policy:
  - approved as a dependable internal no-side-effect contract for compiling and admitting typed research-decision TaskGraphs in downstream implementation, integration, and preflight work
  - not approved as source/evidence authority, scientific decision approval, persistent TaskGraph/TaskCenter truth, final-input readiness, authorization, runner dispatch, claim release, or production capability; those require their own open-gap evidence and promotion records
- rollback_policy:
  - revert `chem_compute_campaign.research_decision_task_graph.v1`, restore `PROM-T0015` and `GAP-005` to the metadata-losing compiler state for audit only, and do not restore handwritten or generic-WorkflowGraph bypasses as accepted behavior
- last_verified: `2026-07-17`

### capability.source.crossref_dry_run_search

- title: Crossref dry-run request preview and normalized fixture search
- owner_package: `chem_compute_lit`
- capability_type: source_provider
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: dry-run provider metadata, fixture-backed normalized records, request preview, engineering-only evidence
- requires: source provider contracts, fixture data, campaign dry-run consumer
- consumes: campaign literature query and provider registry metadata
- downstream_consumers: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- contracts: `SourceProvider`, `EvidenceRecord`, `CrossrefDryRunAdapter`
- fixtures: Crossref fixture-backed record sample
- evidence_refs: task rows `TASK-0011`, `TASK-0052`
- mock_dependencies:
  - `dry_run_preview` because no live Crossref call occurs
- dry_run_dependencies:
  - request preview and normalized fixture records only
- real_dependencies:
  - live provider implementation still missing
- known_limitations:
  - evidence ceiling remains engineering validation only
  - not valid for accepted or external scientific claims
- promotion_policy:
  - may be used as a dry-run upstream for engineering integration
  - not sufficient for real source-provider closure
- rollback_policy:
  - revert to prior fixture-backed provider metadata path
- last_verified: `2026-06-20`

### capability.structure.scientific_validation_gates

- title: Versioned topology, units, reference-state, and method-profile validation gates
- owner_package: `chem_compute_core`
- capability_type: structure_scientific_validation
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `L2 contract_validated`
- provides: stable `GateResult` IDs for topology/ref/count/review consistency, explicit coordinate units and Pint-verified conversion factors, source/value/unit/condition/policy/method-bound reference-state completeness, implicit-default refusal, same-version method-profile drift refusal, copied-model revalidation, and canonical method-profile SHA-256 plus reconstructed engine-family evidence
- requires: caller-supplied `CanonicalStructure` or `CanonicalMolecule`, `CoordinateSet`, `TopologyDescriptor`, `TopologyReviewPacket`, `StructureUnitConversion`, `ReferenceState`, `StructureConditionSet`, and `MethodProfile`; lazy Pint from the PROM-T0017 `structure` extra
- consumes: `capability.common.source_knowledge_structure_contracts`; PROM-T0017 dependency path; caller-owned explicit scientific decisions from PROM-T0014
- downstream_consumers: completed `PROM-T0019` calibrated reference-state examples and `capability.structure.final_input_approval` at candidate scope only
- contracts: `chem_compute_core.structure_scientific_validation.v1`; `core.structure.topology.v1`; `core.structure.units.v1`; `core.structure.reference_state.v1`; `core.structure.method_profile.v1`
- fixtures: in-memory explicit water topology, coordinate conversion, reference-state/condition, and Gaussian method-profile records in `packages/chem_compute_core/tests/test_structure_scientific_validation.py`; recorded-real H2 job `41472` with explicit `298.15 K`, `1 atm`, method profile, units, source hashes, gate hashes, and engineering-only release policy; prior H2 job `41300` remains a negative fixture because its thermochemical conditions were absent
- evidence_refs: `PROM-T0018`; `PROM-T0019`; `TEST-0706`; `TEST-0707`; `run.prom-t0019-gaussian-h2-thermo-41472`; interface `IF-0012`; interface `IF-0152`; component `Structure scientific validation gates v1`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - local caller-supplied fixture records, recorded-real H2 projection, and optional dependency APIs only; no persisted authority or transferable scientific calibration
- real_dependencies:
  - one authorized H2 engineering calibration package is available; multi-system/multi-method calibration, authoritative source/evidence resolution, persistent validation/profile records, final-input materialization, and real scientific qualification remain missing
- known_limitations:
  - gate PASS proves only internal consistency of supplied records, not that topology, reference values, conditions, or method choices are scientifically correct
  - H2 at HF/STO-3G is a single low-level execution calibration and does not establish transferability, accuracy, accepted science, or publication readiness
  - no topology repair, charge/spin/protonation/conformer selection, reference-state creation, final-input approval, runner dispatch, claim release, or production readiness is provided
- promotion_policy:
  - usable as a candidate fail-closed validation dependency for calibrated examples and final-input approval implementation/tests
  - blocked from internal or production promotion until broader calibrated reference evidence, authoritative persistence, engine qualification, and real scientific qualification exist
- rollback_policy:
  - remove `structure_validation.py`, its core exports/tests, and IF-0152/component/document registry rows; retain the underlying shared DTOs and PROM-T0017 optional dependencies
- last_verified: `2026-07-17`

### capability.structure.final_input_approval

- title: Shared evidence-bound final input approval
- owner_package: `chem_compute_core`
- capability_type: final_input_evidence_admission
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `L2 contract_validated`
- provides: one versioned core request/decision contract that binds a VASP, Gaussian, MD, or ML input candidate ref and canonical content SHA-256 to typed canonical-object, coordinate, conversion, unit, topology/review, condition, reference-state, consistency, method-profile/reconstructed-engine/digest, calibrated-reference, ResearchDecisionPackage, MethodDecision, ModelingDecision, ParameterDecisionSet, and four passing structure-gate refs; deterministic SHA-256 approval IDs; copied-model and ref-time nested-content reconstruction; engine/candidate ref/content binding; MD system+protocol composite hashing; ML frozen DatasetSnapshot retention; engine-local exposed-ref checks; complete-decision VASP/Gaussian submit preflight admission
- requires: `capability.structure.scientific_validation_gates`; one explicit calibration evidence ref from `PROM-T0019`; the internally promoted no-side-effect research decision compiler/admission contract from `PROM-T0016`; caller-owned engine preview/render receipt identity
- consumes: `FinalInputApprovalRequest`, `FinalInputApprovalDecision`, `GateResult`, `DomainRef`, and existing VASP/Gaussian/MD/ML preview contracts only
- downstream_consumers: candidate final-input materialization and qualification tasks `PROM-T0029`, `PROM-T0033`, and `PROM-T0037`; future ML job-spec materialization after its separate model registry/dependency gates
- contracts: `chem_compute_core.final_input_approval.v1`; `core.final_input_approval.consume.v1`; interface `IF-0153`
- fixtures: `fixtures/core/final_input_approval_complete_request.json`; core missing/ref-type/duplicate/gate/digest/engine/copy/nested-mutation/candidate tests; VASP/Gaussian canonical-object/coordinate/method binding tests; MD system+protocol mutation tests; ML frozen-dataset mutation tests; VASP/Gaussian complete-decision submit-preflight and tamper refusals
- evidence_refs: `PROM-T0020`; `PROM-T0016`; `PROM-T0018`; `PROM-T0019`; `TEST-0708`; interface `IF-0153`; component `Final input approval contract v1`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - caller-supplied in-memory refs, gates, and engine previews; the complete fixture uses representative IDs and the recorded H2 calibration ref without resolving a persistent authority
- real_dependencies:
  - authoritative structure/conversion/decision/calibration/evidence lookup, persistent approval records, authorized input materialization, POTCAR/checkpoint/force-field/model artifacts, production storage, runner transport, and engine scientific qualification remain missing
- known_limitations:
  - typed refs and deterministic hashes prevent local omission, substitution, copied-model, same-ID content mutation, cross-engine method-profile declaration, and cross-candidate bypasses but are not signatures or persistent authority resolution
  - an approval proves only that the supplied candidate package is internally complete at an `engineering_validation` ceiling; it does not prove the supplied scientific evidence is correct or transferable
  - the candidate digest is not a digest of later materialized VASP or Gaussian file bytes; POSCAR/INCAR/KPOINTS/POTCAR and GJF artifact equality remains blocked on `PROM-T0029` and `PROM-T0033`
  - no file write, input materialization, compute authorization, runner dispatch, remote mutation, scientific success, claim release, dependable-upstream promotion, or capability promotion is provided
- promotion_policy:
  - usable as a candidate fail-closed contract by downstream engine materialization tasks only when those tasks preserve their separate scientific-default, authorization, storage, real-compute, and promotion gates
  - blocked from dependable-upstream or production promotion until authoritative resolution/persistence and engine qualification evidence exist
- rollback_policy:
  - remove `final_input_approval.py` from core and engines, restore VASP/Gaussian preflight fields only through a new versioned contract rather than a naked-ref compatibility layer, and remove IF-0153/component/fixture/test rows
- last_verified: `2026-07-17`

### capability.structure.source_provider_catalog_mcp

- title: Structure source provider catalog and bounded MCP handoff package
- owner_package: `tools/mcp`
- capability_type: structure_source_provider_catalog
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: developer-tool provider catalog rows, source-record dry-run/fixture replay, live provider metadata retrieval for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB, CIF source snapshot canonicalization through managed pymatgen, plus bounded structure handoff packages with source artifact refs, canonical object refs, conversion receipt refs, lineage refs, domain-readiness refs, and task-family structure gate refs
- requires: source registry provider candidates, `chem-structure` MCP runtime, fixture payloads for replay, environment-variable secret refs only, and bounded external provider metadata calls
- consumes: provider ID, optional record ID, optional fixture payload, optional live mode, bounded timeout, and secret environment variables without emitting secret values
- downstream_consumers: future persisted structure canonicalization, conversion receipt, lineage, engine preflight, and VASP safe-submit MCP slices
- contracts: `structure_provider_catalog`, `structure_resolve_source_record`, `structure_prepare_canonical_package`
- fixtures: inline COD fixture replay in `packages/chem_compute_core/tests/test_project_mcp_structure.py`
- evidence_refs: task rows `TASK-0098`, `TASK-0101`, `TASK-0103`, `TASK-0107`, `TASK-0109`, `TEST-0520`, `TEST-0521`, `INIT-0153`
- mock_dependencies:
  - `fixture_replay` because raw provider payload hashes are fixture-backed
- dry_run_dependencies:
  - dry-run source-record preview remains available for missing-secret or no-network inspection
- real_dependencies:
  - product source artifact persistence, authoritative canonical structure models, conversion receipt persistence, lineage gate persistence, and structure quality gate persistence remain missing
- known_limitations:
  - provider responses have `source_metadata_only` evidence ceilings and cannot support accepted or external scientific claims
  - missing required API keys block required-token providers; optional tokens or contact emails are reported only as environment-variable refs
  - no API key, token, contact email value, POTCAR content, source artifact file, or remote state is emitted
  - live metadata retrieval hashes bounded provider responses and records status, content type, content length, and adapter metadata only; raw provider payloads are not persisted or exposed
  - `structure_prepare_canonical_package` emits local MCP handoff refs and, for CIF snapshots, a local canonical POSCAR handoff only; they are not final input approval, product artifact records, accepted claim evidence, or scientific success
  - VASP safe-submit consumes these refs only as a pre-submit hard gate for structure-sensitive families
- promotion_policy:
  - usable as a developer-tool upstream for future source-chain and canonicalization slices only
  - blocked from internal or production promotion until persisted source artifacts, canonicalization, conversion receipts, lineage, and structure quality gates exist
- rollback_policy:
  - remove `structure_provider_catalog`, `structure_resolve_source_record`, `structure_prepare_canonical_package`, related tests, and registry rows
- last_verified: `2026-07-08`

### capability.artifact.materialized_input_bundle

- title: Materialized input bundle preview contract
- owner_package: `chem_compute_core`
- capability_type: artifact_provenance
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: task-linked input-bundle preview, dry-run file-manifest observability, and artifact count observability
- requires: `CalculationEngine.render_inputs`, artifact contracts
- consumes: dry-run task, method profile, workdir preview
- downstream_consumers: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- contracts: `MaterializedInputBundle`, `MaterializedInputFile`
- fixtures: no-write dry-run bundle preview and VASP file manifest for `POSCAR`, `INCAR`, `KPOINTS`, and `POTCAR`
- evidence_refs: task rows `TASK-0014`, `TASK-0035`, `TASK-0051`
- mock_dependencies:
  - `contract_mock` for file materialization side effects
- dry_run_dependencies:
  - no-write bundle preview only
- real_dependencies:
  - real bundle materialization, final-input approval, POTCAR selection, and artifact storage remain missing
- known_limitations:
  - bundle observability and file-manifest metadata do not prove executable renderer closure, final input readiness, artifact promotion, or real VASP execution
- promotion_policy:
  - usable for dry-run integration, not for production rendering closure
- rollback_policy:
  - revert to engine-local preview shape
- last_verified: `2026-07-06`

### TASK-0051 VASP dry-run input manifest snapshot

- completed_at: `2026-07-06`
- evidence_base: current HEAD before edits `ba76f24ebf2e70f35bdaa834ad3f726e64ad8d3a`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query results, `tools/start_task_context.py --task-id TASK-0051 --include-git-status`, official VASP input-file pages, PyPI metadata for `pymatgen`/`ase`/`atomate2`/`custodian`/`jobflow`, legacy manifest path inspection, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local use of the ResearchDecisionPackage-gated readiness package from `TASK-0076`, existing core `MaterializedInputBundle`, and existing VASP dry-run renderer skeleton
- closure_gate_result: `capability.artifact.materialized_input_bundle` adds a no-write VASP file manifest observable through the renderer and campaign CLI dry-run payload, but remains fixture/dry-run only
- downstream_usability: usable only for no-real-compute input-manifest inspection; not final-input approval, not runner dispatch, not POTCAR selection, not artifact/provenance store authority, not evidence-ledger authority, not claim release, and not capability promotion

### capability.runner.local_noop_authorized_run

- title: Authorized no-op runner and compute-run ledger flow
- owner_package: `chem_compute_core`
- capability_type: runner
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: runner admission preview, ticket-backed runner admission preview helper, authorization gate, budget gate, no-op run receipt, ticket-backed no-op run helper, provenance events, compute-run row formatting
- requires: `ComputeAuthorization`, optional `AuthorizationTicketModel` bridge, runner contracts, local dry-run command preview
- consumes: engine render preview and campaign task refs
- downstream_consumers: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- contracts: `Runner`, `NoOpRunner`, `NoOpRunnerAdmissionPreview`, `NoOpRunReceipt`, `ComputeRunRegistryEntry`, `RunObservation`, `ArtifactReceipt`, `ProvenanceEvent`, `preview_no_op_runner_admission_from_ticket`, `execute_authorized_no_op_run_from_ticket`
- fixtures: no-submit runner admission preview and authorized no-op run only
- evidence_refs: task rows `TASK-0015`, `TASK-0084`, `TASK-0099`, `TEST-0505`, `INIT-0143`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - `authorized_noop_run`
- real_dependencies:
  - real runner adapter, SSH, SLURM, or executable integration remain missing
- known_limitations:
  - no-op receipts are engineering validation only
  - runner admission previews are fixture-local and explicitly not dispatch approval or real runner authority
  - ticket-backed helpers only convert issued tickets into local `ComputeAuthorization` objects before existing no-op gates; they do not create approval workflows, TaskCenter admissions, stores, or real runner authority
  - no external compute occurred
- promotion_policy:
  - valid as a dry-run upstream dependency
  - not a substitute for local or external real execution validation
- rollback_policy:
  - revert to pre-runner dry-run path
- last_verified: `2026-06-20`

### capability.runner.ssh_slurm_transport

- title: Profile-bound SSH/Slurm runner transport
- owner_package: `chem_compute_ops`
- capability_type: runner_transport
- status: `promoted_internal`
- promotion_level: `internal`
- validation_level: `authorized_external_hpc_runner_lifecycle`
- closure_level: `L6 authorized_external_or_hpc_validated`
- provides: frozen `chem_compute_ops.ssh_slurm_transport_profile.v1`; exact runner-profile/SSH-target/remote-root/real-executable/lifecycle-command/timeout/plugin/source-ref binding; defensive copied-profile reconstruction; executor-profile equality; default concrete OpenSSH transport; `shell=False` local argument lists; POSIX remote quoting; strict host-key, no-TTY, no-forwarding, no-local-command options; `sbatch`-only submit; ticket-first no-transport refusal; current-source MCP profile projection; warning-free tar data-filter extraction; simulated submit/status/log/checksum/cancel results bound to action-scoped authorization receipts, ordered P0 lifecycle-event refs, artifact refs, read-only fixture evidence lineage, and typed operational failure classes; one authorized current-source idle-node lifecycle with normal completion, owned cancellation, real logs, six SHA-256 receipts, rich accounting, 19 product authorization receipts, and preserved execution evidence
- requires: shared `RunnerPort`; `SshSlurmRunner` lifecycle skeleton from `SYS-T0036`; candidate ticket/decision-receipt enforcement from `PROM-T0002`/`PROM-T0003`; bounded storage/replay prerequisites from `PROM-T0008`/`PROM-T0012`; configured system OpenSSH; current-source MCP profile metadata
- consumes: `RunnerSubmitRequest`, `RunnerPollRequest`, `RunnerLogStreamRequest`, `RunnerArtifactCollectionRequest`, `RunnerCancelRequest`, ticket-projected `ComputeAuthorization`, and one authorization-scoped remote workdir under the configured root
- downstream_consumers: `PROM-T0029`, `PROM-T0033`, and `PROM-T0037` may use the exact registered shared port/profile for separately authorized internal input-handoff and qualification implementation; their scientific defaults, materialization, storage, qualification, and promotion gates remain independent
- contracts: `chem_compute_ops.ssh_slurm_transport_profile.v1`; `IF-0002`; `IF-0118`; component `Profile-bound SSH/Slurm runner`
- fixtures: profile-copy/target/path/executable/command/timeout refusal tests; argument-list and POSIX-quoting capture; local timeout/missing-executable normalization; submit/poll/log/checksum/cancel/accounting recording executor; coherent receipt/event/artifact/evidence lineage; typed submit/scheduler/collection/cancel failure matrix; current-source MCP profile subprocess; safe tar extraction and unsafe-link rejection
- evidence_refs: `PROM-T0021`; `TEST-0709`; `INIT-0308`; `PROM-T0022`; `TEST-0710`; `INIT-0309`; `PROM-T0023`; `auth.prom-t0023-runner-lifecycle-20260717-v1`; execution JSONL; jobs `41482` and `41483`; manifest sha256 `48214347b99364b0b651a48789766efd8a5c0b1f9945645d7cf9e0ca6b7ec4dc`; `TEST-0711`; `INIT-0310`; `PROM-T0024-001`; `TEST-0712`; `INIT-0311`; historical `SYS-T0036`, `SYS-T0037`, job `41293`, `PROM-T0002`, `PROM-T0003`, `PROM-T0008`, and `PROM-T0012`
- mock_dependencies:
  - `RecordingRemoteExecutor` remains regression coverage for failure classes and reference binding; real lifecycle acceptance no longer depends on it
- dry_run_dependencies:
  - the deterministic preflight performs current-source/profile/payload admission without side effects; it cannot replace the recorded real lifecycle
- real_dependencies:
  - system `OpenSSH_for_Windows_9.5p1`, configured `yzw-cluster` host key/credentials, Slurm, and idle `cn8` were exercised through `yzw-cluster.slurm`; job `41482` completed and owned job `41483` was cancelled after startup observation, each with one node and one CPU
- known_limitations:
  - real validation covers one cluster, account, profile, namespace, scheduler, and short non-science marker workload; multi-cluster failover and sustained operations are unproven
  - generic MCP remote shell/scheduler/transfer tools remain separately authorized developer/operator surfaces and cannot be cited as product RunnerPort evidence
  - runner state and authorization receipt journal remain process-local and were exported to immutable evidence; durable external state/receipt authority is incomplete
  - input staging, artifact byte transfer/storage, durable restart/takeover, recovery dispatch, engine science, claim release, and production use are not provided
- promotion_policy:
  - internally dependable only for ticket-backed submit, poll, log streaming, checksum collection, and owned cancellation through the exact registered profile in an authorization-scoped live process
  - every downstream real action still requires its own authorization, exact profile/path/resource/artifact/stop binding, execution evidence, and engine-specific gates; production use remains blocked
- rollback_policy:
  - remove `PROM-T0024-001`, return this capability and `IF-0002`/`IF-0118` to `authorized_real_validated`/`candidate`, re-open `GAP-008`, and block new downstream runner dependencies while preserving authorization/job/log/hash/accounting evidence and the remote namespace; do not add a legacy compatibility layer or delete audit artifacts
- last_verified: `2026-07-17`

### capability.vasp.oszicar_fixture_replay

- title: VASP OSZICAR parser fixture replay
- owner_package: `chem_compute_vasp`
- capability_type: parser
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: `fixture_replay`
- provides: parsed-result replay, parser-quality gate, convergence summary, parser provenance refs
- requires: checked-in OSZICAR fixture and VASP parser contract
- consumes: synthetic or fixture-backed OSZICAR text
- downstream_consumers: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- contracts: `ParserFixtureReplay`, `ParsedResult`, `GateResult`, `EvidenceRecord`, `ProvenanceEvent`
- fixtures: synthetic OSZICAR replay
- evidence_refs: task rows `TASK-0013`, `TASK-0050`, `TASK-0053`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - `fixture_replay`
  - `parser_replay`
- real_dependencies:
  - collected raw outputs, real VASP execution, and artifact-store integration remain missing
- known_limitations:
  - parser replay capability is not full engine closure
  - evidence ceiling remains engineering validation only
- promotion_policy:
  - usable as a fixture-replay upstream only
  - not promotable to production parser readiness without stronger closure
- rollback_policy:
  - revert to earlier replay parser contract
- last_verified: `2026-06-20`

### capability.ops.installed_runtime_freshness

- title: installed Chem MCP freshness and automation heartbeat alignment
- owner_package: `chem_compute_core`
- capability_type: runtime_governance
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: current-source pure contracts only
- closure_level: `L4 dry_run_integration_validated`
- provides: source/installed catalog comparison; source-authoritative alias retirement states; ledger-aligned automation heartbeat receipts
- contracts: `chem_compute_core.installed_runtime.v2`; `IF-0169`
- evidence_refs: `TASK-0188`; `TEST-0742`; prior `TASK-0179`/`TEST-0733` superseded for alias-retirement semantics
- known_limitations: no post-v2 installed-copy sync, no live catalog validation, no yzw-cluster smoke
- last_verified: `2026-07-21`; `TEST-0742`

### capability.knowledge.claim_authority

- title: durable claim qualification tiers and release authority
- owner_package: `chem_compute_knowledge`
- capability_type: claim_governance
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: current-source pure contracts only
- closure_level: `L4 dry_run_integration_validated`
- provides: screening/CI_NEB/static/claim_ready tiers; core-policy-governed fail-closed release projection; permanent scientific-success false
- contracts: `chem_compute_knowledge.claim_authority.v2`; core `ClaimReleasePolicy`; `IF-0168`
- evidence_refs: `TASK-0188`; `TEST-0742`; prior `TASK-0178`/`TEST-0732` superseded for release semantics
- known_limitations: caller-supplied qualification is not persisted authority; external release is always blocked; no installed/live publication workflow
- last_verified: `2026-07-21`; `TEST-0742`

### capability.vasp.scientific_gates

- title: versioned VASP scientific qualification gates
- owner_package: `chem_compute_vasp`
- capability_type: scientific_validation
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: current-source pure/fixture assessments only
- closure_level: `L4 dry_run_integration_validated`
- provides: exactly one magnetism, topology, path-quality, static-settings, and system-quality gate under one profile; derived ceilings; permanent no-claim flags
- contracts: `chem_compute_vasp.scientific_gates.v2`; `IF-0167`
- evidence_refs: `TASK-0188`; `TEST-0742`; prior `TASK-0177`/`TEST-0731` superseded for bundle-integrity semantics
- known_limitations: no real VASP evidence ingestion path in this task; cannot release claims
- last_verified: `2026-07-21`; `TEST-0742`

### capability.campaign.submission_gate_saga

- title: atomic submission admission and recoverable submit saga
- owner_package: `chem_compute_core`; in-memory adapter in `chem_compute_ops`
- capability_type: execution_admission
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: current-source pure contracts plus in-memory saga store only
- closure_level: `L4 dry_run_integration_validated`
- provides: one multi-condition submission gate; idempotent profile-bound saga steps; compensation without science/claim authority
- requires: authorization tickets, runner profile refs, fencing tokens, structure/input hashes, parent readiness signals
- downstream_consumers: later authorized real-scheduler acceptance; WP-09/10 science/claims remain independent
- contracts: `chem_compute_core.submission_gate.v2`; `chem_compute_core.submission_saga.v2`; `IF-0166`
- evidence_refs: `TASK-0188`; `TEST-0742`; prior `TASK-0176`/`TEST-0730` superseded for fencing/idempotency semantics
- known_limitations:
  - no real scheduler mutation or installed MCP path
  - cannot authorize science success or claim release
- promotion_policy: candidate only; real scheduler acceptance is a separate hard gate
- last_verified: `2026-07-21`; `TEST-0742`

### capability.campaign.redis_fenced_lease

- title: fenced campaign ownership lease with stall and warning notifications
- owner_package: `chem_compute_core`; in-memory and Redis adapters in `chem_compute_ops`
- capability_type: campaign_state_authority
- status: `integration_validated`
- promotion_level: `promoted_internal`
- validation_level: current-source pure/in-memory, deterministic provider-transaction tests, and authorized real Redis v2 acceptance
- closure_level: `L6 authorized_external_or_hpc_validated` for isolated local Redis only
- provides: owner-bound fenced-lease acquire/renew/release; highest-token advance checks; collision-free Redis keys; atomic bounded history and warning rate-limit retries; strict single-winner acquisition; fencing token monotonic progression
- requires: campaign aggregate keys from ledger authority; monitor observation samples from TASK-0170 shape
- consumes: campaign/task ownership keys, observation hashes, warning codes
- downstream_consumers: WP-08 saga; WP-11 heartbeat under fresh exact-profile tickets only
- contracts: `chem_compute_core.fenced_lease.v2`; `chem_compute_core.monitor_trend.v1`; `IF-0165`
- evidence_refs: `TASK-0188`; `TEST-0742`; `AUTH-REDIS-V2-001`; `RUN-AUTH-REDIS-V2-001`; TASK-0175/TEST-0729 and TASK-0184-002 retained as invalidated historical evidence
- known_limitations:
  - authorized for isolated local Redis only (Windows Redis 5.0.14.1 validated)
  - shared production Redis HA/TLS/backup/ops denied pending PROM stage
  - multi-tenant Redis, persistence configuration, cluster mode, sentinel not validated
  - science, claims, and external release remain blocked
- promotion_policy:
  - promoted_internal: authorized real Redis v2 acceptance completed 2026-09-17
  - shared production denied: requires HA/TLS ops validation, multi-tenant isolation, backup/recovery, monitoring integration
- last_verified: `2026-09-17`; `AUTH-REDIS-V2-001`; all atomicity and real acceptance tests pass

### capability.campaign.postgresql_ledger_authority

- title: evidence-bound PostgreSQL campaign operational ledger
- owner_package: `chem_compute_core`; PostgreSQL adapter in `chem_compute_ops`
- capability_type: campaign_state_authority
- status: `promoted_internal`
- promotion_level: `internal`
- validation_level: current-source pure/fake contracts plus one authorized isolated loopback PostgreSQL 18.4 acceptance profile
- closure_level: `L6 authorized_external_or_hpc_validated` for the exact isolated profile only
- provides: immutable `chem_compute_core.campaign_ledger.v1`; monotonic operational transition matrix; canonical request/event hashes; exact prior/parent event binding; aggregate/version/idempotency/ref/evidence replay; deterministic event ID; append-only event and rebuildable projection migrations; authorized single-transaction append; exact/read/rebuild/active projections; typed sanitized read failures; real-provider trigger/concurrency/rollback/cleanup evidence under TASK-0173
- requires: promoted-internal bounded `IF-0154` metadata adapter foundation, fresh task-specific authorization for any real database use, and completed current-source observation/parser upstreams from TASK-0168 to TASK-0171
- consumes: task/plan lineage, authorization receipt hashes, input hashes, runner/submission/job receipts, scheduler observations, collected output hashes, and parser evidence
- downstream_consumers: WP-07 fenced monitoring/history; WP-08 submission saga; WP-11 heartbeat migration under fresh exact-profile tickets only; WP-09/10 may consume operational facts only through independent science/claim gates
- contracts: `chem_compute_core.campaign_ledger.v1`; `IF-0164`; `CampaignLedgerTransitionRequest`; `CampaignLedgerEvent`; `CampaignLedgerProjection`; `CampaignLedgerAppendReceipt`; `CampaignLedgerReadError`; `PostgresqlCampaignLedgerAdapter`
- fixtures: legal/illegal matrix, evidence-free refusal, prior/projection/parent tamper, aggregate/idempotency/hash/ref replay, corrupt projection/replay receipts, complete event-chain validation, active state/JSON drift, authorization-denial receipt consistency, stateful fake transaction rollback, duplicate event ID, authorization refusal, active tasks, corrupted/failed reads, migration/trigger DDL; real selector under TASK-0173
- evidence_refs: `TASK-0172`; `TEST-0726`; `INIT-0324`; `TASK-0173`; `TEST-0727`; `INIT-0325`; `IF-0164`; `TASK-0184`; `TEST-0738`; readiness/design/plan dated `2026-07-20`; final v3 audit sha256 `38e64bbceea8c6327165797a6c18f14ffa24f199c4e65551e49201aa5afe211c`
- mock_dependencies:
  - stateful fake cursor/connection remains authoritative for exhaustive corruption cases not economically re-run on every real acceptance
- dry_run_dependencies: none for the accepted isolated profile
- real_dependencies:
  - accepted only for exact authorized loopback PostgreSQL profile/namespace; shared production PostgreSQL remains unvalidated
- known_limitations:
  - allowed actions are transition candidates, not submission permission
  - no shared-production PostgreSQL, HA/TLS/backup/PITR, multi-tenant authority, scientific qualification, claim release, or production promotion
- promotion_policy:
  - `TASK-0184-001` approves bounded internal use only under fresh exact-profile tickets; shared-production and `promoted_production` denied
- rollback_policy:
  - remove `TASK-0184-001` / return status to `authorized_real_validated` / `candidate`, block shared-authority claims, preserve TASK-0172/0173 evidence
- last_verified: `2026-07-21`; promotion review `TASK-0184-001`

### capability.vasp.neb_observation_parser

- title: bounded VASP/NEB parser completeness observation
- owner_package: `chem_compute_vasp`; current-source MCP projection in `tools/mcp`
- capability_type: parser
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: current-source pure/fixture/local integration only
- provides: immutable `chem_compute_vasp.neb_observation.v1`; local `workdir` and remote `target + remote_workdir` routing; one bounded parser-file snapshot; exact target/trusted-workdir/root/image binding; per-image ionic step, energy, last complete force maximum, required-accuracy and fatal-marker states, representation fingerprints, and complete finite local moments; explicit partial/unknown and permanent no-promotion semantics
- requires: completed TASK-0156 remote-read safety, TASK-0168 canonical MCP schema/error behavior, TASK-0169 transport/path receipts, TASK-0170 coherent monitor snapshot, and existing VASP text parser/fatal-marker patterns
- consumes: bounded local files or approved root/image parser frames plus `chem_compute_core.transport_observation.v1` and `chem_compute_core.monitor_snapshot.v1`
- downstream_consumers: WP-06 durable campaign authority may persist observations; WP-08 may consume structure/restart evidence only after its own gate; WP-09/10 may consume parser facts only through separate versioned scientific and claim gates; WP-11 owns installed/live parity
- contracts: `chem_compute_vasp.neb_observation.v1`; `VaspNebObservation`; `IF-0163`; `vasp_parse_neb`; `vasp_neb_check`; remote `vasp_validate_incar_profile`
- fixtures: pure complete/partial/truncated/fatal/force/local-moment parser fixtures; framed remote monitor snapshots; target/path/root/alias/trusted-workdir failures; local compatibility fixtures
- evidence_refs: `TASK-0171`; `TEST-0725`; `INIT-0323`; `IF-0163`; readiness and implementation plan under `docs/execution/readiness/TASK-0171.md` and `docs/superpowers/plans/2026-07-20-remote-vasp-neb-parser-chain.md`
- mock_dependencies:
  - framed snapshot transport and remote workdir observations are fixture/mocked evidence
- dry_run_dependencies:
  - local filesystem fixtures and current-source direct handlers only
- real_dependencies:
  - installed MCP freshness, live SSH/Slurm commands, remote filesystem/version parity, full collected artifacts, durable campaign state, and scientific/claim authority remain missing
- known_limitations:
  - bounded tails can omit earlier or incomplete records; absence remains unknown when truncation prevents a negative conclusion
  - required-accuracy text, force parsing, local moments, fatal markers, and representation fingerprints are observations, not scientific convergence, physical equivalence, magnetic validity, path quality, barrier validity, or claim readiness
  - the contract cannot submit, authorize, persist authoritative state, release claims, or promote capability
- promotion_policy:
  - usable only as a candidate current-source parser-completeness upstream for separately gated WP-06/08/09/10 implementation
  - not promotable to internal or production parser readiness until WP-11 installed/live parity and complete-artifact/operational evidence are independently accepted
- rollback_policy:
  - remove `IF-0163` and the snapshot parser-file projection, restore WP-04 monitor-only image observations, and block downstream use while preserving TASK-0171 failure/test evidence; do not restore local Windows resolution of remote POSIX paths or infer science from legacy barrier fields
- last_verified: `2026-07-20`; `TEST-0725`, repository/diff closeout, and specification/code-quality re-reviews approved in current source

### capability.vasp.task_family_intake

- title: VASP task family intake decision slice
- owner_package: `chem_compute_vasp`
- capability_type: vasp_task_family_decision
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: `fixture_replay`
- closure_level: `L2 fixture_decision_validated`
- provides: fixture-level `VaspTaskFamilyIntakeRequest`, `VaspTaskFamilyDecision`, `VaspTaskFamily`, and a pure `classify_vasp_task_family` function that maps mission/goal text to a bounded VASP task family decision
- requires: current Chem Compute mission/research-decision context for fixture-level refs only; no persistent MissionService, TaskGraph compiler, input compiler, runner, remote tool, or state store is required by this package slice
- consumes: local request ID, mission ref, goal summary, target-system metadata, requested properties, and source refs
- downstream_consumers: future `capability.vasp.input_preview_compile`, future ResearchDecisionPackage-to-VASP preview bridge, and no-real-compute campaign observability slices
- contracts: `VaspTaskFamilyIntakeRequest`, `VaspTaskFamilyDecision`, `VaspTaskFamily`, `classify_vasp_task_family`, `QualificationBoundaryError`, `ForbiddenSideEffectError`
- fixtures: `fixtures/vasp/task_family_intake_minimal.json`
- evidence_refs: task row `TASK-0078`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-only mission/goal text classification and local DTO validation
- real_dependencies:
  - ResearchDecisionPackage integration, TaskGraph node binding, VASP input preview compile, POTCAR policy, final input approval, runner admission, artifact/provenance/evidence persistence, and accepted scientific validation remain missing
- known_limitations:
  - decisions are local intake records only and do not compile POSCAR/INCAR/KPOINTS/POTCAR, select POTCAR, write files, create TaskGraphs, submit jobs, mutate remote state, create accepted claims, produce scientific conclusions, or promote capability
  - ambiguous or unsupported requests return `review_required` or `unsupported` and must be routed back to research-decision scope rather than coerced into executable input previews
- promotion_policy:
  - usable as a fixture-level upstream for later VASP input-preview compile planning only
  - blocked from internal or production promotion until ResearchDecisionPackage/TaskGraph binding, input preview compilation, authorization/artifact/evidence integration, and stronger validation exist
- rollback_policy:
  - remove `chem_compute_vasp.task_families`, package exports, fixture, tests, and registry rows
- last_verified: `2026-07-06`

### capability.vasp.input_preview_compile

- title: VASP input preview compile receipt
- owner_package: `chem_compute_vasp`
- capability_type: vasp_input_preview_receipt
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: `fixture_replay`
- closure_level: `L2 fixture_preview_contract_validated`
- provides: fixture-level `VaspInputPreviewRequest`, `VaspInputTextPreview`, `VaspInputPreviewReceipt`, a pure `compile_vasp_input_preview` function that emits planned INCAR/KPOINTS/POSCAR/POTCAR role previews plus no-write text previews for INCAR/KPOINTS/POSCAR while keeping POTCAR selection blocked, a pure `build_vasp_preview_materialized_input_bundle` helper that converts an existing preview receipt into a no-write `MaterializedInputBundle` preview, a pure `evaluate_vasp_input_materialization_readiness` helper that reports why the preview bundle is not yet final-input materializable, a pure `preview_vasp_input_materialization_authorization` helper that maps readiness plus `ComputeAuthorization` into blocked final-input/POTCAR/filesystem authorization gates, and a pure `build_vasp_final_input_materialization_preflight` helper that packages that preview bundle/readiness/authorization chain into a no-write `VaspFinalInputMaterializationPreflight` handoff before any future final input compiler
- requires: supported `VaspTaskFamilyDecision`, ResearchDecisionPackage ref, TaskGraph ref, MethodDecision ref, ModelingDecision ref, ParameterDecisionSet refs, authorization ticket ref, periodic structure ref, and method profile ref
- consumes: local preview request IDs, upstream decision refs, package-owned task-family decision records, source refs, and operator refs
- downstream_consumers: `capability.campaign.vasp_preview_bridge`, campaign dry-run observability for externally supplied preview receipts, campaign dry-run `vasp_input_bundle_preview` observability, final-input/materialization preflight handoff for future VASP input compiler work, future POTCAR policy/materialization gate, future authorization-aware materialization compiler, and no-real-compute review tooling
- contracts: `VaspInputPreviewRequest`, `VaspInputTextPreview`, `VaspInputPreviewReceipt`, `VaspInputMaterializationReadiness`, `VaspInputMaterializationAuthorizationPreview`, `VaspFinalInputMaterializationPreflight`, `compile_vasp_input_preview`, `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `build_vasp_final_input_materialization_preflight`, `MaterializedInputFile`, `MaterializedInputBundle`, `ComputeAuthorization`, `GateResult`, `QualificationBoundaryError`, `ForbiddenSideEffectError`
- fixtures: `fixtures/vasp/adsorption_minimal_request.json`
- evidence_refs: task rows `TASK-0079`, `TASK-0080`, `TASK-0081`, `TASK-0086`, `TASK-0087`, `TASK-0088`, `TASK-0089`, `TASK-0090`, `TASK-0093`, `TEST-0459`, `TEST-0460`, `TEST-0461`, `TEST-0468`, `TEST-0469`, `TEST-0470`, `TEST-0471`, `TEST-0472`, `TEST-0473`, `TEST-0474`, `TEST-0475`, `TEST-0476`, `TEST-0477`, `TEST-0489`, `TEST-0490`, `INIT-0120`, `INIT-0121`, `INIT-0122`, `INIT-0127`, `INIT-0128`, `INIT-0129`, `INIT-0130`, `INIT-0131`, `INIT-0136`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-local task-family decision record and either string refs or the campaign-owned object-bound bridge for ResearchDecisionPackage, CampaignSpec, TaskGraph, MethodDecision, ModelingDecision, ParameterDecisionSet, authorization, structure, and method profile
- real_dependencies:
  - persistent StateCenter/TaskCenter-backed object resolution, final VASP input rendering, POTCAR policy, filesystem materialization, runner admission, artifact/provenance/evidence persistence, accepted scientific validation, and real compute remain missing
- known_limitations:
  - preview receipts, preview-built `MaterializedInputBundle` objects, materialization-readiness receipts, materialization-authorization previews, and final-input/materialization preflight packages are local DTOs only; INCAR/KPOINTS/POSCAR text previews are fixture-local audit text and bundle/readiness/authorization/preflight manifests are no-write metadata that do not approve final VASP inputs, select or render POTCAR, create run directories, write files, create TaskGraph nodes, submit jobs, mutate remote state, release claims, produce scientific conclusions, or promote capability
  - upstream refs are validated for presence but are not resolved against persistent StateCenter, TaskCenter, authorization, artifact, or evidence stores in this slice
- promotion_policy:
  - usable as a fixture-level upstream for campaign dry-run preview observability and final-input compiler design only
  - blocked from internal or production promotion until real object binding, final input compilation, POTCAR selection policy, authorization/artifact/evidence integration, and stronger validation exist
- rollback_policy:
  - remove `chem_compute_vasp.input_compile`, package exports, fixture, tests, and registry rows
- last_verified: `2026-07-07`

### capability.vasp.safe_submit_mcp

- title: VASP MCP safe-submit preflight gate
- owner_package: `tools/mcp`
- capability_type: vasp_safe_submit_mcp
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `MCP_submit_gate_candidate`
- provides: developer-tool VASP safe-submit and acceptance preflight that requires valid input files, dependency DAG checks, canonical directory checks, task-family checks, forced task-family structure preflight for structure-sensitive families, verified structure package summaries for structure-sensitive families, verified input-bundle/materialization/POTCAR safety summaries, decision-backed parameter reasons for critical INCAR fields, structure/POSCAR hash equality, complete explicit adsorption slab/adsorbate partitions, positive geometry thresholds, selective dynamics, an exact fixed-atom mask, either C2 decision refs or a bounded manual reproduction contract before scheduler submission, chain-consistency checks across structure/input/decision or result refs, and result-qualification refs before family acceptance can be treated as more than parser/postprocess engineering evidence
- requires: `chem-vasp` MCP runtime, VASP input-set fixture directories, authorization ticket input, node-selection fixture inputs, passing task-family structure preflight and structure package refs when task family requires them, input bundle/materialization preflight refs, and decision-source refs or manual reproduction contract refs
- consumes: local or remote workdir, task family, authorization ticket, optional parent/dependency refs, structure package refs, input bundle/materialization preflight refs, ResearchDecisionPackage/MethodDecision/ModelingDecision/ParameterDecisionSet refs, or manual reproduction source/user parameter refs with qualification ceiling
- downstream_consumers: operator-facing MCP submit/acceptance workflow, future final VASP input compiler, future TaskCenter/StateCenter object-resolution slices, and future authorized real-submit/result-qualification validation
- contracts: `submit_canonical_vasp_task`, `remote_submit_canonical_vasp_task`, `vasp_compute_task_audit`, `build_structure_preflight_section`, `build_vasp_submit_preflight`, `build_vasp_submit_parameter_reason_gate`, `build_vasp_submit_structure_preflight_gate`, `adsorption_submit_contract_problems`, `structure_adsorption_preflight`, `build_vasp_submit_structure_package_gate`, `build_vasp_submit_input_bundle_gate`, `build_vasp_submit_decision_source_gate`, `build_vasp_submit_chain_consistency_gate`, `build_vasp_chain_consistency_gate`, `vasp_acceptance_by_family`, `build_vasp_result_qualification_gate`
- fixtures: local VASP fixture input directories and installed `chem-vasp-mcp.ps1` JSON-RPC smoke
- evidence_refs: task rows `TASK-0103`, `TASK-0104`, `TASK-0105`, `TASK-0106`, `TASK-0107`, `TASK-0108`, `TASK-0111`, `TASK-0112`, `TASK-0190`, `TEST-0510`, `TEST-0511`, `TEST-0512`, `TEST-0513`, `TEST-0514`, `TEST-0516`, `TEST-0517`, `TEST-0518`, `TEST-0524`, `TEST-0525`, `TEST-0526`, `TEST-0527`, `TEST-0758`, `INIT-0147`, `INIT-0148`, `INIT-0149`, `INIT-0150`, `INIT-0151`, `INIT-0152`, `INIT-0155`, `INIT-0156`, `INIT-0278`, `INIT-0355`, `SYS-T0079`, `TEST-0681`
- mock_dependencies:
  - local scheduler fixture stdout for no-real-compute submit tests
- dry_run_dependencies:
  - MCP JSON-RPC fixture calls and installed-wrapper smoke
- real_dependencies:
  - persistent C2/TaskCenter/StateCenter/input-bundle/result-qualification ref resolution, final VASP input approval, POTCAR content authorization, reference-state computation, evidence packet construction, artifact/provenance/evidence persistence, product-level family qualification, accepted scientific validation, and capability promotion remain missing
  - authorized SSH/SLURM real submit is now proven only for one bounded manual Si relax smoke (`SYS-T0079`, job `41299`); it is not general runner promotion or scientific readiness evidence
- known_limitations:
  - TASK-0190 is validated against current source and local fixtures only; the installed MCP runtime must be synchronized and re-smoked after the user merges concurrent work
  - safe-submit preflight verifies local structure/input/POTCAR handoff summaries but still does not resolve C2 refs, structure package refs, input bundle/materialization preflight refs, authorization refs, or manual reproduction refs against persistent stores
  - forced task-family structure preflight blocks direct bypasses at audit and submit entry points, but it is still a developer-tool readiness gate and does not prove full surface termination, adsorption site identity, slab correctness, final input approval, real scheduling, or scientific success
  - chain-consistency checks compare bounded MCP refs and summaries only; they do not resolve refs against product stores, prove object identity, certify final inputs, or build accepted evidence packets
  - acceptance result-qualification checks refs and convergence status only; it does not resolve structure/input/method/reference/evidence refs, compute reference states, build evidence packets, or release claims
  - local fixture submission uses scheduler stdout fixtures and does not prove real cluster scheduling, VASP execution, result qualification, or scientific success
  - manual reproduction mode is a bounded operator contract with an evidence ceiling and forbidden auto-upgrade; it is not a C2 approval or claim-evidence path
- promotion_policy:
  - usable as developer-tool MCP hard-gate evidence for future authorized submit slices only
  - blocked from internal or production promotion until persistent object resolution, final-input compiler approval, POTCAR policy, authorization enforcement, artifact/provenance/evidence stores, real-submit validation, and result qualification exist
- rollback_policy:
  - remove MCP safe-submit structure/input-bundle/decision-source gates, submit schema fields, focused tests, and registry rows
- last_verified: `2026-07-27` (`TEST-0758` current-source fail-close validation; prior `SYS-T0079` authorized remote VASP smoke remains historical and is not re-qualified by this repair)

### capability.mcp.multi_engine_readiness_gates

- title: MCP MD system and Gaussian molecule-source readiness gates
- owner_package: `tools/mcp`
- capability_type: multi_engine_readiness_gate_mcp
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `MCP_readiness_gate_candidate`
- provides: developer-tool readiness gates that block MD execution-style use when system/topology/coordinate/force-field/box/backend refs are missing, keep MD trajectory readiness blocked until a trajectory ref is present, and block Gaussian submit readiness unless either a canonical molecule ref or complete manual molecule source contract is present with charge/spin readiness.
- requires: `md-engine` and `gaussian` MCP runtimes, fixture/local refs, a Gaussian manifest and authorization ticket for submit-ready dry-run smoke, and explicit no-promotion boundaries.
- consumes: MD system/topology/coordinate/force-field/box/backend/trajectory refs; Gaussian canonical molecule refs or manual molecule source contracts; Gaussian charge/spin readiness refs and status.
- downstream_consumers: future MD execution readiness package, future Gaussian final-input/submit chain, future persistent object-resolution slices, and future authorized real-compute validation.
- contracts: `md_system_preflight`, `build_gaussian_molecule_readiness_gate`, `validate_manual_molecule_source_contract`, `gaussian_submit_ready_task`, `remote_submit_gaussian_batch_from_manifest`
- fixtures: focused MCP tests in `packages/chem_compute_core/tests/test_project_mcp_md.py` and `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`; installed `chem_compute_call_tool` router smoke.
- evidence_refs: task row `TASK-0110`, `TEST-0522`, `TEST-0523`, `INIT-0154`
- mock_dependencies:
  - local Gaussian manifest and dry-run authorization ticket for installed router smoke
- dry_run_dependencies:
  - MCP JSON-RPC test helpers and installed router dry-run calls
- real_dependencies:
  - persistent canonical molecule and MD system object resolution, final Gaussian input approval, MD force-field science validation, trajectory generation, artifact/provenance/evidence persistence, authorized SSH/SLURM real submit, accepted scientific validation, and real compute remain missing
- known_limitations:
  - readiness gates validate presence and boundary contract shape only; they do not resolve refs against persistent stores, validate force-field science, prove trajectory existence, approve Gaussian final input, submit jobs, or release claim evidence
  - manual molecule source mode is an explicit operator reproduction contract with a claim-evidence ceiling, not a substitute for canonical molecule provenance or scientific approval
- promotion_policy:
  - usable as developer-tool MCP hard-gate evidence for future MD/Gaussian submit/readiness slices only
  - blocked from internal or production promotion until persistent object resolution, engine-owned validators, authorization/artifact/evidence stores, real-submit validation, trajectory/result qualification, and accepted scientific validation exist
- rollback_policy:
  - remove `md_system_preflight`, Gaussian manual molecule source contract validation, focused tests, and registry rows
- last_verified: `2026-07-08`

### capability.production.side_effect_entrypoint_audit

- title: Production side-effect entrypoint audit
- owner_package: `chem_compute_core`
- capability_type: production_promotion_audit
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `unit`
- closure_level: `production_gap_inventory_refreshed`
- provides: structured inventory of known CLI, runner, queue, storage, compute, remote, authorization, developer-tooling, and MCP side-effect entrypoints with source refs, side-effect level, mutation/resource flags, current gate status, current gate strength, missing production blocker, next `PROM-T####` boundary, and exact next code/test files.
- requires: `docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.md`, `docs/execution/PRODUCTION_GAP_LEDGER.md`, `docs/14_REAL_COMPUTE_AUTHORIZATION.md`, and the existing `chem_compute_core._side_effect_entrypoint_audit` inventory.
- consumes: existing side-effect audit entries from the closed `SYS-T0009` stage plus current `PROM-T0001` production-promotion queue requirements.
- downstream_consumers: `PROM-T0002` authorization ticket enforcement, `PROM-T0003` receipt emission, runner transport promotion tasks, storage adapter promotion tasks, and engine qualification tasks.
- contracts: private `SideEffectEntryPoint`, `SideEffectProductionGap`, `side_effect_entrypoint_audit`, and `audit_side_effect_entrypoint_coverage`.
- fixtures: focused audit selector `packages/chem_compute_core/tests/test_side_effect_entrypoint_audit.py`.
- evidence_refs: `PROM-T0001`, `TEST-0668`, `INIT-0288`.
- mock_dependencies:
  - none
- dry_run_dependencies:
  - audit-only static inventory; no side effects are executed.
- real_dependencies:
  - authorization-ticket enforcement, approval/refusal receipts, durable stores, queue consumers, runner transport, and engine real-compute qualification remain split into later `PROM-T####` tasks.
- known_limitations:
  - the audit is a production-promotion map, not an enforcement layer.
  - it does not authorize or execute real compute, remote mutation, queue consumption, database/object-store/vector-store writes, model download/training, claim release, or capability promotion.
- promotion_policy:
  - usable as inventory evidence for `PROM-T0002` and later gated implementation tasks.
  - blocked from dependable upstream promotion until unauthorized mutable paths are proven blocked and receipt contracts exist.
- rollback_policy:
  - revert `_side_effect_entrypoint_audit.py` production-gap fields, the focused audit assertions, and `PROM-T0001` queue/ledger updates.
- last_verified: `2026-07-13`

### capability.production.authorization_ticket_enforcement

- title: Authorization ticket enforcement for mutable runner entrypoints
- owner_package: `chem_compute_core`, `chem_compute_ops`, `chem_compute_campaign`, `chem_compute_cli`, `tools/mcp`
- capability_type: authorization_security_gate
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `cross_package`
- closure_level: `ticket_projection_enforced_before_mutable_runner_actions`
- provides: ticket-file validation at the run CLI, issued-ticket default authorization for campaign no-op dry-run, and ticket-ref, action, target, expiry, runner-profile, resource, stop-condition, and complete-command-template enforcement before local runner mutation or SSH/Slurm transport calls; canonical Gaussian remote submit also denies missing authorization before any remote preflight or scheduler inspection.
- requires: `capability.production.side_effect_entrypoint_audit`, the core authorization ticket validator/bridge, and the shared v1 `RunnerPort` contract.
- consumes: `PROM-T0001` side-effect inventory and existing local storage, event replay, no-op runner, fake runner, and SSH/Slurm adapter denial boundaries.
- downstream_consumers: `capability.production.authorization_decision_receipts`, `PROM-T0004` promotion review, and later production runner/storage tasks.
- contracts: `ComputeAuthorization`; `AuthorizationTicketModel`; `validate_authorization_ticket_for_side_effect`; `build_compute_authorization_from_ticket`; runner request DTOs; `chem-compute run submit/observe/logs/collect/cancel`; `chem-compute campaign dry-run`; `remote_submit_canonical_gaussian_task` authorization-first remote blocker.
- fixtures: authorization-ticket, no-op runner, local fake-runner, SSH/Slurm recording-executor, run CLI, campaign dry-run CLI, canonical Gaussian remote-submit blocker, object-store, metadata-store, vector-index, and event-replay negative tests.
- evidence_refs: `PROM-T0002`, `TEST-0690`, `INIT-0289`, `6a3a5da`, `031d036`, `7590e0b`, `PROM-T0004`, `TEST-0692`, `INIT-0291`.
- mock_dependencies:
  - SSH/Slurm denial is verified with `RecordingRemoteExecutor`; no transport connection is needed because the asserted security property is that denied requests never reach transport.
- dry_run_dependencies:
  - queue and shared storage surfaces remain blocked or local-only; no durable production consumer/store exists yet.
- real_dependencies:
  - real runner transport remains `PROM-T0021`; durable object/database/vector adapters remain later storage tasks; persistent/tamper-verifiable receipt storage, signed or trusted-time authorization authority, converged CLI/MCP receipt entrypoints, manual-takeover execution, and rollback/recovery integration remain missing.
- known_limitations:
  - ticket enforcement and concrete runner receipts do not create a persistent authorization service, signed ticket format, manual-takeover execution path, durable receipt store, or promoted real transport.
  - CLI refusals before runner admission and the developer MCP's separate file-ticket shape do not yet emit the shared core receipt contract.
  - `PROM-T0004` reviewed the evidence and did not promote authorization as a dependable upstream.
- promotion_policy:
  - usable as candidate enforcement evidence together with `capability.production.authorization_decision_receipts` for negative admission tests, local runner evidence refs, and later durable evidence-package design only.
  - not approved as a dependable upstream after `PROM-T0004`; blocked until persistent/tamper-verifiable receipts, CLI/MCP convergence, real transport, manual-takeover execution, rollback/recovery, and explicit promotion evidence exist.
- rollback_policy:
  - revert ticket-projection fields/schema, CLI ticket-file validation, concrete-runner checks, focused tests, and this task's queue/ledger records as one scoped change.
- last_verified: `2026-07-13`

### capability.production.authorization_decision_receipts

- title: Versioned authorization decision receipts and runner linkage
- owner_package: `chem_compute_core`, `chem_compute_ops`
- capability_type: authorization_evidence_contract
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `cross_package`
- closure_level: `stable_content_addressed_core_and_runner_receipt_refs`
- provides: `chem_compute_core.authorization_receipt.v1` approval/refusal decision payloads with canonical content SHA-256 IDs, typed receipt kinds for approval, ordinary refusal, expiration, wrong scope, over-budget, and manual takeover, stable `authorization_receipt` `DomainRef` values, one-pass gate+receipt evaluation, projected approval/risk refs, shared runner response refs, and process-local defensive-copy lookup.
- requires: `capability.production.authorization_ticket_enforcement`, the core authorization ticket validator/bridge, `GateResult`, `DomainRef`, and shared runner response DTOs.
- consumes: issued `AuthorizationTicketModel` or concrete runner `ComputeAuthorization` plus the actual evaluated gate, action/target/operator/purpose context, authoritative refs, runner/command context, requested resources, and UTC decision time.
- downstream_consumers: evidence-package `authorization_receipt_refs`, no-op provenance/compute-run records, `PROM-T0004` promotion review, later real runner transport, durable evidence stores, reporting, and operator workflow tasks.
- contracts: `AUTHORIZATION_RECEIPT_SCHEMA_VERSION`; `AuthorizationReceiptKind`; `AuthorizationEvidenceReceiptModel`; `AuthorizationDecisionEvaluationModel`; `AuthorizationReceiptJournal`; `evaluate_authorization_ticket_for_side_effect`; `build_authorization_evidence_receipt`; `build_compute_authorization_evidence_receipt`; runner `authorization_receipt_ref` response fields.
- fixtures: core authorization ticket/receipt tests, no-op runner tests, local fake-runner tests, SSH/Slurm injected recording-executor tests, foundation schema alignment, and side-effect audit tests.
- evidence_refs: `PROM-T0003`, `TEST-0691`, `INIT-0290`, `PROM-T0004`, `TEST-0692`, `INIT-0291`.
- mock_dependencies:
  - `LocalFakeRunner`, no-op runner, and injected `RecordingRemoteExecutor` verify decision placement and no-call denial without real transport.
- dry_run_dependencies:
  - the lookup journal is process-local and non-durable; no signed receipt, persistent evidence store, or cross-process retrieval exists.
- real_dependencies:
  - persistent/tamper-verifiable receipt storage, real runner transport evidence, CLI pre-admission refusal convergence, developer MCP ticket/receipt convergence, and rollback/recovery integration remain missing.
- known_limitations:
  - content-addressed identity proves deterministic payload integrity inside the contract but is not a signature, trusted timestamp, or durable authorization authority.
  - `manual_takeover` is a receipt classification only; there is no manual-takeover execution path.
  - CLI pre-runner refusal payloads and the developer MCP file-ticket tools still do not emit this receipt contract and are explicit `PROM-T0004` blockers.
- promotion_policy:
  - usable as candidate receipt evidence and downstream local runner/evidence-package refs only.
  - not approved as a dependable upstream after `PROM-T0004`; blocked from internal or production promotion until persistent/tamper-verifiable storage, signed or authority-backed authorization decisions, CLI/MCP convergence, real runner transport evidence, manual-takeover execution, rollback/recovery integration, and explicit promotion evidence exist.
- rollback_policy:
  - revert receipt v1 models/builders/exports, projected approval/risk fields and schema entries, runner response refs/journals, no-op provenance/run-registry linkage, focused tests, and `PROM-T0003` registry/queue records as one scoped public-contract rollback.
- last_verified: `2026-07-13`

### capability.mcp.side_effect_authorization

- title: MCP engine-specific side-effect and scheduler authorization gates
- owner_package: `tools/mcp`
- capability_type: side_effect_authorization_mcp
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `MCP_side_effect_gate_candidate`
- provides: developer-tool authorization gates that block selected VASP and Gaussian local/remote side-effect helpers before local writes, remote write commands, or scheduler rehome plans when no authorization ticket is supplied, plus file-backed ticket semantic checks for selected VASP remote stage/collect and submit paths. Generic remote shell/module/scheduler entrypoints reject new `sbatch`/`qsub` jobs, including quoted executable names, before authorization or transport and route operators to engine-specific safe-submit tools.
- requires: `chem-vasp` and `gaussian` MCP runtimes, existing VASP submit authorization helper, existing Gaussian remote authorization validator, file-backed authorization ticket YAML, and focused MCP authorization tests after source changes.
- consumes: VASP restart/POTCAR write arguments, VASP remote stage/collect and submit arguments, Gaussian checkpoint file utility arguments, Gaussian pending-job rehome arguments, generic remote shell/module/scheduler command arguments, inline authorization tokens, or authorization ticket files.
- downstream_consumers: future authorized real-submit slices, future remote mutation audit matrix, future unified side-effect wrapper, and future compute run registry integration.
- contracts: `prepare_vasp_restart`, `generate_potcar_default`, `generate_remote_potcar_default`, `gaussian_formchk`, `gaussian_unfchk`, Gaussian cube-generation handlers through `_gaussian_file_utility`, `remote_rehome_own_pending_gaussian_job`, `generic_scheduler_submit_block`, `remote_run_shell`, `remote_run_with_modules`, `remote_scheduler`, `validate_authorization_ticket_scope`, `validate_remote_authorization`, `validate_vasp_submit_authorization`
- fixtures: focused MCP tests in `packages/chem_compute_core/tests/test_project_mcp_vasp_campaign.py`, `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`, `packages/chem_compute_core/tests/test_project_mcp_remote.py`, and `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`; installed `chem_compute_call_tool` router smoke remains closeout-only, not per-edit validation.
- evidence_refs: task rows `TASK-0113`, `TASK-0143`, `TASK-0190`, `TEST-0528`, `TEST-0529`, `TEST-0530`, `TEST-0585`, `TEST-0586`, `TEST-0758`, `INIT-0157`, `INIT-0187`, `INIT-0355`
- mock_dependencies:
  - monkeypatched remote execution in tests for remote write command paths
- dry_run_dependencies:
  - MCP subprocess tests and installed router calls only; no real cluster mutation
- real_dependencies:
  - complete MCP side-effect matrix, persistent authorization resolution, compute run registry logging, artifact/provenance/evidence persistence, authorized SSH/SLURM real-submit validation, and real compute remain missing
- known_limitations:
  - the generic scheduler fail-close path intentionally leaves TASK-0189 blocked because no MLIP-specific safe-submit entrypoint currently composes model, structure, parameter, provenance, authorization, and Slurm admission
  - this batch covers selected high-risk VASP/Gaussian helper paths only; other MCP servers and compatibility aliases still need the full side-effect matrix audit
  - inline VASP authorization remains a lightweight MCP compatibility gate and does not prove persistent approval, budget, run registry, or real infrastructure readiness
  - file-backed semantic checks parse bounded ticket text and cover selected VASP remote stage/collect and submit paths only; they are not a replacement for product authorization records, policy ownership, or complete side-effect matrix coverage
  - Gaussian file-authorization tests use fixture authorization and monkeypatched remote execution; they do not prove remote module availability or real file generation
  - the gates do not approve final inputs, select licensed POTCAR policy for production, execute jobs, collect results, build evidence packets, or release claims
- promotion_policy:
  - usable as developer-tool MCP hard-gate evidence for future authorized mutation/submit slices only
  - blocked from internal or production promotion until all write/submit/delete/cleanup tools are matrixed, authorization is resolved against product records, side effects are logged to the compute run registry, and real authorized smoke validation exists
- rollback_policy:
  - remove side-effect authorization checks from VASP/Gaussian MCP helpers and remove `TASK-0113` tests/ledger rows
- last_verified: `2026-07-27` (`TEST-0758`; current source only; installed synchronization deferred until post-merge)

### capability.mcp.real_run_planning_parameter_gates

- title: MCP real-run planning and parameter-reason gates
- owner_package: `tools/mcp`
- capability_type: real_run_planning_parameter_gate_mcp
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `MCP_pre_submit_planning_gate_candidate`
- provides: developer-tool planning and pre-submit gates that list the required VASP/Gaussian real-run sequence without executing side effects, explicitly place Gaussian result qualification after parsing and before execution recording, block missing critical VASP/Gaussian parameter reasons, and block VASP NEB endpoint inconsistencies before submit-style use.
- requires: `chem-compute` router, `chem-vasp` and `chem-gaussian` MCP runtimes, local POSCAR parsing for NEB endpoints, decision-source refs or manual reproduction contracts for parameter-reason coverage, and installed-router smoke after MCP source changes.
- consumes: VASP INCAR/task-family/parameter-reason payloads, VASP NEB endpoint POSCAR paths and image settings, Gaussian route/link0/charge/multiplicity/task-family/parameter-reason payloads, and router real-run plan requests.
- downstream_consumers: future operator runbook skills, future authorized VASP/Gaussian submit orchestration, future lifecycle facade tools, and future real-compute smoke validation.
- contracts: `chem_compute_real_run_plan`, `vasp_parameter_reason_coverage`, `vasp_neb_input_consistency_gate`, `gaussian_parameter_reason_coverage`
- fixtures: focused MCP tests in `packages/chem_compute_core/tests/test_project_mcp_router.py`, `packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py`, `packages/chem_compute_core/tests/test_project_mcp_vasp_family.py`, and `packages/chem_compute_core/tests/test_project_mcp_gaussian.py`; installed `chem_compute_call_tool` router smoke.
- evidence_refs: task rows `TASK-0114`, `TASK-0140`, `TEST-0531`, `TEST-0532`, `TEST-0577`, `INIT-0158`, `INIT-0184`
- mock_dependencies:
  - local POSCAR endpoint fixtures for NEB checks
- dry_run_dependencies:
  - MCP subprocess tests, direct function calls, and installed router calls only
- real_dependencies:
  - persistent decision/source/structure/input/authorization/result ref resolution, final input approval, POTCAR policy completion, unified lifecycle submission facade, compute run registry binding, artifact/provenance/evidence persistence, authorized SSH/SLURM real submit, result qualification on real outputs, and accepted scientific validation remain missing
- known_limitations:
  - real-run planning is a write-free checklist and does not execute submit/status/collect/parse/qualification actions
  - parameter-reason gates check coverage and stated source mode only; they do not decide scientific correctness or replace a persistent `ParameterDecisionSet`
  - NEB endpoint checks cover atom count, species order/count, image consistency, and common warnings; they do not generate NEB paths, run IDPP, validate barriers, or approve final inputs
  - installed-router smoke proves local MCP availability only; it does not prove real cluster execution
- promotion_policy:
  - usable as developer-tool MCP planning and hard-gate evidence for future authorized submit slices only
  - blocked from internal or production promotion until persistent object resolution, final-input approval, authorization/run registry binding, full lifecycle execution, real compute validation, result qualification, and accepted scientific validation exist
- rollback_policy:
  - remove the router real-run plan tool, VASP/Gaussian parameter-reason tools, VASP NEB endpoint gate, focused tests, README notes, and `TASK-0114` ledger rows
- last_verified: `2026-07-09`

### capability.mcp.real_run_lifecycle_facade

- title: MCP real-run lifecycle facade
- owner_package: `tools/mcp`
- capability_type: real_run_lifecycle_facade_mcp
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `MCP_lifecycle_facade_candidate`
- provides: developer-tool lifecycle entrypoints that route VASP/Gaussian status, bounded preview, collect, parse, and qualify actions through existing MCP domain tools while preserving target authorization behavior and explicit non-promotion boundaries. Status routing now reports scheduler/progress evidence completeness, returns `REVIEW` for scheduler-only evidence, and blocks delegated scheduler/progress tool failures instead of hiding target-tool exceptions. Preview failed-target results keep read-only preview flags false, and remote preview execution now blocks without an authorization ticket before remote read delegation. Gaussian collect now routes to the existing remote-transfer collector, router-level remote collect execution blocks without an authorization ticket, failed collect target results keep remote-transfer side-effect flags false, and parse routing returns parser-backend receipts including explicit Gaussian text-summary or cclib fchk selection.
- requires: `chem-compute` router, existing `chem-remote-cluster`, `chem-remote-transfer`, `chem-vasp`, and `chem-gaussian` MCP tools, installed-router smoke after MCP source changes, and operator-supplied authorization when the router facade performs remote artifact transfer or remote read preview.
- consumes: engine name, job IDs, workdir/path arguments, collect destinations, parser selectors, task-family qualification arguments, and optional `execute=false` planning mode.
- downstream_consumers: future real-compute runbook skills, future authorized lifecycle orchestration, future compute run registry binding, and future result evidence packaging.
- contracts: `chem_compute_real_run_status`, `chem_compute_real_run_preview`, `chem_compute_real_run_collect`, `chem_compute_real_run_parse`, `chem_compute_real_run_qualify`
- fixtures: focused router tests in `packages/chem_compute_core/tests/test_project_mcp_router.py`; installed direct-call smoke; installed MCP protocol `tools/list` and `tools/call` smoke.
- evidence_refs: task rows `TASK-0115`, `TASK-0118`, `TASK-0119`, `TASK-0120`, `TASK-0128`, `TASK-0130`, `TASK-0131`, `TASK-0133`, `TEST-0533`, `TEST-0534`, `TEST-0539`, `TEST-0540`, `TEST-0541`, `TEST-0542`, `TEST-0543`, `TEST-0544`, `TEST-0553`, `TEST-0554`, `TEST-0557`, `TEST-0558`, `TEST-0559`, `TEST-0560`, `TEST-0563`, `TEST-0564`, `INIT-0159`, `INIT-0162`, `INIT-0163`, `INIT-0164`, `INIT-0172`, `INIT-0174`, `INIT-0175`, `INIT-0177`
- mock_dependencies:
  - monkeypatched router calls for combined status routing and local temporary parser/collect fixtures
- dry_run_dependencies:
  - direct installed runtime calls, MCP protocol cold-start calls, and dry-run collect calls only
- real_dependencies:
  - authorized remote status/preview/collect execution smoke, persistent compute run registry binding, artifact/provenance/evidence persistence, final input approval, result qualification on real outputs, and accepted scientific validation remain missing
- known_limitations:
  - lifecycle facade tools route or plan calls; they do not own runner execution, authorization, remote transport, parsing science, or result acceptance
  - status completeness requires both scheduler and engine progress evidence; it still does not prove convergence, collection, parsing, qualification, or scientific success
  - status target-tool failure blockers are validated with a monkeypatched local exception and installed-runtime smoke; authorized real remote monitoring evidence remains missing
  - preview failed-target blockers are validated with a monkeypatched local response and installed-runtime smoke; authorized real remote preview evidence remains missing
  - preview no-ticket blockers are validated before delegation; authorized real remote preview evidence remains missing
  - collect failed-target side-effect blockers are validated with a monkeypatched local response and installed-runtime smoke; authorized real remote collection evidence remains missing
  - Gaussian collect routing is local-fixture validated only; authorized real remote collection has not been smoke-tested
  - preview output is bounded read-only inspection and is not scientific evidence
  - parser-backend receipts identify the selected parser route only; parser or qualification success is still not publication-ready scientific success
- promotion_policy:
  - usable as developer-tool MCP lifecycle routing evidence and operator runbook support only
  - blocked from internal or production promotion until authorized real remote smoke, run registry binding, artifact collection records, result qualification on real outputs, evidence packet construction, and accepted scientific validation exist
- rollback_policy:
  - remove the router lifecycle facade tools, README note, focused router tests, and `TASK-0115` ledger rows
- last_verified: `2026-07-09`

### capability.mcp.real_run_record_cancel_facade

- title: MCP real-run record and cancel facade
- owner_package: `tools/mcp`
- capability_type: real_run_record_cancel_facade_mcp
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `MCP_lifecycle_record_cancel_candidate`
- provides: developer-tool lifecycle entrypoints that route execution records and cancellation through existing MCP domain tools while requiring explicit execution for local record writes or remote scheduler cancellation. No-ticket Gaussian cancel requests now block before delegation to the remote scheduler cancel helper.
- requires: `chem-compute` router, existing `chem-authorization` execution-record tool, existing Gaussian remote cancel helper, installed-router smoke after MCP source changes, and valid authorization before delegated cancel tools can perform scheduler mutation.
- consumes: engine name, authorization ticket path, run id, command, status, summaries, artifact ids, append-registry flag, scheduler/job id, and optional authorization ticket payload/path for cancellation.
- downstream_consumers: future real-compute runbook skills, future compute run registry binding, future authorized lifecycle orchestration, and future evidence packaging.
- contracts: `chem_compute_real_run_record`, `chem_compute_real_run_cancel`
- fixtures: focused router tests in `packages/chem_compute_core/tests/test_project_mcp_router.py`; installed MCP protocol `tools/list` and planned record/cancel call smoke.
- evidence_refs: task rows `TASK-0116`, `TASK-0132`, `TEST-0535`, `TEST-0536`, `TEST-0561`, `TEST-0562`, `INIT-0160`, `INIT-0176`
- mock_dependencies:
  - local temporary authorization ticket file for execution-record write
- dry_run_dependencies:
  - planned record/cancel calls and no-authorization cancel blocker only
- real_dependencies:
  - authorized remote scheduler cancellation, durable compute run registry policy, artifact/provenance/evidence persistence, result qualification on real outputs, claim release review, and accepted scientific validation remain missing
- known_limitations:
  - record writes are execution records only; they are not scientific evidence packets or publication-ready claims
  - Gaussian cancellation is delegated to the existing authorization-gated helper; tests do not perform real scheduler cancellation
  - no-ticket Gaussian cancellation is blocked before delegation; authorized real remote cancellation smoke remains missing
  - VASP cancellation currently blocks because no registered VASP-specific cancel helper exists in the routed surface
- promotion_policy:
  - usable as developer-tool lifecycle routing evidence and operator runbook support only
  - blocked from internal or production promotion until authorized real remote cancel smoke, durable run registry binding, evidence packet construction, and accepted scientific validation exist
- rollback_policy:
  - remove the router record/cancel facade tools, README note, focused router tests, and `TASK-0116` ledger rows
- last_verified: `2026-07-09`

### capability.mcp.real_run_preflight_submit_facade

- title: MCP real-run preflight and submit facade
- owner_package: `tools/mcp`
- capability_type: real_run_preflight_submit_facade_mcp
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- closure_level: `MCP_lifecycle_preflight_submit_candidate`
- provides: developer-tool lifecycle entrypoints that route VASP/Gaussian submit-readiness checks and submit delegation through existing MCP domain tools while preserving target authorization behavior and explicit non-promotion boundaries. Delegated failed/error/rejected target results now block the outer preflight/submit facade even when the target tool call itself returns normally.
- requires: `chem-compute` router, existing `chem-vasp` safe-submit/preflight tools, existing Gaussian submit-readiness and canonical remote submit tools, installed-router smoke after MCP source changes, and valid authorization whenever delegated submit tools perform scheduler mutation.
- consumes: engine name, VASP workdir/task-family/structure/input/decision/authorization arguments, Gaussian manifest/workdir/authorization arguments, optional nested target arguments, and an explicit `execute=true` flag for delegated calls.
- downstream_consumers: future real-compute runbook skills, future authorized lifecycle orchestration, future compute run registry binding, and future real-submit validation.
- contracts: `chem_compute_real_run_preflight`, `chem_compute_real_run_submit`, `preflight_vasp_submission_strategy`, `submit_canonical_vasp_task`, `gaussian_submit_ready_task`, `remote_submit_canonical_gaussian_task`
- fixtures: focused router tests in `packages/chem_compute_core/tests/test_project_mcp_router.py`; installed MCP protocol `tools/list` and planned preflight/submit call smoke.
- evidence_refs: task rows `TASK-0117`, `TASK-0129`, `TEST-0537`, `TEST-0538`, `TEST-0555`, `TEST-0556`, `INIT-0161`, `INIT-0173`
- mock_dependencies:
  - local VASP fixture input set and missing-authorization submit blockers
- dry_run_dependencies:
  - planned preflight/submit calls, VASP read-only preflight fixture calls, and installed router smoke only
- real_dependencies:
  - authorized remote scheduler submit smoke, durable compute run registry binding, artifact/provenance/evidence persistence, final input approval, result qualification on real outputs, claim release review, and accepted scientific validation remain missing
- known_limitations:
  - preflight/submit facades route or plan calls; they do not own runner execution, authorization, remote transport, final input approval, parsing science, result acceptance, or claim release
  - failed target-result blockers are validated with monkeypatched local responses and installed-runtime smoke; authorized real remote submit evidence remains missing
  - preflight success is not authorization, scheduler submission, final input approval, or scientific success
  - submit success means the delegated submit tool reported submission; it still is not parser success, result qualification, publication readiness, claim evidence, or accepted scientific success
- promotion_policy:
  - usable as developer-tool lifecycle routing evidence and operator runbook support only
  - blocked from internal or production promotion until authorized real remote submit smoke, durable run registry binding, artifact collection records, result qualification on real outputs, evidence packet construction, and accepted scientific validation exist
- rollback_policy:
  - remove the router preflight/submit facade tools, README note, focused router tests, and `TASK-0117` ledger rows
- last_verified: `2026-07-09`

### capability.campaign.vasp_preview_bridge

- title: ResearchDecisionPackage object-bound VASP preview bridge
- owner_package: `chem_compute_campaign`
- capability_type: campaign_vasp_preview_bridge
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: `unit`
- closure_level: `L3 fixture_readiness_gated_preview_bridge`
- provides: fixture-level `VaspPreviewBridgeRequest`, `VaspPreviewReadinessGateRequest`, `compile_vasp_preview_from_research_decision`, and `compile_vasp_preview_from_task_center_readiness` that validate real `ResearchDecisionPackageModel`, `CampaignSpecModel`, core `WorkflowGraph`, `MethodModelingParameterDecisionModel`, `VaspTaskFamilyDecision`, and local TaskCenter readiness objects before compiling an existing VASP input preview receipt
- requires:
  - `capability.research.decision_package_to_taskgraph`
  - `capability.ops.taskcenter_admission_gate`
  - `capability.vasp.task_family_intake`
  - `capability.vasp.input_preview_compile`
- consumes: C2 ResearchDecisionPackage/CampaignSpec/TaskGraph objects, local TaskCenter readiness refs, method/modeling/parameter decision bundle, task-family decision, authorization ticket ref, periodic structure ref, optional source refs, and optional operator ref
- downstream_consumers: no-real-compute campaign observability, future final VASP input compiler gate, and future TaskCenter/StateCenter object-resolution slices
- contracts: `VaspPreviewBridgeRequest`, `VaspPreviewReadinessGateRequest`, `compile_vasp_preview_from_research_decision`, `compile_vasp_preview_from_task_center_readiness`, `VaspInputPreviewRequest`, `VaspInputPreviewReceipt`
- fixtures: adsorption C2 decision chain compiled into a VASP preview receipt; admitted readiness-gated preview compilation; blocked readiness, authorization mismatch, mismatched task graph, unapproved package, and method-ref mismatch rejection
- evidence_refs: task rows `TASK-0081`, `TASK-0082`, `TEST-0461`, `TEST-0462`, `INIT-0122`, `INIT-0123`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-local C2 object chain, fixture-local TaskCenter readiness package, and fixture-local VASP task-family/input-preview DTOs
- real_dependencies:
  - persistent StateCenter/TaskCenter truth, authorization enforcement, final VASP input rendering, POTCAR selection, filesystem materialization, runner dispatch, artifact/provenance/evidence persistence, accepted scientific validation, and real compute remain missing
- known_limitations:
  - bridge receipts are local preview DTOs only and do not render INCAR/KPOINTS/POSCAR/POTCAR text, select POTCAR, create run directories, write files, submit jobs, mutate stores, release claims, produce scientific conclusions, or promote capability
  - object and readiness refs are validated in memory but are not resolved against persistent StateCenter, TaskCenter, authorization, artifact, or evidence stores
- promotion_policy:
  - usable as a fixture-level upstream for no-real-compute VASP preview inspection
  - blocked from internal or production promotion until persistent state, authorization, final-input, artifact/evidence, runner, and scientific validation edges exist
- rollback_policy:
  - remove `chem_compute_campaign.vasp_preview_bridge`, package exports, tests, and registry rows
- last_verified: `2026-07-07`

### capability.campaign.dry_run_orchestration

- title: Campaign dry-run orchestration and evidence binding
- owner_package: `chem_compute_campaign`
- capability_type: campaign_orchestration
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: workflow graph preview, engine resolution, dry-run evidence binding, local no-op runner admission preview linkage, optional ticket-backed no-op runner admission, local execution evidence package preview, optional TaskCenter readiness evidence metadata binding, optional externally supplied or readiness-gated VASP input preview evidence metadata binding with domain TaskGraph node task-ref alignment, optional no-write VASP preview-built input-bundle observability, optional externally supplied or campaign-derived VASP materialization authorization preview observability, optional derived VASP final-input/materialization preflight observability, optional VASP preflight-to-runner admission consistency gate observability, draft claim, parser replay linkage
- requires:
  - `capability.source.crossref_dry_run_search`
  - `capability.artifact.materialized_input_bundle`
  - `capability.runner.local_noop_authorized_run`
  - `capability.core.artifact_provenance_receipt`
  - `capability.vasp.oszicar_fixture_replay`
  - `capability.ops.taskcenter_admission_gate` for optional fixture-local readiness package metadata only
  - `capability.vasp.input_preview_compile` for optional externally supplied or readiness-gated VASP preview receipt metadata, derived no-write input-bundle preview observability, externally supplied or campaign-derived materialization authorization preview observability, and derived final-input/materialization preflight observability only
  - `capability.campaign.vasp_preview_bridge` for optional readiness-gated preview compilation only
- consumes: campaign spec, plugin registry, no-op runner, explicit runner `ComputeAuthorization` or optional runner `AuthorizationTicketModel`, dry-run knowledge projection, no-op run artifact/provenance receipts, optional `LocalExecutionReadinessPackageModel`-compatible readiness payloads, optional `VaspInputPreviewReceipt`-compatible preview payloads, optional preview-built `MaterializedInputBundle` summaries, optional `VaspInputMaterializationAuthorizationPreview`-compatible payloads, optional materialization `ComputeAuthorization` payloads used only to derive a no-write authorization preview and no-write final-input/materialization preflight, optional `VaspFinalInputMaterializationPreflight`-compatible metadata for a no-write preflight-to-runner admission consistency gate, and optional `VaspPreviewReadinessGateRequest` payloads
- downstream_consumers: `capability.cli.campaign_dry_run_receipt`
- contracts: `CampaignDryRunSpec.task_center_readiness`, `CampaignDryRunSpec.runner_authorization_ticket`, `CampaignDryRunSpec.runner_authorization_operator`, `CampaignDryRunSpec.runner_authorization_purpose`, `CampaignDryRunReceipt.task_center_readiness`, `CampaignDryRunSpec.vasp_input_preview`, `CampaignDryRunSpec.vasp_preview_readiness_gate`, `CampaignDryRunSpec.vasp_materialization_authorization_preview`, `CampaignDryRunSpec.vasp_materialization_authorization`, `CampaignDryRunReceipt.vasp_input_preview`, `CampaignDryRunReceipt.vasp_input_bundle_preview`, `CampaignDryRunReceipt.vasp_materialization_authorization_preview`, `CampaignDryRunReceipt.vasp_final_input_materialization_preflight`, `CampaignDryRunReceipt.local_evidence_package`, `DryRunEvidencePacket`, `WorkflowGraph`, `EvidenceRecord`, `Claim`, `ClaimReleasePolicy`
- fixtures: dry-run campaign spec and no-op orchestration path
- evidence_refs: task rows `TASK-0016`, `TASK-0053`, `TASK-0077`, `TASK-0080`, `TASK-0083`, `TASK-0084`, `TASK-0085`, `TASK-0088`, `TASK-0091`, `TASK-0092`, `TASK-0094`, `TASK-0095`, `TASK-0096`, `TASK-0100`, `TEST-0472`, `TEST-0473`, `TEST-0484`, `TEST-0487`, `TEST-0491`, `TEST-0492`, `TEST-0497`, `TEST-0499`, `TEST-0506`, `INIT-0129`, `INIT-0134`, `INIT-0135`, `INIT-0137`, `INIT-0139`, `INIT-0140`, `INIT-0144`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - Crossref request preview
  - no-op runner
  - parser replay
  - local dry-run evidence packet builder
  - optional fixture-local TaskCenter readiness metadata package
  - optional fixture-local VASP input preview receipt metadata package
  - optional fixture-local VASP preview-built input-bundle metadata package
  - optional fixture-local VASP materialization authorization preview metadata package, either externally supplied or derived from a supplied materialization `ComputeAuthorization` plus a resolved VASP preview bundle
  - optional fixture-local VASP final-input/materialization preflight metadata package derived from a supplied materialization `ComputeAuthorization` plus a resolved VASP preview
  - optional fixture-local VASP preflight-to-runner admission consistency gate metadata
  - optional fixture-local readiness-gated VASP preview bridge request
- real_dependencies:
  - real provider retrieval, real runner, persistent TaskCenter/StateCenter truth, collected artifacts, durable stores, evidence-ledger persistence, and scientific claim review remain missing
- known_limitations:
  - closure level is engineering dry-run integration only
  - downstream consumers must not treat this as real scientific closure
  - TaskCenter readiness metadata is inspectable evidence context only and must not be treated as dispatch approval, final input readiness, persistent state truth, runner authority, or capability promotion
  - VASP input preview metadata and derived preview-built input-bundle summaries are inspectable evidence context only and must not be treated as final input compilation, POTCAR selection/content rendering, filesystem materialization, dispatch approval, persistent state truth, runner authority, or capability promotion
  - VASP materialization authorization preview metadata is inspectable evidence context only whether externally supplied or campaign-derived; it must not be treated as final input approval, POTCAR policy completion, filesystem materialization, runner dispatch permission, persistent state truth, runner authority, or capability promotion
  - VASP final-input/materialization preflight metadata is inspectable evidence context only; it must not be treated as final input compiler permission, POTCAR policy completion, filesystem materialization, runner dispatch permission, persistent state truth, runner authority, or capability promotion
- VASP preflight-to-runner admission gate metadata is a fixture-local consistency check only; blocked status prevents interpreting the local no-op runner path as aligned with the preflight task, but pass status is still not dispatch approval, final input readiness, real runner authority, scientific acceptance, or capability promotion
- readiness-gated VASP preview binding validates in-memory refs only and must not be treated as persistent TaskCenter truth, final input readiness, runner authority, or scientific acceptance
  - local evidence package previews are inspectable no-write bundles only and must not be treated as artifact/provenance store writes, evidence-ledger truth, dispatch approval, accepted claims, or scientific acceptance
- promotion_policy:
  - usable as dry-run engineering integration
  - blocked from internal or production promotion until weaker edges are retired
- rollback_policy:
  - revert to pre-parser-replay dry-run evidence path
- last_verified: `2026-07-07`

### capability.knowledge.dry_run_claim_projection

- title: In-memory dry-run claim and evidence projection
- owner_package: `chem_compute_knowledge`
- capability_type: knowledge_projection
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: in-memory claim/evidence graph and claim-support gate for dry-run review
- requires: dry-run evidence record and draft claim
- consumes: hypothesis, evidence refs, release policy refs
- downstream_consumers: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`
- contracts: `DryRunClaimEvidenceProjection`, `KnowledgeProjectionNode`, `KnowledgeProjectionEdge`, `GateResult`
- fixtures: in-memory only
- evidence_refs: task row `TASK-0017`
- mock_dependencies:
  - `design_mock` for durable knowledge storage
- dry_run_dependencies:
  - draft-only claim path
- real_dependencies:
  - durable knowledge store and claim review workflow remain missing
- known_limitations:
  - not a persistent memory or claim-support system
- promotion_policy:
  - usable for dry-run projection only
- rollback_policy:
  - revert to count-only projection view
- last_verified: `2026-06-20`

### capability.cli.campaign_dry_run_receipt

- title: Public CLI campaign dry-run receipt
- owner_package: `chem_compute_cli` plus `chem_compute_campaign`
- capability_type: cli_surface
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: machine-readable dry-run receipt with workflow, evidence, local evidence package preview, runner gates, runner admission preview, optional ticket-backed local runner admission, parser replay, optional TaskCenter readiness, optional externally supplied or readiness-gated VASP input preview, optional no-write VASP input-bundle preview, optional externally supplied or campaign-derived VASP materialization authorization preview, optional derived VASP final-input/materialization preflight, and claim payloads
- requires:
  - `capability.campaign.dry_run_orchestration`
  - `capability.knowledge.dry_run_claim_projection`
  - `capability.ops.taskcenter_admission_gate` when an external readiness object is supplied
  - `capability.vasp.input_preview_compile` when an external preview receipt or readiness-gated preview request is supplied and converted to a no-write preview-bundle summary, when an external materialization authorization preview is supplied or derived from a supplied materialization `ComputeAuthorization` for observability, or when a no-write final-input/materialization preflight is derived for observability
  - `capability.campaign.vasp_preview_bridge` when a readiness-gated preview request is supplied
- consumes: argument-mode or spec-mode campaign input plus optional runner authorization ticket, optional TaskCenter readiness, VASP input preview, derived VASP input-bundle preview summaries, VASP materialization authorization preview payloads, optional VASP final-input/materialization preflight payloads, optional materialization `ComputeAuthorization` payloads used only for preview/preflight derivation, and readiness-gated VASP preview payloads supplied by the caller
- downstream_consumers: none yet
- contracts: `chem-compute campaign dry-run`, `build_campaign_dry_run_cli_payload(..., task_center_readiness=..., vasp_input_preview=..., vasp_materialization_authorization_preview=..., vasp_materialization_authorization=..., vasp_preview_readiness_gate=..., runner_authorization_ticket=...)`, `build_campaign_dry_run_cli_payload()["runner_admission"]`, `build_campaign_dry_run_cli_payload()["run"]["registry_entry"]`, `build_campaign_dry_run_cli_payload()["vasp_input_bundle_preview"]`, `build_campaign_dry_run_cli_payload()["vasp_materialization_authorization_preview"]`, `build_campaign_dry_run_cli_payload()["vasp_final_input_materialization_preflight"]`, `build_campaign_dry_run_cli_payload()["local_evidence_package"]`
- fixtures: CLI tests for argument-mode, spec-file, and inline-spec
- evidence_refs: task rows `TASK-0018`, `TASK-0021`, `TASK-0024`, `TASK-0053`, `TASK-0077`, `TASK-0080`, `TASK-0083`, `TASK-0084`, `TASK-0085`, `TASK-0088`, `TASK-0091`, `TASK-0092`, `TASK-0094`, `TASK-0102`, `TEST-0472`, `TEST-0473`, `TEST-0484`, `TEST-0487`, `TEST-0491`, `TEST-0492`, `TEST-0507`, `INIT-0129`, `INIT-0134`, `INIT-0135`, `INIT-0137`, `INIT-0146`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - entire upstream path is still dry-run oriented
  - optional runner authorization ticket remains local no-op admission evidence only
  - optional readiness payload remains fixture-local and externally supplied
  - optional VASP input preview payload remains fixture-local and either externally supplied or compiled from an externally supplied readiness-gated bridge request
  - runner admission preview remains local no-op evidence only
  - local evidence package payload remains a no-write dry-run preview only
  - VASP input-bundle preview payload remains derived metadata only and does not replace the runner-owned `input_bundle`
  - VASP materialization authorization preview payload remains externally supplied or campaign-derived fixture-local metadata only and does not approve final inputs or materialization
  - VASP final-input/materialization preflight payload remains derived metadata only and does not approve final inputs, POTCAR policy, filesystem materialization, or dispatch
- real_dependencies:
  - real provider, render, collect, execute, and claim-review closures remain missing
- known_limitations:
  - command output is easy to mistake for promoted capability if the registry is ignored
  - `task_center_readiness` output is observability metadata only and is not dispatch approval, final input readiness, state-center truth, or scientific acceptance
  - `vasp_input_preview` output is observability metadata only and is not final input compilation, POTCAR selection, dispatch approval, state-center truth, or scientific acceptance
  - `vasp_materialization_authorization_preview` output is observability metadata only and is not final input approval, POTCAR policy completion, filesystem materialization, dispatch approval, state-center truth, or scientific acceptance
  -
asp_final_input_materialization_preflight output is observability metadata only and is not final input compiler permission, POTCAR policy completion, filesystem materialization, dispatch approval, state-center truth, or scientific acceptance
  - readiness-gated preview output is still fixture-local dry-run observability and is not persistent TaskCenter truth, runner admission, final input readiness, or scientific acceptance
  - `runner_admission` output is a local no-op pre-submit preview and is not real dispatch approval, runner authority, scheduler evidence, or scientific acceptance
  - `local_evidence_package` output is not a persistent artifact/provenance/evidence store, dispatch approval, final input readiness, accepted claim, or scientific acceptance
- promotion_policy:
  - public CLI is valid for engineering dry-run inspection only
- rollback_policy:
  - revert to prior payload serializer
- last_verified: `2026-07-07`

### capability.core.authoritative_state_models

- title: Authoritative state model seeds
- owner_package: `chem_compute_core`
- capability_type: authoritative_state
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `unit`
- provides: fixture-level `MissionModel`, `CampaignModel`, `TaskGraphModel`, `TaskNodeModel`, state enums, request models, and pure builder functions for local state seed construction
- requires: no upstream capability for local model construction
- consumes: local mission/campaign/task-graph fixture data only
- downstream_consumers: future campaign mission service, TaskCenter, authorization gate, artifact/provenance, repair reentry, API/Web projections
- contracts: `MissionModel`, `CampaignModel`, `TaskGraphModel`, `TaskNodeModel`, `build_mission_model_from_request`, `build_campaign_seed`, `build_task_graph_seed`, `build_task_node`
- fixtures: `fixtures/core/mission_campaign_taskgraph_minimal.json`
- evidence_refs: task row `TASK-CORE-001`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-only local model construction
- real_dependencies:
  - persistent state store, TaskCenter, authorization tickets, execution state transitions, artifact/provenance persistence, and event publication remain missing
- known_limitations:
  - models are local schema/state seeds only and do not create a state-center service, storage layer, executable TaskGraph, runner handle, final input, accepted claim, scientific conclusion, or capability promotion
  - `CampaignModel`, `TaskGraphModel`, and `TaskNodeModel` live in core for this seed slice while lifecycle writers remain campaign/ops-owned in later service slices
- promotion_policy:
  - usable as a fixture-level upstream for TaskCenter/authorization/artifact-provenance scaffolding only
  - blocked from internal or production promotion until persistent state ownership, authorization, provenance, and integration validation exist
- rollback_policy:
  - remove `chem_compute_core.models_state` exports, fixture, tests, and registry rows
- last_verified: `2026-06-24`

### capability.core.authorization_ticket

- title: Authorization ticket model seeds
- owner_package: `chem_compute_core`
- capability_type: authorization
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `unit`
- provides: fixture-level `ApprovalRequestModel`, `ApprovalDecisionModel`, `AuthorizationTicketModel`, side-effect and approval enums, create/request models, pure builder functions for local authorization ticket chain construction, and a pure bridge from issued tickets to `ComputeAuthorization`
- requires: no upstream capability for local model construction
- consumes: local approval request, approval decision, and authorization ticket fixture data only
- downstream_consumers: TaskCenter admission/readiness refs, local no-op runner admission previews, VASP materialization preflight authorization previews, execution package gates, runner command matching, artifact/provenance receipt slices, repair reentry, API/Web projections
- contracts: `ApprovalRequestModel`, `ApprovalDecisionModel`, `AuthorizationTicketModel`, `ApprovalRequestCreate`, `ApprovalDecisionCreate`, `AuthorizationTicketIssueRequest`, `SideEffectLevel`, `ApprovalState`, `build_approval_request`, `record_approval_decision`, `issue_authorization_ticket_from_decision`, `build_compute_authorization_from_ticket`, `validate_side_effect_level`
- fixtures: `fixtures/core/authorization_ticket_minimal.json`
- evidence_refs: task rows `TASK-CORE-002`, `TASK-0097`, `TEST-0350`, `TEST-0501`, `INIT-0076`, `INIT-0141`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-only local model construction
- real_dependencies:
  - persistent authorization store, TaskCenter admission mutation, execution state transitions, artifact/provenance persistence, and event publication remain missing
- known_limitations:
  - models and the ticket-to-compute-authorization bridge are local DTO helpers only and do not create an approval workflow, authorization store, TaskCenter service, executable TaskGraph, runner handle, remote submit receipt, final input, accepted claim, scientific conclusion, or capability promotion
  - command allowlists are required for P4+ ticket objects and can be carried into `ComputeAuthorization`, but persistent runner enforcement and execution state ownership remain future work
- promotion_policy:
  - usable as a fixture-level upstream for TaskCenter/runner-admission/artifact-provenance scaffolding only
  - blocked from internal or production promotion until persistent authorization ownership, state-center integration, runner enforcement, provenance, and integration validation exist
- rollback_policy:
  - remove `chem_compute_core.authorization` exports, fixture, tests, and registry rows
- last_verified: `2026-07-07`

### capability.core.artifact_provenance_receipt

- title: Artifact provenance receipt model seeds
- owner_package: `chem_compute_core`
- capability_type: artifact_provenance
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `unit`
- provides: fixture-level `ArtifactReceiptModel`, `ProvenanceEventModel`, create models, pure builder functions for local artifact/provenance receipt construction, and no-write `DryRunEvidencePacket` context binding for local execution evidence previews
- requires: `capability.core.authoritative_state_models` for fixture-level state refs only
- consumes: local artifact receipt and provenance event fixture data only
- downstream_consumers: campaign dry-run local evidence package previews, future knowledge evidence/claim basics, collection packages, TaskCenter/execution admission, repair reentry, engine parser/renderer evidence binding, API/Web projections
- contracts: `ArtifactReceiptModel`, `ArtifactReceiptCreate`, `build_artifact_receipt`, `ProvenanceEventModel`, `ProvenanceEventCreate`, `build_provenance_event`, `DryRunEvidencePacket`, `build_dry_run_evidence_packet`
- fixtures: `fixtures/core/artifact_provenance_minimal.json`
- evidence_refs: task rows `TASK-CORE-003`, `TASK-0085`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-only local model construction
- real_dependencies:
  - artifact store, provenance store, content addressing, event publication, TaskCenter admission, runner execution, collection, and evidence/claim integration remain missing
- known_limitations:
  - models are local artifact/provenance seeds only and do not create artifact storage, provenance persistence, event buses, executable TaskGraphs, runner handles, remote submit receipts, accepted claims, scientific conclusions, or capability promotion
  - local evidence ceilings are schema guards only and do not promote parser replay, remote receipt, or model prediction evidence
  - local evidence package previews bind refs and metadata only; they are not durable artifact/provenance/evidence ledger truth
- promotion_policy:
  - usable as a fixture-level upstream for knowledge evidence, collection, repair, and parser-evidence scaffolding only
  - blocked from internal or production promotion until artifact/provenance persistence, state-center integration, runner/collection integration, evidence binding, and integration validation exist
- rollback_policy:
  - remove `ArtifactReceiptModel`/`ProvenanceEventModel` exports, fixture, tests, and registry rows
- last_verified: `2026-07-07`

### capability.core.state_center

- title: Local state transition and explanation seeds
- owner_package: `chem_compute_core`
- capability_type: authoritative_state
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `unit`
- provides: fixture-level `StateTransitionRequest`, `StateTransitionRecordModel`, `StateExplanationModel`, `ParticipantStatus`, `StateTransitionState`, and pure builders for local state transition and explanation construction
- requires: `capability.core.authoritative_state_models`, `capability.core.authorization_ticket`, and `capability.core.artifact_provenance_receipt` for fixture-level refs only
- consumes: local authoritative object refs, state family, previous/current state, actor refs, blockers, warnings, next actions, evidence refs, qualification ceilings, participant status maps, and P0 side-effect markers
- downstream_consumers: future unique state center, TaskCenter state explanations, repair reentry, API/Web projections, and projection refresh slices
- contracts: `StateTransitionRequest`, `StateTransitionRecordModel`, `StateExplanationModel`, `ParticipantStatus`, `StateTransitionState`, `record_state_transition`, `build_state_explanation`
- fixtures: `fixtures/core/state_transition_minimal.json`
- evidence_refs: task row `TASK-CORE-004`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-only local state transition and explanation record construction
- real_dependencies:
  - persistent state store, TaskCenter state writer, event publication, projection refresh, authorization enforcement, artifact/provenance persistence, and API/Web projection integration remain missing
- known_limitations:
  - records are local state/explanation seeds only and do not create a persistent state center, projection service, event bus, queue, runner handle, remote submit receipt, final domain input, accepted claim, scientific conclusion, final success, or capability promotion
  - participant statuses and explanations are local DTOs and must not be treated as execution approval or downstream usability without later validation and promotion evidence
- promotion_policy:
  - usable as a fixture-level upstream for TaskCenter/state explanation scaffolding only
  - blocked from internal or production promotion until persistent state ownership, authorization enforcement, event/projection integration, artifact/provenance/evidence binding, and integration validation exist
- rollback_policy:
  - remove `chem_compute_core.state_center`, exports, fixture, tests, readiness report, and registry rows
- last_verified: `2026-06-25`

### capability.knowledge.evidence_and_claim_basics

- title: Evidence and claim basics model seeds
- owner_package: `chem_compute_knowledge`
- capability_type: knowledge_evidence
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `unit`
- provides: fixture-level `EvidenceRecordModel`, `ClaimModel`, create/request models, and pure builder functions for local evidence and draft-claim construction
- requires: `capability.core.artifact_provenance_receipt` for fixture-level artifact/provenance refs only
- consumes: local evidence and draft claim fixture data only
- downstream_consumers: future evidence packages, claim review/release chain, qualified reports, repair reentry, engine parser/renderer evidence binding, API/Web projections
- contracts: `EvidenceRecordModel`, `EvidenceRecordCreate`, `build_evidence_record`, `ClaimModel`, `ClaimDraftRequest`, `build_draft_claim`
- fixtures: `fixtures/knowledge/evidence_claim_minimal.json`
- evidence_refs: task row `TASK-KNOW-001`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-only local model construction
- real_dependencies:
  - durable knowledge store, evidence ledger, claim store, claim review workflow, release policy closure, artifact/provenance persistence, runner collection, and report qualification remain missing
- known_limitations:
  - models are local evidence/claim seeds only and do not create a knowledge store, evidence ledger, claim-review workflow, release decision, accepted claim, scientific conclusion, or capability promotion
  - fixture and engineering-validation ceilings are schema guards only and do not promote parser replay, remote receipt, model prediction, or local probe evidence
- promotion_policy:
  - usable as a fixture-level upstream for evidence package, claim review, repair, and report scaffolding only
  - blocked from internal or production promotion until persistent evidence/claim ownership, artifact/provenance binding, review/release gates, and integration validation exist
- rollback_policy:
  - remove `EvidenceRecordModel`/`ClaimModel` exports, fixture, tests, and registry rows
- last_verified: `2026-06-25`

### capability.ops.repair_admission_and_reentry

- title: Durable repair admission and resume-only reentry contract
- owner_package: `chem_compute_ops` with core contracts in `chem_compute_core`
- capability_type: repair_boundary
- status: `integration_validated`
- promotion_level: `candidate`
- validation_level: `integration`
- provides: versioned `chem_compute_core.durable_recovery_reconstruction.v1` failure/retry/repair facts, durable replay receipt and hash binding, typed failure families, versioned retry policies, complete repair-verification evidence, and resume-only campaign reentry that cannot replace prior history
- requires: candidate use of `capability.ops.durable_lifecycle_projection_replay`, core authorization tickets/receipts, lifecycle envelopes, and existing repair admission/reentry contracts; no authoritative state dependency is inferred
- consumes: validated durable lifecycle events, replay receipt/event hashes, authorization-hashed retry policy refs and limits, failure/cancellation evidence, recovery proposals and one distinct authorization ref per retry, repair admission/attempt/patch/rollback/validation/restore/reentry refs, and completion evidence refs
- downstream_consumers: `PROM-T0012` queue-consumer admission may consume the immutable reconstruction as candidate input; later TaskCenter/state authority, sandbox execution, and repair execution remain gated
- contracts: `RecoveryFailureClassification`, `RecoveryRetryPolicyModel`, `RepairVerificationEvidenceModel`, `DurableRecoveryBranchModel`, `DurableRecoveryReconstructionRequest`, `DurableRecoveryReconstructionModel`, `reconstruct_durable_recovery_state`, `RecoveryAdmissionEventRequest.durable_recovery_branch`, `CampaignRepairBranchRequest.durable_recovery_branch`, and existing repair admission/attempt/reentry contracts
- fixtures: `fixtures/ops/repair_admission_minimal.json`
- evidence_refs: task row `TASK-OPS-001`, `SYS-T0060`, `PROM-T0010`, `PROM-T0011`, `TEST-0699`, `INIT-0298`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - pure event reconstruction and fake-JetStream direct-read integration; no recovery action is executed
- real_dependencies:
  - authorized consumers, ACK/idempotency, authoritative state center, TaskCenter, sandbox runtime, file patching, validation command execution, recovery dispatch, shared broker, claim review, and capability promotion remain missing
- known_limitations:
  - reconstruction is read-only candidate evidence and does not create a sandbox runtime, apply patches, run validation commands, retry/cancel tasks, write authoritative state, create accepted claims, prove scientific conclusions, or promote capabilities
  - `completion_observed` and `approved_for_reentry` are not success or promotion; reentry is resume-only and preserves failure/cancellation history
- promotion_policy:
  - usable only as candidate read-only input for `PROM-T0012` consumer admission and later state-authority work
  - blocked from dependable-upstream or production promotion until authorized consumers, persistent state reconciliation, sandbox/recovery execution, shared deployment, rollback evidence, and promotion review exist
- rollback_policy:
  - revert the v1 recovery additions, restore retry completion markers to the prior projection-only behavior, and return repair admission/reentry to fixture-local records; preserve prior replay evidence
- last_verified: `2026-07-16`

### capability.ops.taskcenter_admission_gate

- title: TaskCenter admission DTO gate
- owner_package: `chem_compute_ops`
- capability_type: taskcenter_admission
- status: `fixture_validated`
- promotion_level: `candidate`
- validation_level: `fixture_replay`
- closure_level: `L3 fixture_replay_validated`
- provides: fixture-level `TaskCenterAdmissionRequest`, `TaskCenterAdmissionRecordModel`, `TaskCenterAdmissionState`, pure admission builder for local admitted/blocked TaskGraph readiness records, a local bridge into core `StateExplanationModel`, and `LocalExecutionReadinessPackageModel` aggregation for the ResearchDecisionPackage-gated TaskGraph readiness chain
- requires: `capability.research.decision_package_to_taskgraph`, `capability.core.authoritative_state_models`, `capability.core.authorization_ticket`, and `capability.core.artifact_provenance_receipt` for fixture-level refs only
- consumes: ResearchDecisionPackage refs, CampaignSpec refs, TaskGraph refs, task-node refs, domain-node payloads with method/modeling/parameter decision refs, TaskCenter admission records, StateExplanation records, authorization ticket refs, artifact expectation refs, provenance expectation refs, evidence expectation refs, requested side-effect level, qualification ceiling, and operator ref
- downstream_consumers: `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`, `TASK-0051` VASP dry-run input renderer fixture, future persistent TaskCenter state center, authorization enforcement, runner admission, artifact/provenance/evidence binding, repair reentry, and API/Web/CLI state explanations
- contracts: `TaskCenterAdmissionRequest`, `TaskCenterAdmissionRecordModel`, `TaskCenterAdmissionState`, `LocalExecutionReadinessPackageModel`, `admit_task_graph_to_task_center`, `explain_task_center_admission_state`, `build_local_execution_readiness_package`
- fixtures: `fixtures/ops/task_center_admission_minimal.json`
- evidence_refs: task rows `TASK-OPS-002`, `TASK-OPS-003`, `TASK-0076`, `TASK-0077`
- mock_dependencies:
  - none
- dry_run_dependencies:
  - fixture-only local admission record construction, local state-explanation mapping, and local execution-readiness package aggregation
- real_dependencies:
  - persistent state center, TaskCenter service, authorization enforcement, runner command matching, artifact/provenance persistence, evidence ledger, event publication, and dispatch integration remain missing
- known_limitations:
  - records are local TaskCenter-admission/readiness DTOs only and do not create persistent state, queue entries, runner handles, remote submit receipts, final domain inputs, artifact/provenance store writes, evidence-ledger writes, accepted claims, scientific conclusions, final success, or capability promotion
  - admission state explanations are local DTOs and must not be treated as persistent state truth, execution authorization, dispatch readiness, final-input readiness, or downstream usability without later validation and promotion evidence
  - admitted readiness is restricted to P0 fixture-local execution-readiness packaging and must not be treated as execution authorization, runner dispatch approval, final-input readiness, or downstream usability without later validation and promotion evidence
- promotion_policy:
  - usable as a fixture-level upstream for persistent TaskCenter, authorization/runner admission, artifact/provenance/evidence, and repair-reentry scaffolding only
  - blocked from internal or production promotion until persistent state ownership, authorization enforcement, artifact/provenance/evidence binding, runner admission, event publication, and integration validation exist
- rollback_policy:
  - remove `chem_compute_ops.task_center`, exports, fixture, tests, readiness reports, and registry rows
- last_verified: `2026-07-06`

### capability.task_admission.dependency_gate

- title: Capability-gated dependency admission check
- owner_package: repo governance
- capability_type: control_plane
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `contract`
- provides: explicit upstream dependency analysis before implementation
- requires: capability registry, task readiness report template, and current capability audit snapshot
- consumes: task request and required reading pack
- downstream_consumers: every future non-trivial task
- contracts: `docs/03_CODEX_EXECUTION_PROTOCOL.md`, `docs/templates/TASK_READINESS_REPORT.md`
- fixtures: verifier smoke checks only
- evidence_refs: task rows `TASK-0054`, `TASK-0055`
- mock_dependencies: none
- dry_run_dependencies: none
- real_dependencies: repeated human and agent use over future non-trivial tasks
- known_limitations:
  - current enforcement is documentation and verifier based
  - current audit coverage is governance-level and does not machine-prove every historical capability claim
- promotion_policy:
  - usable as a candidate planning upstream for `TASK-0056` and future task readiness reports
  - blocked from internal or production promotion until repeated successful audits and stronger automated checks prove enforcement across task selection and closeout
- rollback_policy:
  - revert governance docs and verifier checks together
- last_verified: `2026-07-06`

### capability.task_admission.closure_gate

- title: Closure-level and debt admission check
- owner_package: repo governance
- capability_type: control_plane
- status: `experimental`
- promotion_level: `candidate`
- validation_level: `contract`
- provides: closure-path classification, mock debt declaration, and mainline eligibility decision
- requires: capability registry, task readiness report template, and current capability audit snapshot
- consumes: task request, closure path, and dependency analysis
- downstream_consumers: every future non-trivial task
- contracts: `docs/03_CODEX_EXECUTION_PROTOCOL.md`, `docs/templates/TASK_READINESS_REPORT.md`
- fixtures: verifier smoke checks only
- evidence_refs: task rows `TASK-0054`, `TASK-0055`
- mock_dependencies: none
- dry_run_dependencies: none
- real_dependencies: repeated use in future queue resequencing, implementation admission, and closeout decisions
- known_limitations:
  - current enforcement is lightweight and document-driven
  - current ResearchDecisionPackage-to-TaskGraph path remains local unit/fixture validation only and is not closed-loop execution evidence
- promotion_policy:
  - usable as a candidate planning upstream for `TASK-0056` and future task readiness reports
  - blocked from internal or production promotion until repeated successful audits retire stale queue drift and stronger automated checks enforce closure/debt gates
- rollback_policy:
  - revert governance docs and verifier checks together
- last_verified: `2026-07-06`

## Audit Snapshots

### TASK-0055 capability audit snapshot

- audited_at: `2026-07-06`
- evidence_base: current HEAD `9bbe5abdede6e1c3be3d51162bbd7bb502190411`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB query results, code-review-graph stats, and Serena project memory
- dependency_gate_result: pass for governance resequencing only; fail for treating unit/fixture/dry-run capabilities as promoted upstreams for final inputs, runner dispatch, real compute, accepted claims, or scientific conclusions
- closure_gate_result: current mainline is not closed-loop verified; C2 ResearchDecisionPackage and TaskGraph compilation exist as local unit/fixture planning records, while persistent StateCenter/TaskCenter services, authorization enforcement, artifact/provenance/evidence persistence, runner admission, dispatch integration, and accepted-claim release remain missing
- audited_capability_classes:
  - C2 research-decision chain (`capability.research.question_intake` through `capability.research.decision_package_to_taskgraph`): `experimental` / `candidate`, unit validation, fixture-level upstream use only
  - core/knowledge/ops seed chain (`capability.core.*`, `capability.knowledge.evidence_and_claim_basics`, `capability.ops.*`): `experimental` / `candidate`, unit validation, fixture-level upstream use only
  - older dry-run vertical-slice capabilities (`capability.source.crossref_dry_run_search`, `capability.artifact.materialized_input_bundle`, `capability.runner.local_noop_authorized_run`, `capability.campaign.dry_run_orchestration`, `capability.cli.campaign_dry_run_receipt`): integration-validated candidate evidence only and cannot bypass the C2 ResearchDecisionPackage gate
  - parser/developer-tool capabilities (`capability.vasp.oszicar_fixture_replay` and MCP/recommendation/remote-tool tasks): fixture/developer-tool evidence only and not product StateCenter truth, final input readiness, artifact promotion, or scientific acceptance
- next_queue_effect: `TASK-0056` is ready and must resequence by dependency gate, closure gate, mock/dry-run debt, and closed-loop distance before `TASK-0051` or any downstream VASP preview implementation starts

### TASK-0056 queue resequencing snapshot

- sequenced_at: `2026-07-06`
- evidence_base: current HEAD `c96312db73924e5f66c2816b6ec23a4b85a7fe7f`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query results, `tools/start_task_context.py --task-id TASK-0056 --include-git-status --json`, code-review-graph stats, and Serena project memory
- dependency_gate_result: pass for selecting the next mainline task only; fail for starting downstream VASP input rendering before the ResearchDecisionPackage-gated TaskGraph has a local execution-readiness package through TaskCenter/StateCenter, authorization refs, artifact/provenance expectations, and evidence expectations
- closure_gate_result: resequence to `TASK-0076`; closure before is fragmented L1/L2 unit/contract fixture seeds across C2, core state, authorization, artifact/provenance, knowledge evidence, and ops TaskCenter DTOs; expected after for the next slice is L3 fixture-level local integration for an execution-readiness package only
- selected_next_mainline: `TASK-0076 Add ResearchDecisionPackage-gated local execution readiness package`
- deferred_candidate: `TASK-0051` remains candidate until `TASK-0076` supplies the immediate readiness path; no VASP renderer, final input, runner dispatch, real compute, persistent store, claim release, or capability promotion is approved by this resequencing
- downstream_usability: no capability maturity or promotion level changed; this snapshot is governance sequencing evidence only

### TASK-0076 local readiness package snapshot

- completed_at: `2026-07-06`
- evidence_base: current HEAD before edits `08ef59368ef2b42423c5b923373d47525f970cf4`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query results, `tools/start_task_context.py --task-id TASK-0076 --include-git-status --json`, code-review-graph impact radius, Serena symbol navigation, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local aggregation across `ResearchDecisionPackageModel`, `CampaignSpecModel`, core `WorkflowGraph`, `TaskCenterAdmissionRecordModel`, `StateExplanationModel`, authorization refs, artifact/provenance expectation refs, and evidence expectation refs
- closure_gate_result: `capability.ops.taskcenter_admission_gate` moves from fragmented L1/L2 unit/contract seeds to L3 fixture-level local integration for the readiness package only
- selected_next_mainline: `TASK-0051 Add VASP dry-run input renderer file manifest fixture`
- downstream_usability: usable only as a fixture-level upstream for the next no-real-compute VASP renderer slice; not execution approval, not runner dispatch, not final-input readiness, not persistent TaskCenter/StateCenter truth, not artifact/evidence store authority, and not capability promotion

### TASK-0077 TaskCenter readiness dry-run binding snapshot

- completed_at: `2026-07-06`
- evidence_base: current HEAD before edits `7f15b0d8ee254a1070d16f8db58a0553594da752`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query results, `tools/start_task_context.py --task-id TASK-0077 --include-git-status --json`, code-review-graph content freshness, Serena freshness, OSS metadata checks for Pydantic/jobflow/AiiDA/FireWorks, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local consumption of an externally supplied ops `LocalExecutionReadinessPackageModel` by campaign dry-run receipt/evidence/CLI payloads; no campaign-side TaskCenter admission logic was copied
- closure_gate_result: `capability.campaign.dry_run_orchestration` and `capability.cli.campaign_dry_run_receipt` now expose the existing ResearchDecisionPackage-gated TaskGraph readiness package on the dry-run observable path, but only as engineering metadata
- downstream_usability: usable for no-real-compute inspection of readiness refs and blockers in campaign dry-run output; not persistent StateCenter/TaskCenter truth, not dispatch approval, not runner submission, not final-input readiness, not artifact/evidence store authority, not claim release, and not capability promotion

### TASK-0078 VASP task family intake snapshot

- completed_at: `2026-07-06`
- evidence_base: current HEAD before edits `3aa37a08c6324f25da0a13ad59d25b9145985020`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design slice card `SLICE-VASP-001`, prompt `PROMPT-SLICE-VASP-001`, acceptance matrix entry, model field spec boundary check, legacy anchor map, OSS reference manifest, startup context, code-graph content freshness, Serena freshness, official VASP Wiki page checks, PyPI metadata checks for `pymatgen`/`ase`/`custodian`/`atomate2`, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local VASP task-family decision records from mission/goal text; fail for treating the decision as a MissionService, ResearchDecisionPackage compiler, TaskGraph node, VASP input compiler, final input approval, runner dispatch, or real compute evidence
- closure_gate_result: `capability.vasp.task_family_intake` now supplies the missing upstream decision slice for later `capability.vasp.input_preview_compile`; the downstream input-preview compile path remains unimplemented in this task
- downstream_usability: usable only for no-real-compute VASP intake classification and required-input-role planning; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR selection, not artifact/evidence store authority, not claim release, and not capability promotion

### TASK-0079 VASP input preview compile snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `23d092b279e62c7f3379fa7ebb968875293d0e92`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design queue `TASK-012-vasp-002`, design slice card `SLICE-VASP-002`, prompt `PROMPT-SLICE-VASP-002`, acceptance matrix entry, model field spec boundary check, legacy anchor map, OSS reference manifest, startup context, code-graph impact radius, Serena symbol overview, official VASP Wiki page checks, pymatgen/ASE/custodian reference checks, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local use of `capability.vasp.task_family_intake` plus required ResearchDecisionPackage/TaskGraph/method/modeling/parameter/authorization refs; fail for treating the preview as final-input approval, POTCAR selection, runner authorization, artifact/provenance store authority, evidence-ledger authority, claim release, scientific acceptance, or capability promotion
- closure_gate_result: `capability.vasp.input_preview_compile` now supplies a package-owned VASP preview receipt with planned INCAR/KPOINTS/POSCAR/POTCAR roles, blockers, next actions, P0 side-effect level, and fixture-only qualification ceiling while preserving no filesystem run directory and no execution edge
- downstream_usability: usable only for no-real-compute inspection of planned input roles after ResearchDecisionPackage/TaskGraph refs are present; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR selection, not artifact/evidence store authority, not claim release, and not capability promotion

### TASK-0080 VASP preview campaign observability snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `691623984cc7d845dd042dc734b4826de2a71973`, startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, code graph communities, Serena symbol overview for campaign dry-run/CLI and VASP preview APIs, official VASP Wiki input-file docs, pymatgen/atomate2 official docs as non-adopted references, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local consumption of externally supplied `VaspInputPreviewReceipt`-compatible objects by campaign dry-run receipt/evidence/CLI payloads; fail for treating the preview as campaign-owned input compilation, final input approval, POTCAR selection, dispatch approval, persistent state truth, artifact/evidence store authority, claim release, scientific acceptance, or capability promotion
- closure_gate_result: `capability.campaign.dry_run_orchestration` and `capability.cli.campaign_dry_run_receipt` now expose the existing VASP input-preview receipt on the dry-run observable path, but only as externally supplied engineering metadata
- downstream_usability: usable for no-real-compute inspection of VASP preview refs, planned input roles, blockers, next actions, and boundary flags in campaign dry-run output; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR selection, not artifact/evidence store authority, not claim release, and not capability promotion

### TASK-0081 ResearchDecisionPackage VASP preview bridge snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `a753f5cf3a8c4665b3d016a5945ce1ec9736c4bc`, startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/VASP preview gates, code graph communities, Serena symbol overview for C2 and VASP preview APIs, official VASP Wiki input-file docs, pymatgen official VASP I/O docs/MIT license evidence, atomate2 official VASP workflow docs as non-adopted reference, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local object-bound consumption of `ResearchDecisionPackageModel`, `CampaignSpecModel`, `WorkflowGraph`, `MethodModelingParameterDecisionModel`, `VaspTaskFamilyDecision`, and `VaspInputPreviewRequest`/receipt APIs; fail for final input approval, POTCAR selection, dispatch approval, persistent state truth, artifact/evidence store authority, claim release, scientific acceptance, or capability promotion
- closure_gate_result: `capability.campaign.vasp_preview_bridge` now replaces string-only/manual preview request construction with a validated in-memory C2 object bridge to the existing VASP preview compiler
- downstream_usability: usable for no-real-compute inspection of VASP preview refs from real C2 objects; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR selection, not artifact/evidence store authority, not claim release, and not capability promotion

### TASK-0082 TaskCenter-readiness-gated VASP preview bridge snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `20a19fd7d312925000375118452224c29a0dfcbd`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, startup context for `TASK-0082`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/TaskCenter/authorization/artifact/provenance/evidence, code graph impact radius, Serena symbol overview for VASP bridge, TaskCenter readiness, and VASP preview APIs, official/OSS workflow reference search for Pydantic/jobflow/AiiDA/Temporal, and focused RED/GREEN tests
- dependency_gate_result: pass for fixture-local consumption of `ResearchDecisionPackageModel`, `CampaignSpecModel`, `WorkflowGraph`, `LocalExecutionReadinessPackageModel`-compatible objects, `MethodModelingParameterDecisionModel`, `VaspTaskFamilyDecision`, and `VaspInputPreviewRequest`/receipt APIs; fail for persistent StateCenter/TaskCenter truth, dispatch approval, final input approval, POTCAR selection, artifact/evidence store authority, claim release, scientific acceptance, or capability promotion
- closure_gate_result: `capability.campaign.vasp_preview_bridge` now validates that the object-bound VASP preview path also matches an admitted local TaskCenter readiness package and authorization refs before delegating to the existing VASP preview compiler
- downstream_usability: usable for no-real-compute inspection of readiness-gated VASP preview refs from real C2 objects; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR selection, not artifact/evidence store authority, not claim release, and not capability promotion

### TASK-0083 readiness-gated VASP preview dry-run binding snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `c97f686b361fa1227196747b98187c4aab63193c`, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, startup context, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/TaskCenter/readiness/VASP preview/dry-run observability, code graph stats, Serena symbol overview for campaign dry-run/CLI and VASP preview bridge APIs, internal reuse search for `task_center_readiness`, `vasp_input_preview`, and `compile_vasp_preview_from_task_center_readiness`, and official/OSS reference search for Pydantic/AiiDA workflow patterns.
- dependency_gate_result: pass for fixture-local consumption of an externally supplied `VaspPreviewReadinessGateRequest` by campaign dry-run orchestration and the CLI payload helper; fail for campaign-owned TaskCenter admission, persistent StateCenter/TaskCenter truth, authorization enforcement, dispatch approval, final input approval, POTCAR selection, artifact/evidence store authority, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.campaign.dry_run_orchestration` and `capability.cli.campaign_dry_run_receipt` can now resolve a readiness-gated VASP preview request through the existing bridge and expose readiness plus preview metadata together on the dry-run evidence/CLI observable path.
- downstream_usability: usable for no-real-compute inspection of readiness-gated VASP preview refs in campaign dry-run receipts; not persistent StateCenter/TaskCenter truth, not dispatch approval, not runner submission, not final-input readiness, not POTCAR selection, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0084 no-op runner admission preview snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `f3eb22441ddf97225a69ae347e888b3fe1774975`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/TaskCenter/VASP preview/runner admission, code graph explicit changed-file impact, Serena symbol overviews for no-op runner, TaskCenter readiness, and campaign CLI dry-run APIs, internal reuse search for existing no-op authorization/resource-budget gates and `runner_gates`, plus Firecrawl official/OSS searches for Python dataclasses, AiiDA dry-run/provenance, and jobflow workflow concepts.
- dependency_gate_result: pass for fixture-local reuse of existing `NoOpRunner.validate_authorization`, `NoOpRunner.validate_resource_budget`, `ComputeAuthorization`, and campaign CLI payload serialization; fail for real runner adapters, SSH/SLURM dispatch, persistent authorization/TaskCenter/StateCenter truth, artifact/provenance/evidence persistence, final input readiness, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.runner.local_noop_authorized_run` now exposes a distinct no-submit runner admission preview, records it on no-op run receipts, and blocks no-op handle creation when admission blockers exist; campaign/CLI payloads expose the preview under `runner_admission`.
- downstream_usability: usable for no-real-compute inspection of local runner admission gates before a no-op receipt; not dispatch approval, not runner authority, not scheduler evidence, not final-input readiness, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0085 local execution evidence package preview snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `017817da4dccc2fdf6eceb9ce58a906c4e20ad0a`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/runner admission/artifact provenance/evidence package/VASP preview, code graph content freshness with metadata still lagging HEAD, Serena symbol/reference checks for `build_dry_run_evidence_packet`, internal reuse search for existing `DryRunEvidencePacket`, `EvidenceRecord`, run artifact/provenance receipts, parser replay refs, and no-op runner admission preview, plus W3C PROV, AiiDA provenance, and RO-Crate behavior references.
- dependency_gate_result: pass for fixture-local reuse of existing artifact/provenance/evidence contracts, parser replay refs, optional TaskCenter readiness metadata, optional VASP preview metadata, and no-op runner admission preview; fail for persistent artifact stores, provenance stores, evidence ledgers, real runner adapters, SSH/SLURM dispatch, final input readiness, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.core.artifact_provenance_receipt`, `capability.campaign.dry_run_orchestration`, and `capability.cli.campaign_dry_run_receipt` now expose a no-write local evidence package preview that binds run artifact/provenance refs with readiness, VASP preview, parser replay, runner admission, boundary flags, and limitations on the dry-run path.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> runner admission -> evidence package chain; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not artifact/provenance/evidence store authority, not accepted claim support, not scientific acceptance, and not capability promotion.

### TASK-0086 VASP input text compile preview snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `6a649b3b1b62f112250fc3f597e0992915d59ba9`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for ResearchDecisionPackage/TaskGraph/VASP input preview text roles, code graph minimal context, Serena symbol checks for `VaspInputPreviewReceipt`, internal reuse search for existing `MaterializedInputFile` role previews and fixture payload, official VASP input-file documentation, pymatgen VASP I/O docs, and ASE VASP calculator docs.
- dependency_gate_result: pass for fixture-local reuse of existing `VaspInputPreviewRequest`, `VaspInputPreviewReceipt`, `MaterializedInputFile`, task-family decision DTOs, and adsorption fixture; fail for adding pymatgen/ASE without full version/license evidence, selecting/rendering POTCAR, approving final inputs, filesystem materialization, runner dispatch, artifact/evidence persistence, accepted scientific validation, or real compute.
- closure_gate_result: `capability.vasp.input_preview_compile` now emits no-write `VaspInputTextPreview` entries for INCAR/KPOINTS/POSCAR and a `selection_required` POTCAR blocker while preserving existing role-preview metadata and P0 fixture-only boundaries.
- downstream_usability: usable for no-real-compute inspection of VASP preview text in the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> dry-run/evidence observable path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0087 VASP preview materialized input bundle snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `0721a24c2933fd559468db5ab694f8a057ac1f15`, clean startup context, `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for VASP input preview/materialized input bundle/no-write boundaries, code graph architecture/flow checks plus explicit changed-file review, Serena symbol overviews for VASP input compile/plugin/core contracts, internal reuse search for `MaterializedInputBundle`, `MaterializedInputFile`, and VASP dry-run renderer, official VASP input-file documentation, pymatgen VASP I/O docs, and ASE VASP calculator docs.
- dependency_gate_result: pass for fixture-local reuse of existing `VaspInputPreviewReceipt`, `MaterializedInputFile`, `MaterializedInputBundle`, package export patterns, and adsorption fixture; fail for adding pymatgen/ASE without full version/license evidence, selecting/rendering POTCAR, approving final inputs, filesystem materialization, runner dispatch, artifact/evidence persistence, accepted scientific validation, or real compute.
- closure_gate_result: `capability.vasp.input_preview_compile` now exposes `build_vasp_preview_materialized_input_bundle`, a pure no-write bridge from an existing preview receipt to the core `MaterializedInputBundle` contract with mirrored role manifest and command-preview boundary refs.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0088 Campaign dry-run VASP preview bundle observability snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `6fca130215c51ccb404fb508292b20c2e5ca5baf`, startup context for `TASK-0088`, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design KB coverage, code-review-graph architecture overview, Serena activation/memories, internal reuse checks for `vasp_input_preview`, `MaterializedInputBundle`, local evidence package metadata, and no-op runner authorization, plus official VASP input-file docs and pymatgen/ASE VASP I/O references.
- dependency_gate_result: pass for reusing `build_vasp_preview_materialized_input_bundle`, existing campaign dry-run receipt/evidence/local-evidence/CLI serializers, and current core DTOs; fail for replacing runner-owned `input_bundle`, adding dependencies, selecting/rendering POTCAR, approving final inputs, filesystem materialization, runner authorization/dispatch changes, artifact/evidence persistence, accepted scientific validation, or real compute.
- closure_gate_result: `capability.campaign.dry_run_orchestration` and `capability.cli.campaign_dry_run_receipt` now expose optional `vasp_input_bundle_preview` metadata derived from an existing or readiness-gated `VaspInputPreviewReceipt` while preserving the engine-rendered runner `input_bundle`.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> campaign dry-run/evidence/CLI observable path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0089 VASP input materialization readiness gate snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `47e0ac7a2945b3c1ed50c34959b3d8bfe6fc123f`, startup context for `TASK-0089`, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical queries for VASP final input/POTCAR/materialization boundaries, code-review-graph context, Serena activation/symbol overviews, internal reuse checks for `VaspInputPreviewReceipt`, `MaterializedInputBundle`, and preview role metadata, plus official VASP POTCAR/input-file docs and pymatgen/ASE VASP input-writing references.
- dependency_gate_result: pass for reusing existing preview bundle and role metadata contracts; fail for adding pymatgen/ASE, selecting/rendering POTCAR, approving final inputs, filesystem materialization, runner dispatch, artifact/evidence persistence, accepted scientific validation, or real compute.
- closure_gate_result: `capability.vasp.input_preview_compile` now exposes `VaspInputMaterializationReadiness` and `evaluate_vasp_input_materialization_readiness`, a pure no-write gate that reports final-input approval, POTCAR policy/content selection, and explicit filesystem authorization blockers before any future final input compiler can write files.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> final input materialization gate path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy implementation, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0090 VASP input materialization authorization preview snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `7d757b04350bc1825ca12fcdab298f2d80d4af00`, startup context for `TASK-0090`, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical queries for VASP final input/POTCAR/materialization/authorization boundaries, code-review-graph architecture overview with metadata lag noted, Serena activation/symbol checks for readiness, authorization, gate, and no-op runner patterns, internal reuse checks for `VaspInputMaterializationReadiness`, `ComputeAuthorization`, `GateResult`, and no-op runner command authorization, plus official VASP input/POTCAR docs and pymatgen/ASE VASP input-writing references.
- dependency_gate_result: pass for reusing existing VASP readiness and core authorization/gate contracts; fail for adding pymatgen/ASE/custodian, selecting/rendering POTCAR, approving final inputs, filesystem materialization, runner admission/dispatch, artifact/evidence persistence, accepted scientific validation, or real compute.
- closure_gate_result: `capability.vasp.input_preview_compile` now exposes `VaspInputMaterializationAuthorizationPreview` and `preview_vasp_input_materialization_authorization`, a pure no-write preview that turns final-input, POTCAR policy, and filesystem authorization readiness into `GateResult` objects and checks the `vasp.input.materialize` command scope without permitting materialization.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy implementation, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0091 campaign materialization authorization observability snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `77aae00daa4b9e88981ef8d2f8470f88663f8c24`, startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical query for ResearchDecisionPackage/TaskGraph/VASP materialization authorization/final-input/POTCAR/filesystem boundaries, code-review-graph architecture overview and suggested bridge-node questions, Serena symbol checks for campaign dry-run/CLI and VASP materialization authorization APIs, internal reuse checks for `VaspInputMaterializationAuthorizationPreview`, `VaspInputMaterializationReadiness`, `MaterializedInputBundle`, `EvidenceRecord.metadata`, `DryRunEvidencePacket.context_metadata`, and existing campaign preview metadata serializers, plus Firecrawl official VASP input docs and pymatgen/ASE/custodian VASP input-writing references.
- dependency_gate_result: pass for fixture-local reuse of existing campaign dry-run receipt/evidence/local-evidence/CLI payload paths and existing VASP materialization authorization preview DTOs; fail for final input generation, POTCAR selection/rendering, filesystem materialization, runner admission/dispatch, persistent TaskCenter/StateCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate_result: `capability.campaign.dry_run_orchestration` and `capability.cli.campaign_dry_run_receipt` now expose an externally supplied VASP materialization authorization preview on the dry-run receipt, evidence metadata, local evidence context, and CLI JSON observable path while keeping materialization blocked.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> campaign dry-run/evidence/CLI path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy implementation, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0093 VASP final input materialization preflight snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `c315e32591d55ef834bdf5c2aee29da2b79a8cd3`, clean startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical queries for ResearchDecisionPackage/TaskGraph/VASP final input/POTCAR/materialization authorization boundaries, code-review-graph status and no-change detection with metadata lag noted, startup-reported Serena fresh state, internal reuse checks for `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `VaspInputMaterializationReadiness`, `VaspInputMaterializationAuthorizationPreview`, `ComputeAuthorization`, and `GateResult`, plus official VASP input/POTCAR docs and pymatgen/ASE/custodian VASP input-writing references.
- dependency_gate_result: pass for fixture-local reuse of existing VASP preview receipt, no-write preview-bundle helper, materialization readiness helper, materialization authorization preview helper, core `ComputeAuthorization`, and core `GateResult`; fail for final VASP input rendering, POTCAR selection/rendering, filesystem materialization, runner admission/dispatch, persistent StateCenter/TaskCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate_result: `capability.vasp.input_preview_compile` now exposes `VaspFinalInputMaterializationPreflight` and `build_vasp_final_input_materialization_preflight`, a pure no-write package that binds the preview bundle, readiness, authorization preview, file manifest, blockers, next actions, and final-input/POTCAR/filesystem gate results before any future final input compiler.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> final-input/materialization preflight path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy implementation, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0094 campaign VASP final input materialization preflight observability snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `ac75565aedbe6d0a3b08859f6796fc5b21268fc4`, clean startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB coverage at 224 documents and 18 capabilities, code graph content check with metadata lag noted, startup-reported Serena fresh state, internal reuse checks for `build_vasp_final_input_materialization_preflight`, existing campaign evidence/local-evidence/CLI serializers, `ComputeAuthorization`, `MaterializedInputBundle`, and VASP preview chain, plus official VASP input/POTCAR docs and pymatgen/ASE/custodian VASP input-writing references.
- dependency_gate_result: pass for fixture-local reuse of existing campaign dry-run receipt/evidence/local-evidence/CLI payload paths, the VASP final-input/materialization preflight builder, existing VASP preview receipt/bundle/readiness/authorization-preview chain, and core `ComputeAuthorization`; fail for final VASP input rendering, POTCAR selection/rendering, filesystem materialization, runner admission/dispatch, persistent StateCenter/TaskCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate_result: `capability.campaign.dry_run_orchestration` and `capability.cli.campaign_dry_run_receipt` now derive and expose a VASP final-input/materialization preflight package on the dry-run receipt, evidence metadata, local evidence context, and CLI JSON observable path while keeping nested authorization-preview metadata visible and final-input/POTCAR/materialization gates blocked.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> final-input/materialization preflight -> campaign dry-run/evidence/CLI path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not POTCAR policy implementation, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0095 VASP preflight runner-admission consistency gate snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `aa59dfeaba7b3c4d6894c95e18178263af1fe859`, clean startup context, current `TASK_REGISTRY.md`, `CAPABILITY_REGISTRY.md`, design-KB lexical hits for ResearchDecisionPackage/TaskGraph/final input preflight/runner admission/evidence package, code graph minimal context with content checked and metadata lag noted, Serena fresh state, internal reuse checks for `VaspFinalInputMaterializationPreflight`, `NoOpRunnerAdmissionPreview`, `GateResult`, campaign evidence/local-evidence/CLI serializers, plus Firecrawl GitHub search for AiiDA workflow/provenance references.
- dependency_gate_result: pass for fixture-local reuse of existing campaign dry-run receipt/evidence/local-evidence/CLI payload paths, VASP final-input/materialization preflight metadata, core no-op runner admission preview, and core `GateResult`; fail for real runner adapters, final VASP input rendering, POTCAR selection/rendering, filesystem materialization, persistent TaskCenter/StateCenter truth, artifact/provenance/evidence persistence, accepted scientific validation, real compute, or dependency adoption.
- closure_gate_result: `capability.campaign.dry_run_orchestration` and `capability.cli.campaign_dry_run_receipt` now expose a no-write VASP preflight-to-runner admission consistency gate on the dry-run receipt, evidence metadata, local evidence context, and CLI JSON observable path.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview -> final-input/materialization preflight -> runner admission -> evidence/CLI path; not persistent StateCenter/TaskCenter truth, not dispatch approval, not final-input readiness, not real runner authority, not POTCAR policy implementation, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0096 readiness-gated VASP preview task-ref alignment snapshot

- completed_at: `2026-07-07`
- evidence_base: current HEAD before edits `29ca53aff12182da3f9b9084b901417763417c8b`, clean fast-start context, targeted task/capability registry lookup, code graph campaign/VASP community context, Serena symbol overview for the VASP preview bridge tests, and internal reuse checks for the existing bridge/readiness/domain-node helpers and campaign dry-run preflight/runner gate.
- dependency_gate_result: pass for fixture-local reuse of existing campaign VASP preview bridge, `_domain_task_graph_node_id`, readiness validation, VASP preview compiler, campaign dry-run, and no-op runner admission preview; fail for new workflow engines, TaskCenter logic, VASP final input rendering, POTCAR selection/rendering, filesystem materialization, persistent stores, real compute, or dependency adoption.
- closure_gate_result: `capability.campaign.vasp_preview_bridge` now emits readiness-gated VASP preview receipts using the validated domain TaskGraph node ID, allowing `capability.campaign.dry_run_orchestration` to produce a passing preflight-to-runner admission consistency gate for aligned campaign tasks.
- downstream_usability: usable for no-real-compute inspection of the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> final-input/materialization preflight -> runner admission -> evidence path; not persistent TaskCenter truth, not dispatch approval, not final-input readiness, not real runner authority, not POTCAR policy implementation, not filesystem materialization, not artifact/evidence store authority, not claim release, and not capability promotion.

### TASK-0121 MCP real-run qualification blocker propagation snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP result qualification gate, RED focused qualification test, direct source smoke, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, and diff check.
- dependency_gate_result: pass for reusing existing MCP router and VASP result qualification output; fail for real compute, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now propagates rejected, blocked, failed, or unknown qualification outcomes as non-passing outer lifecycle states instead of treating target tool-call success as result acceptance.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute blocker propagation; not accepted scientific evidence, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0122 MCP real-run parse input and exception blockers snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, existing router lifecycle facade, existing Gaussian/VASP parser tools, RED focused parse test, direct source smoke, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, and diff check.
- dependency_gate_result: pass for reusing existing MCP router and parser routes; fail for real compute, persistent artifact/ref stores, final input approval, evidence packet construction, claim release, scientific acceptance, parser-quality promotion, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks missing parse inputs before delegation and converts delegated parser exceptions into structured non-passing lifecycle states instead of crashing.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute parser blocker propagation; not parser quality proof, not accepted scientific evidence, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0123 MCP real-run collect missing-output blockers snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, existing router lifecycle facade, existing Gaussian collector, RED focused collect tests, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, and diff check.
- dependency_gate_result: pass for reusing the existing Gaussian collector and router lifecycle response propagation; fail for real compute, persistent artifact/ref stores, final input approval, authorized remote transfer proof, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` and the Gaussian collect tool now block missing local source directories and zero-collected-output cases instead of reporting collect success with an empty manifest.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute collect blocker propagation; not authorized remote transfer proof, not artifact-store ingestion, not parser proof, not accepted scientific evidence, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0124 MCP real-run record authorization path blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, existing router lifecycle facade, existing authorization record tool, RED focused record test, adjacent lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, and diff check.
- dependency_gate_result: pass for reusing the existing authorization record tool and router lifecycle boundary payloads; fail for real compute, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks explicit execution-record writes when the authorization ticket path is missing, before delegating to the record writer.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute record blocker propagation; not authorization semantic proof, not compute-run registry persistence, not accepted scientific evidence, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0125 MCP real-run cancel authorization path blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, existing router lifecycle facade, existing Gaussian cancel tool, RED focused cancel test, adjacent lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, and diff check.
- dependency_gate_result: pass for reusing the existing Gaussian cancel tool and router lifecycle boundary payloads; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks explicit Gaussian cancellation when an authorization ticket path is supplied but missing, before delegating to the remote scheduler mutation tool.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute cancel blocker propagation; not authorization semantic proof, not real scheduler cancellation proof, not compute-run registry persistence, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0126 MCP real-run submit authorization path blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP/Gaussian submit tools, RED focused submit test, adjacent lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, and diff check.
- dependency_gate_result: pass for reusing the existing VASP/Gaussian submit tools and router lifecycle boundary payloads; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks explicit VASP/Gaussian submission when an authorization ticket path is supplied but missing, before delegating to scheduler submit tools.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute submit blocker propagation; not authorization semantic proof, not real scheduler submission proof, not compute-run registry persistence, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0127 MCP real-run collect authorization path blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP/Gaussian remote collection tools, RED focused collect test, adjacent lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, and diff check.
- dependency_gate_result: pass for reusing the existing VASP/Gaussian remote collection tools and router lifecycle boundary payloads; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks explicit VASP/Gaussian remote collection when an authorization ticket path is supplied but missing, before delegating to remote artifact transfer tools.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute collect blocker propagation; not authorization semantic proof, not real remote transfer proof, not artifact-store ingestion, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0128 MCP real-run status target-tool exception blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing scheduler/progress delegation, RED focused status exception test, adjacent status/lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads and scheduler/progress status delegation; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks delegated scheduler/progress target-tool errors as monitoring evidence failures instead of downgrading them to ordinary missing evidence review.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute monitoring blocker propagation; not authorized real remote monitoring proof, not parser proof, not result qualification, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0129 MCP real-run preflight and submit failed-result blockers snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP/Gaussian preflight/submit delegation, RED focused failed-result test, adjacent lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads and preflight/submit target delegation; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_preflight_submit_facade` now blocks delegated preflight/submit failed target results instead of treating a normal target tool call as usable preflight or submit evidence.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute preflight/submit blocker propagation; not authorization semantic proof, not real scheduler submission proof, not final input approval, not publication readiness, not claim release, not real-run completion proof, and not capability promotion.

### TASK-0130 MCP real-run collect failed-result side-effect boundary snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP/Gaussian collect delegation, RED focused failed-collect test, adjacent collect/lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads and collect target delegation; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now keeps remote-transfer and side-effect flags false when delegated collect target results fail, instead of deriving those flags from requested execution shape alone.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute collect blocker propagation; not authorization semantic proof, not real remote transfer proof, not artifact-store ingestion, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0134 MCP real-run status remote-read authorization blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing scheduler/progress status delegation, RED focused status no-ticket test, adjacent status/lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads, authorization-ticket shape, and scheduler/progress status delegation; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks no-ticket remote status reads before delegating to scheduler/progress tools, while fixture-backed local tests remain usable for parser and monitoring-shape checks.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute monitoring authorization blocker propagation; not authorization semantic proof, not authorized real remote monitoring proof, not parser proof, not result qualification, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0135 MCP real-run submit no-ticket pre-delegation blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP/Gaussian submit delegation, RED focused submit no-ticket test, adjacent preflight/submit/lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads, authorization-ticket shape, and VASP/Gaussian submit delegation; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks no-ticket submit execution before delegating to VASP/Gaussian submit tools, while authorized target-failure tests still verify target result propagation.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute submit authorization blocker propagation; not authorization semantic proof, not real scheduler submission proof, not final input approval, not publication readiness, not claim release, not real-run completion proof, and not capability promotion.

### TASK-0136 MCP real-run VASP preflight remote-read authorization blocker snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP preflight delegation, RED focused VASP preflight no-ticket test, adjacent preflight/submit/lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads, authorization-ticket shape, and VASP preflight delegation; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks no-ticket non-fixture VASP preflight remote reads before delegating to the VASP preflight tool, while fixture-backed preflight tests remain usable for no-real-compute checks.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute VASP preflight authorization blocker propagation; not authorization semantic proof, not authorized real remote preflight proof, not final input approval, not publication readiness, not claim release, not real-run completion proof, and not capability promotion.

### TASK-0137 MCP real-run Gaussian preflight remote-environment gate snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing Gaussian submit-readiness and remote environment probes, RED focused Gaussian preflight environment test, adjacent preflight/submit/lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads, authorization-ticket shape, Gaussian submit-readiness tool, and remote Gaussian module/scratch probes; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks no-ticket Gaussian remote preflight before delegation and, when authorized, combines submit-readiness with remote module and scratch checks before returning preflight `ok`.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute Gaussian preflight environment blocker propagation; not authorization semantic proof, not authorized real remote environment proof, not final input approval, not publication readiness, not claim release, not real-run completion proof, and not capability promotion.

### TASK-0138 MCP real-run qualification input-evidence gate snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing VASP/Gaussian qualification gates, RED focused qualification missing-evidence test, adjacent qualification/lifecycle selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads, VASP/Gaussian qualification gate delegation, and parse/collect evidence boundary shape; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks execute-mode result qualification before delegation when no collected output evidence, parsed result reference, bounded log/path input, or explicit gate input is present.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute missing-evidence qualification blocker propagation; not collected artifact proof, not parser evidence proof, not authorized real result qualification proof, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0139 MCP real-run execution-record evidence gate snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router lifecycle facade, existing authorization execution-record tool, RED focused record missing-evidence test, adjacent record/cancel selector, installed-runtime smoke, Ruff, MCP compileall, installer sync, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router lifecycle boundary payloads, authorization execution-record delegation, and no-promotion fields; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` now blocks execute-mode execution records before writing when scheduler job id, artifact ids, or outcome/return-code evidence is missing; successful records preserve those facts.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute execution-record blocker propagation; not compute-run registry completeness proof, not artifact-store ingestion, not authorized real compute proof, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0140 MCP real-run Gaussian plan qualification step snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, `ChemCompute_MCP_Optimization_Analysis.md`, real-compute runbook skills, existing router real-run plan, existing Gaussian gate surface, RED focused Gaussian plan test, adjacent real-run plan selector, Ruff, MCP compileall, installer sync, installed-runtime smoke, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing the existing router plan payload, Gaussian gate tool naming, and no-promotion fields; fail for real compute, remote mutation in tests, persistent artifact/ref stores, final input approval, authorization-store replacement, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_planning_parameter_gates` now lists Gaussian result qualification after parsing and before execution recording, so parser or normal-termination status is not the planned lifecycle endpoint.
- downstream_usability: usable for operator-facing MCP lifecycle inspection and no-real-compute runbook planning; not parser evidence proof, not result qualification on real outputs, not compute-run registry completeness proof, not publication readiness, not claim release, not final input approval, not real-run completion proof, and not capability promotion.

### TASK-0141 MCP Gaussian real remote smoke closure batch snapshot

- completed_at: `2026-07-09`
- evidence_base: `TASK_REGISTRY.md`, real-compute runbook skills, authorization ticket `auth.mcp-gaussian-h2-sp-20260709`, MCP Gaussian input render/stage/submit/status/tail/collect/parse/qualify/record calls, failed job `41241`, retry job `41242`, collected manifest `runs/TASK-0141/mcp_gaussian_h2_sp_20260709/collected_41242/gaussian_collect_manifest.json`, authorization execution JSONL, compute run registry row, focused tests, installer sync, installed-runtime smoke, Ruff, compileall, repo contracts, task context, and diff check.
- dependency_gate_result: pass for reusing existing MCP router/domain tools, authorization-ticket flow, Gaussian renderer/parser/gate, remote-cluster status/tail, remote-transfer collect, and authorization execution-record writer; fail for persistent artifact/ref stores, final input approval, product evidence packet construction, StateCenter/TaskCenter write, accepted scientific validation, VASP closure, or capability promotion.
- closure_gate_result: `capability.mcp.real_run_lifecycle_facade` has now been exercised against one authorized Gaussian H2 remote smoke through stage, submit, status/log preview, collect, parse, qualify, and record. The batch also hardened `remote_stage_gaussian_bundle` to block before remote writes without a ticket and fixed Gaussian input rendering to terminate the molecular section with a blank line.
- downstream_usability: usable as developer/operator evidence that the Gaussian MCP toolchain can run a minimal authorized remote smoke and preserve parser/qualification/record boundaries; not an artifact-store ingestion proof, not final input approval, not a scientific claim, not publication readiness, not product claim release, not VASP closure, and not capability promotion.
- remaining_mcp_acceptance_gaps: Gaussian real-run preflight should accept MCP staged work-root/bundle readiness; preview execute schema should expose and propagate `authorization_ticket_path`; qualification execute schema should expose collected/parsed evidence refs.

### PLAN-B001 core state foundation local slice snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, core state/authorization tests, campaign/ML/Gaussian/MD new-slice tests, lit/ops/knowledge/VASP existing local-slice tests, touched Ruff, repository contracts, and code-review-graph impact analysis.
- dependency_gate_result: pass for using existing core authoritative state models, authorization ticket models, lit source route, ops repair admission, knowledge evidence/claim basics, VASP task-family and input-preview slices; fail for real compute, durable StateCenter/TaskCenter persistence, artifact-store ingestion, final input approval, dependency adoption, scientific default changes, accepted claims, or capability promotion.
- closure_gate_result: `capability.core.authoritative_state_models`, `capability.core.authorization_ticket`, `capability.campaign.mission_service`, `capability.ml.dataset_freeze`, `capability.gaussian.route_preview`, and `capability.md.backend_preview` now have fixture-local implementation/test evidence inside PLAN-B001. Outputs remain local DTO/preview metadata only.
- downstream_usability: usable as local engineering evidence for later batch wiring and fixture validation; not promoted upstream proof, not execution readiness, not real runner evidence, not final input approval, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B002 local evidence path snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, core artifact/provenance tests, campaign mission-service tests, lit source-route/source-quality tests, ops repair-admission tests, core state/authorization regression tests, touched Ruff, repository contracts, task context, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B001 state/authorization DTOs plus existing Chem Compute artifact/evidence contracts, campaign mission service, lit source quality rules, and repair boundary contracts; fail for real compute, remote mutation, durable artifact/provenance stores, external source-provider calls, policy-engine adoption, repair mainline success, scientific-default changes, accepted claims, or capability promotion.
- closure_gate_result: `capability.core.artifact_provenance_receipt`, `capability.campaign.mission_service`, `capability.lit.source_route_and_quality`, and `capability.ops.repair_admission_and_reentry` now have fixture-local implementation/test evidence inside PLAN-B002. Outputs remain P0 local DTO/gate/admission records only.
- downstream_usability: usable as local engineering evidence for later knowledge binding, research decisions, and interface/report wiring; not promoted upstream proof, not durable artifact ingestion, not external literature retrieval, not execution readiness, not repair success, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B003 knowledge evidence draft-claim snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, `SLICE-KNOW-001`, `PROMPT-SLICE-KNOW-001`, knowledge evidence/claim tests, core artifact/provenance regression tests, fixture `fixtures/knowledge/evidence_claim_minimal.json`, forbidden import/output text scan, touched Ruff, repository contracts, task context, acceptance matrix and legacy anchor checks, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B002 artifact/provenance receipt boundaries, existing core evidence-level and claim-eligibility ceilings, and existing knowledge DTO/builders; fail for real compute, remote mutation, durable evidence stores, source-provider or vector-index calls, external release policy, accepted claims, scientific conclusions, or capability promotion.
- closure_gate_result: `capability.knowledge.evidence_and_claim_basics` now has fixture-local implementation/test evidence inside PLAN-B003. Outputs remain P0 draft evidence and draft-claim DTOs only.
- downstream_usability: usable as local engineering evidence for later research decision, review, projection, and report wiring; not promoted upstream proof, not accepted evidence, not external release, not source retrieval, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B004 research decision package snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, research decision tests, design anchors for research core objects, method/parameter decision layer, candidate workflow scoring, research retrieval chain, cross-program templates, touched Ruff, generated queue rebuild, repository contracts, task context, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B002 local evidence/source-quality path, PLAN-B003 draft evidence/claim path, existing campaign DTO/builders, lit source quality gates, and core workflow graph contracts; fail for real compute, remote mutation, final domain input compilation approval, execution approval, external provider calls, dependency adoption, scientific-default changes, accepted claims, or capability promotion.
- closure_gate_result: `capability.research.question_intake`, `capability.research.context_package`, `capability.research.candidate_workflows`, `capability.research.workflow_scoring`, `capability.research.method_modeling_parameter`, and `capability.research.decision_to_taskgraph` now have fixture-local implementation/test evidence inside PLAN-B004. Outputs remain local research-decision, campaign-spec, and decision-bound workflow graph objects only.
- downstream_usability: usable as local engineering evidence for later execution-contract, domain-preview, interface, and report wiring; not promoted upstream proof, not final input readiness, not real execution readiness, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B005 execution package contract snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, execution/state/package design anchors, StateCenter tests, no-op runner tests, authorization-ticket tests, TaskCenter admission tests, CLI plan/dry-run tests, new core package-contract tests, touched Ruff, queue build, repository contracts, task context, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B001 state/authorization DTOs, PLAN-B002 artifact/provenance evidence path, PLAN-B003 evidence ceilings, PLAN-B004 ResearchDecisionPackage/TaskGraph path, existing StateCenter/TaskCenter/no-op runner gates, and existing Chem Compute Pydantic DTO patterns; fail for real compute, remote mutation, persistent StateCenter/TaskCenter services, runner dispatch, durable artifact/evidence stores, dependency adoption, scientific-default changes, accepted claims, or capability promotion.
- closure_gate_result: `capability.core.execution_package_contracts` now has fixture-local implementation/test evidence for minimum-field `ExecutionPackage`, `CollectionPackage`, `EvidencePackage`, `ReportPackage`, `HandoffPackage`, `ReviewPackage`, and `NegativeResultPackage` DTOs. Evidence packages enforce claim eligibility ceilings, and negative-result packages require explicit `what_is_forbidden_to_claim`.
- downstream_usability: usable as local engineering evidence for later execution, collection, evidence, report, handoff, review, and negative-result wiring; not promoted upstream proof, not persistent execution truth, not dispatch approval, not artifact-store ingestion, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B006 common capability contract snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, generated common-capability design anchors, core contract tests, lit source-route tests, scientific-governance regression tests, knowledge evidence regression tests, touched Ruff, queue build, repository contracts, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B004 research decision outputs, PLAN-B005 execution package contracts, existing lit source-route/source-quality behavior, existing knowledge evidence ceilings, and existing Chem Compute Pydantic/`DomainRef`/gate/claim-boundary contracts; fail for real compute, remote mutation, source-provider calls, structure-provider calls, conversion execution, topology inference, durable knowledge/reference stores, dependency adoption, scientific-default changes, accepted claims, or capability promotion.
- closure_gate_result: `capability.common.source_knowledge_structure_contracts` now has fixture-local implementation/test evidence for `KnowledgeBindingPackage`, `CanonicalStructure`, `CanonicalMolecule`, `ConversionReceipt`, `TopologyReviewPacket`, `ConsistencyCheck`, extended `ReferenceState` metadata refs, and design-aligned `SourceRoutePackage` fields. Boundary validators preserve source/evidence claim ceilings and block partial topology/consistency surfaces from being treated as passable comparisons.
- downstream_usability: usable as local engineering evidence for later domain preview/intake, conversion receipt projection, topology review handoff, knowledge binding, and reference-state consistency wiring; not promoted upstream proof, not external source retrieval, not structure conversion execution, not topology inference, not durable writeback, not final input approval, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B007 domain preview intake snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, generated domain-preview design anchors, ML dataset freeze tests, VASP task-family intake tests, VASP input preview/materialization readiness tests, Gaussian route preview tests, MD backend preview tests, campaign/lit/core regression tests, queue build, repository contracts, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B004 research decision outputs, PLAN-B005 execution/materialized-input contracts, PLAN-B006 common contracts, and existing package-owned local preview DTOs/builders; fail for real compute, remote mutation, filesystem input materialization, run directory creation, scheduler submission, engine runtime execution, dependency adoption, scientific-default changes, final input approval, accepted claims, or capability promotion.
- closure_gate_result: `capability.domain.local_preview_intake` now has fixture-local validation evidence for ML dataset snapshot freezing, VASP task-family intake, VASP input preview and materialization-readiness blocking, Gaussian route preview, and MD backend preview. The validated surfaces preserve P0/dry-run boundaries and explicitly reject remote execution or final input/materialization claims.
- downstream_usability: usable as local engineering evidence for later domain package implementation, CLI/report wiring, fixture examples, and authorized real-compute preparation; not promoted upstream proof, not final input readiness, not filesystem materialization, not scheduler readiness, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B014 reuse governance decision-map snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, generated queue build, `SOURCE_REGISTRY.md` domain extraction source gate, `OSS_REUSE_LEDGER.md` cross-domain decision row, `LEGACY_REUSE_LEDGER.md` legacy decision row, task/pr/test ledgers, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B002 local evidence/source-quality foundations, existing source registry metadata, current Chem Compute contracts, existing OSS policy, and existing legacy inventory decisions; fail for live provider calls, dependency adoption, legacy code copy/import, old CLI or package compatibility, duplicated core stores/runners, scientific-default changes, accepted claims, real compute, or capability promotion.
- closure_gate_result: `capability.cross_package.reuse_governance_map` now has a recorded source, OSS, and legacy decision map for VASP, Gaussian, MD, ML, literature/source, structure, molecule, dataset, fixture, and remote-operation extraction boundaries before the next domain batches.
- downstream_usability: usable as governance evidence that later domain tasks must default to current Chem Compute contracts and registered provider IDs, while treating mature OSS and legacy assets only as future adapter, behavior-reference, or test-oracle candidates after package-specific gates; not dependency approval, not live source authorization, not source-quality evidence, not scientific evidence, not domain implementation, and not capability promotion.

### PLAN-B008 VASP local domain chain preview snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, VASP design anchors, existing VASP task-family/input-preview/parser contracts, new VASP domain-chain tests, full VASP package tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B004 research decision refs, PLAN-B005 execution/materialized-input contracts, PLAN-B006 canonical structure/common contracts, PLAN-B007 task-family/input-preview surfaces, existing OSZICAR parser replay, and PLAN-B014 reuse governance; fail for final VASP input rendering, structure materialization, POTCAR selection/rendering, filesystem writes, runner dispatch, scheduler submission, remote mutation, dependency adoption, scientific-default changes, accepted claims, or capability promotion.
- closure_gate_result: `capability.vasp.local_domain_chain_preview` now has fixture-local implementation/test evidence for canonical-structure preview, local preflight aggregation, blocked execution descriptor preview, OSZICAR parsed-output packaging, engineering-only analysis gating, and recovery-review proposals.
- downstream_usability: usable as local engineering evidence for later VASP campaign/report wiring, fixture examples, and future authorized final-input/real-compute preparation; not final structure approval, not final input readiness, not scheduler readiness, not real VASP execution evidence, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B009 Gaussian local domain chain preview snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, Gaussian design anchors, existing Gaussian route/toolkit contracts, new Gaussian domain-chain tests, route-preview TS/IRC regression tests, full Gaussian package tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B004 research decision refs, PLAN-B006 canonical molecule/common contracts, PLAN-B007 Gaussian route-preview surface, existing Gaussian toolkit parser/recovery behavior, and PLAN-B014 reuse governance; fail for final Gaussian input materialization, geometry or run-directory writes, runner dispatch, scheduler submission, remote mutation, dependency adoption, scientific-default changes, accepted claims, thermochemistry/reaction-profile release, or capability promotion.
- closure_gate_result: `capability.gaussian.local_domain_chain_preview` now has fixture-local implementation/test evidence for canonical-molecule preview, no-write input preview, local preflight aggregation, blocked execution descriptor preview, Gaussian log parsed-output packaging, engineering-only thermochemistry gating, TS/IRC route keyword preview, and recovery-review proposals.
- downstream_usability: usable as local engineering evidence for later Gaussian campaign/report wiring, fixture examples, and future authorized final-input/real-compute preparation; not final molecule approval, not final GJF/com readiness, not scheduler readiness, not real Gaussian execution evidence, not thermochemistry or reaction-profile acceptance, not claim release, and not capability promotion.

### PLAN-B010 MD local domain chain preview snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, MD design anchors, existing MD backend preview contracts, core `ScientificSystem`/`TopologyReviewPacket`/gate/evidence contracts, new MD domain-chain tests and fixture metrics, full MD package tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B004 research decision refs, PLAN-B006 scientific-system/topology/evidence/common contracts, PLAN-B007 MD backend preview surface, and PLAN-B014 reuse governance; fail for final MD protocol approval, topology or trajectory materialization, runner dispatch, scheduler submission, remote mutation, dependency adoption, scientific-default changes, accepted diffusion or transport claims, claim release, or capability promotion.
- closure_gate_result: `capability.md.local_domain_chain_preview` now has fixture-local implementation/test evidence for system preparation preview, protocol/materialization preview, local preflight aggregation, blocked execution descriptor preview, trajectory metrics parser-replay packaging, engineering-only diffusion analysis gating, and recovery-review proposals.
- downstream_usability: usable as local engineering evidence for later MD campaign/report wiring, fixture examples, and future authorized materialization/real-compute preparation; not simulation readiness, not final protocol approval, not scheduler readiness, not real MD trajectory evidence, not diffusion or transport-property acceptance, not claim release, and not capability promotion.

### PLAN-B011 ML local domain chain preview snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, ML design anchors, existing dataset freeze contracts, core gate/evidence/analysis/recovery contracts, new ML domain-chain tests and candidate-ranking fixture, full ML package tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B004 research decision refs, PLAN-B007 dataset freeze surface, PLAN-B014 reuse governance, and current Chem Compute Pydantic/core evidence contracts; fail for real training, benchmark execution, external evaluation request/collection, model registry writes, dependency adoption, scientific-default changes, accepted model or scientific claims, claim release, or capability promotion.
- closure_gate_result: `capability.ml.local_domain_chain_preview` now has fixture-local implementation/test evidence for input object preview, feature/training/evaluation preview, active-learning ranking bridge, model-prediction evidence packaging, proposal-only analysis gating, and recovery-review proposals.
- downstream_usability: usable as local engineering evidence for later ML campaign/report wiring, fixture examples, and future authorized training/external-evaluation preparation; not benchmark completion, not production model registration, not external evaluation evidence, not accepted model or scientific claims, not claim release, and not capability promotion.

### PLAN-B012 interfaces and report projection snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, interface/report/projection/result-wording design anchors, existing campaign dry-run receipt contract, existing knowledge projection and claim/evidence payloads, new CLI projection test, CLI and ops package tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B005 execution/report/negative-result package contracts, PLAN-B007 domain-preview downstream evidence, existing campaign dry-run receipt payloads, existing knowledge projection refs, and current CLI/ops package boundaries; fail for persistent projection services, Web/API server runtime, authoritative state writes, event queues, runner dispatch, scheduler submission, durable artifact/evidence stores, dependency adoption, scientific-default changes, accepted claims, external release, or capability promotion.
- closure_gate_result: `capability.interfaces.projection_report_surface` now has local implementation/test evidence for converting an existing campaign dry-run receipt into read-only mission, node, report, API endpoint-shape, result-wording, and negative-result template JSON with authoritative refs, optional-module statuses, and qualification ceilings.
- downstream_usability: usable as local engineering evidence for later Web/API service adapters, fixture examples, and report bundle previews; not a persistent projection service, not API server readiness, not authoritative state truth, not external report approval, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B013 lifecycle event and replay planning snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, lifecycle/event/storage/replay design anchors, new core lifecycle tests, new ops replay tests, full ops package tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B005 execution package contracts, PLAN-B012 projection/report boundary, existing core authorization side-effect levels, current Chem Compute Pydantic/export patterns, and PLAN-B014 reuse governance; fail for persistent StateCenter/TaskCenter services, metadata database writes, object-store writes, vector-store writes, cache/UI authority, event-bus publish, queue consumers, runner dispatch, scheduler submission, remote mutation, dependency adoption, scientific-default changes, accepted claims, final success, or capability promotion.
- closure_gate_result: `capability.ops.lifecycle_event_replay_planning` now has local implementation/test evidence for P0-only lifecycle event records, storage placement plans, and projection-rebuild-only replay plans with authoritative refs, artifact receipt refs, idempotency keys, topic filters, deduplicated event IDs, blocked event IDs, and explicit no-write/no-side-effect boundaries.
- downstream_usability: usable as local engineering evidence for later durable metadata/object/vector storage adapters, event bus topics, projection rebuild consumers, and lifecycle fixture examples; not authoritative persistence, not event delivery evidence, not projection truth, not replayed side effects, not runner readiness, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B015 fixture payload library snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, generated fixture/example design anchors, `fixtures/payload_library_index.json`, new payload index tests, existing owner contract tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using PLAN-B008 through PLAN-B012 owner contracts, existing root fixtures, and PLAN-B014 reuse governance; fail for production model changes, provider calls, external dataset download, filesystem materialization beyond fixture metadata, durable store writes, dependency adoption, scientific-default changes, accepted claims, final success, or capability promotion.
- closure_gate_result: `capability.cross_package.fixture_payload_library` now has local implementation/test evidence for a cross-package fixture index covering every root fixture payload with owner package, payload kind, contract refs, validation commands, authoritative refs, P0 side-effect ceilings, and qualification ceilings.
- downstream_usability: usable as local engineering evidence for acceptance-pack inspection, future example payload docs, and fixture coverage checks; not production payload certification, not durable state, not complete acceptance evidence by itself, not scientific acceptance, not claim release, and not capability promotion.

### PLAN-B016 audit reconciliation snapshot

- completed_at: `2026-07-09`
- evidence_base: `docs/execution/AGENT_EXECUTION_PLAN.md/json`, `AGENT_CLAIMED_BATCH.md/json`, historical tool audit and dependency-delta design anchors, `docs/execution/AUDIT_RECONCILIATION.md`, new audit reconciliation tests, existing owner contract tests, touched Ruff, queue build, repository contracts, diff check, and code-review-graph impact analysis.
- dependency_gate_result: pass for using completed PLAN-B001 through PLAN-B015 implementation evidence, generated execution-plan source anchors, and PLAN-B014 reuse governance; fail for live environment refresh, provider calls, external dependency adoption, legacy source inspection or copying, real compute, remote mutation, public contract changes, scientific-default changes, accepted claims, final success, or capability promotion.
- closure_gate_result: `capability.cross_package.audit_reconciliation` now has maintenance/test evidence for covering every PLAN-B016 `indexed_missing` source anchor in the execution plan and binding raw audit artifacts to implementation-context evidence without treating them as runtime truth.
- downstream_usability: usable as local maintenance evidence for future audit refreshes, drift checks, and queue-plan reviews; not current host-environment proof, not dependency approval, not provider readiness, not real-compute readiness, not scientific acceptance, not claim release, and not capability promotion.

### SYS-T0039 deterministic VASP input renderer snapshot

- completed_at: `2026-07-11`
- evidence_base: VASP design anchors, SYS-T0038 maturity audit, shared `CanonicalStructure`/`CoordinateSet`/`MethodProfile` contracts, current-source MCP behavior review, `TEST-0645`, and repository-contract validation.
- dependency_gate_result: pass for explicit caller-supplied shared structure, method profile, decision references, and VASP-domain parameter inputs; fail for method-profile selection, dependency adoption, POTCAR content access, filesystem materialization, runner dispatch, remote mutation, real compute, claim release, scientific acceptance, and capability promotion.
- closure_gate_result: `capability.vasp.input_preview_compile` now also has deterministic in-memory render evidence for POSCAR, INCAR, KPOINTS, and safe pseudopotential manifest assembly. This replaces only the former placeholder-text gap; final input approval and materialization remain open.
- downstream_usability: usable by the following VASP preflight package to inspect explicit rendered inputs and trace method/profile/policy refs. It is not final input readiness, licensed POTCAR selection, scheduler readiness, real VASP evidence, scientific acceptance, claim release, or capability promotion.

### SYS-T0040 VASP runner-submit preflight snapshot

- completed_at: `2026-07-11`
- evidence_base: VASP design anchors, `SYS-T0039` rendered-input receipts, existing core `ExecutionPackage`/`RunnerSubmitRequest`/`MaterializedInputBundle`/`ComputeAuthorization` contracts, `TEST-0646`, and repository-contract validation.
- dependency_gate_result: pass only for the explicit no-dispatch handoff to existing core contracts; fail for POTCAR selection/content access, materialization, runner invocation, SSH/SLURM, remote mutation, real compute, durable writes, claim release, scientific acceptance, and capability promotion.
- closure_gate_result: `capability.vasp.runner_preflight` now rejects missing input roles, final approval, policy approval, authorization scope, resource budgets, and authorized stop conditions before emitting matching core execution and submit-request DTOs.
- downstream_usability: the next VASP parser task may consume the typed package as contract evidence only. It is not proof of input-file existence, licensed POTCAR provenance, runner transport, scheduler submission, collected outputs, VASP execution, scientific acceptance, or capability promotion.

### SYS-T0041 VASP output fixture parser snapshot

- completed_at: `2026-07-11`
- evidence_base: VASP design anchors, `SYS-T0040` handoff, existing core result/evidence/provenance contracts, current-source MCP parser behavior review, `TEST-0647`, and repository-contract validation.
- dependency_gate_result: pass only for in-memory fixture text and existing core contracts; fail for dependency adoption, artifact collection, production-workdir I/O, remote mutation, real VASP execution, scientific-default selection, accepted claims, and capability promotion.
- closure_gate_result: `capability.vasp.output_fixture_parse` now parses OUTCAR, vasprun.xml, and CONTCAR-like fixture data into artifact-bound energy, force, convergence, and structure summaries, while malformed XML becomes a failed parser gate and fixture adsorption-energy arithmetic stays blocked from scientific use.
- downstream_usability: recovery work may consume the parser gate and structured failure indicators as fixture-local evidence. This is not proof of real artifact integrity, collected-output qualification, scientific convergence, accepted adsorption energy, claim release, or capability promotion.

### SYS-T0042 VASP fixture recovery policy snapshot

- completed_at: `2026-07-11`
- evidence_base: VASP design anchors, `SYS-T0041` fixture parser evidence, existing core `FailureRecord`/`RecoveryPlan` contracts, current-source MCP behavior review, `TEST-0648`, and repository-contract validation.
- dependency_gate_result: pass for local failure classification only; fail for restart/retry execution, artifact recollection, queue observation or mutation, remote access, real compute, durable writes, scientific acceptance, claim release, and capability promotion.
- closure_gate_result: `capability.vasp.fixture_recovery_policy` now produces explicit blocked review plans for nonconvergence, stale static-from-relax, missing artifact, and queue/scheduler failure, while reference-state absence remains non-recoverable and science-blocked.
- downstream_usability: later authorized recovery operations may inspect these proposed actions and blockers, but this policy is not restart authorization, evidence of queue state, artifact recollection proof, VASP success, claim release, or capability promotion.

### SYS-T0045 Gaussian runner-submit preflight snapshot

- completed_at: `2026-07-12`
- evidence_base: Gaussian design anchors, `SYS-T0044` input preview and explicit GJF rendering evidence, existing core `ExecutionPackage`/`RunnerSubmitRequest`/`MaterializedInputBundle`/`ComputeAuthorization` contracts, current-source Gaussian real-compute runbook gate review, `TEST-0650`, and repository-contract validation.
- dependency_gate_result: pass only for the explicit no-dispatch handoff to existing core contracts; fail for input materialization, runner invocation, SSH/SLURM, remote mutation, real compute, durable writes, scientific acceptance, claim release, and capability promotion.
- closure_gate_result: `capability.gaussian.runner_preflight` now rejects missing input approval, missing `.gjf`, incomplete expected artifact roles, authorization scope mismatches, resource overages, and unauthorized stop conditions before emitting matching core execution and submit-request DTOs.
- downstream_usability: the next Gaussian parser task may consume the typed package as contract evidence only. It is not proof of input-file existence, runner transport, scheduler submission, collected outputs, Gaussian execution, thermochemistry correctness, scientific acceptance, or capability promotion.

### SYS-T0046 Gaussian output fixture parser snapshot

- completed_at: `2026-07-12`
- evidence_base: Gaussian design anchors, `SYS-T0045` runner handoff contract evidence, existing core parsed-result/evidence/provenance contracts, existing Gaussian toolkit parser behavior, `TEST-0651`, and repository-contract validation.
- dependency_gate_result: pass only for in-memory fixture text and existing core evidence contracts; fail for artifact collection, production-workdir I/O, dependency adoption, remote mutation, real Gaussian execution, accepted thermochemistry or mechanism claims, claim release, and capability promotion.
- closure_gate_result: `capability.gaussian.output_fixture_parse` now parses route metadata, termination status, SCF energy, frequency lists, imaginary-mode counts, thermochemistry corrections and sums, and failure markers into parsed-result and evidence metadata. Thermochemistry analysis exposes those fields but remains blocked from scientific use.
- downstream_usability: recovery work may consume parser blockers, failure markers, termination status, and thermochemistry availability as fixture-local evidence. This is not proof of real artifact integrity, collected-output qualification, normal-termination sufficiency, accepted thermochemistry, claim release, or capability promotion.

### SYS-T0047 Gaussian fixture recovery policy snapshot

- completed_at: `2026-07-12`
- evidence_base: Gaussian design anchors, `SYS-T0046` fixture parser evidence, existing core `FailureRecord`/`RecoveryPlan`/`GateResult` contracts, existing Gaussian toolkit recovery options, `TEST-0652`, and repository-contract validation.
- dependency_gate_result: pass for local failure classification only; fail for checkpoint mutation, retry/restart execution, artifact recollection or transfer, queue observation or mutation, remote access, real compute, durable writes, scientific acceptance, claim release, and capability promotion.
- closure_gate_result: `capability.gaussian.fixture_recovery_policy` now produces explicit blocked plans for SCF, optimization, frequency rerun, memory, walltime, malformed-output/parser, frequency-validation, evidence-gap, and unmapped failures. Compute-affecting branches require method/resource/checkpoint review plus compute authorization, parser branches require artifact-quality review, and evidence or mode-validation failures remain non-retryable science-blocked actions.
- downstream_usability: later operator-facing recovery workflows may inspect these proposed actions and blockers, but this policy is not restart authorization, checkpoint validation, artifact recollection proof, Gaussian success, claim release, or capability promotion.

### SYS-T0049 MD explicit system preparation snapshot

- completed_at: `2026-07-12`
- evidence_base: MD design anchors, `SYS-T0048` audit evidence, existing core `ScientificSystem` and `TopologyReviewPacket` contracts, MD domain-chain preview tests, `TEST-0653`, and repository-contract validation.
- dependency_gate_result: pass for caller-supplied method profile, topology asset, coordinate asset, force-field compatibility, solvent model, box spec, constraint profile, validation receipt, and system asset refs; fail for hidden method/default selection, topology or coordinate materialization, force-field parameter validation, backend compatibility proof, runner dispatch, scheduler submission, remote mutation, real compute, durable writes, scientific acceptance, claim release, and capability promotion.
- closure_gate_result: `capability.md.system_preparation_gate` now rejects missing topology evidence, force-field refs not listed as topology-compatible, topology/coordinate assets absent from the system asset set, and unsafe `auto/default/implicit/infer/unspecified` scientific refs. Successful previews expose all explicit refs while staying no-write and not simulation-ready.
- downstream_usability: the following MD protocol/backend package task may consume the explicit preparation refs as contract evidence only. This is not proof that topology files exist, parameters are physically correct, coordinates are prepared, the chosen backend supports the package, a trajectory can be produced, MD science is accepted, claims can be released, or the capability is promoted.

### SYS-T0050 MD backend protocol package snapshot

- completed_at: `2026-07-12`
- evidence_base: MD design anchors, `SYS-T0049` explicit system-preparation refs, existing MD backend/protocol preview contracts, `TEST-0654`, and repository-contract validation.
- dependency_gate_result: pass for local backend capability metadata, caller-supplied resource envelope, stop conditions, trajectory expectations, and dry-run runner-package preview; fail for final protocol approval, topology/protocol materialization, MD engine invocation, runner dispatch, scheduler submission, remote mutation, real compute, artifact collection, scientific acceptance, claim release, and capability promotion.
- closure_gate_result: `capability.md.backend_protocol_package` now emits a blocked `MdBackendRunnerPackage` only when selected backend, required features, runner profile, ensemble, and trajectory formats are compatible. The package carries resource envelope, stop conditions, expected artifact roles, trajectory expectations, collect policy, failure policy, and blocked command preview.
- downstream_usability: trajectory ingest and later real-run preflight tasks may consume expected artifact roles and trajectory expectations as contract evidence. This is not proof that protocol files exist, that an MD backend is installed, that scheduler transport works, that trajectories can be collected, that diffusion metrics are scientifically valid, that claims can be released, or that the capability is promoted.

### SYS-T0051 MD trajectory fixture ingest snapshot

- completed_at: `2026-07-12`
- evidence_base: MD design anchors, `SYS-T0050` expected trajectory/artifact refs, existing core `ParsedResult`/`GateResult`/`EvidenceRecord`/`ProvenanceEvent` contracts, `TEST-0655`, and repository-contract validation.
- dependency_gate_result: pass for checked-in metrics fixture replay, metric unit binding, metric evidence refs, and engineering-only analysis; fail for production trajectory reads, MDAnalysis/MDTraj dependency adoption, MD engine execution, artifact collection, real-compute evidence, scientific acceptance, claim release, and capability promotion.
- closure_gate_result: `capability.md.trajectory_fixture_ingest` now records unit bindings and metric-to-artifact evidence refs in parsed result data, evidence metadata, provenance metadata, and analysis summary. Unsupported unit systems block trajectory quality and analysis readiness.
- downstream_usability: MD recovery policy and later acceptance packs may consume parser-replay blockers, unit/evidence metadata, and analysis readiness gates. This is not proof of real trajectory integrity, statistical sampling sufficiency, PBC handling, accepted diffusion coefficients, claim release, or capability promotion.

### SYS-T0052 MD review-only recovery policy snapshot

- completed_at: `2026-07-12`
- evidence_base: MD design anchors, `SYS-T0051` parser-replay and analysis blocker evidence, existing core `FailureRecord`/`RecoveryPlan`/`GateResult` contracts, `TEST-0656`, and repository-contract validation.
- dependency_gate_result: pass for local failure classification only; fail for restart/retry execution, artifact recollection, runner or scheduler calls, queue observation or mutation, remote access, real compute, durable writes, scientific acceptance, claim release, and capability promotion.
- closure_gate_result: `capability.md.review_only_recovery_policy` now produces distinct blocked plans for unstable simulations, missing trajectory artifacts, backend failures, analysis failures, topology/parameter failures, and unknown failures. Retry and recollection branches require review plus authorization, while analysis failures route to rework or negative/inconclusive result handling.
- downstream_usability: later operator-facing recovery workflows may inspect proposed actions and blockers, but this policy is not retry authorization, artifact recollection proof, MD success evidence, accepted diffusion science, claim release, or capability promotion.

### SYS-T0054 ML dataset and feature freeze snapshot

- completed_at: `2026-07-12`
- evidence_base: ML design anchors, `SYS-T0053` maturity audit, current Chem Compute ML preview contracts, user-owned legacy ML dataset/split provider behavior review, scikit-learn/DVC/MLflow/DeepChem future-adapter review, `TEST-0657`, and repository-contract validation.
- dependency_gate_result: pass for explicit caller-supplied split strategy, feature recipe, source refs, local CSV fixture parsing, and Pydantic frozen models; fail for hidden feature/split defaults, dependency adoption, model download, training, benchmark execution, DVC/MLflow/model-registry writes, remote execution, real compute, accepted claims, and capability promotion.
- closure_gate_result: `capability.ml.dataset_freeze` now records source SHA-256 records, split refs with row counts, feature recipe refs, leakage check records, and reproducibility hashes for schema and row order. It rejects missing source evidence, mutable tuple-field inputs, target/split leakage, cross-split row-identity leakage, missing columns, unsupported split strategies, and input-preview target/feature/split mismatches.
- downstream_usability: the following ML training/evaluation package may consume the frozen snapshot as local contract evidence only. This is not benchmark completion, feature materialization proof, model artifact evidence, production model readiness, external evaluation evidence, scientific acceptance, claim release, or capability promotion.

### SYS-T0055 ML training and evaluation package snapshot

- completed_at: `2026-07-12`
- evidence_base: ML design anchors, `SYS-T0054` dataset/feature freeze, current Chem Compute ML preview contracts, current core evidence/gate contracts, user-owned legacy ML benchmark/provider behavior review, scikit-learn/MLflow/DVC future-adapter review, `TEST-0658`, and repository-contract validation.
- dependency_gate_result: pass for a ready local ML input preview, explicit resource profile, stop conditions, model output contract, metric values, metric directions, benchmark targets, and model-prediction evidence; fail for model download, real training, benchmark execution, registry/tracking writes, dependency adoption, external evaluation, remote execution, accepted claims, and capability promotion.
- closure_gate_result: `capability.ml.training_evaluation_package` now emits deterministic small-run resource and stop-condition contracts, model output contract metadata, metric evidence records, stable determinism key, expected artifact roles, and a model-prediction `EvidenceRecord`; analysis exposes metric evidence while blocking model registry review, external evaluation, and accepted-claim release.
- downstream_usability: `SYS-T0056` may consume the typed training/evaluation package and metric evidence as local contract evidence for registry-candidate and active-learning bridge work. This is not proof of executed training, benchmark completion, model artifact integrity, production model registration, external validation, scientific acceptance, claim release, or capability promotion.

### SYS-T0056 ML model registry and active learning bridge snapshot

- completed_at: `2026-07-12`
- evidence_base: ML design anchors, `SYS-T0055` training/evaluation package, current Chem Compute ML bridge contracts, current core evidence/gate contracts, user-owned legacy ML registry/provider behavior review, MLflow registry/model packaging and modAL/scikit-learn active-learning references, `TEST-0659`, and repository-contract validation.
- dependency_gate_result: pass for local training metric evidence, explicit selection criteria, candidate score/uncertainty payloads, registry-review-only model card candidates, and side-effect-free campaign task proposals; fail for model registry writes, model promotion, real campaign task creation, external evaluation requests, training execution, dependency adoption, accepted claims, and capability promotion.
- closure_gate_result: `capability.ml.registry_active_learning_bridge` now emits model card candidate metadata, training evidence refs, metric evidence refs, acquisition/selection criteria, uncertainty-gated ranked campaign task proposals, and selection rationale bound to evidence refs. Missing candidate uncertainty blocks campaign task proposal emission.
- downstream_usability: `SYS-T0057` may consume the bridge outputs and blockers as local evidence for ML recovery policy. This is not proof of production model registration, active-learning service execution, campaign task admission, external evaluation authorization, scientific acceptance, claim release, or capability promotion.

### SYS-T0057 ML review-only recovery policy snapshot

- completed_at: `2026-07-12`
- evidence_base: ML design anchors, `SYS-T0056` registry/active-learning bridge, current Chem Compute core recovery contracts, adjacent VASP/Gaussian/MD recovery policy patterns, user-owned legacy ML benchmark/holdout/leakage and MLflow-provider behavior review, MLflow/Ray Train/scikit-learn/DVC/Evidently behavior references, `TEST-0660`, and repository-contract validation.
- dependency_gate_result: pass for local failure classification only; fail for training retry execution, external-evaluation request or collection, registry writes, model promotion, campaign task creation, runner or scheduler calls, remote access, dependency adoption, accepted claims, and capability promotion.
- closure_gate_result: `capability.ml.review_only_recovery_policy` now produces distinct blocked plans for training runtime/resource failures, external-evaluation trace/artifact failures, metric target failures, dataset drift/leakage failures, registry metadata failures, benchmark/feature review failures, and unknown failures. Retry-like branches require review plus authorization, while metric and drift/leakage branches route to negative/inconclusive result or holdout/leakage review.
- downstream_usability: `SYS-T0058` and later campaign/CLI/reporting tasks may inspect these proposed actions and blockers as local contract evidence. This policy is not retry authorization, external-evaluation evidence, production model registration, accepted ML science, claim release, or capability promotion.

### SYS-T0058 campaign orchestration gap audit snapshot

- completed_at: `2026-07-12`
- evidence_base: system skeleton and repair-center design anchors, workflow DAG/scientific workflow contracts, current campaign research-decision/task-graph/dry-run code, ML active-learning proposal bridge, core repair contracts, user-owned legacy mission-loop and ML orchestration-provider behavior review, NetworkX/Dask/Prefect/jobflow workflow behavior references, `TEST-0661`, and repository-contract validation.
- dependency_gate_result: pass for read-only local gap mapping and package exports; fail for scheduler implementation, queue consumers, proposal admission mutation, repair sandbox execution, remote actions, real compute, durable stores, dependency adoption, claim release, and capability promotion.
- closure_gate_result: `capability.campaign.orchestration_gap_audit` now exposes a tested read-only audit that maps hypothesis routing, multi-engine DAG scheduling, active-learning campaign admission, repair branch orchestration, and cross-engine dry-run evidence gaps to `SYS-T0059`, `SYS-T0060`, and `SYS-T0061`.
- downstream_usability: `SYS-T0059` may consume the audit as implementation input for the multi-engine DAG scheduler. This is not an executable scheduler, not campaign task admission, not repair reentry, not cross-engine e2e proof, not real execution readiness, not claim release, and not capability promotion.

### SYS-T0059 multi-engine DAG scheduler snapshot

- completed_at: `2026-07-12`
- evidence_base: system skeleton and end-to-end scenario design anchors, workflow DAG and scientific workflow contracts, current core `WorkflowGraph` contracts, campaign task-graph code, SYS-T0058 gap audit, legacy mission-loop/executor and ML orchestration-provider status behavior review, NetworkX/Prefect/jobflow/FireWorks official workflow semantics review, `TEST-0662`, and repository-contract validation.
- dependency_gate_result: pass for local pure scheduling, dependency-gated runnable state calculation, resource/evidence metadata projection, and package exports; fail for runner dispatch, queue consumers, durable state writes, active-learning proposal mutation, repair branch execution, remote actions, real compute, claim release, dependency adoption, and capability promotion.
- closure_gate_result: `capability.campaign.multi_engine_dag_scheduler` now schedules explicit VASP/Gaussian/MD/ML node specs with deterministic order, pending/runnable/running/completed/failed/blocked states, produced/expected evidence refs, and upstream failure blockers while preserving projection to core `WorkflowGraph`.
- downstream_usability: `SYS-T0060` may consume scheduler states and failure blockers for repair branch orchestration. This is not a queue worker, not a real execution engine, not active-learning admission, not repair reentry, not cross-engine e2e proof, not real execution readiness, not claim release, and not capability promotion.

### SYS-T0060 repair branch orchestration snapshot

- completed_at: `2026-07-12`
- evidence_base: repair-center design anchors, current Chem Compute core repair contracts, current campaign scheduler/gap-audit package, ops repair-admission tests, user-owned legacy mission-loop/executor and ML orchestration-provider behavior review, custodian official recovery/validator workflow reference, `TEST-0663`, and repository-contract validation.
- dependency_gate_result: pass for local repair admission planning, validation-result-gated reentry decisions, sandbox/verification state projection, package exports, and manual-tamper rejection; fail for patch application, validation subprocess execution, sandbox runtime ownership, runner dispatch, queue consumption, durable writes, remote actions, real compute, claim release, dependency adoption, and capability promotion.
- closure_gate_result: `capability.campaign.repair_branch_orchestration` now composes failed campaign node refs and repair validation evidence into the existing core `RecoveryAdmissionEventPlan`, exposes explicit sandbox/verification states, and rejects mainline state replacement unless validation passed and reentry was approved for explicit targets.
- downstream_usability: `SYS-T0061` may use this local orchestration result as repair-boundary evidence inside the campaign dry-run e2e path. This is not proof of real sandbox execution, patch correctness, runner readiness, queue-worker behavior, real execution readiness, claim release, or capability promotion.

### SYS-T0061 campaign dry-run e2e snapshot

- completed_at: `2026-07-12`
- evidence_base: system skeleton, repair-center, and typical end-to-end scenario design anchors; current campaign scheduler, repair-boundary, and workflow-graph contracts; user-owned legacy mission-loop/executor and ML orchestration-provider behavior review; workflow reference projects from previous SYS-P014 checks; `TEST-0664`; and repository-contract validation.
- dependency_gate_result: pass for local multi-engine dry-run traversal, explicit engine-family separation, evidence-ref emission, workflow-graph projection, package exports, and no-side-effect boundary checks; fail for runner dispatch, queue consumption, persistent writes, remote actions, real compute, claim release, dependency adoption, accepted scientific results, and capability promotion.
- closure_gate_result: `capability.campaign.multi_engine_dry_run_e2e` now traverses at least two engine-family nodes through the campaign scheduler and emits node-level dry-run evidence refs plus a report evidence ref while keeping dispatch, real compute, persistent writes, and claim release blocked.
- downstream_usability: later CLI/API/report and authorized real-compute tasks may consume the dry-run receipt as engineering evidence that cross-engine orchestration wiring exists. This is not proof of remote submission, artifact collection, parser qualification, scientific success, storage persistence, claim release, or capability promotion.

### SYS-T0063 local metadata store profile snapshot

- completed_at: `2026-07-12`
- evidence_base: data-platform and storage-placement design anchors, real-compute/storage authorization doc, event replay authority rules, ADR-0004, ADR-0007, Python `sqlite3` and SQLite transaction documentation, `TEST-0665`, and repository-contract validation.
- dependency_gate_result: pass for authorized local SQLite metadata profile, local migration execution, explicit rollback execution, local transaction receipt, failed-batch rollback, package exports, and storage-boundary audit update; fail for shared PostgreSQL connection, production schema migration, object-store writes, vector-store writes, queue/worker publication, remote actions, production data writes, artifact promotion, claim release, dependency adoption, and capability promotion.
- closure_gate_result: `capability.storage.local_metadata_profile` now provides a local-only profile and ops adapter that create pytest temp SQLite metadata databases, apply migrations, write metadata records transactionally, roll back schema, and prove failed transactions leave no partial metadata records.
- downstream_usability: `SYS-T0064` and `SYS-T0065` may rely on the storage-boundary distinction and local metadata profile receipts as local contract evidence. This is not a production PostgreSQL adapter, not an object store, not a vector index, not a queue replay authority, not a production migration, and not capability promotion.

### SYS-T0064 local object store abstraction snapshot

- completed_at: `2026-07-12`
- evidence_base: object-store/storage-placement design anchors, real-compute/storage authorization doc, event replay artifact-stream rules, ADR-0004, ADR-0007, Python `hashlib` behavior, existing `ArtifactReceipt` content-hash contract, `TEST-0666`, and repository-contract validation.
- dependency_gate_result: pass for authorized local file object-store profile, namespace policy, content-addressed local object write, SHA-256 artifact receipt binding, denied unsafe namespace write, denied S3/shared-profile write, package exports, and storage-boundary audit update; fail for production S3/MinIO adapter, shared object-store write, object retention/rollback policy, vector-store writes, queue/worker publication, remote actions, production data writes, artifact promotion, claim release, dependency adoption, and capability promotion.
- closure_gate_result: `capability.storage.local_object_store_abstraction` now stores bytes under pytest/local `file://` paths only after ticket, namespace, and storage-byte budget gates pass, and returns denied receipts without touching shared infrastructure when those gates fail.
- downstream_usability: `SYS-T0065` and later CLI/API/report tasks may rely on the object-store write receipt and denied-write contract as local engineering evidence. This is not a production S3/MinIO adapter, not a vector index, not a retention policy, not artifact promotion, not claim release, and not capability promotion.

### SYS-T0065 local vector index boundary snapshot

- completed_at: `2026-07-12`
- evidence_base: storage-placement and Qdrant design anchors, real-compute/storage authorization doc, event replay artifact/rebuild rules, ADR-0004, ADR-0007, Qdrant/FAISS/hnswlib/Chroma adapter review, `TEST-0667`, and repository-contract validation.
- dependency_gate_result: pass for authorized local JSONL vector-index profile, local write/read boundary, no-secret provider config validation, embedding dimension checks, denied missing-ticket write, denied Qdrant/shared-profile write, package exports, source-registry storage audit update, and core storage-boundary audit update; fail for production Qdrant adapter, embedding model download/selection, semantic retrieval ranking, vector rebuild from PostgreSQL plus artifact receipts, queue/worker publication, remote actions, production data writes, claim retrieval/release, dependency adoption, and capability promotion.
- closure_gate_result: `capability.storage.local_vector_index_boundary` now writes and reads fixture vectors under pytest/local `file://` JSONL paths only after ticket, vector-count, and storage-byte budget gates pass, and returns denied receipts without touching shared infrastructure when those gates fail.
- downstream_usability: `SYS-T0066` and later CLI/API/report tasks may rely on storage package closure and vector-index denial behavior as local engineering evidence. This is not a production Qdrant adapter, not semantic retrieval readiness, not a model/embedding pipeline, not claim release, and not capability promotion.

### SYS-P016 operator CLI workflow surface snapshot

- completed_at: `2026-07-12`
- evidence_base: `TEST-0668`, `TEST-0669`, `TEST-0670`, `TEST-0671`, `INIT-0265`, `INIT-0266`, `INIT-0267`, `INIT-0268`, focused CLI tests, workflow-audit tests, queue/text/repo contract checks.
- dependency_gate_result: pass for reusing current Typer CLI wiring, campaign Mission/ResearchDecisionPackage services, core `RunnerPort` and evidence package contracts, knowledge claim/evidence binding contracts, ops `LocalFakeRunner`, projection surface, and repair helpers; fail for Web/API server runtime, authoritative state writes, persistent evidence/provenance/claim stores, SSH/SLURM adapters, local subprocess execution, remote mutation, report publication, claim release, accepted science, or capability promotion.
- closure_gate_result: `capability.cli.operator_workflow_surface` now has local JSON command coverage for mission creation, decision review, local fake-runner submit/observe/log/collect/cancel, evidence package inspection, provenance trace, claim review with negative evidence blockers, dry-run report projection, and repair admission/verification/reentry receipts.
- downstream_usability: `SYS-T0070` and later report/projection/release tasks may consume these CLI surfaces as local engineering entry points and regression selectors. This is not persistent state authority, not real runner readiness, not remote scheduler authority, not artifact/evidence promotion, not report release, not claim release, and not capability promotion.

### SYS-T0070 projection/report gap audit snapshot

- completed_at: `2026-07-12`
- evidence_base: report qualification and negative-result design anchors from the design KB/index, current `chem_compute_ops` projection surface, current campaign/knowledge dry-run projection payloads, `TEST-0672`, and touched-file static checks.
- dependency_gate_result: pass for read-only mapping of existing projection output to result state, evidence ceiling, claim state, knowledge gate status, release-decision gaps, overclaim risks, and negative-result package field gaps; fail for release decision gates, negative-result package creation, internal/external report generation, persistent report stores, claim release, remote actions, real compute, dependency adoption, accepted science, and capability promotion.
- closure_gate_result: `capability.ops.projection_report_gap_audit` now emits a tested `projection_gap_audit` payload inside dry-run projection output, listing the risks and missing paths that `SYS-T0071`, `SYS-T0072`, and `SYS-T0073` must close.
- downstream_usability: `SYS-T0071` may consume the audit as the release-decision gate input. This is not a release eligibility decision, not a negative result package, not a final report, not report publication, not claim release, and not capability promotion.

### SYS-T0071 release decision gate snapshot

- completed_at: `2026-07-12`
- evidence_base: report qualification design anchors from the design KB/index, current core evidence/claim eligibility ceilings, current knowledge evidence record models, `SYS-T0070` projection gap audit, `TEST-0673`, and touched-file static checks.
- dependency_gate_result: pass for local classification of requested output as draft, internal, publishable, rejected, or negative from evidence level and claim eligibility; fail for accepted claim object creation, claim release execution, report publication, negative-result package creation, persistent writes, remote actions, real compute, dependency adoption, accepted science, and capability promotion.
- closure_gate_result: `capability.knowledge.release_decision_gate` now prevents dry-run and model-prediction evidence from becoming stronger claims, routes negative/rejected inputs away from publishable outputs, and marks strong real-compute evidence as publishable-eligible without performing claim release.
- downstream_usability: `SYS-T0072` and `SYS-T0073` may consume `ReleaseDecisionModel` as the release/negative/report qualification gate. This is not publication, not an accepted claim, not a negative result package, not claim release, and not capability promotion.

### SYS-T0072 negative result surface snapshot

- completed_at: `2026-07-12`
- evidence_base: negative-result design anchors from the design KB/index, `SYS-T0070` projection gap audit, `SYS-T0071` release decision gate, current ops projection payloads, `TEST-0674`, and touched-file static checks.
- dependency_gate_result: pass for read-only negative-result projection with complete package fields, reason, evidence refs, artifact/failure/recovery refs, usable-output notes, forbidden claims, and next actions; fail for negative-result persistence, report publication, recovery execution, claim release, remote actions, real compute, dependency adoption, accepted science, and capability promotion.
- closure_gate_result: `capability.ops.negative_result_surface` now represents non-promotable, failed, rejected, and inconclusive outcomes as first-class reportable objects without turning them into claims or persisted reports.
- downstream_usability: `SYS-T0073` may consume the negative-result surface when building final report projection and wording guards. This is not report publication, not durable negative-result storage, not recovery execution, not claim release, and not capability promotion.

### SYS-T0073 final report projection snapshot

- completed_at: `2026-07-12`
- evidence_base: report qualification and wording design anchors from the design KB/index, `SYS-T0070` projection gap audit, `SYS-T0071` release decision gate, `SYS-T0072` negative-result surface, current ops projection payloads, `TEST-0675`, and touched-file static checks.
- dependency_gate_result: pass for read-only final-report projection with authoritative refs, source citations, result wording level, claim ceiling, allowed/forbidden sections, negative-result ref, no-claim-release flag, and prohibited-phrase blocking for dry-run overclaims; fail for report publication, report-store writes, negative-result persistence, claim release, remote actions, real compute, dependency adoption, accepted science, and capability promotion.
- closure_gate_result: `capability.ops.final_report_projection_guard` now prevents dry-run report wording from exceeding its evidence level while preserving the reportable evidence and negative-result context needed for review.
- downstream_usability: `SYS-T0074` may audit this surface as a completed report-path selector input. This is not a published report, not an accepted scientific result, not claim release, and not capability promotion.

### SYS-T0074 acceptance matrix gap audit snapshot

- completed_at: `2026-07-12`
- evidence_base: external acceptance matrix design anchor, payload library index design anchor, legal-ref example anchor, current root fixture index, existing package tests, current `TEST_EVIDENCE.md`, and `TEST-0676`.
- dependency_gate_result: pass for identifying all 18 fixture/local acceptance-matrix selectors and their missing production-selector gaps; fail for creating production selectors, adding missing research-decision fixtures, executing real compute, proving durable stores, releasing claims, or promoting capability maturity.
- closure_gate_result: `capability.cross_package.acceptance_matrix_gap_audit` now records the full selector gap map: all 18 matrix rows are fixture/local-only, and 6 research-decision rows name fixture files absent from the root fixture library/index.
- downstream_usability: `SYS-T0075` may consume the audit to build a focused selector tool, and `SYS-T0076` may consume the missing-fixture list. This is not production validation evidence and not capability promotion.

### SYS-T0075 acceptance selector tool snapshot

- completed_at: `2026-07-12`
- evidence_base: `SYS-T0074` acceptance matrix gap audit, current package pytest selectors, existing `tools/run_focused_tests.py`, `TEST-0677`, and repository-contract validation.
- dependency_gate_result: pass for local selector listing, area filtering, dry-run command projection, and focused-runner delegation; fail for production selector promotion, authorized remote smoke execution, durable store proof, real artifact collection, claim release, and capability promotion.
- closure_gate_result: `capability.cross_package.acceptance_selector_tool` now gives operators and later agents one local command surface to enumerate and run current focused acceptance selectors by area while preserving each selector's evidence ceiling and production gap.
- downstream_usability: `SYS-T0076` can use the selector tool as regression coverage while completing the missing payload fixture library. This is not production validation evidence, not real compute evidence, and not capability promotion.

### SYS-T0076 fixture payload library snapshot

- completed_at: `2026-07-12`
- evidence_base: payload library design anchor, legal reference example anchor, `SYS-T0074` missing-fixture audit, 12 campaign research-decision fixtures, `fixtures/payload_library_index.json`, `TEST-0678`, and repository-contract validation.
- dependency_gate_result: pass for root fixture/index coverage, expected behavior metadata, evidence ceilings, no-side-effect boundary checks, and campaign research-decision selector compatibility; fail for production validation evidence, real artifact collection, authorized remote smoke, durable store proof, claim release, and capability promotion.
- closure_gate_result: `capability.cross_package.fixture_payload_library` now covers the research-decision chain gaps named by `SYS-T0074`, including question intake, ambiguity blocking, context evidence gaps, candidate routes, scoring review, method/modeling/parameter decisions, decision-package compilation, and missing-package TaskGraph denial.
- downstream_usability: `SYS-T0077` may use the completed fixture library when recording evidence-policy levels. This remains fixture-local evidence only and cannot promote any production capability.

### SYS-T0077 acceptance evidence policy snapshot

- completed_at: `2026-07-12`
- evidence_base: `SYS-T0074` acceptance matrix audit, `SYS-T0075` selector tool, `SYS-T0076` fixture library, `TEST-0679`, and the acceptance evidence policy table in `TEST_EVIDENCE.md`.
- dependency_gate_result: pass for classifying `fixture_local`, `local_contract`, `local_smoke`, `authorized_remote_smoke`, and `production_promotion_evidence`; fail for treating fixture/local selector success as production validation, real-compute validation, claim release, or capability promotion.
- closure_gate_result: `capability.cross_package.acceptance_evidence_policy` now states that only `production_promotion_evidence` can support capability promotion, and only after authorization, qualified artifacts, evidence packages, provenance refs, residual-risk recording, and registry updates exist.
- downstream_usability: `SYS-P019` real-compute validation tasks and `SYS-P020` promotion tasks must record evidence at the correct class. Current acceptance-package success remains local engineering evidence only.

### SYS-T0078 real-compute authorization packets snapshot

- completed_at: `2026-07-12`
- evidence_base: `docs/14_REAL_COMPUTE_AUTHORIZATION.md`, VASP/Gaussian/MD/ML sample-package design anchors, four `auth.sys-t0078-*` YAML packets, planned rows in `COMPUTE_RUN_REGISTRY.md`, and `TEST-0680`.
- dependency_gate_result: pass for named authorization IDs, operator, baseline code version, runner profiles, allowed roots, command whitelists, idle-resource policy, resource/storage budgets, expected artifacts, stop conditions, expiration, and audit destinations; fail for any actual SSH/SLURM execution, model download, training, engine run, artifact transfer, parser/qualification proof, claim release, accepted science, or capability promotion.
- closure_gate_result: `capability.cross_package.real_compute_authorization_packets` now gives `SYS-P019` the bounded records needed before VASP, Gaussian, MD, or ML validation may perform side effects.
- downstream_usability: `SYS-T0079` through `SYS-T0082` may use these authorization packets as the starting gate for real validation, but each execution task must record actual commands, job/run IDs, artifacts, resource usage, outcome, and stop-condition evidence before claiming remote-smoke or promotion evidence.

### SYS-T0080 authorized Gaussian validation snapshot

- completed_at: `2026-07-12`
- evidence_base: `auth.sys-t0078-gaussian-validation-20260712.yaml`, execution JSONL, Slurm job `41300`, full artifact manifest under `B:\Chem_Compute\work\SYS-P019\gaussian\sys_t0080_h2_sp_smoke`, `COMPUTE_RUN_REGISTRY.md`, and `TEST-0682`.
- dependency_gate_result: pass for authorized current-source Gaussian readiness, remote staging, canonical Slurm submit, scheduler/log monitoring, artifact collection, log parsing, single-point gate, checkpoint presence check, and execution recording; fail for final input approval, evidence-package construction, artifact/provenance persistence in production stores, claim release, publication readiness, and capability promotion.
- closure_gate_result: `capability.gaussian.authorized_remote_smoke` now has one real H2 single-point smoke on `yzw-cluster` proving the operator lifecycle can execute through stage, submit, scheduler completion, collection, parse, gate, checkpoint check, and record within the authorization boundary.
- downstream_usability: later Gaussian and cross-engine promotion tasks may cite this as `authorized_remote_smoke` evidence only. It is not product scientific qualification, not accepted Gaussian production readiness, not an artifact promotion, and not a dependable upstream promotion.

### SYS-T0081 authorized MD validation snapshot

- completed_at: `2026-07-12`
- evidence_base: `auth.sys-t0078-md-validation-20260712.yaml`, execution JSONL, Slurm jobs `41301`-`41305`, full artifact manifest under `B:\Chem_Compute\work\SYS-P019\md\sys_t0081_gromacs_smoke_job_41305`, `COMPUTE_RUN_REGISTRY.md`, and `TEST-0683`.
- dependency_gate_result: pass for authorized current-source MD backend materialization, Slurm submit, scheduler/log monitoring, GROMACS backend execution, artifact collection, hash manifest, and execution recording; fail for diffusion analysis, sampling adequacy, evidence-package construction, artifact/provenance persistence in production stores, claim release, publication readiness, and capability promotion.
- closure_gate_result: `capability.md.authorized_remote_smoke` now has one real GROMACS `2022.2` toy trajectory smoke on `yzw-cluster` proving the operator lifecycle can execute through materialize, submit, scheduler completion, backend execution, collection, and record within the authorization boundary.
- downstream_usability: later MD and cross-engine promotion tasks may cite this as `authorized_remote_smoke` evidence only. It is not a diffusion coefficient result, not product MD scientific qualification, not an artifact promotion, and not a dependable upstream promotion.

### SYS-T0082 authorized ML validation snapshot

- completed_at: `2026-07-12`
- evidence_base: `auth.sys-t0078-ml-validation-20260712.yaml`, execution JSONL, local B-drive run directory `B:\Chem_Compute\work\SYS-P019\ml\sys_t0082_sklearn_smoke_20260712`, trained model under `B:\Chem_Compute\models\SYS-P019\sys_t0082_sklearn_smoke_20260712`, artifact manifest sha256 `087f117b343fff982641f01aa06c7e843378575516b8694adf4572097a561c0f`, `COMPUTE_RUN_REGISTRY.md`, and `TEST-0684`.
- dependency_gate_result: pass for authorized current-source ML dataset snapshot, input preview, training metric evidence object, local CPU scikit-learn training/evaluation, model artifact hashing, model-card candidate emission, execution recording, and no-registry/no-claim boundary checks; fail for production dataset authority, model registry writes, external evaluation request/collection, artifact/provenance persistence in production stores, claim release, publication readiness, and capability promotion.
- closure_gate_result: `capability.ml.authorized_local_training_smoke` now has one real local CPU training/evaluation run proving that ML validation can execute through dataset freeze, training, metric capture, model artifact collection, model-card candidate generation, and record within the authorization boundary.
- downstream_usability: later ML and cross-engine promotion tasks may cite this as `authorized_local_smoke` evidence only. It is not a production model, not external evaluation evidence, not accepted ML scientific qualification, not a model registry write, not an artifact promotion, and not a dependable upstream promotion.

### SYS-T0083 promotion readiness audit snapshot

- completed_at: `2026-07-12`
- evidence_base: evidence matrix source anchor `07_附录/03_证据等级_结果等级_发布资格矩阵.md`, `TEST-0677` to `TEST-0685`, `COMPUTE_RUN_REGISTRY.md`, `PRODUCTION_GAP_LEDGER.md`, and current `SYS-P019` authorized validation snapshots.
- promotable_candidates_for_next_gate: `capability.cross_package.real_compute_authorization_packets` and execution-record workflow as an operational authorization gate; evidence-ceiling/acceptance-selector governance as readiness metadata; VASP/Gaussian/MD/ML authorized smoke evidence classes as smoke-evidence classifications only.
- blocked_capabilities: VASP, Gaussian, MD, and ML production scientific/model chains remain blocked for product-level refs, durable artifact/provenance/evidence persistence, qualification gates, external evaluation where applicable, and promotion review; production storage, queue/replay, CLI/API, reporting, claim release, and runbook surfaces remain blocked by their open `GAP-*` rows.
- fixture_local_only: local preview/domain chains, fake runner paths, parser fixture replay, local storage profiles, campaign dry-runs, fixture payloads, and review-only recovery classifiers remain engineering evidence only and cannot become dependable upstreams without stronger acceptance evidence.
- downstream_usability: `SYS-T0084` may use this audit to decide whether to promote only the narrow operational/governance/smoke-evidence classifications. This audit itself promotes nothing and releases no scientific or production capability.

### SYS-T0084 capability promotion records

#### PROM-SYS-T0084-001 evidence ceiling governance

- promotion_id: `PROM-SYS-T0084-001`
- capability_id: `capability.cross_package.acceptance_evidence_policy`
- from_status: `integration_validated`
- to_status: `promoted_internal`
- required_validation_level: `L2 contract_validated`
- actual_validation_level: `L4 dry_run_integration_validated`
- evidence_refs: `TEST-0677`, `TEST-0679`, `TEST-0685`, `TEST-0686`, `docs/execution/TEST_EVIDENCE.md`
- test_commands: `tools/check_text_files.py`; `tools/check_structured_files.py`; `tools/verify_repo_contracts.py`; `git diff --check`
- fixtures: acceptance selector registry, payload library index, and evidence-policy table only; no scientific fixture is promoted.
- contracts_verified: evidence class policy distinguishes `fixture_local`, `local_contract`, `local_smoke`, `authorized_remote_smoke`, `authorized_local_smoke`, and `production_promotion_evidence`; weaker classes cannot silently become accepted scientific or release evidence.
- mock_debt_remaining: downstream production chains still carry fixture/local/dry-run debt unless a later promotion record cites stronger evidence.
- dry_run_limitations: this promotion approves the policy for internal downstream use, not any dry-run result.
- rollback_plan: remove this promotion record and revert `IF-0140`, the component registry promotion row, and `SYS-T0084` ledger entries.
- decision_rationale: the policy has repository validation and is needed before any later task can safely consume mixed fixture, local, remote-smoke, and production evidence.
- approved_for_downstream_use: yes, as an internal governance rule for evidence ceilings and promotion decisions only.

#### PROM-SYS-T0084-002 real compute authorization and execution record workflow

- promotion_id: `PROM-SYS-T0084-002`
- capability_id: `capability.cross_package.real_compute_authorization_packets`
- from_status: `authorized_real_validated`
- to_status: `promoted_internal`
- required_validation_level: `L5 local_real_execution_validated`
- actual_validation_level: `L6 authorized_external_or_hpc_validated` for VASP/Gaussian/MD and `L5 local_real_execution_validated` for ML
- evidence_refs: `TEST-0680`, `TEST-0681`, `TEST-0682`, `TEST-0683`, `TEST-0684`, `TEST-0685`, `TEST-0686`, `COMPUTE_RUN_REGISTRY.md`, and `auth.sys-t0078-*` authorization/execution records.
- test_commands: `tools/check_structured_files.py`; `tools/check_text_files.py`; `tools/verify_repo_contracts.py`; `git diff --check`
- fixtures: none as promotion proof; prior fixture selectors remain only regression support.
- contracts_verified: every real validation path used a bounded authorization record before side effects and recorded actual commands, run/job IDs when applicable, artifacts, resource usage, stop conditions, and outcome afterward.
- mock_debt_remaining: production stores, product evidence packages, final-input approval, and scientific qualification are not covered.
- dry_run_limitations: dry-run records remain insufficient; only the authorized execution records named above support this promotion.
- rollback_plan: remove this promotion record and return `GAP-019` to pre-promotion state; keep raw compute-run evidence intact.
- decision_rationale: the workflow has been exercised across authorized VASP, Gaussian, MD, and ML validation paths and can now be treated as a dependable internal precondition for future real-compute tasks.
- approved_for_downstream_use: yes, as an internal operational gate for future authorized validation and runbook tasks; no scientific result or artifact is promoted.

#### PROM-SYS-T0084-003 authorized smoke evidence classifications

- promotion_id: `PROM-SYS-T0084-003`
- capability_id: `capability.cross_package.authorized_smoke_evidence_classes`
- from_status: `authorized_real_validated`
- to_status: `promoted_internal`
- required_validation_level: `L5 local_real_execution_validated`
- actual_validation_level: `L6 authorized_external_or_hpc_validated` for `authorized_remote_smoke` and `L5 local_real_execution_validated` for `authorized_local_smoke`
- evidence_refs: `TEST-0681`, `TEST-0682`, `TEST-0683`, `TEST-0684`, `TEST-0685`, `TEST-0686`, VASP job `41299`, Gaussian job `41300`, MD job `41305`, and the ML local artifact manifest sha256 `087f117b343fff982641f01aa06c7e843378575516b8694adf4572097a561c0f`.
- test_commands: `tools/check_structured_files.py`; `tools/check_text_files.py`; `tools/verify_repo_contracts.py`; `git diff --check`
- fixtures: none as promotion proof; parser and fixture selectors remain bounded engineering regression evidence.
- contracts_verified: the four smoke classes carry explicit no-promotion, no-claim, no-publication, and no-scientific-success boundaries while remaining citeable as operator lifecycle evidence.
- mock_debt_remaining: engine production chains remain blocked by `GAP-009` to `GAP-012`; storage, queue/replay, reporting, claim release, and runbook gaps remain blocked by `GAP-003`, `GAP-004`, `GAP-014` to `GAP-016`, and `GAP-019`.
- dry_run_limitations: dry-run and fixture evidence cannot be upgraded into these classes.
- rollback_plan: remove this promotion record and require future tasks to cite each raw smoke record directly.
- decision_rationale: the evidence classes have been exercised by real authorized VASP/Gaussian/MD/ML validation and are useful as bounded downstream inputs, provided they are not used as scientific acceptance.
- approved_for_downstream_use: yes, only as internal evidence-class labels for later promotion, qualification, and runbook work.

#### SYS-T0084 blocked promotion decisions

- not_promoted: `capability.vasp.production_chain`; reason: missing final-input/POTCAR materialization gate, product-level refs, reference-state evidence, durable evidence package, and promotion review.
- not_promoted: `capability.gaussian.production_chain`; reason: missing product-level mechanism/TS/IRC evidence as applicable, durable evidence package, runner transport integration, and promotion review.
- not_promoted: `capability.md.production_chain`; reason: missing production protocol, sampling/statistical qualification, diffusion analysis/evidence package, and durable persistence.
- not_promoted: `capability.ml.production_model_chain`; reason: local toy model smoke is not production dataset/model qualification; external evaluation, registry adapter, durable evidence, and promotion review remain required.
- not_promoted: production storage, queue/replay, CLI/API workflow, report publication, claim release, and production runbook surfaces; reason: current evidence is local, read-only, or governance-only and lacks the product persistence/runbook gates required for production promotion.

### PROM-T0004 authorization dependable-upstream review

#### PROM-T0004-001 authorization ticket enforcement review

- promotion_id: `PROM-T0004-001`
- capability_id: `capability.production.authorization_ticket_enforcement`
- from_status: `integration_validated`
- to_status: `integration_validated`
- required_validation_level: `L6 authorized_external_or_hpc_validated` plus persistent authorization authority, durable receipt/evidence storage, promoted runner transport, converged CLI/MCP entrypoints, manual-takeover execution, and rollback/recovery evidence.
- actual_validation_level: `L4 dry_run_integration_validated` with cross-package negative admission tests and injected no-transport SSH/Slurm denial.
- evidence_refs: `PROM-T0001`, `PROM-T0002`, `PROM-T0003`, `PROM-T0004`, `TEST-0689`, `TEST-0690`, `TEST-0691`, `TEST-0692`, `INIT-0288`, `INIT-0289`, `INIT-0290`, `INIT-0291`.
- test_commands: `tools/check_text_files.py docs/execution/CAPABILITY_REGISTRY.md docs/execution/INTERFACE_REGISTRY.md docs/execution/COMPONENT_REGISTRY.md docs/execution/PRODUCTION_GAP_LEDGER.md`; `tools/verify_repo_contracts.py`; `git diff --check`.
- fixtures: authorization-ticket, local fake-runner, no-op runner, SSH/Slurm recording-executor, run CLI, campaign dry-run CLI, canonical Gaussian remote-submit blocker, and storage/queue negative tests only.
- contracts_verified: issued-ticket projection is required before mutable runner actions; denied actions do not create handles or reach injected transport; result DTOs can carry authorization receipt refs.
- mock_debt_remaining: real SSH/SLURM transport, durable store writes, CLI/MCP convergence, manual-takeover execution, and rollback/recovery are not proven.
- dry_run_limitations: no remote transport call, queue consumer, durable authorization service, database/object-store/vector-store write, or real compute occurred in this review.
- rollback_plan: remove this review record and revert the `PROM-T0004` queue/task/ledger updates; if ticket enforcement itself must roll back, use the `PROM-T0002` rollback policy.
- decision_rationale: the gate is strong enough as candidate local/integration evidence, but the missing durable authority, converged entrypoints, real transport, and manual-takeover path block dependable-upstream promotion.
- approved_for_downstream_use: limited candidate use only for negative admission tests, local runner evidence refs, and later durable evidence-store design; not approved as a dependable upstream, production authorization authority, remote-run approval, or claim-release basis.

#### PROM-T0004-002 authorization decision receipt review

- promotion_id: `PROM-T0004-002`
- capability_id: `capability.production.authorization_decision_receipts`
- from_status: `integration_validated`
- to_status: `integration_validated`
- required_validation_level: `L6 authorized_external_or_hpc_validated` plus persistent/tamper-verifiable receipt storage, signed or authority-backed decisions, cross-process retrieval, real runner transport receipts, converged CLI/MCP refusal receipts, manual-takeover execution, and rollback/recovery evidence.
- actual_validation_level: `L4 dry_run_integration_validated` with deterministic content-addressed receipt refs, process-local lookup, and cross-package runner linkage tests.
- evidence_refs: `PROM-T0003`, `PROM-T0004`, `TEST-0691`, `TEST-0692`, `INIT-0290`, `INIT-0291`.
- test_commands: `tools/check_text_files.py docs/execution/CAPABILITY_REGISTRY.md docs/execution/INTERFACE_REGISTRY.md docs/execution/COMPONENT_REGISTRY.md docs/execution/PRODUCTION_GAP_LEDGER.md`; `tools/verify_repo_contracts.py`; `git diff --check`.
- fixtures: core authorization ticket/receipt tests, no-op runner tests, local fake-runner tests, SSH/Slurm injected recording-executor tests, foundation schema alignment, campaign/run CLI projection tests, and side-effect audit tests.
- contracts_verified: `chem_compute_core.authorization_receipt.v1` has deterministic content-addressed approval/refusal IDs, typed refusal classes, `DomainRef` refs, one-pass gate+receipt evaluation, runner result refs, and process-local defensive-copy lookup.
- mock_debt_remaining: persistent receipt storage, trusted timestamp/signature authority, cross-process lookup, real runner transport evidence, CLI pre-runner refusal convergence, developer MCP ticket/receipt convergence, manual-takeover execution, and rollback/recovery integration remain missing.
- dry_run_limitations: content-addressed identity proves deterministic payload integrity only; it is not a signature, trusted timestamp, durable authorization authority, or production evidence store.
- rollback_plan: remove this review record and revert the `PROM-T0004` queue/task/ledger updates; if the receipt contract itself must roll back, use the `PROM-T0003` rollback policy.
- decision_rationale: receipt refs are citeable candidate evidence, but dependable-upstream promotion would be misleading without durable authority, entrypoint convergence, real transport receipts, and operational rollback/recovery proof.
- approved_for_downstream_use: limited candidate use only for local runner/evidence-package refs and future durable-store work; not approved as a dependable upstream, production authorization authority, remote-run approval, manual-takeover approval, or claim-release basis.

### PROM-T0005 durable local artifact-store adapter snapshot

- completed_at: `2026-07-13`
- capability_id: `capability.storage.local_artifact_store_adapter`
- maturity: `L5 local_real_execution_validated` / `candidate`; no capability promotion was requested or granted.
- evidence_base: `chem_compute_core.artifact_store.v1`, `schemas/artifact_store_manifest.schema.json`, `auth.prom-t0005-local-artifact-store-20260713`, `run.prom-t0005.local-artifact-store-20260713-v3`, `TEST-0693`, and `INIT-0292`.
- dependency_gate_result: pass for candidate use of the current ticket validator and content-addressed authorization receipt refs, the existing core artifact DTOs, the prior local object-store boundary, and the standard-library local filesystem/hash primitives; fail for treating authorization as a signed/durable authority or treating local storage as shared production infrastructure.
- closure_gate_result: the old write-only protocol is replaced by one versioned write/read port. The ops adapter denies writes before directory creation when authorization, exact profile, namespace, immutable policy, or byte budgets fail; accepted writes install immutable object and canonical manifest files, return both hashes, require the prior manifest hash for an existing-pair retry, and read only when both expected hashes and metadata bindings verify. Typed missing and integrity failures cover absent, incomplete, tampered, blind-retry, spoofed, and path-escape cases.
- real_local_evidence: current repository source wrote, securely retried, and read 69 bytes under `B:\Chem_Compute\work\PROM-T0005\artifact-store`; content SHA-256 is `ca61315a0ba41208524042411ac01b6b0f7a0cb2dc3a9ac7dedbe019f37dc71d`, manifest SHA-256 is `725a34192fa23226aa40cb566d6716ea636e5efc91e8ba863c66824576970b8f`, the retry returned the same manifest hash, `integrity_verified=true`, and `shared_infrastructure_touched=false`.
- downstream_usability: `PROM-T0006` and `PROM-T0007` may use the v1 local adapter and its receipts as candidate persisted-ref evidence. They may not infer durable provenance/evidence closure, shared S3/MinIO readiness, retention/deletion/recovery authority, production authorization, artifact promotion, claim release, scientific acceptance, or production capability promotion.
- mock_debt_remaining: persistent provenance graph, evidence packages, prior-smoke backfill, cross-process authorization receipt authority, S3/MinIO, retention/recovery, migration, and production operations remain open.
- rollback_plan: stop new local writes, preserve already written immutable evidence, revert `INIT-0292` contract/adapter registrations, and return `PROM-T0005` plus `GAP-003` to the pre-adapter state; do not delete stored artifacts during rollback.
- process_delta: slow point: the first direct smoke used two invalid root API assumptions before any write; repeated work: source-backed smoke scripts need import/enum contract checks; reusable automation: the committed contract-introspection and round-trip tests now catch those assumptions; proposed rule/script change: no new script because this is the first adapter smoke and the focused tests are the maintained path; apply now: no.

### PROM-T0006 persisted provenance graph and lineage snapshot

- completed_at: `2026-07-15`
- capability_id: `capability.storage.local_provenance_store_adapter`
- maturity: `L5 local_real_execution_validated` / `candidate`; no capability promotion was requested or granted.
- evidence_base: `chem_compute_core.provenance_store.v1`, `schemas/provenance_graph.schema.json`, `auth.prom-t0006-local-provenance-store-20260715`, `run.prom-t0006.local-provenance-store-20260715-v1`, `TEST-0694`, and `INIT-0293`.
- dependency_gate_result: pass for candidate use of `PROM-T0005`'s local `ArtifactStore`, existing `DomainRef` and authorization receipt refs, current result/evidence DTOs, and core authoritative-reference orphan/cycle validation patterns; fail for treating the local store as shared production infrastructure or the authorization receipt as signed/durable authority.
- closure_gate_result: one versioned core provenance graph/store contract now records required input, output, log, validation, authorization-receipt, producing-node, and evidence lineage. Canonical bytes and content-derived object keys round-trip only through `ArtifactStore`; duplicate, orphaned, cyclic, ambiguous, malformed, role-mismatched, tampered, misidentified, noncanonical, profile/namespace/object-key/hash/size-mismatched storage is rejected before read-only `ResultPackage` reconstruction.
- real_local_evidence: current repository source persisted a 2596-byte canonical graph under `B:\Chem_Compute\work\PROM-T0006\provenance-store`, securely retried it with the prior manifest hash, read and reconstructed `result.prom-t0006.local.001`, and independently matched graph SHA-256 `9268cce535d08e19e37f254b192b5534cb6eaa90d314e0f9f1495ea6ede81bb9` plus manifest SHA-256 `20b20e2045316694c004f12373ae566b69c7d3979e4947a626315e929cc71d8c`; `integrity_verified=true` and `shared_infrastructure_touched=false`.
- downstream_usability: `PROM-T0007` may use the v1 graph/store refs and reconstructed result lineage as candidate persisted provenance evidence. It may not infer evidence-package persistence, production S3/MinIO readiness, retention/recovery authority, durable authorization, claim creation/release, scientific acceptance, or production capability promotion.
- mock_debt_remaining: durable evidence packages, prior-smoke backfill, shared S3/MinIO, retention/recovery, cross-process authorization authority, claim-release workflow, and production operations remain open.
- rollback_plan: stop new graph writes, preserve already written immutable evidence, revert `INIT-0293` contract/adapter registrations, and return `PROM-T0006` plus `GAP-003` to the pre-provenance-store state; do not delete stored graph or manifest evidence during rollback.
- process_delta: slow point: public persistence adapters require repeated identity checks at both the storage-ref and lower-store receipt boundaries; repeated work: the same profile/namespace/key/hash binding appeared in `PROM-T0005` and `PROM-T0006`; reusable automation: the shared `ArtifactStore` receipt plus focused provenance misbinding tests now make this boundary reusable without another framework; proposed rule/script change: keep the checks in adapter contract tests and add no new tool; apply now: yes, receipt-identity checks were added before closeout.

### PROM-T0007 persisted evidence package and projection snapshot

- completed_at: `2026-07-15`
- capability_id: `capability.storage.local_evidence_store_adapter`
- maturity: `L5 local_real_execution_validated` / `candidate`; no capability promotion was requested or granted.
- evidence_base: `chem_compute_core.evidence_store.v1`, `schemas/evidence_package_document.schema.json`, `auth.prom-t0007-local-evidence-store-20260715`, `run.prom-t0007.local-evidence-store-20260715-v1`, `TEST-0695`, and `INIT-0294`.
- dependency_gate_result: pass for candidate use of `PROM-T0005`'s local `ArtifactStore`, `PROM-T0006`'s `ProvenanceStore`, existing `EvidencePackageAssemblyModel`, evidence/claim ceilings, authorization receipt refs, and `DomainRef`; fail for treating local storage as shared production infrastructure, current authorization receipts as signed/durable authority, or persistence as claim release/scientific acceptance.
- closure_gate_result: one versioned evidence document/store contract now binds output artifacts, logs, validation refs/statuses, authorization receipts, citations, limitations, and a provenance storage ref. Canonical serialization and content-derived keys round-trip only through `ArtifactStore`; unauthorized writes stop before provenance reads; input/output/log/validation/authorization refs must match a verified exact-storage-ref provenance receipt role-for-role; empty/duplicate/malformed refs, ceiling escalation, forged projections, unverified or misbound nested receipts, noncanonical bytes, tampered storage, and profile/namespace/key/hash/manifest/media/role/package mismatches are rejected.
- real_local_evidence: current repository source persisted a 2598-byte graph and 1830-byte evidence package under `B:\Chem_Compute\work\PROM-T0007\evidence-store`, securely retried both with prior manifest hashes, read and verified the package, and reconstructed a `fixture` / `engineering_validation` read-only projection. Graph SHA-256 is `26423c0c2efed2653ac199983e2d3dd679fa127f206d529939dd12ba7242df8b`; graph manifest SHA-256 is `142dc35a30ad1596aa8287b721fbd202d8889167d9150350f298c5c72cd355ec`; evidence SHA-256 is `c1c1843a4699fc46c448047a6e8dcfe6dfcfc9022a53375df757dd3044eb1441`; evidence manifest SHA-256 is `a49ca04ba5d5296be313fd9670cc63f781230a2b637b89252ffeb5ab7e8edfa7`; both secure-retry flags and integrity verification are true, `read_only=true`, `claim_release_performed=false`, and `shared_infrastructure_touched=false`.
- downstream_usability: `PROM-T0008` may use the v1 evidence document/store and local immutable refs to backfill already recorded smoke artifacts while preserving their original evidence levels and claim ceilings. It may not infer shared S3/MinIO readiness, retention/recovery authority, signed authorization, scientific qualification, claim creation/release, or production capability promotion.
- mock_debt_remaining: prior VASP/Gaussian/MD/ML smoke backfill, shared S3/MinIO, retention/recovery, cross-process authorization authority, claim-release workflow, and production operations remain open.
- rollback_plan: stop new evidence writes, preserve already written immutable graph/package/manifests, revert `INIT-0294` contract/adapter registrations, and return `PROM-T0007` plus `GAP-003` to the pre-evidence-store state; do not delete persisted evidence during rollback.
- process_delta: slow point: late trust-boundary review found nested receipts and projections could be forged unless explicitly revalidated; repeated work: lower receipt integrity escalation also appeared in `PROM-T0006`; reusable automation: shared public receipt validators plus focused model-copy misbinding tests now enforce this pattern; proposed rule/script change: keep explicit nested receipt revalidation and negative tests in every persistence adapter rather than add a framework; apply now: yes, the v1 evidence contract and adapter were tightened before closeout.

### PROM-T0008 trusted recorded-smoke backfill snapshot

- completed_at: `2026-07-15`
- capability_id: `capability.storage.trusted_recorded_smoke_backfill`
- maturity: `L5 local_real_execution_validated` / `candidate`; no capability promotion was requested or granted.
- evidence_base: `examples/compute_authorizations/prom_t0008_recorded_smoke_source_registry.json`, `auth.prom-t0008-recorded-smoke-backfill-20260715`, `run.prom-t0008.recorded-smoke-backfill-20260715-v5`, `TEST-0696`, and `INIT-0295`.
- dependency_gate_result: pass for candidate use of `PROM-T0005` ArtifactStore, `PROM-T0006` ProvenanceStore, `PROM-T0007` EvidenceStore, the four SYS-T0079 to SYS-T0082 manifests, and their hash-pinned authorization/execution records; fail for treating current local storage as shared infrastructure, old run receipts as signed cross-process authority, or the smoke results as production science.
- closure_gate_result: one bounded ops ingestion service now rejects missing authorization before historical source-record/artifact reads; unregistered engine/task/run/authorization/manifests; authorization-file ID mismatch; source hash/path drift; malformed or non-success execution records; incomplete VASP parser/qualification, Gaussian parser/gate/checkpoint, MD scheduler/backend, or ML metric/blocked-gate evidence; promotion flags; invalid numeric source-read limits; source-read/object-count/storage-budget overflow; post-admission source growth before reading; actual/planned source-read mismatch; nested write-receipt misbinding; and graph/package receipt or readback mismatch before the next persistence stage. One batch authorization and content-addressed deduplication cover all four registered runs.
- real_local_evidence: current repository source wrote 60 unique source objects, four provenance graphs, four evidence packages, and 68 metadata manifests under `B:\Chem_Compute\work\PROM-T0008\recorded-smoke-backfill\verified-bindings-v5`. The service fixed and admitted 2,646,595 planned source-read bytes, consumed exactly 2,646,595 bounded bytes, and performed 63 logical source-artifact readbacks plus immediate graph/package receipt validation and readback; independent audit verified all 68 content/metadata pairs, 136 files, and 2,731,957 bytes with `failure_count=0`. VASP/Gaussian/MD remain `authorized_real_compute`; ML remains `model_prediction`; all claim ceilings are `engineering_validation` with `[pass, blocked]`, read-only projections, and no shared infrastructure.
- downstream_usability: later lifecycle, runner, and production-storage tasks may cite these durable historical refs as candidate engineering evidence. They may not infer shared S3/MinIO readiness, retention/deletion/recovery authority, signed authorization, scientific qualification, claim creation/release, or production capability promotion.
- mock_debt_remaining: shared S3/MinIO, retention/deletion/recovery, cross-process signed authorization authority, durable event replay, production runner transport, product-level engine qualification, claim-release workflow, and production operations remain open.
- rollback_plan: stop new backfills, preserve the immutable v1, verified-bindings-v2, verified-bindings-v3, verified-bindings-v4, and verified-bindings-v5 objects for audit, revert `INIT-0295` source-registry/service registrations, and return `PROM-T0008` plus `GAP-003` to the pre-backfill state; do not delete persisted evidence during rollback.
- process_delta: slow point: final trust-boundary review followed preliminary real writes; repeated work: nested receipt identity and budget enforcement had already appeared in prior persistence tasks; reusable automation: source-registry hashing, engine-specific negative tests, cumulative bounded source reads, explicit invalid-budget denial, immediate derived-object readback, batch object/storage admission, and the independent store audit now make the migration boundary reusable; proposed rule/script change: keep trust-boundary mutation/TOCTOU tests and real validation before final ledger closeout, without adding another framework; apply now: yes, preliminary evidence was retained, final source was rerun in a new namespace, and only v5 is used for acceptance.

### PROM-T0009 lifecycle event-bus and local JetStream snapshot

- completed_at: `2026-07-16`
- capability_id: `capability.ops.lifecycle_event_bus_transport`
- maturity: `L5 local_real_execution_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- evidence_base: `chem_compute_core.lifecycle_event_bus.v1`, `auth.prom-t0009-local-jetstream-v9-20260716`, `run.prom-t0009.local-jetstream-20260716-v9`, `audit.prom-t0009.local-jetstream.v9`, `TEST-0697`, and `INIT-0296`; v1-v8 remain immutable superseded or failed evidence.
- dependency_gate_result: pass for candidate use of the existing lifecycle envelope/topic enums, authorization tickets and content-addressed decision receipts, `SecretRef`, and the official NATS JetStream server plus `nats-py`; fail for treating JetStream as authoritative workflow/scientific state, running consumers, replaying side effects, reconstructing durable state, recovery reentry, shared broker readiness, claim release, or capability promotion.
- closure_gate_result: core exposes one versioned event-bus port with complete topic registration, topic-to-stream/object/state semantics, ordering-key-to-object binding, contiguous per-object sequence admission, bounded retention and local/shared profile validation, P3/P4 side-effect minimums, exact adapter-profile and registry checks, registration message/storage capacity admission, canonical event hashes, content-bound authorization receipts, authoritative-state sequence anchors, and typed register/publish receipts. `PROM-T0010` extends the current local profile to six distinct provisioner/publisher/replay-reader references and runtime values. Ops deep-snapshots construction and side-effect input, creates or verifies Streams without update/delete/purge, rejects full runtime config drift including `template_owner`, allows only server-owned `_nats.*` metadata, validates duplicate receipts through the process journal, protects message-ID/authorization/anchor/expected-last-subject-sequence headers, distinguishes optimistic concurrency from unrelated `APIError`, reconciles provable lost acknowledgements, returns `OUTCOME_UNKNOWN` for unresolved writes, reads back exact accepted payloads, and reserves direct replay reads for the dedicated reader role.
- real_local_evidence: final exact-profile v9 under `B:\Chem_Compute\work\PROM-T0009\local-jetstream-v9` used NATS server `2.14.3` and `nats-py 2.15.0` on `127.0.0.1:14222`. It created nine Streams with `max_msgs=64`, `max_bytes=4194304`, `max_msg_size=131072`, file storage, `deny_delete=true`, and `deny_purge=true`; proved exact two-role ACL refusals; stored/read back sequences 1 and 2; verified an immediate duplicate and denied conflicting content, stale, gap, wrong-topic, missing-ticket, and P0-ticket writes; allowed exactly one of two concurrent sequence-3 contenders; restored three messages after restart; reconciled a lost sequence-4 acknowledgement; expired all four messages; refused unanchored sequence 5; and stored anchored sequence 5 with anchor SHA-256 `9baaa2a0d3fd76af3d6de913da61fa072fa67557fd6ccf2cdefc91a45aa21802`. It ended with one message, 1,534 broker bytes, zero consumers, 27 store files, 9,830 filesystem bytes, zero credential-value occurrences, released ports, and independent `failure_count=0`. v1-v8 remain preserved; v8 records the final pre-v9 wrong-last misclassification failure.
- downstream_usability: `PROM-T0010` consumed the v1 port and v9 durable transport and added candidate read-only projection replay with a dedicated reader and restored publication receipts. Later work may use transport/publication and replay receipts as candidate engineering input, but may not infer consumer authorization/acknowledgement, retry/cancel/recovery actuation, shared TLS broker operations, authoritative state, claim release, or production promotion.
- mock_debt_remaining: retry/cancel/timeout/repair reentry actuation, consumer authorization/idempotency and shutdown/rollback, shared broker credentials/TLS/HA, authoritative metadata reconciliation, operational monitoring, signed authorization authority, and promotion review remain open.
- rollback_plan: stop the exact local process, preserve v1-v9 Stream stores/logs/receipts for audit, revert `INIT-0296` contracts/adapter/dependency/config/registry rows, and return `PROM-T0009` plus `GAP-004` to contract-only lifecycle planning. Do not delete or purge retained Streams without a new explicit authorization.
- process_delta: slow point: late security review invalidated a passing v7 namespace and v8 then exposed wrong-last misclassification; repeated work: real-write fixes required fresh authorization and immutable namespaces; reusable automation: exact profile/ACL, deep-snapshot, forged-receipt, acknowledgement-loss, cross-credential, anchor, and hash-audit tests now define this adapter boundary; proposed rule/script change: retain the existing pre-final-review and fresh-namespace rules; apply now: no, the regression suite and current repository rule already encode the improvement.

### PROM-T0010 durable lifecycle projection-replay snapshot

- completed_at: `2026-07-16`
- capability_id: `capability.ops.durable_lifecycle_projection_replay`
- maturity: `L5 local_real_execution_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- evidence_base: authorization/execution records for immutable v1-v6 roots; final `auth.prom-t0010-local-replay-v6-20260716`, `run.prom-t0010.local-replay-20260716-v6`, `audit.prom-t0010.local-replay.v6`, `TEST-0698`, and `INIT-0297`; v1-v5 remain failed or superseded evidence.
- dependency_gate_result: pass for candidate use of `PROM-T0009`'s lifecycle event-bus port and local JetStream adapter, authorization tickets and decision receipts, typed lifecycle envelope/topic/profile contracts, and existing projection-only reducer; fail for consumer execution, acknowledgement, replayed side effects, authoritative-state writes, retry/cancel/recovery actuation, shared broker readiness, claim release, or promotion.
- closure_gate_result: core local profiles now require six distinct provisioner/publisher/replay-reader `SecretRef` values and share topic/object/state/order/idempotency/message-size semantic validation between publication and replay. Ops deep-snapshots requests, admits P3 Stream/message/stored-byte budgets before reads, connects replay only through the reader role, reuses the complete immutable Stream configuration comparator, restores and content-validates every publication authorization receipt through an injected persistent resolver after restart, validates canonical payload plus Stream/topic/subject/message ID/contract/order/anchor headers, records gaps/invalid messages, and delegates accepted envelopes to the existing reducer. Receipts expose event/read counts, bytes, event-set hash, invalid messages, caller-supplied non-authoritative comparisons, and explicit no-consumer/no-side-effect/no-state-authority flags.
- real_local_evidence: v1-v5 preserve one original helper mismatch, superseded v2 functional evidence, and three later helper/security-closeout failures without deletion or relabeling. Final v6 used NATS server `2.14.3` and `nats-py 2.15.0`, registered nine exact bounded Streams, published 14 events and persisted 14 authorization receipts, stopped/restarted PIDs `7932`/`21256`, restored every receipt into a new adapter, direct-read 9,306 payload bytes, reconstructed mission/planning/execution/artifact/evidence projections with success/failure/retry/cancel/timeout/re-entry markers, denied six replay-reader write/consumer probes, found zero invalid messages/consumers/password occurrences, released ports, and ended with `failure_count=0`. The caller-supplied `attempt.failure` mismatch is explicitly non-authoritative; audit SHA-256 is `23ca25584f413746c45aad8613a04e59ca5b23a265a0839c3fc6c8342f9f6f69`.
- downstream_usability: `PROM-T0011` may consume the durable projection receipt and reconstructed lifecycle states as candidate engineering input under its separate public-contract gate. It may not infer automatic retry/cancel/repair execution, consumer idempotency/acknowledgement, authoritative state, shared TLS broker readiness, claim release, or production promotion.
- mock_debt_remaining: durable recovery/re-entry contract integration, queue-consumer authorization/idempotency/shutdown/rollback, shared broker credentials/TLS/HA, authoritative metadata reconciliation, operational monitoring, claim release, and promotion review remain open.
- rollback_plan: stop new replays, preserve v1-v6 Stream stores/logs/receipts for audit, revert `INIT-0297` replay adapter/contracts/registries, and return `PROM-T0010` plus `GAP-004` to durable transport without replay. Do not delete or purge retained Streams without new authorization.
- process_delta: slow point: preliminary real runs exposed stop-wait, case-normalization, and username/secret-classification assumptions; repeated work: PROM-T0009 already established fixed non-secret audit principals and password-only leakage checks; reusable automation: the retained v6 helper records both PIDs, receipt restoration, role connections, ACL refusals, source/evidence hashes, password scanning, and final stop; proposed rule/script change: inspect the latest successful same-broker helper before authoring another task-local runner; apply now: yes, v6 reused that pattern without adding a framework.

### PROM-T0011 durable recovery reconstruction snapshot

- completed_at: `2026-07-16`
- capability_id: `capability.ops.durable_recovery_reconstruction`
- maturity: `L4 integration_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- evidence_base: `chem_compute_core.durable_recovery_reconstruction.v1`, the retained `PROM-T0010` v6 replay receipt/event-set evidence as candidate input, fake-JetStream direct-read integration, focused recovery/campaign tests, `TEST-0699`, and `INIT-0298`.
- dependency_gate_result: pass for candidate use of typed lifecycle envelopes, the authorization-gated durable replay receipt, existing repair admission/attempt/reentry records, and campaign repair orchestration; fail for consumers, ACKs, automatic retry/cancel/repair execution, authoritative-state mutation, shared broker operation, claim release, or promotion.
- closure_gate_result: core now owns typed failure families, versioned retry-policy bindings, complete repair verification evidence, and immutable replay/hash-bound recovery branches. Ops reconstructs failed/cancelled/timeout histories, retry count/limit, recovery proposals and distinct per-retry authorization refs, repair admission/patch/rollback/reproduce/focused/contract/restore/reentry refs, and completion evidence from validated durable events. The replay authorization hash includes the retry-policy set, and replay warnings remain identical on the receipt and reconstruction. JetStream replay receipts carry the read-only reconstruction. Campaign and the lower recovery planner both require the same durable branch, revalidate copied models at function boundaries, permit resume only, and keep `mainline_state_replacement_allowed=false`.
- validation_evidence: RED tests exposed false retry success markers, mainline replacement, missing reconstruction API, incomplete repair evidence, unbound reentry decisions, `model_copy` bypasses, missing durable-branch/replay integration, reused retry refs, contradictory cancelled-resume disposition, unbound retry-policy hashes, and replay-warning drift. GREEN selectors passed 27 focused recovery/replay/campaign tests; the required ops+campaign suite passed `267`; core passed `508` with one existing Python 3.14 tar extraction warning. The first required suite run also exposed two stale ticketless VASP campaign fixtures; they were migrated to the current ticket bridge without weakening authorization, after which the suite passed.
- downstream_usability: `PROM-T0012` may consume this reconstruction as candidate read-only admission input. It may not infer consumer idempotency, recovery execution, authoritative state, shared readiness, scientific success, claim release, or capability promotion.
- mock_debt_remaining: authorized consumer start, ACK/idempotency, shutdown/rollback, authoritative metadata reconciliation, shared TLS/HA broker operation, actual recovery dispatch, persistent repair/evidence authority, and promotion review remain open.
- rollback_plan: revert the v1 models/reconstructor/replay receipt field/campaign binding, restore the prior marker semantics, and return `PROM-T0011` plus `GAP-004` to projection replay only; preserve all `PROM-T0010` v1-v6 evidence unchanged.
- process_delta: slow point: the first implementation allowed the low-level repair planner to accept hand-built evidence without a durable branch; repeated work: prior tasks already established content/hash-bound trust boundaries and function-boundary revalidation; reusable automation: recovery tests now cover event/replay hash binding, policy versions, retry limits, complete repair evidence, reentry consistency, copied-model forgery, and no-history-replacement; proposed rule/script change: no new framework, retain these contract tests as the reusable boundary; apply now: yes.

### PROM-T0012 durable lifecycle queue-consumer snapshot

- completed_at: `2026-07-16`
- capability_id: `capability.ops.durable_lifecycle_queue_consumer`
- maturity: `L5 local_real_execution_validated` / `candidate`; dependable-upstream and production capability promotion were reviewed and denied.
- evidence_base: `chem_compute_ops.nats_event_consumer`, immutable v1-v3 authorization/execution records, final `auth.prom-t0012-local-consumer-v3-20260716`, `run.prom-t0012.local-consumer-20260716-v3`, orchestration SHA-256 `6a0f7febd119c62e103b9889ebee4149d46bfc61225903b86344c26ef59b5f3c`, `TEST-0700`, and `INIT-0299`.
- dependency_gate_result: pass for candidate use of `PROM-T0009` transport, `PROM-T0010` durable-message/publication-receipt validation, `PROM-T0011` read-only recovery facts, core authorization tickets/receipts, `SecretRef`, and official NATS JetStream/`nats-py`; fail for production durable idempotency authority, authoritative state reconciliation, shared TLS/HA, recovery dispatch, claim release, or scientific acceptance.
- closure_gate_result: ops now owns one local-only exact-bound durable pull consumer adapter. It deep-snapshots broker/topic/consumer inputs, requires eight pairwise-distinct provisioner/publisher/replay-reader/consumer credential refs and runtime values, refuses missing or mismatched authorization before connect, create-or-verifies the complete consumer configuration, validates canonical durable payload/header/publication-receipt semantics, requires an injected external effect receipt to be stored and read back before explicit ACK, skips the handler for an identical replay receipt, NAKs message/handler/store failures, closes subscription/connection on stop, and deletes only a consumer recorded as created by the same adapter after a separate rollback authorization passes.
- real_local_evidence: v1 registered nine Streams then correctly stopped before message storage on `event_idempotency_key_mismatch`; v2 stopped before broker startup when a line-ending-sensitive helper transform failed. Final fresh v3 preflight admitted two corrected events with zero connections, then NATS server `2.14.3` and `nats-py 2.15.0` stored two events and two external effect receipts, produced one NAK/redelivery, deduplicated two restart replays with zero handler re-entry, denied four ACL probes, and completed two exact rollbacks. Final state was nine Streams, two messages, zero consumers/password occurrences/listeners/processes, stopped PIDs `7572`/`37936`, and `failure_count=0`.
- promotion_review: denied. ACK is only a persisted-effect-receipt transport fact and cannot establish scientific success or authoritative state completion. Local loopback validation cannot establish shared deployment, disaster recovery, state reconciliation, or executable recovery authority.
- downstream_usability: `PROM-T0013` and later packages may treat `PROM-P003` as completed local candidate evidence and may reuse the registered ops interface. They may not assume a shared worker fleet, authoritative workflow state, automatic retry/cancel/repair execution, dependable-upstream status, claim release, or production promotion.
- mock_debt_remaining: production durable idempotency/effect-receipt store, cross-process authorization authority, authoritative TaskCenter/state reconciliation, shared broker credentials/TLS/HA, operational monitoring and disaster recovery, actual recovery dispatch, and promotion evidence remain open.
- rollback_plan: stop new local consumers, preserve immutable v1-v3 roots and authorization/execution records, revert the ops consumer module/exports/registries, and return `PROM-T0012` plus `GAP-004` to read-only recovery reconstruction. Never delete retained Streams or consumer evidence without a new explicit authorization.
- process_delta: slow point: model admission and generated-helper checks occurred too late in v1/v2; repeated work: preliminary real-write failures already require immutable replacement namespaces; reusable automation: source-backed preflight, syntax checks, marker checks, and exact resource-release audit now precede/close the real run; proposed rule/script change: reuse this task-local harness pattern without adding a framework; apply now: yes.

### PROM-T0013 research-input provenance snapshot

- completed_at: `2026-07-16`
- capability_id: `capability.research.input_provenance_chain`
- maturity: `L4 integration_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- evidence_base: `chem_compute_campaign.research_input_provenance.v1`, `ResearchQuestionModel`, `ResearchContextPackageModel`, `CandidateWorkflowModel`, score-admission reconstruction and chain validation, campaign/knowledge integration tests, `TEST-0701`, and `INIT-0300`.
- dependency_gate_result: pass for candidate use of the current campaign research-decision models, lit-owned `SourceQualityGate`, knowledge evidence binding, and installed Pydantic validation; fail for live or durable source/evidence authority, policy-backed scientific method/model/parameter decisions, executable TaskGraph readiness, authoritative state, real compute, claim release, dependable-upstream status, or production promotion.
- closure_gate_result: mission intake rejects absent source/operator/intake-method/evidence refs; context construction reconstructs the question, retains its refs, merges source-quality records, and cites the gate decision; candidates exact-bind question/context IDs and inherit complete ref lists; scoring requires all three objects, reconstructs copied models, rejects missing/empty/mismatched links, and emits only trusted evidence refs; rejected routes retain score rationale and review reasons.
- validation_evidence: initial RED produced `20 failed, 19 passed` because the fields and admission checks were absent; a separate RED refused the missing public version constant; final review RED proved an unverified context source was still admitted. Focused GREEN passed `40`; adjacent VASP preview and TaskCenter consumers passed `20`; the required campaign+knowledge selector passed `120`. Touched Ruff, targeted mypy, compile, queue/text/structured checks, repository contracts, and diff validation passed at closeout.
- downstream_usability: `PROM-T0014` may consume the provenance-bound local candidate chain while implementing its separate scientific-default gate. Downstream code may not treat refs as resolved durable authority, use fixed scientific templates, infer TaskGraph execution readiness, release claims, or claim production promotion.
- mock_debt_remaining: mission service integration, live provider/source retrieval, durable source/evidence lookup, source/operator/method/evidence ref resolvers, policy-backed scoring, explicit scientific decisions, executable TaskGraph compilation, approval/authorization integration, and formal promotion review remain open.
- rollback_plan: revert the v1 fields/version export/scoring admission, restore prior test callers and registry records, and return `PROM-T0013` plus `GAP-005` to unbound local decision fixtures; do not alter completed `PROM-P002` or `PROM-P003` evidence.
- process_delta: slow point: copied Pydantic models can bypass validators at trust boundaries; repeated work: equivalent copied-model risks were already fixed in persistence and durable recovery; reusable automation: the existing module now owns question/context/candidate reconstruction and equality checks with negative copy tests; proposed rule/script change: no new framework, retain these validators as the reusable boundary; apply now: yes.

### PROM-T0014 explicit scientific-decision snapshot

- completed_at: `2026-07-17`
- capability_id: `capability.research.method_modeling_parameter_decisions`
- maturity: `L4 integration_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- evidence_base: `chem_compute_campaign.scientific_decision.v1`, explicit method/modeling/parameter models, versioned candidate route fixtures, copied-model reconstruction at selection/package boundaries, existing TaskGraph decision-ref admission, `TEST-0702`, and `INIT-0301`.
- dependency_gate_result: pass for local candidate use of the `PROM-T0013` provenance-bound question/context/candidate/scoring chain and installed Pydantic validation; fail for live/durable source authority, policy-approved method profiles, approval service, executable durable TaskGraph mainline, final inputs, authorization, real compute, claim release, dependable-upstream status, or production promotion.
- closure_gate_result: production selection no longer takes the first method candidate, hard-codes parameter values, fabricates method evidence, or generates rule/default parameter sources. All three decision objects are mandatory, selected/rejected method profiles are versioned, model and parameter fields match design, route/profile/domain/assumption/value/source boundaries are checked, and missing authority/unresolved choices/explicit approvals propagate blockers.
- validation_evidence: initial focused RED produced `10 failed, 38 deselected`; copied-decision package admission separately produced `1 failed`. Final decision tests passed `49`, explicit fixture validation passed `2`, required campaign tests passed `111`, and adjacent TaskCenter tests passed `8`. Touched Ruff and targeted production-source mypy passed. The broader test-inclusive mypy probe retained 53 existing unrelated findings rather than expanding scope.
- downstream_usability: `PROM-T0015` may consume these local explicit decisions and existing engine-node ref gates while implementing its separately versioned evidence/recovery-bound TaskGraph contract. Downstream code may not infer durable source authority, final-input readiness, execution approval, real compute success, claim release, or promotion.
- mock_debt_remaining: no autonomous scientific decision provider, live source/policy resolver, approval authority, durable decision persistence, evidence/recovery-complete executable TaskGraph, TaskCenter authority, final-input compiler, real validation, or formal promotion review exists.
- rollback_plan: revert the v1 version export/model fields/explicit selector and fixtures, and return `PROM-T0014` plus `GAP-005` to a blocked state. Do not restore automatic method/parameter/default synthesis as an accepted production path.
- process_delta: slow point: downstream fixtures encoded implicit selector output; repeated work: copied-model trust-boundary bypass recurred from prior provenance/recovery work; reusable automation: explicit versioned fixtures and model reconstruction assertions now cover both selection and package compilation; proposed rule/script change: retain this local pattern without adding a new framework; apply now: yes.

### PROM-T0015 evidence-bound TaskGraph compiler snapshot

- completed_at: `2026-07-17`
- capability_id: `capability.research.decision_package_to_taskgraph`
- maturity: `L4 integration_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- evidence_base: `chem_compute_campaign.research_decision_task_graph.v1`, canonical package/graph digests, typed node/edge contracts, source-backed TaskCenter and VASP-preview admission, fixture/payload updates, `TEST-0703`, and `INIT-0302`.
- dependency_gate_result: pass for local candidate use of the `PROM-T0013` provenance chain, `PROM-T0014` explicit decisions, installed Pydantic validation, and existing TaskCenter/VASP-preview boundaries; fail for live/durable evidence or policy authority, persistent graph/state services, final inputs, authorization, runner dispatch, real compute, claim release, dependable-upstream status, or production promotion.
- closure_gate_result: an evidence-bound package now compiles deterministically to a versioned typed graph whose nodes retain decision/evidence/recovery/provenance refs and whose edges retain role/readiness/invalidation semantics. Source-package and graph hashes are revalidated; handwritten requests, generic graph downgrade, copied tampering, package/graph mismatch, non-engine executable nodes, and CampaignSpec-divergent payloads fail closed.
- validation_evidence: initial contract RED produced `4 failed, 51 deselected`; focused research-decision GREEN passed `55`; intermediate campaign passed `115`; research-decision/VASP-preview/TaskCenter integration passed `89`; first complete campaign closeout exposed two stale readiness fixtures at `2 failed, 124 passed`; the repaired fixture selector passed `3` and the copied-request execution-boundary selector passed `2`; final campaign passed `127`, and final ops passed `193`. Touched Ruff, five-file targeted mypy, compile, structured/text/repository checks, and diff validation passed at closeout; the broader six-source mypy probe retained 11 pre-existing `dry_run.py` findings outside the three edited whitelist lines.
- downstream_usability: `PROM-T0016` may review this local candidate for a narrowly approved downstream scope. Until then, engine production work may not infer persistent authority, final-input readiness, dispatch approval, real compute success, accepted science, claim release, or production promotion.
- mock_debt_remaining: fixture-local source/evidence/recovery/provenance refs, no live resolver or policy authority, no durable TaskGraph/TaskCenter store, no final-input compiler approval, no authorized scientific run, and no formal promotion decision.
- rollback_plan: revert the v1 typed compiler/binding/handoff changes and return `PROM-T0015` plus `GAP-005` to blocked metadata-losing planning evidence; never restore handwritten or generic-WorkflowGraph bypasses as accepted production behavior.
- process_delta: slow point: complete package testing exposed two readiness fixtures that narrow feature selectors did not cover; repeated work: public-contract additions must propagate through downstream fixture constructors and evidence whitelists; reusable automation: package suites plus source-binding negative tests now cover that path; proposed rule/script change: no new framework, retain downstream constructor and evidence-whitelist checks in the existing package suites; apply now: yes.

### PROM-T0016 research-decision mainline promotion review

#### PROM-T0016-001 typed TaskGraph compiler and admission contract

- promotion_id: `PROM-T0016-001`
- capability_id: `capability.research.decision_package_to_taskgraph`
- from_status: `integration_validated`
- to_status: `promoted_internal`
- required_validation_level: `L4 integration_validated` for a deterministic, no-side-effect compiler/admission contract; persistent or real-execution evidence is required only for the explicitly excluded runtime authority surfaces.
- actual_validation_level: `L4 integration_validated` across campaign, VASP-preview, and TaskCenter boundaries.
- evidence_refs: `PROM-T0013`, `PROM-T0014`, `PROM-T0015`, `TEST-0701`, `TEST-0702`, `TEST-0703`, `INIT-0300`, `INIT-0301`, and `INIT-0302`.
- test_commands: campaign package `127 passed`; ops package `193 passed`; targeted five-source mypy; touched Ruff and py_compile; queue/fixture structured checks; ledger text checks; repository contracts; `git diff --check`.
- fixtures: evidence-bound adsorption package, typed graph round trip, TaskCenter admission, and VASP preview fixtures are regression evidence only; no fixture source, method, result, or claim is promoted as scientific authority.
- contracts_verified: `chem_compute_campaign.research_decision_task_graph.v1` deterministically binds package/graph hashes, complete decision/evidence/recovery/provenance refs, typed edge semantics, engine-only executable role, source-backed TaskCenter/VASP admission, and execution-entry revalidation; handwritten, generic-graph, copied, tampered, mismatched, and non-engine-executable inputs fail closed.
- mock_debt_remaining: live/durable source and policy resolution, approved method profiles, persistent TaskGraph/TaskCenter services, final-input compilers, execution authorization, runner transport, authorized scientific validation, accepted claims, and production operations.
- dry_run_limitations: internal promotion proves compiler and admission behavior only. It does not promote the local refs, package contents, readiness record, VASP preview, or any dry-run/fixture result.
- rollback_plan: remove this promotion record, return the capability to `integration_validated` / `candidate`, restore `GAP-005` as open, and re-block downstream dependable use while preserving `TEST-0701` to `TEST-0703` as historical evidence.
- decision_rationale: the pure compiler and admission boundaries are deterministic, versioned, hash-bound, negative-tested, and integrated across their current consumers, so later production implementation can depend on this contract without reintroducing handwritten execution routes. Runtime and scientific authority require different evidence and remain separately blocked.
- approved_for_downstream_use: yes, as an internal no-side-effect compiler/admission contract for downstream structure, engine, model, integration, and preflight implementation. No downstream task may treat this promotion as live source authority, scientific method approval, final-input approval, execution authorization, real-compute success, claim release, or production readiness.

#### PROM-T0016 blocked promotion decisions

- not_promoted: `capability.research.input_provenance_chain`; reason: string refs and local source-quality fixtures are not live/durable source or evidence authority.
- not_promoted: `capability.research.method_modeling_parameter_decisions`; reason: decisions are caller-supplied local records without approved method-profile policy, live source resolution, or approval authority.
- not_promoted: persistent ResearchDecisionPackage/TaskGraph/TaskCenter services; reason: no durable store, state reconciliation, retention, migration, or operational recovery evidence exists.
- not_promoted: final-input compilation, execution, scientific acceptance, claim release, and production readiness; reason: these require separate authorization, runner, engine qualification, artifact/evidence, report, and release gates.

### PROM-T0024 shared runner transport promotion review

#### PROM-T0024-001 profile-bound SSH/Slurm runner transport

- promotion_id: `PROM-T0024-001`
- capability_id: `capability.runner.ssh_slurm_transport`
- from_status: `authorized_real_validated`
- to_status: `promoted_internal`
- required_validation_level: `L6 authorized_external_or_hpc_validated` for the exact product transport profile and complete shared-port lifecycle; broader runtime authority requires separate evidence.
- actual_validation_level: `L6 authorized_external_or_hpc_validated` from current-source product-runner jobs `41482` and `41483`, backed by local integration/failure-class regression evidence.
- evidence_refs: `PROM-T0021`, `PROM-T0022`, `PROM-T0023`, `TEST-0709`, `TEST-0710`, `TEST-0711`, `INIT-0308`, `INIT-0309`, `INIT-0310`, `auth.prom-t0023-runner-lifecycle-20260717-v1`, its 23-row execution JSONL, run `run.prom-t0023.runner-lifecycle.41482.41483`, and manifest sha256 `48214347b99364b0b651a48789766efd8a5c0b1f9945645d7cf9e0ca6b7ec4dc`.
- test_commands: profile/transport and warning regression `48 passed`; focused lifecycle `17 passed`; adjacent contracts `38 passed`; final core+ops `760 passed` without warnings; deterministic preflight and one authorized real orchestrator; independent six-artifact/19-receipt/23-event/log/accounting/manifest audit; registry text checks; queue JSON structure; repository contracts; `git diff --check`.
- fixtures: recording-executor lifecycle, timeout, submission/scheduler/collection/cancellation failure matrix, profile-copy/target/path/command refusal, and unsafe-tar-link tests remain regression evidence only; promotion relies on the separate authorized real lifecycle for transport behavior.
- contracts_verified: the single greenfield `RunnerPort` contract and `chem_compute_ops.ssh_slurm_transport_profile.v1` exact-bind authorization, profile, target, remote root, OpenSSH executable, command allowlist, timeout, plugin, source ref, submit, poll with accounting fallback, logs, checksum receipts, and owned cancellation. Engine packages cannot call SSH, Slurm, or local subprocesses around this port.
- mock_debt_remaining: process-local run records and receipt journal; no durable cross-process state/receipt authority; no restart/manual takeover of an existing scheduler job; no input-byte staging or artifact-byte transfer/store; no recovery dispatch; one cluster/account/profile and short marker workload only; no credential rotation, multi-cluster failover, sustained operations, engine science, artifact promotion, claim release, or production deployment evidence.
- dry_run_limitations: deterministic preflight and local recording-executor tests remain admission/regression support only and cannot replace the authorized real run or approve a downstream scientific job.
- rollback_plan: remove this promotion record; return the capability, `IF-0002`, and `IF-0118` to `authorized_real_validated`/`candidate`; restore `GAP-008` as open; block new downstream runner dependencies; preserve all authorization, job, remote namespace, log, checksum, accounting, execution JSONL, and B-drive manifest evidence. Never restore direct engine SSH/Slurm or a legacy compatibility layer.
- decision_rationale: exact profile binding, fail-closed authorization, complete lifecycle/failure regression tests, and one current-source authorized completion-plus-owned-cancellation run prove the bounded transport behavior needed by later implementation tasks. The evidence does not support production deployment, durable orchestration authority, byte staging/transfer, recovery, or scientific acceptance, so only a constrained internal promotion is defensible.
- approved_for_downstream_use: yes, only for `PROM-T0029`, `PROM-T0033`, `PROM-T0037`, and later explicitly gated implementation/qualification work to call ticket-backed submit, poll, logs, checksum collection, and owned cancellation through the exact registered shared port/profile. Every real call requires a fresh task-specific authorization and evidence record. No downstream task may infer input materialization, persistence, restart takeover, recovery authority, scientific success, claim release, or production readiness.

#### PROM-T0024 blocked promotion decisions

- not_promoted: `capability.runner.ssh_slurm_transport` to `promoted_production`; reason: one short cluster lifecycle lacks durable state/receipt authority, restart takeover, operational recovery, credential lifecycle, multi-cluster failover, sustained workload, and production deployment evidence.
- not_promoted: remote input staging, artifact byte transfer/storage, and durable execution evidence authority; reason: the shared runner currently submits declared commands and returns log/checksum metadata but does not own those separately gated capabilities.
- not_promoted: developer MCP remote shell/scheduler/transfer surfaces; reason: they remain operator tools and are not product `RunnerPort` authority or a bypass path for engine packages.
- not_promoted: VASP, Gaussian, MD, ML, campaign, scientific qualification, artifact promotion, report publication, and claim release; reason: each retains its own materialization, storage, method, real-qualification, evidence, promotion, and release gates.

### PROM-T0025 PostgreSQL metadata adapter snapshot

- completed_at: `2026-07-17`
- capability_id: `capability.storage.postgresql_metadata_adapter`
- maturity: `L5 local_real_execution_validated` / `internal` under `PROM-T0028-001`; bounded exact-profile downstream use is approved, while shared-production and production promotion remain blocked.
- evidence_base: `chem_compute_core.metadata_store_profile.v1`; `IF-0154`; official `psycopg[binary] 3.3.4`; pinned PostgreSQL `18.4` image digest `sha256:9a8afca54e7861fd90fab5fdf4c42477a6b1cb7d293595148e674e0a3181de15`; v1/v2 failed authorization and execution records; final `auth.prom-t0025-postgresql-v3-20260717`; `run.prom-t0025.postgresql-20260717-v3`; two-pass preflight sha256 `b31e35197432295349f26bc4842ad22cd8fdaffa59a90ffa17e0148239ac8b2f`; final audit sha256 `7696311493bbab8d0edb4ea5e06fe6fb698071549e789901c527c452e1d79c4a`; `TEST-0713`; `INIT-0312`.
- dependency_gate_result: pass for candidate reuse of existing Chem Compute metadata/migration/record/receipt, authorization-ticket/receipt-journal, `SecretRef`, storage-plane, and local SQLite evidence contracts plus the official PostgreSQL client; fail for treating process-local tickets/receipts, one loopback container, or `sslmode=disable` as shared production authority.
- closure_gate_result: core now version-binds credential-free PostgreSQL URI/schema/target/SecretRef/TLS/timeout/P4 profile semantics and schema-scoped migration plans. Ops refuses missing/wrong authorization before environment-secret resolution or connection, uses `psycopg.sql.Identifier` for schema composition and parameters for values, atomically applies migrations, records content digests, treats exact replay as idempotent, rejects same-version drift without a database write, writes and reads typed records, and rolls back the records table plus migration history.
- real_local_evidence: v1 stopped before database testing after the PostgreSQL 18 image rejected the pre-18 nested data-path mount; v2 proved the corrected exact tmpfs and zero-volume runtime but stopped on an over-strict inspect-shape assertion. Fresh v3 shared one pure runtime checker between six offline fixtures and execution, bound `127.0.0.1:55427`, used exact `/var/lib/postgresql` tmpfs with no Docker volume, generated process-only credentials, and passed current-source integration `1 passed`. Post-rollback PostgreSQL `18.4` retained schema plus an empty migration table, removed the records table, used `7,927,487` bytes under the 16 MiB budget, contained zero credential occurrences, and left no container, listener, or task volume.
- downstream_usability: `PROM-T0028-001` approves `IF-0154` for internal task-specific use only through a fresh exact-profile ticket, bounded schema/record namespace, migration digest, transaction receipt, and rollback plan. Later consumers may not infer shared database availability, authoritative cross-process state, backup/recovery, production migration, scientific truth, artifact/claim release, or production readiness.
- mock_debt_remaining: one local Docker engine/image/profile and a short isolated lifecycle only; no shared `verify-full` endpoint, certificate/credential rotation, HA/failover, connection pool, concurrency/load, backup/restore/PITR, monitoring/alerts, schema-upgrade fleet, durable receipt/state authority, production data migration, MinIO/S3, Qdrant, cross-store recovery, or production operations.
- rollback_plan: stop new adapter use, preserve v1-v3 authorization/execution/B-drive evidence, revert `INIT-0312` profile/adapter/dependency/interface/component/gap/queue records, and return `PROM-T0025` plus `GAP-014` to pre-adapter state. Never delete failed or final evidence, restore URI credentials, expose psycopg objects through core, or permit direct engine database access.
- process_delta: slow point: two real namespaces were consumed by harness assumptions rather than product behavior; repeated work: container image and Docker inspect semantics need exact source-backed modeling; reusable automation: v3's pure runtime checker accepts the observed safe shape and rejects old-path, volume, non-loopback, auto-remove, and resource-drift fixtures; proposed rule/script change: require image config inspection, delayed explicit cleanup, and shared pure runtime validation for containerized database runs; apply now: yes, `AGENTS.md` is updated.

### PROM-T0026 retained S3/MinIO artifact-store snapshot

- completed_at: `2026-07-18`
- capability_id: `capability.storage.s3_retained_artifact_store`
- maturity: `L5 local_real_execution_validated` / `internal` under `PROM-T0028-002`; bounded exact-profile downstream use is approved, while shared-production and production promotion remain blocked.
- evidence_base: `chem_compute_core.artifact_store.v1`; `IF-0003`; `IF-0155`; official `boto3`/`botocore 1.43.51`; pinned MinIO `RELEASE.2025-09-07T16-13-09Z` digest `sha256:a1a8bd4ac40ad7881a245bab97323e18f971e4d4cba2c2007ec1bedd21cbaba2`; preserved `auth.prom-t0026-minio-v1-20260718` failure; final `auth.prom-t0026-minio-v2-20260718`; run `run.prom-t0026.minio-20260718-v2`; stable preflight sha256 `46ba567fdc3b52e0f8d463f9c566ccb96ad27908023d21a052fa52ba6f0131de`; final audit sha256 `516a4c8dcadb0ada57d3f74dde5c2870cd649e812e00da5fa9b30d4b4486437e`; `TEST-0714`; `INIT-0313`.
- dependency_gate_result: pass for candidate reuse of the existing artifact-store, content-addressed receipt, authorization ticket/journal, `SecretRef`, namespace, and canonical-manifest contracts plus the official S3 SDK; fail for treating process-local tickets, root credentials, one loopback MinIO container, HTTP, or ephemeral tmpfs as shared production authority.
- closure_gate_result: core now binds credential-free S3 endpoint/region/bucket/prefix/SecretRef/TLS/P4 profile semantics, version IDs, GOVERNANCE retention, and rollback receipts. Ops refuses missing/wrong authorization before environment-secret resolution or client creation, writes retained object and canonical manifest versions with requested SHA-256, verifies exact-version bytes/metadata/retention, rejects rollback without explicit bypass, and deletes only the two authorized exact versions with readback.
- real_local_evidence: v1 wrote and read the retained pair but MinIO classified the required no-bypass refusal as `InvalidRequest` rather than AWS-style `AccessDenied`; cleanup removed both versions and the bucket, and a harness post-cleanup endpoint-order failure was preserved without acceptance. Fresh v2 shared one parameterized pure runtime checker across seven positive/negative fixtures and execution, bound `127.0.0.1:59027`, used exact `/data` tmpfs with no Docker volume, generated process-only credentials, and passed current-source integration `1 passed`. Four authorization receipts, content sha256 `5dd8cf2afcad32df8c6bc4a228e2eeb349a9610457109fe72613f369d24e9776`, manifest sha256 `ac6cf8a1b456c486e747b71d18254edb8860865e8f9a3efdc2818118a17bf356`, retention readback, provider refusal, exact rollback, empty version inventory, bucket deletion, zero credential occurrences, and zero container/port/volume residue passed independent audit.
- downstream_usability: `PROM-T0028-002` approves `IF-0003`/`IF-0155` for internal task-specific use only through a fresh exact-profile ticket, bounded bucket/prefix, exact checksums/version IDs, explicit retention mode, and rollback plan. Later consumers may not infer shared S3 availability, durable authorization/provenance authority, backup/recovery, production migration, scientific truth, automatic artifact promotion, claim release, or production readiness.
- mock_debt_remaining: one local Docker engine/image/profile and short isolated lifecycle only; no verified TLS endpoint, least-privilege non-root S3 identity, credential rotation, HA/failover, replication, concurrency/load, versioned backup/restore, monitoring/alerts, durable receipt/state authority, production data migration, Qdrant, cross-store recovery, or production operations.
- rollback_plan: stop new S3 adapter use, preserve both authorization/execution records and B-drive v1/v2 evidence, revert `INIT-0313` profile/adapter/dependency/interface/component/gap/queue records, and return `PROM-T0026` plus `GAP-014` to pre-adapter state. Never delete failure/final evidence, expose credential values, restore direct engine S3 calls, or add a legacy compatibility layer.
- process_delta: slow point: v1 acceptance encoded an AWS-specific refusal code and checked bucket absence after stopping its ephemeral service; repeated work: real provider semantics and cleanup order must be modeled from observed behavior; reusable automation: one parameterized harness now separates provider refusal from provider code and confirms remote namespace cleanup before service shutdown; proposed rule/script change: no new repo framework is needed because the existing real-run rule already requires preserving failed evidence, fresh namespaces, runtime readback, and post-run audit; apply now: no.

### PROM-T0027 Qdrant vector-index rebuild adapter snapshot

- completed_at: `2026-07-18`
- capability_id: `capability.storage.qdrant_vector_index_adapter`
- maturity: `L5 local_real_execution_validated` / `internal` under `PROM-T0028-003`; bounded exact-profile downstream use is approved, while shared-production, semantic-quality, claim-release, and production promotion remain blocked.
- evidence_base: `chem_compute_core.vector_index.v1`; `IF-0135`; `IF-0156`; official `qdrant-client 1.18.0`; official `zstandard 0.25.0`; pinned Qdrant `1.18.0` image digest `sha256:ce6abddfc04252a7198cbfd0dbfdd6883893cfc27bf474f4a050ecf04f4dde35`; preserved v1/v2 failures; final `auth.prom-t0027-qdrant-20260718-v3`; run `run.prom-t0027.qdrant-20260718-v3`; stable preflight sha256 `9ce8fa63c902edcca8f7de86f9ed4b6fa00f8a65e632dc9deb2e2487f16774ef`; final audit sha256 `d176a2b96de6fdc7932cd86bbd32cfc3e21dc16f351c60f3d1222eac054fdf11`; `TEST-0715`; `INIT-0314`.
- dependency_gate_result: pass for candidate reuse of the existing local vector profile, authorization ticket/journal, `SecretRef`, knowledge source refs, artifact receipt refs, and completed candidate PostgreSQL/S3 boundaries plus the official Qdrant client and zstd decoder; fail for treating process-local tickets/receipts, one loopback container, fixture embeddings, or an isolated dependency overlay as shared production authority or semantic retrieval evidence.
- closure_gate_result: core now owns a versioned explicit-distance Qdrant profile plus rebuild, snapshot, rollback-plan, and receipt contracts while preserving knowledge's original exports and local JSONL behavior. Ops refuses missing/wrong authorization before secret resolution/client construction, derives physical collections from canonical record hashes, verifies count/payload/source/artifact/vector readback, treats exact replay as idempotent, snapshots the previous collection, atomically switches the declared alias, restores it, and deletes only the replacement.
- real_local_evidence: v1 reached Qdrant but failed before collection creation on the initial collection-existence compatibility path. V2 used the repaired inventory path but failed before collection creation because two un-restarted installed Chem MCP processes held a partial shared `zstandard` install with no `ZstdDecompressor`; its container, port, and volumes were cleaned. V3 used a zero-write compatibility probe to prove raw Qdrant JSON and generated models were valid, bound a complete CPython 3.12 zstandard wheel, then passed current-source integration `1 passed`. Four authorization receipts, exact source/artifact refs, first rebuild, unchanged replay, second rebuild, one 65,536-byte snapshot, alias rollback to two v1 points, replacement deletion, zero secret occurrences, and zero container/listener/volume residue passed independent audit.
- downstream_usability: `PROM-T0028-003` approves `IF-0156` for internal task-specific use only through a fresh exact-profile ticket, explicit distance/provider/source/artifact bindings, bounded alias/physical collections, snapshot, and rollback plan. Later consumers may not infer shared Qdrant availability, embedding-model suitability, semantic-ranking quality, durable authorization/provenance authority, production migration, cross-store recovery, scientific truth, claim release, or production readiness.
- mock_debt_remaining: one local Docker engine/image/profile, two three-dimensional fixture records per rebuild, HTTP loopback, and process-local authority only; no verified shared TLS/API-key rotation, HA/failover/replication, concurrency/load, backup restore, monitoring/alerts, durable receipt/state authority, production embedding pipeline/data migration, semantic-quality benchmark, cross-store recovery, or production operations.
- rollback_plan: stop new Qdrant adapter use, preserve all v1-v3 authorization/execution records and B-drive evidence, revert `INIT-0314` contract/adapter/dependency/interface/component/gap/queue records, and return `PROM-T0027` plus `GAP-014` to pre-adapter state. Never delete failure/final evidence, expose credentials, restore direct engine vector clients, infer a scientific distance default, or add a legacy compatibility layer.
- process_delta: slow point: repeated PowerShell statement-form `foreach` piping, unsupported `-LiteralPath` assumptions, and nested `python -c` quoting caused avoidable auxiliary failures; repeated work: multi-step Windows diagnostics need stable script files and literal-path-safe APIs; reusable automation: the v3 probe and final harness use structured Python/configuration and deterministic preflight; proposed rule/script change: strengthen the existing PowerShell guard to materialize `foreach` results, use cmdlet-supported literal APIs, and move JSON/backslash-heavy Python into checked temporary files; apply now: yes, `AGENTS.md` is updated.

### PROM-T0028 storage adapter promotion review

#### PROM-T0028-001 PostgreSQL metadata adapter

- promotion_id: `PROM-T0028-001`
- capability_id: `capability.storage.postgresql_metadata_adapter`
- from_status: `authorized_real_validated`
- to_status: `promoted_internal`
- required_validation_level: `L5 local_real_execution_validated` for the exact metadata profile, authorization refusal, migration/write/read/rollback lifecycle, and cleanup; shared-production use requires separate operational evidence.
- actual_validation_level: `L5 local_real_execution_validated` from the final isolated PostgreSQL 18.4 v3 run plus contract and integration regression evidence.
- evidence_refs: `PROM-T0025`; `TEST-0713`; `INIT-0312`; `IF-0154`; `auth.prom-t0025-postgresql-v3-20260717`; `run.prom-t0025.postgresql-20260717-v3`; preflight sha256 `b31e35197432295349f26bc4842ad22cd8fdaffa59a90ffa17e0148239ac8b2f`; final audit sha256 `7696311493bbab8d0edb4ea5e06fe6fb698071549e789901c527c452e1d79c4a`.
- test_commands: PROM-T0025 contract/adapter `5 passed, 1 skipped`; real integration `1 passed, 1 deselected`; core+ops `763 passed, 1 skipped`; PROM-T0028 registry text, queue/open-gap consistency, repository contracts, and `git diff --check`.
- fixtures: local SQLite and recording/failure fixtures remain regression evidence; promotion relies on the separately authorized real PostgreSQL migration/idempotency/drift/write/read/rollback lifecycle and cleanup audit.
- contracts_verified: `chem_compute_core.metadata_store_profile.v1` credential-free PostgreSQL URI/schema/target/SecretRef/TLS/timeout/P4 profile, migration digests, exact replay, same-version drift refusal, identifier-safe SQL, parameterized records, transaction receipts, and rollback to an empty migration history.
- mock_debt_remaining: process-local tickets/receipts; one loopback `sslmode=disable` container; no shared verified TLS, least privilege/rotation, HA/failover, pooling, load, backup/restore/PITR, monitoring, durable authority, production migration/data, or operational recovery.
- dry_run_limitations: pure runtime fixtures and deterministic preflight prove admission and drift refusal only; they do not replace the recorded real migration/write/read/rollback or establish shared production readiness.
- rollback_plan: remove `PROM-T0028-001`, return this capability and `IF-0154` to `authorized_real_validated` / `candidate`, reopen bounded `GAP-014`, block new downstream metadata dependencies, and preserve all v1-v3 authorization, failure, migration, log, and audit evidence.
- decision_rationale: versioned contracts, fail-closed authorization, exact migration and transaction behavior, real rollback, and zero-residue audit support bounded internal reuse. The missing shared operational and authority evidence prohibits production promotion.
- approved_for_downstream_use: yes, only for `PROM-T0029`, `PROM-T0033`, `PROM-T0037`, `PROM-T0041`, `PROM-T0048`, and later explicitly gated implementation/qualification work to use `IF-0154` under a fresh task-specific ticket, exact registered profile, bounded schema/record namespace, migration digest, and rollback plan. No downstream task may infer authoritative shared state, production migration, scientific truth, claim release, or production readiness.

#### PROM-T0028-002 retained S3/MinIO artifact adapter

- promotion_id: `PROM-T0028-002`
- capability_id: `capability.storage.s3_retained_artifact_store`
- from_status: `authorized_real_validated`
- to_status: `promoted_internal`
- required_validation_level: `L5 local_real_execution_validated` for exact profile authorization, checksum/version/retention readback, delete refusal, authorized rollback, and cleanup; shared-production use requires separate operational evidence.
- actual_validation_level: `L5 local_real_execution_validated` from the final isolated MinIO v2 run plus contract and integration regression evidence.
- evidence_refs: `PROM-T0026`; `TEST-0714`; `INIT-0313`; `IF-0003`; `IF-0155`; `auth.prom-t0026-minio-v2-20260718`; `run.prom-t0026.minio-20260718-v2`; preflight sha256 `46ba567fdc3b52e0f8d463f9c566ccb96ad27908023d21a052fa52ba6f0131de`; final audit sha256 `516a4c8dcadb0ada57d3f74dde5c2870cd649e812e00da5fa9b30d4b4486437e`.
- test_commands: PROM-T0026 focused contract/audit `12 passed, 1 skipped`; real integration `1 passed`; required core+ops contained `765 passed, 2 skipped` plus one independently repaired external Packmol selector; PROM-T0028 registry text, queue/open-gap consistency, repository contracts, and `git diff --check`.
- fixtures: local file-store and provider refusal fixtures remain regression evidence; promotion relies on the separately authorized real retained object/manifest writes, exact readback, provider refusal, rollback, empty inventory, bucket deletion, and cleanup audit.
- contracts_verified: `chem_compute_core.artifact_store.v1` credential-free S3 endpoint/region/bucket/prefix/SecretRef/TLS/P4 profile, content/manifest hashes, exact version IDs, GOVERNANCE retention, explicit bypass policy, typed rollback, authorization-before-secret/client, and exact-version deletion/readback.
- mock_debt_remaining: process-local tickets/receipts; one loopback HTTP root-credential container; no shared verified TLS, least privilege/rotation, HA/failover/replication, load, versioned backup/restore, monitoring, durable provenance/evidence authority, production migration/data, or cross-store recovery.
- dry_run_limitations: local file adapters, fake clients, and deterministic preflight prove contract/admission behavior only; they do not replace the recorded MinIO retention/refusal/rollback lifecycle or establish shared production readiness.
- rollback_plan: remove `PROM-T0028-002`, return this capability plus `IF-0003`/`IF-0155` to `authorized_real_validated` / `candidate`, reopen bounded `GAP-014`, block new downstream retained-store dependencies, and preserve all v1/v2 authorization, object-version, log, and audit evidence.
- decision_rationale: versioned immutable receipts, fail-closed authorization, real checksum/version/retention behavior, provider-level delete refusal, exact rollback, and zero-residue audit support bounded internal reuse. Root credentials, HTTP, and missing shared operations prohibit production promotion.
- approved_for_downstream_use: yes, only for explicitly gated implementation/qualification work to use `IF-0003`/`IF-0155` under a fresh task-specific ticket, exact registered profile, bounded bucket/prefix, immutable content/manifest hashes, exact version IDs, declared retention, and rollback plan. No downstream task may infer automatic artifact promotion, durable evidence authority, shared availability, scientific truth, claim release, or production readiness.

#### PROM-T0028-003 Qdrant vector-index adapter

- promotion_id: `PROM-T0028-003`
- capability_id: `capability.storage.qdrant_vector_index_adapter`
- from_status: `authorized_real_validated`
- to_status: `promoted_internal`
- required_validation_level: `L5 local_real_execution_validated` for exact profile authorization, evidence-bound idempotent rebuild, snapshot, atomic alias switch, rollback, replacement deletion, and cleanup; shared-production or semantic use requires separate evidence.
- actual_validation_level: `L5 local_real_execution_validated` from the final isolated Qdrant v3 run plus contract, in-memory, dependency, and integration regression evidence.
- evidence_refs: `PROM-T0027`; `TEST-0715`; `INIT-0314`; `IF-0156`; `auth.prom-t0027-qdrant-20260718-v3`; `run.prom-t0027.qdrant-20260718-v3`; preflight sha256 `9ce8fa63c902edcca8f7de86f9ed4b6fa00f8a65e632dc9deb2e2487f16774ef`; final audit sha256 `d176a2b96de6fdc7932cd86bbd32cfc3e21dc16f351c60f3d1222eac054fdf11`.
- test_commands: PROM-T0027 focused vector `8 passed, 1 skipped`; real integration `1 passed`; required knowledge+ops `227 passed, 3 skipped`; decoder/runtime/source/hash cleanup audit; PROM-T0028 registry text, queue/open-gap consistency, repository contracts, and `git diff --check`.
- fixtures: in-memory Qdrant and three-dimensional evidence records remain regression evidence; promotion relies on the separately authorized real rebuild/replay/snapshot/alias-switch/rollback/deletion lifecycle and cleanup audit.
- contracts_verified: `chem_compute_core.vector_index.v1` explicit distance/provider/source/artifact bindings, credential-free endpoint, loopback-or-verified-shared profile, authorization-before-secret/client, canonical record-set hashes, point/payload/vector readback, snapshot metadata, alias rollback plan, and replacement deletion.
- mock_debt_remaining: process-local tickets/receipts; one loopback HTTP container; tiny fixture embeddings; isolated decoder overlay; no shared verified TLS/API-key rotation, HA/failover/replication, load, backup/restore, monitoring, durable authority, production embeddings/data migration, semantic-quality benchmark, or cross-store recovery.
- dry_run_limitations: in-memory clients, no-write preflight, and the zero-write compatibility probe prove contract/dependency admission only; they do not replace the recorded real rebuild/rollback or establish embedding suitability, retrieval quality, or shared production readiness.
- rollback_plan: remove `PROM-T0028-003`, return this capability and `IF-0156` to `authorized_real_validated` / `candidate`, reopen bounded `GAP-014`, block new downstream Qdrant dependencies, and preserve all v1-v3 authorization, failure, snapshot, log, and audit evidence.
- decision_rationale: explicit versioned contracts, fail-closed authorization, evidence/source binding, real idempotent rebuild, snapshot, exact alias rollback, replacement deletion, and zero-residue audit support bounded internal reuse. Missing shared operations and semantic evidence prohibit production or scientific promotion.
- approved_for_downstream_use: yes, only for explicitly gated implementation/qualification work to use `IF-0156` under a fresh task-specific ticket, exact registered profile, explicit distance/provider/source/artifact refs, bounded alias/physical collections, snapshot, and rollback plan. No downstream task may infer embedding suitability, semantic quality, shared availability, scientific truth, claim release, or production readiness.

#### PROM-T0028 blocked promotion decisions

- not_promoted: all three storage capabilities to `promoted_production`; reason: isolated loopback evidence lacks shared verified TLS, least privilege and credential rotation, HA/failover/replication, load, backup/restore, monitoring, durable cross-process authority, production migration/data, and operational recovery.
- not_promoted: cross-store atomicity, consistency, backup, or recovery across PostgreSQL, S3/MinIO, and Qdrant; reason: each adapter proved only its own exact namespace and rollback path, with no distributed transaction or recovery orchestration evidence.
- not_promoted: PostgreSQL as authoritative workflow/scientific state or S3/MinIO as automatic artifact/provenance/evidence promotion authority; reason: durable policy authority, state reconciliation, release gates, and production operations remain separate tasks.
- not_promoted: Qdrant embedding-model selection, semantic retrieval quality, claim evidence ranking, or scientific conclusions; reason: fixture embeddings and vector integrity prove storage behavior only.
- not_promoted: direct engine database, object-store, or vector-client access; reason: engines must continue through the core/internal contracts and task-specific authorization gates.

### capability.vasp.final_input_materialization

- capability_id: `capability.vasp.final_input_materialization`
- completed_at: `2026-07-18`
- status: `promoted_internal`
- promotion_level: `internal`
- maturity: `L3 authorized_local_materialization_validated` / `internal` under `PROM-T0032-001`; the exact materialized bytes were additionally consumed without drift by the L6 PROM-T0031 real Si-relax run.
- owner: `chem_compute_vasp`
- requires: explicit `VaspInputRenderingReceipt`, shared `FinalInputApprovalDecision`, passing structure/reference/method gates, passing POTCAR policy gate, ticket-backed `ComputeAuthorization`, and a fresh declared local workdir.
- provides: `VaspFinalInputMaterializationRequest`, pure four-gate admission, atomic fresh-namespace materialization of `POSCAR`, `INCAR`, `KPOINTS`, and `POTCAR.manifest.json`, exact byte/hash readback, `VaspFinalInputMaterializationReceipt`, and a bounded core `MaterializedInputBundle` projection.
- evidence_refs: `PROM-T0029`; `TEST-0717`; `TEST-0718`; `INIT-0316`; `PROM-T0031`; `TEST-0720`; job `41546`; `PROM-T0032-001`; `TEST-0751`; `INIT-0348`; `IF-0157`; final `run.prom-t0029.vasp-local-materialization-20260718-v2`; final `auth.prom-t0029-vasp-local-materialization-20260718-v2`; preliminary superseded run `run.prom-t0029.vasp-local-materialization-20260718`; source commit `b9dc349` plus the verifier loading repair in the closeout commit.
- dependency_gate_result: pass for the existing VASP deterministic renderer, core final-input approval, structure/reference validation, core authorization-ticket validator, `GateResult`, and `MaterializedInputBundle`; fail for scientific-default selection, persistent authority, durable artifact/provenance/evidence stores, runner transport execution, and production promotion.
- closure_gate_result: the preview-only edge now has an authorized local byte-materialization edge with deterministic hashes and fail-closed refusal paths for missing decisions, unapproved reference state, POTCAR policy mismatch, expired/wrong-scope authorization, path escape, existing namespace, and runner bypass.
- downstream_usability: internal qualification work may reuse `IF-0157` only with a fresh task-specific ticket, approved ResearchDecisionPackage/final-input decisions, exact contract/profile/hash bindings, a new immutable namespace, and independent engine/scientific gates. PROM-T0031 proves the exact two-atom Si `relax` / `vasp.si.relax.required-accuracy-qualification@2` bytes reached VASP 6.2.1 unchanged; it does not authorize any other system or task family, including NEB.
- mock_dry_run_debt: materialization and one exact downstream real use are no longer dry-run-only. Persistent authorization/state authority, shared artifact stores, restart/recovery, calibration breadth, other systems and task families, NEB input/image semantics, scientific correctness, claims, and production operations remain open.
- rollback_plan: remove `PROM-T0032-001`, return this capability and `IF-0157` to `authorized_local_materialization_validated` / `candidate`, block new downstream materialization dependencies, and preserve every PROM-T0029/PROM-T0031 authorization, namespace, input, job, artifact, manifest, audit, and failure; do not restore direct engine/runner paths.
- decision_rationale: the ticket-first atomic materializer passed direct local evidence and its exact output hashes were exercised by the final authorized external-HPC Si run. This supports bounded internal stability of the materialization boundary, not general method or production validity.
- approved_for_downstream_use: yes, under `PROM-T0032-001` only for separately gated internal qualification with the restrictions above. Scientific success, claim release, external publication, NEB use, shared production, and `promoted_production` are denied.
- last_verified: `2026-07-27`; `TEST-0751`.

### capability.vasp.product_evidence_package

- capability_id: `capability.vasp.product_evidence_package`
- completed_at: `2026-07-19`
- status: `promoted_internal`
- promotion_level: `internal`
- maturity: `L6 authorized_external_or_hpc_validated` / `internal` under `PROM-T0032-002`; no production or scientific-authority promotion.
- owner: `chem_compute_vasp`; consumes unchanged core ports and ops adapters.
- requires: exact `VaspFinalInputMaterializationReceipt`; shared runner submit/terminal/collection DTOs; ten durable artifact write/read bindings; parser result/ref/version/gate and evidence level; exact `ReferenceState`/`MethodProfileRef`; convergence and analysis gates; authorization receipt refs; citations.
- provides: `chem_compute_vasp.product_evidence.v1`, derived VASP qualification gate and claim ceiling, `EvidencePackageAssemblyModel`, `ResultPackage`, complete shared `ProvenanceGraph`, and finalizable `EvidencePackageDocument` compatible with the existing artifact-backed provenance/evidence stores.
- evidence_refs: `PROM-T0030`; `PROM-T0031`; `PROM-T0032-002`; `TEST-0719`; `TEST-0720`; `TEST-0751`; `INIT-0317`; `INIT-0318`; `INIT-0348`; `IF-0158`; readiness reports `docs/execution/readiness/PROM-T0030.md`, `docs/execution/readiness/PROM-T0031.md`, and `docs/execution/readiness/PROM-T0032.md`; final authorization `auth.prom-t0031-vasp-qualification-20260719-v7`; Slurm job `41546`; manifest sha256 `60a75551cc9de00dc2bb86c20a21a022e702223c61e5ea525048b24ae7d30dbd`; audit sha256 `77131e8dab61cabc3a6ecd7b4e91f33ba2a8cb5af4a669c269c11573908850c7`.
- dependency_gate_result: pass for the exact PROM-T0031 Si qualification chain through PROM-T0029 materialization, PROM-T0024 shared runner, current-source parser/acceptance, and existing local artifact/provenance/evidence adapters. It still fails for general scientific truth, claim authority, external release, production readiness, or use outside a separately reviewed promotion decision.
- closure_gate_result: final v7 used two byte-identical preflights, exact source/materialized/remote input hashes, Slurm `COMPLETED`/`0:0`, actual six-column OUTCAR parsing, required-accuracy/convergence checks, ten durable artifact readbacks, reference/method/analysis bindings, and provenance/evidence integrity. The product gate reached blocker-free `PASS_internal_review_candidate`; scientific success, publication readiness, claim release, and capability promotion remained false.
- downstream_usability: internal qualification and campaign-integration work may consume `IF-0158` as a dependable evidence-composition boundary only under a fresh ticket and exact task/run/input/profile/scheduler/collection/parser/reference/method/gate/artifact/provenance/evidence bindings. The promotion proves the exact two-atom Si `relax` chain mechanics; every new system, method, task family, NEB path, scientific conclusion, and release decision remains independently gated.
- mock_dry_run_debt: the exact two-atom Si path no longer depends on synthetic scheduler/parser/store evidence and receives bounded internal promotion. Remaining debt includes broader method calibration, additional systems/task families, NEB barrier qualification, shared persistent production stores and authorization/state authority, recovery/restart, sustained monitoring and multi-run operation, claim/release policy, and production operations.
- rollback_plan: remove `PROM-T0032-002`, return this capability and `IF-0158` to `authorized_real_validated` / `candidate`, reopen bounded `GAP-009`, and block new downstream evidence-package dependencies while preserving all v1-v7 authorizations, jobs, remote namespaces, artifacts, manifests, audits, and failure evidence. Do not restore the six-column parser defect, legacy evidence schemas, engine-owned stores, direct runners, or caller-supplied ceilings.
- decision_rationale: reuse the current core runner, authorization, artifact, provenance, evidence, reference-state, and method contracts plus ops adapters. The only production-code repair accepts VASP's real six-column force rows. The `NSW=2` change is an explicit task-scoped method profile version with separate source/materialized hashes, not a silent global default. No dependency, compatibility layer, legacy package, or installed Chem MCP was used.
- approved_for_downstream_use: yes, under `PROM-T0032-002` only for separately authorized internal implementation and qualification that preserves all exact bindings and evidence ceilings. No scientific success, general VASP validity, NEB barrier validity, claim release, external publication, automatic execution, shared production, or `promoted_production`.
- last_verified: `2026-07-27`; `TEST-0751`.

### PROM-T0032 bounded VASP production-chain promotion review

#### PROM-T0032-001 authorized final-input materialization

- promotion_id: `PROM-T0032-001`
- capability_id: `capability.vasp.final_input_materialization`
- interface_id: `IF-0157`
- from_status: `authorized_local_materialization_validated` / `candidate`
- to_status: `promoted_internal` / `internal`
- required_validation_level: authorized exact-hash materialization plus downstream consumption by one fresh real VASP qualification without input drift; general system or task-family use requires separate qualification.
- actual_validation_level: PROM-T0029 final v2 proved ticket-first atomic four-file local materialization and readback; PROM-T0031 final v7 consumed the exact two-atom Si `relax` bytes in VASP 6.2.1 through job `41546` at L6.
- evidence_refs: `PROM-T0029`; `TEST-0717`; `TEST-0718`; `INIT-0316`; `PROM-T0031`; `TEST-0720`; `INIT-0318`; job `41546`; input hashes in manifest sha256 `60a75551cc9de00dc2bb86c20a21a022e702223c61e5ea525048b24ae7d30dbd`; `TEST-0751`; `INIT-0348`.
- test_commands: direct final v7 audit/manifest SHA-256 and ten-object readback audit; queue JSON/Markdown consistency; changed-ledger text checks; repository contracts; `git diff --check`.
- fixtures: contract and refusal fixtures remain regression support only; promotion depends on the separately authorized local materialization and external-HPC consumption evidence.
- contracts_verified: shared final-input approval and decision refs, POTCAR policy without content exposure, ticket-first refusal, fresh bounded namespace, exact POSCAR/INCAR/KPOINTS/POTCAR-manifest bytes, atomic write, readback, and no direct runner bypass.
- mock_debt_remaining: one exact Si `relax` profile; no NEB or other task-family materialization evidence, shared persistent authority/store, restart/recovery, sustained operation, scientific truth, claims, or production operations.
- dry_run_limitations: preview, admission, and fixture hashes cannot extend the approved system/task-family scope or replace a fresh ticket and exact byte readback.
- rollback_plan: remove `PROM-T0032-001`, return this capability and `IF-0157` to candidate, block new downstream materialization dependencies, and preserve all PROM-T0029/PROM-T0031 authorizations, namespaces, inputs, jobs, artifacts, manifests, audits, and failures.
- decision_rationale: the materializer's exact bytes passed both its own authorized local boundary and the final real VASP chain without drift. That is enough for bounded internal reuse of the mechanism, not general VASP or scientific correctness.
- approved_for_downstream_use: yes, only under fresh task-specific authorization and exact decision/profile/hash/namespace bindings for separately reviewed internal qualification. NEB, general systems, scientific success, claim release, and production use remain denied.

#### PROM-T0032-002 VASP product evidence package

- promotion_id: `PROM-T0032-002`
- capability_id: `capability.vasp.product_evidence_package`
- interface_id: `IF-0158`
- from_status: `authorized_real_validated` / `candidate`
- to_status: `promoted_internal` / `internal`
- required_validation_level: one fresh end-to-end scheduler-backed VASP qualification with exact inputs, runner/scheduler/collection evidence, real parsing and convergence, reference/method/analysis gates, durable artifact/provenance/evidence readback, and independent audit; scientific or production use requires broader evidence.
- actual_validation_level: L6 final v7 job `41546` on `cn5/64cores`, 48 CPUs, `COMPLETED` / `0:0`, blocker-free `PASS_internal_review_candidate`, ten durable readbacks, provenance/evidence integrity, and matching manifest/audit sidecars.
- evidence_refs: `PROM-T0030`; `TEST-0719`; `INIT-0317`; `PROM-T0031`; `TEST-0720`; `INIT-0318`; `auth.prom-t0031-vasp-qualification-20260719-v7`; job `41546`; manifest sha256 `60a75551cc9de00dc2bb86c20a21a022e702223c61e5ea525048b24ae7d30dbd`; audit sha256 `77131e8dab61cabc3a6ecd7b4e91f33ba2a8cb5af4a669c269c11573908850c7`; `TEST-0751`; `INIT-0348`.
- test_commands: direct final v7 audit/manifest SHA-256 and ten-object readback audit; queue JSON/Markdown consistency; changed-ledger text checks; repository contracts; `git diff --check`.
- fixtures: PROM-T0030 unit and temporary-store fixtures remain regression evidence only; promotion relies on the final authorized external-HPC run and direct retained-object audit.
- contracts_verified: exact materialization, task/run/scheduler/collection, parser/version, reference state, method profile, convergence, analysis, ten artifact readbacks, authorization receipts, result package, provenance graph, evidence document, and internal-review ceiling bindings.
- mock_debt_remaining: only one two-atom Si `relax` profile and one short run; local task-scoped artifact store; no general calibration, adsorption/surface/defect/NEB/band/DOS/phonon/AIMD evidence, shared authority/store, restart/recovery, sustained monitoring, claim policy, or production operations.
- dry_run_limitations: synthetic package, parser fixture, replay, and preflight evidence cannot widen the exact real-run scope or establish scientific correctness.
- rollback_plan: remove `PROM-T0032-002`, return this capability and `IF-0158` to `authorized_real_validated` / `candidate`, reopen bounded `GAP-009`, block new downstream evidence-package dependencies, and preserve every v1-v7 authorization, job, remote namespace, artifact, manifest, audit, and failure.
- decision_rationale: one complete exact-hash real chain plus independent readback is sufficient to treat the evidence-composition mechanism as a bounded internal upstream. Its internal-review ceiling and narrow system/profile coverage prohibit general scientific or production promotion.
- approved_for_downstream_use: yes, only for fresh separately authorized internal implementation and qualification that preserves every binding and reruns system/task-specific scientific gates. No automatic execution, scientific success, accepted claim, external release, or production readiness may be inferred.

#### PROM-T0032 blocked promotion decisions

- not_promoted: generic `capability.vasp.production_chain` or either promoted capability to `promoted_production`; reason: one two-atom Si `relax` run does not prove calibration breadth, multiple systems/task families, shared availability, sustained operation, recovery, or production controls.
- not_promoted: adsorption, surface, defect, NEB, band, DOS, phonon, AIMD, SOC, hybrid, or any other VASP task family; reason: no corresponding real materialization, execution, parser, reference-state, convergence, analysis, evidence-package, and repeatability qualification exists.
- not_promoted: `capability.vasp.neb_observation_parser`, `capability.vasp.scientific_gates`, NEB energy/barrier qualification, path scientific validity, or claim-ready evidence; reason: those current contracts remain fixture/local candidates and were not part of job `41546`.
- not_promoted: shared persistent authorization, TaskCenter/campaign state, artifact/provenance/evidence authority, production isolation, restart/manual takeover, recovery dispatch, or sustained remote monitoring; reason: v7 used one authorization-scoped process and local task store.
- not_promoted: scientific success, publication readiness, claim release, external report, or automatic capability advancement; reason: the authoritative v7 result is exactly `PASS_internal_review_candidate`, with all those flags false.

### capability.gaussian.checkpoint_postprocess

- capability_id: `capability.gaussian.checkpoint_postprocess`
- completed_at: `2026-07-30`
- status: `integration_validated`
- promotion_level: `candidate`
- maturity: `L4 dry_run_integration_validated` / `candidate`; no dependable-upstream or production promotion.
- owner: `chem_compute_gaussian`; consumes shared Core runner/submission contracts and exposes one thin developer-tool projection.
- requires: Gaussian `FinalInputApprovalDecision` and candidate digest/type; typed mission/task-graph refs; checkpoint policy/source/artifact binding; content-addressed resource envelope with explicit positive output-storage budget; exact input artifact digest; ticket-backed `ComputeAuthorization`; immutable `SubmissionInputManifest` and `TrustedSubmissionReadback`; engine-neutral `RemoteExecutionBindingV1`; exact runner profile/target/namespace/command/action/resource/storage/stop-condition scope.
- provides: `chem_compute_gaussian.checkpoint_postprocess.v1`; four `gaussian.postprocess.checkpoint_validate/formatted_checkpoint/geometry_extract/cube_generate` TaskNode types; deterministic content-addressed command manifests and `Gaussian/16.A03` Slurm scripts; attempt-level `ExecutionPackage` / `RunnerSubmitRequest` identities bound to the complete authorization/staging/readback/remote request; one dispatch path that rebuilds with a non-caller-controlled UTC time before `RunnerPort.submit`; strict no-execution MCP node projection.
- evidence_refs: `PROM-T0033`; `TEST-0760`; `INIT-0357`; `IF-0177`; `docs/execution/readiness/PROM-T0033.md`; `fixtures/gaussian/postprocess/authorized_four_node_requests.json`.
- dependency_gate_result: pass for candidate contract composition using previously promoted internal final-input, runner, and storage boundaries. The additive Core change accepts `immutable_execution_staging` while preserving `immutable_vasp_staging`. Fail for direct utility execution, local Gaussian installation, SSH/Slurm, remote mutation, installed-runtime synchronization, durable store use, parser/thermochemistry qualification, scientific success, claims, or promotion.
- closure_gate_result: the prior developer-only MCP wrappers no longer represent the product path. Each formal node binds the exact Gaussian approval and route, typed graph refs, checkpoint/source/artifact lineage, resource digest and output-storage budget, output role, command manifest, authorization, trusted staged input/script hashes, readback receipt/time, service/scheduler identities, remote binding, and runner profile before creating a runner request. Dispatch discards caller-supplied request time, rebuilds the full attempt and ID from trusted current UTC, and refuses expired tickets or future readback. Cross-engine approval, arbitrary script rehash, forged plan/package identity, time-zone or attempt replay, path escape, digest/ref/storage drift, missing readback, command/profile/resource drift, ambiguous cube/MO options, and direct runner bypass fail closed.
- downstream_usability: `PROM-T0034` may consume this candidate contract only to implement an evidence package over explicit node/run/checkpoint/parser/frequency/artifact refs. It may not infer utility availability, completed execution, valid output bytes, thermochemistry correctness, scientific qualification, claim eligibility, or production readiness.
- mock_dry_run_debt: all execution/staging/readback providers are typed fixtures or fakes. No real `chkchk`, `formchk`, `newzmat`, or `cubegen`; no remote module probe, SSH/Slurm job, collection, parser replay over newly produced artifacts, durable evidence package, repeatability, scientific gate, claim, installed MCP, or operational production control was validated.
- rollback_plan: remove `IF-0177`, the Gaussian postprocess module/exports/MCP projection and additive engine-neutral staging ref type; return `PROM-T0033` to available and `PROM-T0034` to pending; preserve all RED/GREEN and baseline evidence; never restore direct utility wrappers as product nodes or erase their developer-only label.
- approved_for_downstream_use: no dependable-upstream approval. Candidate-only use is allowed for the separately gated `PROM-T0034` evidence-contract implementation with exact refs and unchanged evidence ceilings.
- last_verified: `2026-07-30`; `TEST-0760`.

### capability.gaussian.thermochemistry_evidence

- capability_id: `capability.gaussian.thermochemistry_evidence`
- completed_at: `2026-09-14`
- status: `authorized_real_validated`
- promotion_level: `candidate`
- maturity: `L6 authorized_external_or_hpc_validated` / `candidate`; engineering qualified for internal use, production scientific use blocked.
- owner: `chem_compute_gaussian`; consumes Core evidence assembly contracts and exposes thermochemistry evidence package construction.
- requires: Gaussian runner `RunHandle`/`RunnerSubmitResult`/`RunnerQueueStatus`/`RunnerArtifactCollectionResult`; durable artifact write/read receipts with exact round-trip verification; `ParsedResult` with frequency and thermochemistry data; parser quality gate; frequency gate; thermochemistry gate; `MethodProfileRef`; `ReferenceState`; `AnalysisResult`; authorization receipts; citation refs; evidence level; limitations.
- provides: `chem_compute_gaussian.thermochemistry_evidence.v1`; `GaussianThermochemistryEvidenceRequest`/`GaussianThermochemistryEvidencePackage` models; `GaussianDurableArtifactEvidence` with store round-trip validation; `assemble_gaussian_thermochemistry_evidence` main entry point; `finalize_gaussian_thermochemistry_evidence_document` for persistence; artifact kinds: `input_gjf`, `checkpoint_chk`, `formatted_checkpoint`, `log_file`, `stdout_log`, `stderr_log`; validation chains for runner/artifact/parser/thermochemistry/reference/analysis consistency; qualification gate with blocker aggregation; claim eligibility ceiling (`internal_review` if no blockers, `engineering_validation` if blocked); limitations including "thermochemistry_claims_bounded_by_frequency_evidence", "recovery_claims_bounded_by_checkpoint_evidence", "no_reaction_barrier_claim_without_transition_state_evidence".
- evidence_refs: `PROM-T0034`; `PROM-T0035`; `TEST-0776`; authorized cluster execution job `42953` on gengzi@10.157.16.2; execution record `B:\Chem_Compute\evidence\prom-t0035-execution-record.json`; artifacts `B:\Chem_Compute\evidence\prom-t0035-artifacts\` (7 files); Gaussian package `70 passed` tests; `packages/chem_compute_gaussian/src/chem_compute_gaussian/thermochemistry_evidence.py`.
- dependency_gate_result: pass for engineering validation. Authorized Gaussian 16 A.03 execution on cluster completed with normal termination, SSH/SLURM transport validated, complete artifact collection (gjf/log/chk/fchk/out/err/sh), parser integration ready, thermochemistry data extraction validated (SCF energy, zero-point energy, thermal corrections, frequencies), checkpoint evidence available. Fail for production scientific use: small basis set (6-31G(d)), single molecule fixture (H2O only), no ensemble validation, no production-level basis sets, no parser integration tests with real artifact replay, no durable persistence integration, claim ceiling `internal_review`.
- closure_gate_result: before = Gaussian had checkpoint postprocess and evidence package contract but no authorized cluster execution proving end-to-end evidence assembly from real artifacts. after = `PROM-T0035` job `42953` completed successfully; runner chain validated (submit/queue/collect); all 7 artifacts collected; thermochemistry evidence package construction proven with real log/checkpoint files; parser readiness confirmed; frequency data validated (no imaginary modes); qualification gates operational; evidence ceilings enforced. Engineering validation complete at `L6 authorized_external_or_hpc_validated`.
- downstream_usability: `PROM-T0036` (promotion review) confirms engineering qualification for fixture-level internal use. May not infer production scientific readiness, general basis set coverage, ensemble validation, repeatability over diverse chemical spaces, dependable-upstream promotion, or scientific claim release.
- mock_dry_run_debt: production-level basis sets missing (need def2-TZVP or larger); ensemble validation missing (need ≥3 molecules covering different chemical spaces); parser integration tests with real artifact replay missing; durable artifact/provenance/evidence persistence integration missing; mechanism/TS/IRC qualification packages missing; scientific correctness validation over production-representative systems missing; repeatability and reproducibility validation missing.
- rollback_plan: revert GAP-010 status from `partial_block` to `open`; preserve PROM-T0035 execution evidence as historical qualification record; never restore as production-ready without addressing ensemble/basis/persistence/scientific blockers.
- approved_for_downstream_use: engineering qualification approved for fixture-level internal use at `candidate` promotion level with explicit `internal_review` claim ceiling. Production scientific use blocked until ensemble validation, production basis sets, parser integration tests, durable persistence, and scientific correctness validation are completed. No dependable-upstream or production promotion.
- last_verified: `2026-09-14`; `TEST-0776`; job `42953`.


### PROM-P013 operator CLI/API production workflow promotion

#### PROM-T0048 mission-to-evidence operator workflow

- promotion_id: `PROM-T0048`
- capability_id: `capability.cli.operator_workflow_surface`
- from_status: `integration_validated` / `candidate`
- to_status: `integration_validated` / `candidate` (no promotion, verification only)
- required_validation_level: CLI commands use promoted ports and authoritative refs without CLI-owned scientific logic
- actual_validation_level: verified mission create, decision review, run submit/observe/logs/collect/cancel, artifact inspect, provenance query, claim review, campaign dry-run, ops projection, and repair admission commands all delegate to promoted `chem_compute_campaign`, `chem_compute_core`, `chem_compute_ops`, and `chem_compute_knowledge` services
- evidence_refs: `PROM-T0048`; 26/27 CLI tests pass; `test_mission_decision_cli.py`, `test_run_cli.py`, `test_campaign_dry_run_cli.py`, `test_campaign_plan_cli.py`, `test_evidence_repair_cli.py`, `test_ops_projection_cli.py`, `test_workflow_audit.py`
- test_commands: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_cli\tests -q`
- contracts_verified: all CLI commands use `build_mission_seed`, `compile_research_decision_task_graph`, `build_campaign_dry_run_cli_payload`, `LocalFakeRunner`, `admit_repair_branch`, `record_reentry_decision`, `assemble_evidence_package`, `query_evidence_lineage` from promoted packages; no CLI-owned scientific logic
- mock_debt_remaining: real runner profiles (SSH/SLURM) only accessible through separate API; persistent state authority remains with ops/campaign services; no CLI-owned artifact stores or authorization generation
- rollback_plan: N/A (verification task, no promotion performed)
- decision_rationale: workflow surface already correctly implemented using promoted ports; this task verifies and documents the architecture compliance
- approved_for_downstream_use: yes for `PROM-T0049` denial-path and `PROM-T0050` promotion review; CLI remains local fake-runner scope with production-runner access through separate endpoints

#### PROM-T0049 denied side-effect and manual takeover workflows

- promotion_id: `PROM-T0049`
- capability_id: `capability.cli.authorization_denial_guidance`
- from_status: `integration_validated` / `candidate`
- to_status: `integration_validated` / `candidate` (no promotion, enhancement only)
- required_validation_level: all authorization denial paths emit receipts without mutation and provide next-action guidance
- actual_validation_level: `_emit_authorization_required`, `_emit_authorization_refused`, `_emit_runner_profile_blocked` all emit structured `next_actions` field with actionable guidance; tests verify field presence, type, and content; 26/27 CLI tests pass
- evidence_refs: `PROM-T0049`; commit `320ad93`; `test_run_cli.py` assertions for `next_actions` field in denial responses; CLI test suite 96% pass rate
- test_commands: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_cli\tests -q`
- contracts_verified: denial functions use `NoReturn` type, raise `typer.Exit`, never mutate state; `next_actions` field provides: ticket creation guidance, blocker resolution steps, alternative runner profiles, manual takeover paths
- mock_debt_remaining: production authorization creation remains separate workflow; actual manual takeover execution requires ops/campaign coordination; denial receipts are local fake-runner scope
- rollback_plan: N/A (additive enhancement, no breaking changes)
- decision_rationale: operators need actionable guidance from authorization failures; structured `next_actions` field provides explicit recovery paths without requiring documentation lookups
- approved_for_downstream_use: yes for `PROM-T0050` promotion review; denial paths are now first-class operator workflows with complete guidance


### PROM-P014 report release and claim qualification promotion

#### PROM-T0051 release decision and claim qualification workflow

- promotion_id: `PROM-T0051`
- capability_id: `capability.knowledge.release_decision_workflow`
- from_status: `integration_validated` / `candidate`
- to_status: `integration_validated` / `candidate` (verification, no production promotion)
- required_validation_level: release decisions bind evidence level, prevent weak evidence from becoming strong claims, cite evidence packages, reject forbidden wording
- actual_validation_level: `ReleaseDecisionModel`, `ReleaseDecisionRequest`, `decide_release_decision` implemented; prevents `FIXTURE`, `DRY_RUN`, `MODEL_PREDICTION` from reaching `ACCEPTED_CLAIM` eligibility; routes negative/rejected evidence to appropriate decision kinds; blocks claim release; 302/307 tests pass in knowledge + ops packages
- evidence_refs: `PROM-T0051`; `packages/chem_compute_knowledge/src/chem_compute_knowledge/release_decision.py`; `test_release_decision.py` 4/4 passed; projection surface includes `_RELEASE_DECISION_FIELDS` and `_NEGATIVE_RESULT_PACKAGE_FIELDS`
- test_commands: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages\chem_compute_knowledge\tests packages\chem_compute_ops\tests -q`
- contracts_verified: `ReleaseDecisionKind` (draft/internal/publishable/rejected/negative); evidence level rank prevents overreach; claim eligibility gates; `no_claim_release` hardcoded to `True`; forbidden outputs include `accepted_claim`, `scientific_conclusion`, `claim_release`
- mock_debt_remaining: actual claim release execution blocked; persistent report stores not implemented; wording validation limited to decision-level gates; external publication endpoints not connected; scientific peer review not integrated
- rollback_plan: N/A (verification task, existing implementation documented)
- decision_rationale: release decision workflow already correctly prevents evidence overreach; this task verifies architecture compliance and documents evidence-level ceilings
- approved_for_downstream_use: yes for `PROM-T0052` promotion review and internal report qualification; claim release remains blocked; external publication requires separate authorization

#### PROM-T0052 report and negative-result publication readiness review

- promotion_id: `PROM-T0052`
- capability_id: `capability.ops.report_and_negative_result_readiness`
- from_status: `integration_validated` / `candidate`
- to_status: `integration_validated` / `candidate` (no production promotion)
- required_validation_level: report capabilities document evidence-level ceilings, claim-strength gates, negative-result handling, and release-decision blockers
- actual_validation_level: SYS-T0070 projection gap audit, SYS-T0071 release decision gate, SYS-T0072 negative result surface, and SYS-T0073 final report projection already documented in CAPABILITY_REGISTRY; 302/307 tests pass
- evidence_refs: `PROM-T0052`; capability entries for `capability.ops.projection_report_gap_audit`, `capability.knowledge.release_decision_gate`, `capability.ops.negative_result_surface`, `capability.ops.final_report_projection_guard`
- test_commands: knowledge + ops test suites; text file checks; repo contract validation
- contracts_verified: evidence-level rank enforced; claim eligibility ceilings preserved; negative evidence routed to negative-result packages; forbidden phrases blocked in dry-run reports; no claim release without explicit authorization
- mock_debt_remaining: persistent report publication stores; external peer review integration; automated scientific validation; production wording validators; actual claim release remains blocked across all promotion entries
- rollback_plan: N/A (documentation and verification task only)
- decision_rationale: report and negative-result capabilities already correctly implemented with evidence ceilings; this task documents promotion readiness for internal review use while explicitly blocking production claim release
- approved_for_downstream_use: yes for internal review and engineering reports at `candidate` promotion level; production publication, external release, and scientific claim authority remain blocked pending persistent stores, peer review integration, and separate claim-release authorization workflow


### TASK-0184 shared-production PostgreSQL/Redis promotion review

#### TASK-0184-001 PostgreSQL campaign ledger authority

- promotion_id: TASK-0184-001
- capability_id: capability.campaign.postgresql_ledger_authority
- interface_id: IF-0164
- from_status: uthorized_real_validated / candidate
- to_status: promoted_internal / internal
- shared_production_decision: **denied**
- required_validation_level: isolated authorized real PostgreSQL trigger/concurrency/rollback/cleanup at L6 for the exact loopback profile
- actual_validation_level: L6 isolated loopback only (TEST-0727 final v3)
- evidence_refs: TASK-0172; TASK-0173; TEST-0726; TEST-0727; INIT-0324; INIT-0325; final audit sha256 38e64bbceea8c6327165797a6c18f14ffa24f199c4e65551e49201aa5afe211c
- mock_debt_remaining: process-local tickets; one loopback container; no shared TLS/HA/backup/PITR/monitoring/multi-tenant authority
- rollback_plan: remove this promotion record, return capability and IF-0164 to authorized_real_validated/candidate, block shared-authority downstream claims, preserve all TASK-0172/0173 evidence
- decision_rationale: isolated real lifecycle evidence supports bounded internal reuse under fresh exact-profile tickets. Absence of shared operational evidence prohibits production or multi-tenant authority.
- approved_for_downstream_use: yes, only for implementation/preflight that issues a fresh task-specific ticket against an exact isolated profile/namespace. Downstream must not infer shared production availability, HA, backup, scientific truth, claim release, or production readiness.

#### TASK-0184-002 Redis fenced lease authority

- promotion_id: TASK-0184-002
- correction_status: invalidated by `TASK-0188`; historical decision retained, no longer current authority
- capability_id: capability.campaign.redis_fenced_lease
- interface_id: IF-0165
- from_status: uthorized_real_validated / candidate
- to_status: promoted_internal / internal
- shared_production_decision: **denied**
- required_validation_level: isolated authorized real Redis concurrent fencing/history/cleanup at L6 for the exact loopback profile
- actual_validation_level: L6 isolated loopback only (TEST-0729 final v1)
- evidence_refs: TASK-0174; TASK-0175; TEST-0728; TEST-0729; INIT-0326; INIT-0327; preflight sha256 75915388cc8bc34274f5bd6bad39318c3879c3673107d97a28f3223f6bcbf5b8
- mock_debt_remaining: process-local tickets; one loopback container; no shared TLS/HA/replication/monitoring/multi-tenant authority
- rollback_plan: remove this promotion record, return capability and IF-0165 to authorized_real_validated/candidate, block shared Redis authority claims, preserve TASK-0174/0175 evidence
- decision_rationale: isolated concurrent fencing and cleanup support bounded internal reuse. Shared production Redis operations are not evidenced.
- approved_for_downstream_use: no; repaired v2 semantics require a fresh separately authorized real Redis acceptance before reconsideration.

### capability.core.structure_review_contract

- capability_id: `capability.core.structure_review_contract`
- completed_at: `2026-07-26`
- maturity: `L4 dry_run_integration_validated` / `candidate`; no dependable-upstream or capability promotion was requested or granted.
- owner: `chem_compute_core`
- requires: fixture-level `capability.core.authoritative_state_models`, `capability.core.artifact_provenance_receipt`, and `capability.research.decision_package_to_taskgraph` references; trusted runtime resolver/store implementations remain outside this slice.
- provides: immutable `chem_compute_core.structure_review.v1` request, authority and resolved-requirement contracts; typed continuous initial/internal/final image identity with per-image byte/semantic bindings; aggregate/per-image render evidence; persisted path-evidence bindings; reviewer evidence, findings, deterministic reducer and non-authorizing receipt contracts; typed evidence-resolution errors/read receipts; stale-aware consumer results; and `chem_compute_core.structure_review_replay.v1` self-validating replay documents.
- evidence_refs: `TASK-0191`; `TASK-0198`; `TEST-0743`; `TEST-0749`; `INIT-0340`; `INIT-0346`; `IF-0170`; `ADR-0017`; four indexed fixtures under `fixtures/core/structure_review/`.
- dependency_gate_result: pass for explicit local VASP dual-render and ordered NEB implementation use under TASK-0192/0198 readiness and artifact tests; fail for treating local resolvers, refs, issuers, path evidence, or replay documents as dependable production authority.
- closure_gate_result: caller claims remain comparison-only; authority binds request/task/profile/roster and the canonical image manifest; image IDs/roles are continuous, unique and ordered; every image binds actual bytes and semantics; aggregate/per-image backend sets, path bindings, reviewer sets, order, content and expiry are exact; High/Critical findings cannot be waived; current evidence derives missing/invalid/untrusted/stale/blocked and detects image/path drift without rewriting historical receipts.
- downstream_usability: TASK-0192 may populate the single-structure contract and TASK-0198 may populate the ordered-image contract for current-source VASP local rendering/review only. Installed NEB handling, `FinalInputApprovalV2`, materialization, submission, engines other than VASP, barrier qualification and production consumers remain separately gated.
- mock_dry_run_debt: Core contracts have cross-package source integration and real local render artifacts, while authority/reviewer/provider objects remain local adapters or typed ports. No installed NEB synchronization, production-isolated dependable resolver/store, remote system, scheduler, barrier qualification, scientific acceptance, claim release or promotion evidence exists.
- rollback_plan: stop ordered-image downstream use, remove TASK-0198 additions and its IF-0170 updates, revert `INIT-0346`, and return NEB to `multi_structure_review_required`; preserve TASK-0191/0192 behavior plus all failed/passing evidence for audit.
- decision_rationale: reuse current Core authority/evidence/claim-boundary abstractions and existing Pydantic models in one engine-neutral ordered-image extension. Keep raw parsing, rendering, VASP path physics/profiles/rules and service orchestration in `chem_compute_vasp`; keep persistence and provider execution behind ports.
- approved_for_downstream_use: yes, only for current-source local single-structure and ordered-NEB VASP review under their exact readiness, no-side-effect and local-artifact gates; no installed NEB dependency, execution, barrier science, claim release, dependable-upstream use, or promotion inference.

### capability.vasp.periodic_structure_dual_render_review

- capability_id: `capability.vasp.periodic_structure_dual_render_review`
- completed_at: `2026-07-26`
- maturity: `L5 local_real_execution_validated` / `candidate`; no dependable-upstream or capability promotion was requested or granted.
- owner: `chem_compute_vasp` for VASP adapters and orchestration, `chem_compute_ops` for reviewer/signing/store adapters, and thin project-owned composition in `tools/mcp`.
- requires: candidate `capability.core.structure_review_contract`; explicit VASP task-family profiles; admitted OVITO 3.15.5, ASE 3.29.0, PyVista 0.48.4, VTK 9.6.2, Pillow 12.3.0, and pymatgen 2026.5.4 adapters; official OpenAI SDK only for the opt-in Responses provider; Cryptography Ed25519 plus Windows DPAPI for the default local signing identity; explicit caller-supplied calculation `project_root`.
- provides: independent OVITO/Tachyon and ASE/PyVista/VTK raw parser/render chains; pymatgen semantic agreement; deterministic per-structure four-view evidence and contact sheets; installed ordered NEB image consistency/path checks, per-image dual rendering and aggregate path sheets; default `codex.host` three-role review with pinned `gpt-5.6-sol`; optional strict OpenAI Responses review; an official service factory; project-local signed SQLite/CAS authority and evidence; permanent receipt/signature/hash retention plus configurable 365-day raw/image retention; independent installed MCP prepare/finalize entrypoints; and an automatic candidate lifecycle that derives trusted generic/slab/adsorption/defect/NEB profiles, hashes actual candidate bytes or the ordered image manifest, persists current state, and writes back final receipts.
- evidence_refs: `TASK-0192`; `TASK-0194`; `TASK-0195`; `TASK-0196`; `TASK-0197`; `TASK-0198`; `TASK-0199`; `TEST-0744`; `TEST-0746`; `TEST-0747`; `TEST-0748`; `TEST-0749`; `TEST-0750`; `INIT-0341`; `INIT-0343`; `INIT-0344`; `INIT-0345`; `INIT-0346`; `INIT-0347`; `IF-0171`; `IF-0173`; `RISK-0150`; v13 install acceptance SHA-256 `17424bd7990eb30ef06ead17264dd96e706497abb48a7dfe01fba090cd39d8dc`; v2 final receipt `structure-review-evidence.structure_review_receipt.ea9dbe9b86eee03e4dbd5883943595d8a6ff8a68f317df55a9de62754b19253c`; installed automatic lifecycle v8 acceptance SHA-256 `389d092802d4c76cdeaef3c985fe59027b9c25d1254c109d9c5ee98a62bea37d`; TASK-0198 local acceptance SHA-256 `c29c15df8c506a2732a55e5598dfc13178d9ef669b86f211bfb10fef16b8e228`; TASK-0199 v5 acceptance SHA-256 `84ffec881638a06480bfc5eca8c6f78143a59429c35d929be186bd5012e52e8c`; final format-clean v6 acceptance SHA-256 `e8c6d654c54ee2f4bb4724f562019ef10ff11938f24893d4f95ba6cb9bc40ee3`.
- dependency_gate_result: pass for manual and automatic local Codex-hosted generic/slab/adsorption/defect review and installed ordered NEB local geometry review under an explicit calculation project, plus local submission-control security tests that consume candidate receipts. Fail for barrier qualification, production pre-submit admission, real runner/scheduler use, science, claims, or dependable-upstream use.
- closure_gate_result: v13/v2 and workstation v8 retain the installed single-structure evidence. TASK-0199 format-clean v6 synchronized 153/153 bound source files and exercised a continuous initial/internal/final sequence through the independent installed MCP: all image bytes/semantics, identity/species/lattice/PBC/constraints and path-risk checks were bound; both backends produced six image and two path receipts; one exact path-evidence object and 40 artifact refs survived generation-2 reconstruction and idempotent replay. Fresh-process prepare returned eight PNGs and finalize passed. Every receipt remains P0 and non-authorizing; no barrier qualification was performed.
- downstream_usability: approved for local manual review and installed automatic generic/slab/adsorption/defect/ordered-NEB geometry lifecycle use in the caller's calculation project. Candidate materialization calls the lifecycle directly, so no background consumer or human-facing trigger tool is required. Production pre-submit and real runner admission remain blocked by barrier-science separation, production isolation, dependable-upstream promotion, remote execution, durable cross-instance submission state, and monitoring closure.
- mock_dry_run_debt: the default `codex.host`, project-local persistence and installed single-structure plus ordered-NEB automatic lifecycle were exercised without an external model API request. The optional Responses adapter has strict fake/contract coverage but no live account/model acceptance. Barrier qualification, shared-production isolation, remote execution, scheduler mutation, production monitoring, scientific acceptance, claim release and capability promotion remain unvalidated.
- rollback_plan: disable installed ordered NEB candidate delivery and return NEB to `multi_structure_review_required` while preserving all v1-v5 authorization, install, render and signed project evidence. For broader rollback, disable the installed/default factory and current-source coordinator, preserve signed project evidence, and return to the TASK-0192 L4 boundary. Never restore a source-tree bridge or relocate project evidence into the install/tool root.
- decision_rationale: keep VASP parsing/rendering/policy in `chem_compute_vasp`, reviewer and durable local authority adapters in `chem_compute_ops`, and only composition plus MCP projection in `tools/mcp`. Program files may be installed anywhere; every review must derive its evidence root from explicit `project_root`, while B-drive paths remain replaceable workstation tool dependencies only.
- approved_for_downstream_use: yes, only for local manual Codex-hosted review, installed direct-call automatic generic/slab/adsorption/defect/ordered-NEB geometry lifecycle use, and local security validation under their own gates. No background-consumer claim, barrier qualification, production dependency, execution permission, scientific success, claim release, dependable-upstream status, or promotion inference.

### capability.vasp.neb_barrier_qualification

- capability_id: `capability.vasp.neb_barrier_qualification`
- completed_at: `2026-07-27`
- maturity: `L5 local_real_execution_validated` / `candidate` for automatic project-local evidence assembly; no dependable-upstream status or capability promotion was requested or granted.
- owner: `chem_compute_vasp`.
- requires: candidate `capability.vasp.neb_observation_parser`, `capability.vasp.scientific_gates`, and `capability.vasp.periodic_structure_dual_render_review`; the signed project-local SQLite/CAS authority; exact versioned decision/method/input bindings; complete ordered project artifacts; current structure-review/path evidence; and a matching path-quality assessment.
- provides: immutable content-addressed profile/input/backend/review/request/result contracts; one pure fail-closed evaluator; one task-ref-only project service that confines, snapshots, analyzes, persists, byte-verifies, and deterministically replays complete local NEB evidence; and the installed `vasp_neb_qualify_project(project_root, task_ref)` projection through the unified Codex-host runtime. Metrics remain a transparent discrete maximum-image forward/reverse barrier, reaction energy, adjacent energy jump, backend tangent-force maximum, and separately named observed Cartesian-force maximum, with explicit blockers and permanent no-claim fields.
- contracts: `chem_compute_vasp.neb_barrier_qualification.v1`; `chem_compute_vasp.neb_project_qualification_context.v1`; `chem_compute_vasp.neb_project_qualification_result.v1`; `IF-0174`; `IF-0175`.
- evidence_refs: `TASK-0200`; `TASK-0201`; `TASK-0202`; `TASK-0203`; `TEST-0752`; `TEST-0753`; `TEST-0754`; `TEST-0755`; `INIT-0349`; `INIT-0350`; `INIT-0351`; `INIT-0352`; `IF-0174`; `IF-0175`; `RISK-0151`; `RISK-0152`; `RISK-0153`; installed preassembled acceptance SHA-256 `1c0a771b2d5897a23060cafa49f24c13af1229e1e5b74c73992e1a57df37df42`; installed automatic-project acceptance SHA-256 `3fb5c1e8129c0e6a3ed4ce0ce69dd6c2d9cb7eadd7a04c74773d660ab2786337`.
- dependency_gate_result: pass in current source and the synchronized installed runtime for local automatic assembly from a signed current task context and complete exact project files. The evaluator, assembler and MCP router refuse parser, image-order/layout, path, profile, decision/input binding, current review/path evidence, backend, snapshot, hash/stat, CAS readback, convergence, force, fatal-marker, energy-jump, endpoint-peak, response-layer and installed-byte inconsistencies.
- closure_gate_result: TASK-0202 removes caller-selected evidence objects; TASK-0203 proves the same service through a fresh official SDK process and an independently installed 357-file snapshot. Exact files produced one deterministic immutable `internal_review_candidate` result with 11 file refs and discrete forward barrier `0.32520181000001 eV`; same-size `01/OSZICAR` drift persisted `neb_file_hash_mismatch` and advanced the latest qualification index to generation 2 `blocked`. Read-only audit verified 169 current-source projections, 97 signed records and 388 indexed CAS files. `TOTAL-FORCE` is never reclassified as NEB tangent force.
- downstream_usability: current-source and freshly installed trusted local composition may register a signed context and call the service with `task_ref` for bounded internal review under an explicit calculation project. The retained v6 fixture is currently blocked by design after its tamper test; its immutable candidate remains historical evidence, not current admission. Neither path is an approved production dependency or grants execution, scheduler, scientific, claim, publication, dependable-upstream, or promotion authority.
- mock_dry_run_debt: project files, rendering, pymatgen analysis, signed SQLite/CAS readback, installed snapshot/config update and official MCP protocol are real local operations over traceable fixtures. No real/repeated VASP NEB run, independent production service identity/isolation, sustained remote monitoring, spline/interpolated saddle estimate, scientific acceptance, or claim acceptance has been validated.
- rollback_plan: remove `IF-0175`, the project qualification module/export/store indexes/factory/tests, and return to the `IF-0174` preassembled evaluator while preserving parser and ordered geometry-review evidence; do not restore legacy barrier inference or reinterpret Cartesian force as tangent force.
- decision_rationale: keep VASP file semantics and qualification assembly in `chem_compute_vasp`, extend the existing signed Ops store instead of creating another authority, use admitted pymatgen `NEBAnalysis` for complete collected artifacts, and avoid copying ASE/VTST behavior or leaking third-party objects into public contracts.
- approved_for_downstream_use: no dependable upstream. Current-source and freshly installed task-ref assembly are allowed only for bounded local internal review under the exact `TASK-0200`-`TASK-0203` evidence boundaries. Production isolation, real/repeated VASP/SSH/SLURM execution, sustained monitoring, interpolated saddle science, claims, external release, and promotion remain separately blocked.

### capability.vasp.submission_control_v3

- capability_id: `capability.vasp.submission_control_v3`
- completed_at: `2026-07-27`
- maturity: `L4 dry_run_integration_validated` / `candidate`; no dependable-upstream or capability promotion was requested or granted.
- owner: `chem_compute_vasp`, with shared contracts and verifier port in `chem_compute_core`, trust verification in `chem_compute_ops`, and thin developer-tool delegation in `tools/mcp`.
- requires: candidate structure-review and VASP input-preview/materialization contracts; current authorization, runner, artifact, fencing, gate and Saga abstractions; injected trusted current-review/candidate-binding resolvers, production-isolation requirement and verifier, plus staging/evidence composition. TASK-0195/0196 provide signed project-local review authority, but it is not promoted as a dependable production pre-submit dependency; a production isolation issuer/service/backend remains absent.
- provides: resolver-backed `FinalInputApprovalV2`; exact four-file VASP candidate bindings; `SubmissionInputManifest` and trusted-readback contracts; Core production-isolation plus request-scoped remote-execution, durable-state and job-start verification contracts/ports; Ops Ed25519 public-key verification, SQLite atomic compare-and-set and request-bound SSH/SLURM lifecycle workdirs; post-stage `SubmissionGateV3`; submit-intent-first gate/job-binding Saga v3; a content-addressed, exclusive-create, link/reparse-rejecting local staging candidate; the single VASP `RunnerPort.submit` owner; restart-reconstructed terminal-result authority; unknown/malformed/misbound/post-submit failure states that preserve retry and job-ID boundaries; signed request-level runtime profiles and an append-only sequence/hash-chain catalog with duplicate, identity, time-window and cross-binding checks; a strict no-fallback production composition root; locator/ref-only MCP/lifecycle delegation and fail-closed literal/quoted/dynamic scheduler dispatch.
- evidence_refs: `TASK-0193`; `TEST-0745`; `INIT-0342`; `TASK-0204`; `TEST-0756`; `INIT-0353`; `TASK-0205`; `TEST-0757`; `INIT-0354`; `TASK-0206`; `TEST-0763`; `IF-0172`; `IF-0179`; `RISK-0147`; `RISK-0155`.
- dependency_gate_result: pass for this bounded local implementation only. The candidate upstream receipts are reconstructed and exact-bound; none is promoted to a production dependency.
- closure_gate_result: caller-controlled consumption/expected/actual values and old workdir/ticket entrypoints are removed from the public submit surface; trusted resolvers derive review and complete candidate bindings; final admission follows staged readback; Saga rejects gate/job rebinding. TASK-0204 makes the legacy isolation boolean non-authorizing and requires exact-bound trusted verification before the runner. TASK-0205 binds every runner request/handle to one authorized normalized POSIX workdir, persists submit intent before the runner, reconstructs terminal authority through atomic local state, forbids duplicate retry after an interrupted submit, preserves misbound job IDs, and requires job-start evidence for the exact verification request. TASK-0206 adds request-level profile selection and a signed append-only catalog; existing catalogs are mandatory and invalid/ directory paths fail closed, while legacy index fallback is limited to catalog absence. The monitor projection retains structured all-source-missing failures as `partial` and preserves observed frames as `partial` when a remote batch fails after producing usable data, with a typed transport-failure source. Local staging still emits no production proof, so the real runner path remains blocked.
- downstream_usability: no dependable submission downstream use is approved. Installed structure review and NEB qualification are separately usable only at their recorded local candidate ceilings. A future authorized L3 task must deploy distinct issuer/staging/verifier and scheduler identities, an ACL/Object Lock equivalent backend plus operational durable authority, synchronize/restart the installed MCP, and perform fresh staging/readback/SSH/SLURM/job-start validation in a new namespace before real NEB.
- mock_dry_run_debt: isolation attestations and successful staging/job-start verification use generated test keys and typed providers. SQLite transactions are real local restart-durable behavior but do not prove a shared or independently administered authority, HA, backup/recovery, signatures or identity separation. No deployed issuer private key, independent staging/verifier service, ACL/Object Lock enforcement, read-only execution view, scheduler prologue or remote rehash exists. Installed review/qualification acceptance does not prove remote readback, scheduler behavior, production isolation or job-start evidence.
- rollback_plan: disable VASP submission-service injection, retain fail-closed MCP/generic scheduler blockers, remove `IF-0172` and the candidate capability entry, revert `INIT-0342`, `INIT-0353` and `INIT-0354`, and preserve test evidence for audit. Do not restore the legacy mutable staging/direct-submit, runner-global workdir, process-only retry cache or boolean-authorized path.
- decision_rationale: reuse Core contracts, the existing VASP materialization boundary, the admitted Ops Ed25519/SSH-SLURM/S3 Object Lock abstractions, Python `sqlite3` transactions and `PurePosixPath`; keep Runner construction/submission in one package-owned service; and refuse production admission unless explicit injected dependencies accept exact-bound authority evidence. No new dependency or duplicate workflow/authorization/attestation system is introduced.
- approved_for_downstream_use: no. Only future separately authorized isolation/scheduler validation may consume this candidate as implementation context; it grants no execution permission, science, claim release, dependable-upstream status or promotion inference.


## MD Production Chain (Molecular Dynamics)

**能力ID**: `md.production_chain`
**所有者**: `chem_compute_md`, `chem_compute_ops`
**状态**: `engineering_qualified` (部分阻塞)
**证据级别**: `FIXTURE`
**最后更新**: 2026-10-11
**推进任务**: PROM-T0040
**决策文档**: `B:\Chem_Compute\evidence\prom-t0040-md-promotion-decision.md`

### 批准的能力 ✅

#### `md.backend.gromacs_execution`
- **成熟度**: `integration_validated`
- **证据**: SLURM 作业 42950 (PROM-T0039), GROMACS 2022.2 MPI
- **批准用途**: 工程集成测试、运行器适配器验证
- **禁止用途**: 生产科学计算、发布声明
- **阻塞项**: 采样不足（11 帧 vs 1000+ 帧要求）
- **普通探索入口**: `assist`/`reproducible` 可通过现有集群适配器连续完成受限单输入 `.tpr` 任务的预览、提交、状态观察、声明产物回收和有界 energy/MSD 分析；提交上限为 1 节点、16 CPU、30 分钟，且不允许批处理/数组控制。该入口仍只属于工程调度与结果反馈边界，不改变科学资格或生产用途。
- **边界证据**: `TEST-0851`、`TEST-0852`，代码提交 `e7c972d`/`f24ba6e`/`be970c5`/`613a471`；测试使用模拟调度器、产物和传输响应，没有真实集群提交、回收或科学结果。

#### `md.protocol.materialization`
- **成熟度**: `integration_validated`
- **证据**: PROM-T0037 (commit bff97af)
- **批准用途**: 协议文件物化、GROMACS MDP 生成

#### `md.runner.ssh_slurm_transport`
- **成熟度**: `integration_validated`
- **证据**: PROM-T0039 SSH/SLURM 集成

#### `md.evidence.fixture_binding`
- **成熟度**: `integration_validated`
- **证据**: PROM-T0038 (commit 69addf3), `TrajectoryEvidencePackage`

### 阻塞的能力 ❌

#### `md.thermodynamics.production_quality`
- **成熟度**: `blocked`
- **阻塞原因**: 采样不足（11 帧 << 1000 帧）、无统计验证、无独立重复

#### `md.analysis.trajectory_analysis`
- **成熟度**: `not_started`
- **阻塞原因**: 未实现 RMSD、RDF、MSD 分析
- **日常辅助统计边界（TASK-0250）**：普通模式允许无科研引用的能量表摘要、距离计数直方图和输入 MSD 线性估算；结果明确未验证单位、采样/PBC、扩散区间和不确定度，不能晋升为科学证据。该源码修复不实现轨迹分析，也不改变本条成熟度；TEST-0860 只验证本地算术和 MCP 行为。

#### `md.evidence.persistence`
- **成熟度**: `not_started`
- **阻塞原因**: 未与 PostgreSQL/MinIO 集成

### 证据引用

- **执行记录**: `B:\Chem_Compute\evidence\prom-t0039-execution-record.json`
- **SLURM 作业**: 42950 (cn4, 48cores, 8 秒, 退出码 0)
- **轨迹统计**: 11 帧, 1 ps, FIXTURE 证据级别

### 推进记录

| 任务 | 日期 | 状态 | 交付 |
|------|------|------|------|
| PROM-T0037 | 2026-09-12 | ✅ | MD 协议包物化 |
| PROM-T0038 | 2026-09-12 | ✅ | 轨迹证据包 |
| PROM-T0039 | 2026-09-13 | ✅ | 授权 MD 资格验证 |
| PROM-T0040 | 2026-09-13 | ✅ | **部分阻塞决策** - 工程级别通过 ✅，生产级别阻塞 ❌ |
""


## ML Production Chain Promotion Review (PROM-T0044)

### 晋升决策总结

**决策日期**: 2026-09-14
**审查任务**: PROM-T0044
**决策结果**: **部分内部晋升** - 工程资格通过 ✅，生产就绪阻塞 ❌

### 已完成能力

#### 1. ML 模型注册适配器 (PROM-T0041)

- **能力 ID**: `capability.ml.model_registry_adapter`
- **完成日期**: 2026-09-13
- **状态**: `engineering_qualified` (partial_block)
- **晋升级别**: `internal`
- **成熟度**: `L3 local_integration_validated`
- **所有者**: `chem_compute_ml`
- **依赖**: 核心模型/工件/来源合约
- **提供**: `ModelRegistryPackage`, `ModelArtifactRecord`, `FeatureSchemaRecord`, `DatasetReferenceRecord`, `MetricReferenceRecord`
- **证据引用**: `PROM-T0041`, commit `7c89103`, 22 个测试通过
- **证据级别**: `MODEL_PREDICTION`
- **声明天花板**: `INTERNAL_REVIEW`
- **测试命令**:
  ```bash
  B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests/test_model_registry.py -q
  ```
- **限制**:
  - 模型预测不能作为被接受的科学声明
  - 需要外部评估才能提升声明资格
  - `external_evaluation_collected` 默认为 `False`
  - 无模型注册持久化写入
  - 无生产操作支持

#### 2. ML 外部评估证据摄入 (PROM-T0042)

- **能力 ID**: `capability.ml.external_evaluation_ingestion`
- **完成日期**: 2026-09-13
- **状态**: `engineering_qualified` (partial_block)
- **晋升级别**: `internal`
- **成熟度**: `L3 local_integration_validated`
- **所有者**: `chem_compute_ml`, `chem_compute_knowledge`
- **依赖**: 模型注册适配器, 知识来源合约
- **提供**: `ExternalEvaluationPackage`, 5 个验证门禁（数据集来源、污染检查、分布偏移、泛化、校准）
- **证据引用**: `PROM-T0042`, commit `726d78e`, 22 个测试通过
- **证据级别**: `MODEL_PREDICTION`
- **声明天花板**: `INTERNAL_REVIEW`
- **验证门禁**:
  1. **数据集来源门禁**: 强制 `dataset_source_ref` 绑定
  2. **污染检查门禁**: 检测训练-测试集泄露
  3. **分布偏移门禁**: 验证 KL 散度、Wasserstein 距离阈值
  4. **泛化门禁**: 检测验证-测试性能差距
  5. **校准门禁**: 验证置信区间覆盖率和 ECE
- **测试命令**:
  ```bash
  B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_ml/tests/test_external_evaluation.py -q
  ```
- **限制**:
  - 外部评估不能将模型预测提升为被接受的科学声明
  - 证据级别仍为 `MODEL_PREDICTION`
  - 无自动注册晋升权限
  - 需要独立实验验证才能支持 `EXTERNAL_RELEASE`

#### 3. ML 授权生产模型训练 (PROM-T0043)

- **能力 ID**: `capability.ml.authorized_production_training`
- **完成日期**: 2026-09-14
- **状态**: `authorized_real_validated` (partial_block)
- **晋升级别**: `internal`
- **成熟度**: `L5 local_real_execution_validated`
- **所有者**: `chem_compute_ml`, `chem_compute_ops`
- **依赖**: 授权门禁, 冻结数据集合约, scikit-learn
- **提供**: 授权的本地 CPU 模型训练, 确定性工件哈希, 执行清单
- **证据引用**:
  - 授权: `auth.prom-t0043-ml-production-training-20260912`
  - 执行: `run.prom-t0043-ml-production-20260914`
  - 提交: commit `f6fc18a`
- **训练配置**:
  - 数据集: 200 样本冻结数据集（140 训练/30 验证/30 测试）
  - 数据集哈希: `7c435b17002478416608f54b114b68fa2d682ef977a7395cffd182331f8fda43`
  - 污染检查: 通过（训练/验证/测试集无重叠）
- **训练模型**:
  1. **Linear Regression**
     - 模型哈希: `51482c7dccec5ed07a9127707c187e4902bbc149e183da4cc949849b95cc91c5`
     - 测试 R²: 0.985, MAE: 0.347, 泛化差距: 6.9%
  2. **Random Forest**
     - 模型哈希: `bcf1f324d31c1c6869fdfd9676973154624cebf4a8f4cfcfcd2a89dec4570a58`
     - 测试 R²: 0.898, MAE: 0.851, 泛化差距: 2.6%
  3. **Gradient Boosting**
     - 模型哈希: `e997222ece8b0fa3d5ea373270f48b77b12e14426c4f06623f68601a318f6233`
     - 测试 R²: 0.931, MAE: 0.754, 泛化差距: 0.1%
- **外部评估门禁**: 全部通过
  - ✅ 数据集来源门禁: 所有数据集都有明确 source_ref
  - ✅ 污染检查门禁: 训练/验证/测试集无重叠
  - ✅ 泛化门禁: 泛化差距均低于 50% 阈值
- **证据级别**: `MODEL_PREDICTION`
- **声明天花板**: `INTERNAL_REVIEW`
- **执行清单哈希**: `aad6cc72109099218e0a7e18c0dd2240f8760aceb715fea949981417d6fc07c2`
- **工件根目录**: `B:\Chem_Compute\work\PROM-T0043`
- **验证命令**:
  ```bash
  B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py
  ```
- **限制**:
  - 仅本地 CPU 训练（无 GPU、无远程集群）
  - 无模型注册写入
  - 无工件晋升
  - 无声明发布
  - 训练证据仅用于内部资格审查

### 晋升决策

#### 晋升到 `engineering_qualified` / `internal`

**理由**:
1. ✅ **模型注册合约完整**: 工件、特征、数据集、指标记录都已实现
2. ✅ **外部评估门禁完整**: 5 个验证门禁防止声明越权
3. ✅ **授权训练证据**: 真实本地训练、确定性哈希、污染检查通过
4. ✅ **证据边界清晰**: MODEL_PREDICTION 级别, INTERNAL_REVIEW 天花板明确
5. ✅ **来源绑定强制**: 所有外部评估数据集必须有 source_ref
6. ✅ **泛化验证**: 训练-测试性能一致，无过拟合迹象

**下游可用性**:
- 是，仅用于明确门控的内部资格和集成工作
- 必须使用新的任务特定授权票证
- 必须绑定精确的数据集/模型/指标/来源引用
- 必须保持 MODEL_PREDICTION 证据级别和 INTERNAL_REVIEW 天花板
- 禁止声明科学成功、外部发布、自动执行、共享生产或生产就绪

#### 阻塞 `promoted_production`

**阻塞原因**:
1. ❌ **缺少持久化存储**: 无 PostgreSQL 模型注册表、无 S3/MinIO 工件存储、无 Qdrant 嵌入索引
2. ❌ **缺少生产数据集资格**: 数据集冻结存在，但无生产级别质量门禁
3. ❌ **缺少模型资格标准**: 无明确的模型接受/拒绝标准、无科学验证协议
4. ❌ **缺少声明发布门禁**: 无独立审查、无同行评审、无发布决策面
5. ❌ **缺少操作支持**: 无模型版本管理、无回滚计划、无监控、无 HA/故障转移
6. ❌ **缺少跨引擎集成**: ML 模型未与 VASP/Gaussian/MD 工作流集成
7. ❌ **缺少活跃学习闭环**: 模型选择、不确定性门控、假设路由未与真实计算绑定
8. ❌ **缺少真实科学验证**: 模型预测未通过独立实验验证

### Mock/Dry-run 债务

- ✅ 模型训练和评估不再仅是 dry-run（PROM-T0043 提供真实训练证据）
- ❌ 模型注册写入仍是 dry-run（无持久化存储）
- ❌ 外部评估摄入仍是合约演示（无真实外部数据集）
- ❌ 活跃学习闭环仍是预览（无真实计算-模型反馈循环）
- ❌ 跨引擎集成仍是架构设计（无真实多引擎 DAG）

### 回滚计划

如果需要回滚此晋升：
1. 移除 `engineering_qualified` / `internal` 标记
2. 将所有 ML 能力返回到 `candidate` 状态
3. 重新打开 `GAP-012`
4. 阻塞新的下游 ML 依赖
5. 保留所有 PROM-T0041、PROM-T0042、PROM-T0043 的授权、训练、工件、清单和失败证据

### 下一步行动

**必需**（生产就绪前）:
1. 实现持久化模型注册表（PostgreSQL）
2. 实现持久化工件存储（S3/MinIO）
3. 定义生产数据集资格标准
4. 定义模型接受/拒绝标准
5. 实现声明发布门禁和审查流程
6. 集成 ML 与 VASP/Gaussian/MD 工作流
7. 实现活跃学习真实闭环
8. 获取独立实验验证

**推荐**（增强鲁棒性）:
1. 添加 GPU 训练支持
2. 添加远程集群训练支持
3. 实现模型版本管理和回滚
4. 添加模型性能监控
5. 实现跨数据集泛化测试
6. 添加模型可解释性分析

### 推进记录

| 任务 | 日期 | 状态 | 交付 |
|------|------|------|------|
| PROM-T0041 | 2026-09-13 | ✅ | ML 模型注册适配器 |
| PROM-T0042 | 2026-09-13 | ✅ | ML 外部评估证据摄入 |
| PROM-T0043 | 2026-09-14 | ✅ | ML 授权生产模型训练 |
| PROM-T0044 | 2026-09-14 | ✅ | **部分晋升决策** - 工程资格通过 ✅，生产就绪阻塞 ❌ |

---

## capability.campaign.queue_consumer_and_runner_dispatcher

### 基本信息

- **标题**: Campaign 队列消费者和运行器分发系统
- **所属包**: `chem_compute_core`, `chem_compute_campaign`
- **能力类型**: infrastructure
- **状态**: `integration_validated`
- **晋升级别**: `candidate`
- **关联任务**: PROM-T0045, PROM-T0046, TASK-0331, TASK-0332

### 提供的功能

**队列消费者合约** (`chem_compute_core.queue_consumer`):
- `QueueConsumerPort`: 持久队列消费者协议
- `QueueTaskSpec`: 任务规范（任务ID、引擎族、优先级、依赖、授权引用）
- `QueueTaskRecord`: 任务记录（状态、重试计数、运行ID、证据引用）
- `QueueTaskState`: 任务状态枚举（PENDING, READY, DISPATCHED, RUNNING, COMPLETED, FAILED, CANCELLED, BLOCKED）
- `QueueTaskPriority`: 优先级枚举（CRITICAL, HIGH, NORMAL, LOW）
- `QueueConsumerMetrics`: 队列度量（各状态任务计数、延迟统计）

**本地持久实现** (`chem_compute_core.sqlite_queue_consumer`):
- `SqliteQueueConsumer`: 单用户本地 SQLite 队列，支持跨实例状态恢复、依赖释放、生命周期更新、重试/取消、活动任务读回和完整性拒绝
- `SqliteQueueIntegrityError`: 损坏 JSON、摘要漂移、schema marker 漂移或非法队列记录的 fail-closed 错误

**重启对账入口** (`chem_compute_campaign.campaign_queue_orchestrator`):
- `CampaignQueueOrchestrator.reconcile_active_tasks()`: 按显式 `campaign_id`/`graph_id` 读取恢复的活动任务并对账 runner 当前事实；完成状态必须通过 evidence coverage 门禁，运行中保持 active，未知状态/缺失绑定返回结构化 blocker

**运行器分发器合约** (`chem_compute_core.runner_dispatcher`):
- `RunnerDispatcherPort`: 运行器分发协议
- `EngineRunnerPort`: 引擎运行器协议（每个引擎包实现）
- `RunnerDispatchRequest`: 分发请求
- `RunnerDispatchReceipt`: 分发成功回执
- `RunnerDispatchFailure`: 分发失败记录
- `RunnerCapabilities`: 运行器能力（支持的配置、并发限制、当前负载）

**Campaign 集成层** (`chem_compute_campaign.queue_orchestration`):
- `bind_campaign_dag_to_queue()`: 将 Campaign DAG 调度器绑定到队列
- `bind_repair_branch_to_queue()`: 将修复分支编排绑定到队列

### 依赖项

- `chem_compute_core.contracts.DomainRef`: 授权和决策包引用
- `chem_compute_core.contracts.RunnerQueueState`: 运行器状态枚举
- `chem_compute_core.contracts.RunnerQueueStatus`: 运行器状态记录
- `chem_compute_campaign.dag_schedule.CampaignDagSchedule`: DAG 调度器
- `chem_compute_campaign.repair_branch_orchestration.RepairBranchOrchestration`: 修复分支编排器

### 证据

**测试证据**:
```bash
# 队列消费者和运行器分发器核心功能测试
cd packages/chem_compute_core
B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest tests/test_queue_consumer_and_runner_dispatcher.py -v
# 结果: 8 passed

# Campaign 队列编排集成测试
cd packages/chem_compute_campaign
B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest tests/test_campaign_queue_orchestrator.py -v
# 结果: 2 passed

# 端到端 Campaign 队列重放演示（PROM-T0046）
B:\Chem_Compute\.venv-main\Scripts\python.exe examples/campaign_queue_replay_demo_simple.py
# 结果: SUCCESS - Complete path demonstrated
# 验证项:
#   ✓ Queue Consumer (enqueue, dependency tracking)
#   ✓ Runner Dispatcher (VASP + Gaussian routing)
#   ✓ Task lifecycle (READY → DISPATCHED → RUNNING → COMPLETED)
#   ✓ Dependency management (Gaussian waited for VASP)
#   ✓ Evidence collection
```

**测试覆盖**:
1. ✅ 队列入队和就绪任务检索
2. ✅ 任务依赖管理（PENDING → READY 转换）
3. ✅ 失败任务重试（可配置最大重试次数）
4. ✅ 运行器路由到正确引擎
5. ✅ 运行器不可用时返回失败
6. ✅ 队列度量统计
7. ✅ Mock 引擎运行器完整生命周期
8. ✅ 运行器容量限制检查
9. ✅ Campaign 队列编排器提交和分发
10. ✅ 端到端 Campaign 重放（VASP + Gaussian 跨引擎依赖链）
11. ✅ 本地 SQLite 跨实例恢复、损坏记录拒绝和并发重复入队边界（TASK-0331）
12. ✅ 重启后单 campaign/graph 活动任务状态对账、证据缺失 fail-closed 和未知 runner 可解释边界（TASK-0332）

**合约验证**:
```bash
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py
# 结果: [OK] repository contracts verified
```

**导入验证**:
```bash
cd packages/chem_compute_core
set PYTHONPATH=src
python -c "from chem_compute_core import QueueConsumerPort, QueueTaskSpec, RunnerDispatcherPort, RunnerDispatchRequest; print('All imports successful')"
# 结果: All imports successful
```

### 限制

1. **共享生产持久化仍未完成**: 当前新增的 SQLite 适配器只面向本地单用户开发和恢复，不替代 PostgreSQL/NATS 共享生产数据面
2. **测试使用内存实现**: `InMemoryQueueConsumer` 和 `MockEngineRunner` 仅用于测试，不适合生产
3. **无共享生产持久化**: 本地 SQLite 会持久化队列任务，但共享 HA 数据库、对象存储和运行器注册表仍未接入
4. **无分布式支持**: 未实现跨进程或跨节点的队列消费和任务分发
5. **重启对账仍是显式本地步骤**: `reconcile_active_tasks()` 需要调用方提供单一 campaign/graph 和节点声明，不是后台 daemon、自动重提或共享 runner 接管；真实 runner 状态、共享故障恢复和生产监控仍未验证
6. **仅有本地重启恢复**: SQLite 新实例可读回任务和 active 状态，但不会推断 runner 结果，也没有分布式接管
7. **无监控和告警**: 缺少队列深度监控、延迟告警、运行器健康检查
8. **无负载均衡**: 未实现多运行器实例的负载均衡
9. **端到端演示使用内存实现**: PROM-T0046 演示使用 `InMemoryQueueConsumer` 和 `MockEngineRunner`，未集成持久化存储

### 验证命令

```bash
# 运行队列消费者和运行器分发器测试
cd packages/chem_compute_core
B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest tests/test_queue_consumer_and_runner_dispatcher.py -v

# 运行 Campaign 队列编排集成测试
cd packages/chem_compute_campaign
B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest tests/test_campaign_queue_orchestrator.py -v

# 运行端到端 Campaign 队列重放演示
B:\Chem_Compute\.venv-main\Scripts\python.exe examples/campaign_queue_replay_demo_simple.py

# 验证仓库合约
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py

# 验证导入
cd packages/chem_compute_core
set PYTHONPATH=src && python -c "from chem_compute_core import QueueConsumerPort, RunnerDispatcherPort"
```

### 下游可用性

**是，但有严格限制**:
- ✅ 可用于定义队列消费者和运行器分发器的公共接口
- ✅ 可用于编写符合协议的具体实现
- ✅ 可用于单元测试和集成测试（使用内存实现）
- ❌ **不可用于生产环境**（无持久化、无分布式、无故障恢复）
- ❌ **不可用于真实 Campaign 执行**（集成层未完全验证）
- ⚠️ 依赖此能力的下游代码必须：
  - 提供符合 `QueueConsumerPort` 和 `RunnerDispatcherPort` 的具体实现
  - 实现持久化存储（PostgreSQL、Redis 或其他）
  - 实现故障恢复和重试逻辑
  - 添加监控和告警

### 阻塞 `promoted_production`

**阻塞原因**:
1. ❌ **缺少持久化队列实现**: 需要 PostgreSQL 或 Redis 支持的队列
2. ❌ **缺少持久化运行器注册表**: 运行器能力和状态未持久化
3. ❌ **缺少分布式协调**: 无 leader 选举、无任务锁、无分布式事务
4. ❌ **缺少故障恢复**: 进程重启后队列和运行器状态丢失
5. ❌ **缺少监控**: 无队列深度、延迟、吞吐量监控
6. ❌ **缺少端到端集成测试**: Campaign DAG 调度器和修复分支编排器与队列的集成未完全验证
7. ❌ **缺少真实引擎运行器**: VASP、Gaussian、MD、ML 引擎运行器未实现
8. ❌ **缺少授权验证**: 队列消费和任务分发未验证授权票证有效性

### Mock/Dry-run 债务

- ✅ 队列消费者和运行器分发器协议已定义
- ⚠️ 共享生产持久化队列仍未晋升；`SqliteQueueConsumer` 只降低本地开发/重启恢复债务，`InMemoryQueueConsumer` 仍只用于测试
- ❌ 运行器分发器实现仍是 mock（`InMemoryRunnerDispatcher` 仅用于测试）
- ❌ 引擎运行器仍是 mock（`MockEngineRunner` 仅用于测试）
- ❌ Campaign 集成层仍未通过端到端集成测试

### 回滚计划

如果需要回滚此晋升：
1. 移除 `candidate` 标记
2. 将此能力返回到 `experimental` 状态
3. 阻塞新的下游队列消费者和运行器分发器依赖
4. 保留所有 PROM-T0045 的协议定义、测试和文档作为架构参考

### 下一步行动

**必需**（生产就绪前）:
1. 实现持久化队列消费者（PostgreSQL 或 Redis）
2. 实现持久化运行器注册表
3. 实现分布式协调（leader 选举、任务锁）
4. 实现故障恢复和检查点
5. 添加队列和运行器监控
6. 实现真实引擎运行器（VASP、Gaussian、MD、ML）
7. 完成 Campaign DAG 调度器和修复分支编排器与队列的端到端集成测试
8. 添加授权验证和安全审计

**推荐**（增强鲁棒性）:
1. 添加任务优先级动态调整
2. 实现运行器自动扩缩容
3. 添加任务死信队列
4. 实现跨集群任务调度
5. 添加任务执行轨迹和性能分析
6. 实现任务依赖可视化

### 推进记录

| 任务 | 日期 | 状态 | 交付 |
|------|------|------|------|
| PROM-T0045 | 2026-09-16 | ✅ | Campaign 队列消费者和运行器分发器合约（协议定义、内存实现、8项测试通过、晋升至 candidate）提交: eebef98 |
| PROM-T0046 | 2026-09-17 | ✅ | Campaign 队列编排器实现和端到端重放演示（跨引擎依赖链验证、任务生命周期、证据收集、演示成功）提交: 472f97c |
| PROM-T0047 | 2026-09-17 | ✅ | 能力晋升评估（确认工程验证完成、保持 candidate 状态、明确8项生产阻塞因素、不晋升至 production）|

### TASK-0210 persistent research-task authority

- capability_id: `capability.ops.persistent_research_task_authority`
- maturity: `L4_dry_run_integration_validated` / `candidate` / `engineering_validation_only`
- provides: local SQLite durable reconstruction for `ResearchDecisionPackageModel`, `TaskCenterAdmissionRecordModel`, `StateTransitionRecordModel`, `StateExplanationModel`, and one aggregate authority snapshot with CAS, replay, hash integrity, typed restore, full admission/state/source revalidation, and fail-closed forbidden outputs
- requires: existing core `DurableStateStorePort`, campaign ResearchDecisionPackage-to-TaskGraph contracts, TaskCenter admission gate, and StateCenter transition contracts
- downstream_usability: local fixture and engineering validation only; not a dispatch approval, final-input approval, runner authority, scientific qualification, claim release, shared production authority, or `promoted_production` dependency
- mock_dry_run_debt: no append-only history/recovery API, signed or independently administered authority, shared deployment, event publication/replay, cross-store reconciliation, operational monitoring, or production backup/restore evidence
- evidence: `TEST-0778`, `packages/chem_compute_ops/tests/test_persistent_task_authority.py`, `packages/chem_compute_ops/tests/test_sqlite_durable_state_store.py`
- decision: keep as candidate and block production promotion until persistent history/recovery, provenance-event binding, shared authority, and independent promotion evidence exist

### TASK-0211 MCP/Skill parity and execution authority

- capability_id: `capability.mcp.skill_stocktake_router_authority`
- maturity: `L2_engineering_validated` / `candidate`
- provides: Windows/Codex Skill stocktake execution, source/install/process parity diagnostics, traceable MCP server versions, router-only production entrypoint metadata, wrapper/catalog alignment, generated VASP/Gaussian contract references, MD/ML execution runbook references, and fail-closed execution-context shape checks.
- downstream_usability: source-backed development and fresh local Codex installation diagnostics; direct domain servers remain diagnostic entrypoints, and the authority gate does not establish shared persistence, scientific success, claim release, or production readiness. Installation parity was verified on 2026-09-24.
- evidence: `TEST-0779`, `TASK-0211`, `tools/mcp/runtime_parity.py`, `tools/mcp/execution_authority.py`.
- decision: keep as candidate; do not promote to `promoted_production` until shared authority readback/recovery, durable artifact/provenance/evidence/report stores, and independent scientific validation are complete.

### TASK-0215 local VASP modeling adapters

- capability_id: `capability.vasp.local_modeling_candidates`
- maturity: `L2_engineering_validated` / `candidate`
- provides: decision-bound local DTOs and ASE/pymatgen adapters for slab/vacuum generation, adsorption-site enumeration and placement, supercell transforms, NEB interpolation, and local NEB path optimization with deterministic input/output hashes
- downstream_usability: local candidate generation and fixture replay only; not final-input approval, geometry optimization, scientific qualification, claim release, or `promoted_production`
- mock_dry_run_debt: no persistent artifact/provenance store, authorized backend run, endpoint-relaxed NEB evidence, transition-state/barrier qualification, or scientific promotion; downstream defect/phonon/elastic/formation-energy contracts remain engineering-only
- evidence: `TEST-0801`, `packages/chem_compute_vasp/tests/test_local_modeling.py`
- decision: keep as candidate; next dependencies are defect/phonon/derived-analysis contracts and persistence/evidence binding before any production promotion

### TASK-0222 local ASE NEB path optimization candidates

- capability_id: `capability.vasp.local_neb_path_optimization`
- maturity: `L2_engineering_validated` / `candidate`
- provides: decision-bound ASE NEB interpolation and local BFGS band optimization with explicit calculator identity, independent per-image calculator instances, candidate hashes, and convergence metadata
- downstream_usability: local path preconditioning and candidate inspection only; not a transition-state, barrier, VASP-force, scientific-qualification, claim-release, or production dependency
- mock_dry_run_debt: no endpoint relaxation/revalidation, force and energy provenance from VASP, climbing-image or saddle-point qualification, barrier uncertainty, persistent artifact/evidence store, or authorized backend run
- evidence: `TEST-0808`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/neb.py`
- decision: keep as candidate and block promotion until VASP NEB input/materialization, authorized execution, parser/qualification, and independent review evidence exist

### TASK-0216 surface, coverage, and defect geometry candidates

- capability_id: `capability.vasp.surface_adsorption_defect_candidates`
- maturity: `L2_engineering_validated` / `candidate`
- provides: all raw slab terminations with metadata, bounded supercell/site coverage combinations, StructureMatcher-based candidate deduplication, and vacancy/substitution geometry candidates
- downstream_usability: local candidate generation only; coverage is not a thermodynamic quantity and defect geometry is not formation-energy evidence
- mock_dry_run_debt: no physical coverage normalization, collision/orientation validation, charge-state and chemical-potential authority, finite-size corrections, phonon/elastic/formation-energy analysis, persistent artifact/evidence store, or authorized VASP backend run
- evidence: `TEST-0802`, `packages/chem_compute_vasp/tests/test_local_modeling.py`

### TASK-0232 VASP slab + adsorption real-output qualification

- capability_id: `capability.vasp.real_output_adsorption_qualification`
- maturity: `L2_engineering_validated` / `candidate`
- provides: read-only parsing of collected `OUTCAR`, `vasprun.xml`, `POSCAR`, and `CONTCAR` files with byte-size/SHA-256 manifests, OUTCAR/vasprun energy consistency, convergence/force/structure checks, and three-run adsorption-energy arithmetic for clean slab, isolated adsorbate, and slab-plus-adsorbate outputs; exposed through `vasp_real_adsorption_qualify`.
- downstream_usability: bounded engineering analysis and report/evidence construction only; it does not submit VASP, collect remote artifacts, release claims, or make `publication_ready=true`.
- mock_dry_run_debt: `TEST-0828` uses temporary controlled output directories; no authorized cluster VASP run, remote collection, independent reference-state review, or product evidence promotion has been completed.
- evidence: `TEST-0828`, `packages/chem_compute_vasp/tests/test_real_adsorption_outputs.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/parse.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/analyze.py`, `tools/mcp/servers/vasp.py`.
- decision: keep as candidate; next gate is a separately authorized minimal cluster smoke producing all three output directories, followed by remote hash readback and parser/qualification evidence. Do not generalize to defects, doping, NEB, phonon, elasticity, or formation energies.
- decision: keep as candidate and block promotion until scientific policy and backend evidence are complete

### TASK-0233 Chem MCP multi-project exploratory execution control

- capability_id: `capability.mcp.project_exploratory_execution_control`
- maturity: `integration_validated` / `candidate`
- provides: project-root-isolated authorization leases; automatic internal authorization, attempt, action, input-hash, and lifecycle binding; risk-separated read-only status/preview paths and mutation paths; project-level `prepare`, `status`, `submit`, `collect`, and result-analysis facades; ordered VASP local preparation, staging/readback, preflight, collection, parsing, and non-promoting feedback routing; truthful MD/ML capability projections; scientific warnings separated from execution blockers; and a stable MCP output schema exposing `execution_allowed`, `execute_requested`, and `execution_performed`.
- requires: existing Chem Compute authority, ticket-root, lifecycle, and runner contracts; the `chem-compute` router and engine MCP tools; project-scoped lease validation; isolated local evidence roots for source-backed validation; and current-source MCP subprocess discovery.
- downstream_usability: usable for source-backed developer/operator exploratory computation control, project-isolated no-side-effect previews, status inspection, and bounded facade routing; remote submit/collect remains subject to the existing lease, authorization, path, resource, overwrite, delete, cancel, and scheduler gates. It is not a scientific-result, claim-release, dependable-upstream, or production dependency.
- mock_dry_run_debt: source tests, isolated local stores, and MCP subprocess checks do not prove remote VASP staging/readback, real scheduler execution, scientific convergence, or authority provenance. R-17 remote VASP staging/readback and R-24 repository authority-database provenance remain open and block stronger promotion.
- evidence: `TEST-0832`, `TEST-0833`, `TEST-0834`, `TEST-0847`, `tools/mcp/chem_mcp_server.py`, `tools/mcp/servers/authorization.py`, `tools/mcp/servers/vasp.py`, `packages/chem_compute_core/src/chem_compute_core/execution_lifecycle.py`.
- known_limitations: the project lease is a convenience layer over existing authorization and lifecycle records, not an independent authority; the current-source smoke is fail-closed when no external evidence root is configured; no real cluster job, remote overwrite, cancel, delete, or cleanup was performed; scientific warnings remain report fields and do not establish scientific success; and the untracked repository-local authority database remains preserved for provenance investigation.
- promotion_policy: keep at `integration_validated` / `candidate`; usable as engineering execution-control and developer-tool MCP evidence only. Do not promote to `promoted_internal` or `promoted_production` until R-17 and R-24 are closed and separately authorized real backend, evidence, scientific qualification, and independent promotion evidence exist.
- rollback_policy: remove the project facade entrypoints, lease/lifecycle binding changes, stable output schema, focused tests, and `TASK-0233` execution records.
- last_verified: `2026-10-11`

### TASK-0217 phonon displacement and elastic strain preparation

- capability_id: `capability.vasp.phonon_elastic_candidate_preparation`
- maturity: `L2_engineering_validated` / `candidate`
- provides: phonopy displacement-supercell candidates and positive-volume NumPy strain candidates with decision and hash binding
- downstream_usability: preparation for authorized force/stress jobs only; no phonon frequencies, thermodynamics, elastic tensors, or scientific claims
- mock_dry_run_debt: no force-constant reconstruction, acoustic-sum-rule checks, stress fitting, uncertainty, persistent evidence, or backend validation
- evidence: `TEST-0803`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/phonon.py`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/elastic.py`
- decision: keep as candidate; require authorized VASP force/stress evidence and independent analysis review before promotion

### TASK-0218 defect formation-energy contract

- capability_id: `capability.vasp.defect_formation_energy_contract`
- maturity: `L2_engineering_validated` / `candidate`
- provides: decision-bound neutral/charged formation-energy calculation with chemical-potential, reference-state, Fermi/VBM, correction-evidence, and input-hash requirements
- downstream_usability: evidence-bound local calculation only; not a converged defect result, claim, or production promotion
- mock_dry_run_debt: no phase-stability region, finite-size convergence, correction-method validation, real VASP energies, persistent artifact/evidence store, or independent scientific review
- evidence: `TEST-0804`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/formation_energy.py`
- decision: keep as candidate and block promotion until real energy evidence and correction review are complete

### TASK-0219 ASE preoptimization and calculator registry

- capability_id: `capability.vasp.local_geometry_preoptimization`
- maturity: `L2_engineering_validated` / `candidate`
- provides: registered calculator identity/version checks, explicit ASE BFGS/LBFGS/FIRE preoptimization, and deterministic candidate score ranking
- downstream_usability: local preconditioning and screening only; output must be re-evaluated by the approved VASP path
- mock_dry_run_debt: no persistent calculator/model-weight registry, CHGNet/MACE/MatGL adapters, pyxtal/ASE-GA search generation, VASP re-evaluation, or independent scientific validation
- evidence: `TEST-0805`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/optimization.py`
- decision: keep as candidate and block promotion until calculator provenance and VASP evidence are bound

### TASK-0220 bounded pyxtal crystal search

- capability_id: `capability.vasp.bounded_crystal_search_candidates`
- maturity: `L2_engineering_validated` / `candidate`
- provides: seeded, bounded pyxtal crystal candidates with composition/space-group validation, StructureMatcher deduplication, and decision/hash binding
- downstream_usability: search candidate input to calculator preoptimization only; no stability, energy ranking, VASP evidence, or claim release
- mock_dry_run_debt: no production search policy, persistent candidate store, calculator/weight provenance, VASP re-evaluation, or independent scientific validation; pyxtal `pkg_resources` deprecation remains
- evidence: `TEST-0806`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/search.py`
- decision: keep as candidate and block promotion until downstream optimization and VASP evidence exist

### TASK-0229 remote MLIP result to VASP candidate bridge

- capability_id: `capability.vasp.remote_mlip_candidate_bridge`
- maturity: `L2_engineering_validated` / `candidate`
- provides: versioned `yzw_mlip_relax.v1` summary parsing, project-confined ASE `extxyz` input/output readback, atom order/cell/input-coordinate identity checks, model/weight provenance, readback hashes, and a VASP MCP import entrypoint
- downstream_usability: imported MLIP structure can be ranked or passed to strict VASP input rendering only after a complete decision context is attached; unbound assist records remain engineering prescreen candidates
- mock_dry_run_debt: no live transfer in this slice, no fresh VASP authority/preflight, no final-input approval, no scheduler execution, no DFT convergence/qualification, no persistent claim evidence, and no production promotion
- evidence: `TEST-0854`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/preoptimization.py`, `tools/mcp/servers/vasp_modeling_tools.py`
- decision: keep as candidate; preserve the cluster as the only MLIP runtime and require strict authority/input gates before VASP reevaluation

### TASK-0221 pymatgen defect generator integration

- capability_id: `capability.vasp.pymatgen_defect_geometry_generation`
- maturity: `L2_engineering_validated` / `candidate`
- provides: official vacancy/substitution geometry generators with versioned algorithm metadata and a controlled optional-dependency fallback
- downstream_usability: defect candidate input to formation-energy and VASP workflows only; no charged-defect or energetic claim
- mock_dry_run_debt: no charge-state generation policy, chemical-potential stability, correction validation, finite-size convergence, persistent evidence, or authorized backend energies
- evidence: `TEST-0807`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/defects.py`
- decision: keep as candidate and block promotion until formation-energy evidence gates close

### TASK-0223 phonopy force-set analysis and phonon thermodynamic candidates

- capability_id: `capability.vasp.phonon_force_set_analysis`
- maturity: `L2_engineering_validated` / `candidate`
- provides: decision-bound phonopy force-set shape validation, force-constant construction, q-point/weight-preserving mesh frequencies, explicit imaginary-mode counting, and unit-labeled thermal-property candidates
- downstream_usability: analysis input to later evidence assembly only; not a stability decision, converged phonon result, claim release, or production dependency
- mock_dry_run_debt: no authorized VASP force artifacts, force/displacement/q-mesh convergence, ASR/non-analytic correction review, uncertainty, persistent evidence store, or independent scientific review
- evidence: `TEST-0809`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/phonon.py`
- decision: keep as candidate and block promotion until real force evidence and phonon qualification gates close

### TASK-0224 pymatgen elastic stress-strain fitting candidates

- capability_id: `capability.vasp.elastic_stress_strain_analysis`
- maturity: `L2_engineering_validated` / `candidate`
- provides: decision-bound independent-strain and symmetric-stress validation, pymatgen Voigt stiffness fitting, unit-labeled bulk/shear/Young modulus candidates, fit RMSE, and deterministic input hash
- downstream_usability: analysis input to later evidence assembly only; not an elastic tensor qualification, Born stability decision, claim release, or production dependency
- mock_dry_run_debt: no authorized VASP stress artifacts, strain/volume convergence, uncertainty, Born stability policy, persistent evidence store, or independent scientific review
- evidence: `TEST-0810`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/elastic.py`
- decision: keep as candidate and block promotion until real stress evidence and elastic qualification gates close

### TASK-0225 adsorption collision gates and surface-area coverage metadata

- capability_id: `capability.vasp.adsorption_geometry_collision_screen`
- maturity: `L2_engineering_validated` / `candidate`
- provides: decision-bound pymatgen adsorption placement with periodic minimum-distance rejection and surface-area/site-count/adsorbates-per-nm2 metadata for bounded coverage candidates
- downstream_usability: collision-screened geometry input to preoptimization only; not orientation, relaxation, adsorption-energy, coverage-thermodynamics, claim-release, or production evidence
- mock_dry_run_debt: no conformer/orientation search, reconstruction policy, VASP relaxation/energy artifacts, thermodynamic reference states, persistent evidence store, or independent review
- evidence: `TEST-0811`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/adsorption.py`
- decision: keep as candidate and block promotion until relaxation and thermodynamic evidence gates close

### TASK-0226 explicit defect charge-state candidate enumeration

- capability_id: `capability.vasp.defect_charge_state_candidates`
- maturity: `L2_engineering_validated` / `candidate`
- provides: bounded, duplicate-free charge-state expansion for vacancy/substitution geometry candidates with deterministic charge-labelled IDs and metadata
- downstream_usability: charged-defect candidate input to formation-energy preparation only; no charged energy or qualification claim
- mock_dry_run_debt: no Fermi/VBM authority, chemical-potential phase stability, finite-size/electrostatic correction validation, charged VASP evidence, persistent evidence store, or independent scientific review
- evidence: `TEST-0812`, `packages/chem_compute_vasp/src/chem_compute_vasp/modeling/defects.py`
- decision: keep as candidate and block promotion until charged-defect evidence gates close

## VASP AIMD温度历史观察 / TASK-0333 / 2026-10-27

`capability.vasp.outcar_observation` 与 `capability.ops.research_workbench_projection` 增加受限 AIMD 温度观察：当前源码从 OUTCAR 流式提取明确 `T=`/`temperature T=`，保留出现顺序、有限 Kelvin 值、解析版本和来源 SHA-256；工作台以来源绑定的 `convergence_curve`、`K`、`preliminary` 形式展示，并在来源变化、无效记录或空快照时 fail-closed 清空旧曲线。TEST-0934 通过 60 项受影响回归及静态/契约检查。

能力仍保持 `candidate` / `engineering_validation_only`。温度曲线不表示恒温器设置正确、热平衡完成、采样充分、热力学收敛、科学资格、claim release 或生产晋升；真实 AIMD、统计采样和科学资格需要独立门禁与证据。

### capability.cli.plugin_inventory

- title: Built-in plugin inventory and inspect CLI
- maturity: `L2_engineering_validated` / `candidate`
- owner_package: `chem_compute_campaign`, `chem_compute_cli`
- provides: cross-engine `PluginRegistry` assembly for the four current built-in engines; text-compatible `plugin list`; versioned JSON inventory and single/all-plugin inspect with engine ID, family, local contract probe capabilities, scope, and qualification ceiling
- downstream_usability: Codex/local automation can discover registered built-in plugin contracts and choose a later route; output is read-only metadata and cannot authorize or dispatch work
- evidence: `TEST-0935`, `packages/chem_compute_campaign/src/chem_compute_campaign/plugin_inventory.py`, `packages/chem_compute_cli/src/chem_compute_cli/main.py`, `packages/chem_compute_cli/tests/test_plugin_inventory_cli.py`
- mock_dry_run_debt: no external executable detection, runner registry, authorization admission, persistent state, scientific qualification, claim release, dynamic entry-point installation, or production operations
- decision: keep as candidate / engineering_validation_only; do not treat registry registration or local probe success as execution or scientific readiness

## TASK-0335 / INIT-0442 / 2026-10-27

- `capability.campaign.queue_observation_sink`: candidate，engineering_validation_only；可在 queue submit/poll/reconcile 后发出版本化、脱敏快照。
- `capability.ops.workbench_result_projection`: candidate，engineering_validation_only；可校验 queue 快照并原子重建 project-local derived projection，保留状态、run/evidence 引用、阻塞和固定下一步。
- 下游边界：不把 projection 视为 authority，不替代 runner/持久 queue、科学解析、资格门、claim release、共享事件流或生产晋升。
## TASK-0336 / INIT-0443 / 2026-10-27

Campaign 队列编排的本地候选能力新增原子 ready-task claim：跨 SQLite 实例只有一个 claim winner，第二个编排器可解释地跳过 runner；runner 失败可释放 claim，成功绑定真实 `run_id`，重启对账保留未决 claim 并 fail-closed。成熟度仍为 `engineering_validated` / `candidate`，没有改变科学资格、claim release 或生产状态。共享 PostgreSQL 实例、分布式接管、外部 runner 幂等和生产运维仍是后续前置条件。

## TASK-0337 / INIT-0444 / 2026-10-27

- `capability.ops.workbench_result_projection`：新增向后兼容的统一 `result_state`，贯穿 project operation、campaign queue observation、authority rebuild、merge、report manifest 和前端状态栏；状态优先表达运行观察、需复核、未收敛、失败、取消，再表达工程/内部资格上限。
- 能力保持 `candidate` / `engineering_validation_only`。投影不会解析原始科学输出、选择方法、改变 authority、自动提升 qualification、执行 claim/release 或宣称 scientific success；共享实时事件流、生产持久化、通用科学资格和生产晋升仍开放。
