# Production Gap Ledger
## TASK-0326 TaskCenter authority chain 调用方易漏写 / 2026-10-27

已关闭受限工程断点：新增显式本地 P0 顺序入口，统一写入并返回 TaskCenter admission、StateTransition、StateExplanation 和 authority snapshot，跨新实例可恢复；缺失持久 ResearchDecisionPackage、中间写失败或 revision 冲突均 fail-closed。TEST-0927 通过 25 项 ops authority/TaskCenter 回归和 61 项 TaskCenter/campaign/MCP 相关选择器及静态/契约检查。

仍开放：跨记录原子事务、共享多用户/跨机器 authority、备份/灾备、授权消费、调度/runner 接管、科学资格、claim release 和生产晋升；本批不执行真实计算、远端动作或自动调度。

## TASK-0325 TaskCenter admission 未持久化却显示可调度 / 2026-10-27

已关闭受限状态解释断点：纯 TaskCenter admission 现在返回 `persistence_pending`，固定要求调用现有 `PersistentTaskAuthority.write_task_center_admission()`，不再把内存结果显示为 `ready_to_dispatch`，也不再指向不存在的 persistence slice。TEST-0926 通过 57 项相关回归及静态/契约检查。

仍开放：admission 自动写 authority、授权消费、调度/runner 接管、共享多用户协调、跨机器一致性、科学资格、claim release 和生产晋升；本批不产生持久副作用。

## TASK-0324 ResearchPlanStore 计划内容可被篡改后继续读取 / 2026-10-27

已关闭新写入 project-local 计划的受限完整性断点：`research_plan.v2` 记录使用 `plan_storage_sha256` 绑定脱敏后的完整 payload、schema、元数据和回执；普通字段、回执或摘要被修改时，读取和列表发现均 fail-closed。TEST-0925 通过 20 项计划存储回归、54 项相关入口回归及静态/契约检查。

仍开放：旧 v1/legacy 记录的无损升级与字节完整性、共享生产权威、备份/灾备、跨机器一致性、签名信任根、调度接管、科学资格、claim release 和生产晋升；本批不执行计算、远端动作或自动迁移。

## TASK-0323 campaign checkpoint 列表可能展示损坏文件 / 2026-10-27

已关闭受限持久读取断点：`list_checkpoints()` 现在复用恢复路径的 envelope、SHA-256、payload 模型和 checkpoint ID/文件名映射校验；篡改、缺失字段、坏 payload 或身份漂移均 fail-closed，不会进入可用 checkpoint 列表。TEST-0924 通过 13 项 fault recovery 回归及静态/契约检查。

仍开放：共享生产存储与备份、跨机器/多用户权威、原子替换和灾备恢复、调度接管/自动恢复、科学资格、claim release 和生产晋升；本批不执行恢复、重试、远端动作或真实计算。

## TASK-0322 同一计算身份的来源漂移仍可能显示旧图 / 2026-10-27

已关闭受限工作台断点：输入或分析输入摘要身份变化会标为 stale 并保留固定复核原因；状态刷新和跨进程 authority rebuild 保留标记；新分析明确绑定当前身份后可恢复，历史版本不会重复触发。TEST-0923 通过 69 项相关回归及静态/契约检查。

仍开放：输入/分析来源的共享不可变版本服务、真实跨机器/多用户权威、方法与参考态等价性、自动重算、科学资格、claim release 和生产晋升。


## TASK-0320 跨进程任务失败解释恢复 / 2026-10-27

已关闭受限恢复断点：daily task authority 保存安全白名单失败解释，工作台可在新进程从权威记录恢复 blockers、warnings、next actions、资格上限和固定诊断观察，并保持 `needs_attention` 与人工介入边界。TEST-0922 通过76项核心/ops回归及静态/契约检查。

仍开放：真实远程日志与调度作业绑定、重启接管/恢复执行、共享生产 authority、科学资格、claim release 和生产晋升；本批不重新解析日志、不触发重试、不执行真实计算或远端动作。

## TASK-0319 科研入口失败与继续边界缺少统一解释 / 2026-10-27

已关闭受限接口解释断点：计划缺失、继续令牌失效、不可继续回执和最终保存失败现在保留计划身份、失败原因、阶段/分支事实、人工介入边界、科学资格上限和 `resume_token=null`；保存失败仍明确 `side_effects_executed=true`，禁止把不确定提交当作未提交。TEST-0921 通过25项新增/相关恢复回归、268项科研入口与路由回归、Ruff/format/compile 和仓库契约检查。

仍开放：真实调度状态对账、跨进程执行接管、后台自治、工作台自动投影回接、科学方法/参数资格、claim release 和生产晋升仍需独立任务；本批没有执行真实计算或远端动作。

## TASK-0318 科研入口信息不足时缺少顶层下一步 / 2026-10-27

已关闭受限接口解释断点：非执行科研入口现在返回持久 `plan_id`、`planning_status`、`execution_skipped_reason` 和 `next_action`；`needs_information` 保留 `information_requests`、完整候选路线和持久计划，同时明确零项目工具调用且不发放 `resume_token`。TEST-0920 通过30项相关源码回归、静态/契约检查和外部源码复现。

仍开放：补充信息后的重新规划仍由新入口调用完成；未接通路线不因此获得执行能力，科学方法/参数/授权、后台自治、工作台展示、科学资格和生产晋升仍需独立任务。

## TASK-0317 工作台首屏演示数据可能被误认为真实结果 / 2026-10-27

已关闭受限展示风险：工作台首屏不再植入演示任务、结构、自由能、数值或图形；没有真实投影时显示 `unavailable`，真实旧快照断连时只保留旧数据并标记 `stale`。TEST-0919 通过35项前端回归、语法/契约检查和无投影Chrome回放。

仍开放：真实投影服务的长期可用性、多用户共享权威、科学资格、生产报告发布、自动科研路线与总系统完成；本批不改变 schema/EventSource，不执行计算或远端动作。

## TASK-0316 电子历史在首个离子汇总前不可见 / 2026-10-27

已关闭受限展示断点：OSZICAR电子迭代现在可在首个离子汇总出现前进入既有分析、工作台和独立报告；`E` 与带符号 `dE/d eps` 保留来源、解析版本和原始N，循环/步号边界、容量限制、不可用和新快照清空均有明确行为。TEST-0918通过公开60循环/310条、集群40条、XML交叉核对、当前源码恢复和浏览器精确数据检查。

仍开放：电子/离子/力科学收敛资格、完整力与电子历史、AIMD `T=`、多来源比较、更多物理量自动路线及通用VASP/生产能力。电子图不改变状态机或科学门禁；本批无新计算、远端写入或生产晋升。

## TASK-0315 多观察误阻塞与离子步曲线缺失 / 2026-10-27

已关闭受限断点：同次VASP DOS+收敛不再当不支持的独立多目标阻塞，复用原联合facade一次分析；OSZICAR离子F及汇总d E通过固定科研图/来源/报告可见。TEST-0917验证真实同次远端只读收回、独立60步输出、逐点oracle、新进程防重、任务筛选/缩放/精确JSON和CSV；未拼不同计算，未把真实电子未收敛当成功。

仍开放：多来源比较与任意多物理量自动路线、完整电子/力历史、AIMD T=格式、方法/知识判断和完整自动科研闭环。仅显示末128条F=记录、完整解析保留；曲线不是收敛/科学资格。无新计算/远端写入/生产晋升，整体审计未完成。

## TASK-0314 独立报告只有结构原文 / 2026-10-27

已关闭此展示断点：官方固定3Dmol、来源/hash/完整许可随在线和独立HTML/便携payload共用，不依赖CDN；TEST-0916通过真实归档分子/周期结构的选择、任务/版本筛选、旋转/缩放、严格CSP及无外部脚本的loopback预览。不是原始文件备份，不提升结构收敛/科学/生产资格；WebGL前提、file协议/物理断网未实测范围明确保留。在线Plotly原CDN不在本批变化范围，独立报告仍内嵌Plotly。

TASK-0288/0313所列离线三维未打包限制由本批解除；多输出比较/自动多物理量、更多后处理、科研方法知识和完整可恢复自动科研闭环继续开放，不能将本批完成当成总目标完成。

## TASK-0313 已有结果仍被要求准备新任务 / 2026-10-27

已关闭受限入口断点：现有VASP/Gaussian结果分析可由科研目标自动衔接到一次现有工具，本地不再要求结构、输入或CPU预算；TEST-0915验证本地真实归档输出和远端隔离副本的实际只读收回、哈希、新进程防重及科研图/报告。新计算和独立物理目标不会被单次解析冒充完成。

仍开放：多输出比较/多物理量的自动完整路线、更多量化后处理和正式科学资格；相同完成请求复用保存快照，源变化需Codex发起新分析。当时独立HTML未打包3D查看器的缺口，已由后续TASK-0314/TEST-0916关闭；该后续证据限于自包含报告展示。总目标未完成，无通用生产晋升。

## TASK-0312 MSD拟合不可追溯 / 2026-10-27

已补齐从完整原始XVG到显式SciPy区间回归、单位换算候选、残差/log-log固定科研图和中文报告/身份/恢复的窄能力；TEST-0914的真实已收回短轨迹显示高R²但幂指数近2，不冒充扩散结果。直接工具不再使用无单位/默认3D/全段隐含拟合。GROMACS2025.4原生sub-ps拟合NaN显式保留为诊断，独立方法不冒充上游D。

上述工程缺口关闭；正式扩散线性区/相关协方差及置信区间/平衡与重复采样/有限尺寸/其他轨迹物理量仍开放，全程序和通用MD生产未完成。此次只分析既有字节，无新远端命令或模拟，不抹除前序真实执行边界。

## TASK-0311 真实 MSD 上游兼容性 / 2026-10-27

默认已有轨迹MSD规划、显式方法、固定科研图与报告已实现，原裸MSD不再用隐含拟合默认值。真实现有后端GROMACS2022.2暴露上游时间取整/lag分组错误；旧版在生成结果前明确拒绝，防止崩溃或错误曲线冒充可用能力。源码与本机隔离稳定2025.4数值/独立坐标验证不能证明当前集群MSD已可用。

2026-10-27续验：TEST-0913已在项目内隔离稳定2025.4远端环境完成单一科研入口执行、哈希收回、独立7点核对、科研图/报告和跨新进程防重；TASK-0311完成，前述远端工程闭环缺口关闭，执行设计外存删除。仍开放：扩散线性区、采样科学资格、分子质心/二维/动态选择、其他专用物理量和通用生产能力；此次不晋升科学/通用MD成熟度。支持的环境仍需存在于项目范围内，程序不改集群共享安装。

## TASK-0310 计数伪采样合格 / 2026-10-27

TASK-0308/0309指出的“正式采样门禁仅凭帧数/重复数即PASS”误判已修复（TEST-0911）：移除通用数量阈值，真实与重复真实摘要明确尚未评估；无效计数/非有限时间不被转换洗掉，手填PASS或接受/发布上限也不能取得科学资格。日常计算、曲线和条件诊断不因此被阻断。

这只关闭错误判定，不关闭真正采样评价缺口：仍需绑定实际观测数据、目标物理量、版本方法的平稳性、慢模、相关性、误差与重复一致性评价。任意科研问题到方法/模型、其他专用分析和全程序资格继续开放，无完整GAP行关闭或科学晋升。

## TASK-0309 已有能量输出默认选路 / 2026-10-27

上一TASK-0308中“分析已有energy却要求新模拟TPR”的窄障碍已由TEST-0910关闭：默认科研请求无手写steps/materials/TPR可实际分析既有EDR并显示曲线/诚实诊断，新进程不重算；明确新模拟仍执行模拟链，复合科研需求不被吞掉。不是任意自然语言理解、自动科学方法选择或全程序GAP关闭。

仍开放：正式采样资格数量即PASS、平稳性/重复一致性/慢模、MSD默认已有输出入口、自动建模与方法判断、跨项目资源和后台自治。MD与全程序生产资格未晋升。

## TASK-0308 能量的实际采样诊断 / 2026-10-27

原审计“只有数量字段, 还没有真正计算时间相关性”的缺口已在现有GROMACS energy单标量列上局部补齐: 完整原始序列的相关性因子/有效样本/修正SEM和条件分块区间进入固定科研图、报告与分析版本, 不借绘图抽稀数据（TEST-0909）。过短等不适用数据保持不可估。

仍开放且不能被此任务覆盖: 正式build_sampling_qualification_gate的帧数/重复数即PASS问题; 仅描述分析已有energy时默认规划索要TPR; 平稳性/独立重复/长时间慢模/跨observable统计、轨迹建模和全程序生产资格。本批真实11点只验收不适用分支, AR1/IID为明确统计验证而非MD科学结果。无完整GAP行关闭或科学晋升。


## TASK-0307 分析输入来源 / 2026-10-27

已有GROMACS energy/MSD/RDF的实际源文件、所需TPR和可选索引现在与方法参数、已校验收回输出共同绑定，并在持久任务记录和固定工作台/报告可查（TEST-0908）。输入变化或记录不完整不能产生新的已绑定分析；旧图及现场保留。此前“只有输出字节核验、缺分析输入身份”的窄缺口已补齐。

前后身份一致不是不可变快照，也不证明轨迹所属作业、统计收敛或科学用途；通用MD生产、其他专用分析、任意科研问题到方法/模型、跨项目资源协调、后台自治及全程序资格继续开放，不关闭任何完整GAP行或总目标。


## TASK-0300 分子到 Gaussian 输入交接 / 2026-10-27

原审计中“只有建模或已有输入，缺自动生成/上传”的Gaussian日常分支已局部补齐：SMILES/XYZ/MOL/SDF进入科研自动链，显式方法/电荷/自旋/频率条件、新目录独占写、输入身份和跨进程恢复有TEST-0901及真实43775支持。1G格式拒绝与预检身份缺项在真实尝试中发现并修复，失败证据保留。TASK-0299原4项预检/范围夹具失败已在后续9f43a803关闭，本轮结构回归重测通过。

不关闭整个结构/科学决策/全生产GAP：任意问题到可靠方法和分子身份、自旋/参考态选择、全局/多片段建模、专用输入族、其他引擎的对应闭环、后台持续推进、完整科学资格及其他历史失败仍须继续。本轮无科学或生产成熟度晋升。


## TASK-0299 分子初始结构准备 / 2026-10-27

已修复生成参数/格式无效、优化丢失原几何和力场失败伪0能量，增加明确拓扑、同力场收敛筛选与防覆盖（TEST-0900）；缺RDKit与Packmol已在外部环境补齐，不以依赖不足遗留失败。较广检查剩余4项在独立HEAD复现：3项快照预检被local_output_exists误拦、1项旧builder夹具输出范围不匹配，后续需修复/验证，不关闭相关整项GAP。任意问题到方法/分子身份/建模、Gaussian输入生成上传、其他结构检查和完整科学资格继续开放。

## TASK-0298 真实日志条件进入结果展示 / 2026-10-27

Gaussian日常解析丢失方法/温压/热化学观察的缺口得到局部补齐，单点热化学误报及D指数/缓冲类型/错误位置丢失已修复，真实日志与cclib和工作台/报告核对通过（TEST-0899）。这不是任意科研问题到方法/模型、热化学参考态校正、逐阶段完整科学资格或生产资格完成，不关闭整项GAP。较广测试中17项旧授权/目录/专门检查断言在独立HEAD源码同样失败，登记为后续测试/流程一致性修复，不因本批验收掩盖。

## TASK-0297 量化逐输入配置 / 2026-10-27

TASK-0296保留的多输入配置衔接缺口得到局部补齐：在同一计划中精确绑定各材料的已选设置、独立目录和资源等待，支持持久续接/失败隔离并防重投；TEST-0898及真实Gaussian43772/43773验证工程链路和各自工作台结果。科学参数仍由Codex明确选定，程序不凭问题文字猜测方法或参考态。任意问题到方法/建模、完整科学分析、其他引擎、跨项目全局资源协调、后台自治与全生产资格仍开放；不关闭任何完整GAP行或总目标。

## TASK-0296 量化自动链衔接 / 2026-10-27

科研入口自动VASP提交携带非法结构字段、VASP/Gaussian已选运行/输入/解析设置丢失，以及派生计划脱敏后的量化续接问题已局部补齐（TEST-0897）。真实Gaussian43771跨进程返回工作台；阶段完成、正常结束及解析成功都不构成科学接受。多输入独立配置分配、任意问题到方法/建模、完整科研工作流、其他引擎、后台自治和全生产资格仍开放；不关闭完整GAP行或总目标。

## TASK-0295 多项目展示入口 / 2026-10-27

同一页面只能连接一个项目的展示缺口已局部补齐：启动时显式指定最多32份投影，侧栏独立摘要与选中项目的图、任务、结构和报告隔离；故障/恢复及旧响应串入防护已通过当前源码本地真实文件与浏览器验证（TEST-0896）。文件清单仍由调用者明确组织，不自动发现或增加项目权威；跨项目资源调度、长期离线推进、多用户共享和全生产/科学资格保持开放，不关闭完整GAP行或全程序目标。

## TASK-0294 输出字节来源更新 / 2026-10-26

GAP-016中的输入/输出溯源展示得到局部补齐：VASP/Gaussian/MD解析字节与收集或显式本地导入清单绑定，状态/重启保持，图形/CSV/离线报告带准确输出身份；本次清单外残留或变化文件不能产生本次数字（TEST-0895）。已登记输入可显示但不构成远端参数生效或作业生成关系的证明。完整原始文件备份、方法适用/科学资格、权威发布及长期共享生产验证仍开放；不关闭任何完整GAP行或全程序目标。

## TASK-0292 quantum status visibility update / 2026-10-26

TEST-0893 closes the bounded interface gap where nested VASP/Gaussian scheduler query success could hide actual job states. Workbench and durable task state consume exact per-allocation observations; missing, conflicting and nonzero-completion evidence cannot release resources as successful completion. Confirmed single-job failures obtain bounded fixed-log symptoms; historical Gaussian jobs reuse accounting fallback. Old isolated jobs43599/43600/43601 and report/browser were verified. Full scientific acceptance, causal diagnosis, automatic recovery, other-engine coverage and shared production operations remain open. No GAP row is closed or promoted.

## TASK-0291 bounded failure visibility update / 2026-10-26

TEST-0892 closes the bounded gap where successful status queries masked failed GROMACS jobs in the workbench. Confirmed failure now obtains confined byte-limited log observations and fixed symptom/next-step notes; source read-only jobs43762/43763 and browser were verified. Detailed log adapter remains GROMACS-only, directory logs are not independently bound to the scheduler job, root-cause confirmation/automatic recovery/all-engine science and production operation remain open. No GAP row is closed or promoted by this update.

## TASK-0289 多输入工程链更新 / 2026-10-26

多个已准备 MD 输入现在可以在不同子目录内自动分为子任务、限制计划内并发并跨进程继续，逐项回收/分析/展示已用真实作业 43756–43758 验证（TEST-0890）。不再将“任何多输入都无法自动推进”列为现状；任务失败后的独立分支继续、输入自动建模/搬运、跨计划统一资源协调、长期采样与生产资格仍开放。既有完整生产缺口行与总目标不关闭。

## TASK-0288 阶段报告使用链更新 / 2026-10-26

GAP-016 的“没有可稳定保存的用户审阅报告”已补齐为局部能力：当前项目投影可保存为离线 HTML，并保留图、数值、任务检查、来源标识与用途边界（TEST-0889）。这不关闭 GAP-016：完整方法与原始输入/输出绑定、权威证据存储、科学验证、正式报告发布、外部同行评审及持续生产验收仍开放。全程序目标保持进行中。

## TASK-0287 使用链更新 / 2026-10-26

已准备的单 GROMACS 输入现可从科研问题入口进入实际准备/提交/等待/新进程续接/回收和显式分析，TEST-0888 的作业 43755 已回到工作台。该受限工程链不再作为完全未接通缺口；MD 自动体系建模、长采样/统计、多个输入目录分配、跨引擎方法判断、通用后台服务与共享生产权威等既有缺口仍开放，未据此关闭任何完整生产能力行。

## Purpose

This ledger separates design coverage from production completion. `PLAN-B001` through `PLAN-B016` are historical implementation and audit evidence, but they do not prove the Research OS is production-complete. The first human-curated system-completion queue closed in `INIT-0285`; remaining open production gaps are now claimable through `AGENT_PRODUCTION_PROMOTION_QUEUE.md` / `AGENT_PRODUCTION_PROMOTION_QUEUE.json`.

## Design

| Gap ID | Capability package | Owner | Current maturity | Missing production behavior | Next SYS task / promotion task | Status |
|---|---|---|---|---|---|---|
| GAP-001 | Production authoritative models and schema governance | `chem_compute_core` | local implementation plus contract evidence from `PLAN-B001` and `PLAN-B005` | Complete model coverage, schema version registry, authoritative reference graph validation, and projection-safe serialization. | `SYS-T0005` to `SYS-T0008` | closed by `INIT-0209` |
| GAP-002 | Authorization and side-effect gate enforcement | `chem_compute_core`, `chem_compute_ops` | integration-validated candidate ticket enforcement and content-addressed authorization receipts from `PROM-T0001` to `PROM-T0004`; `PROM-T0004` explicitly did not promote dependable-upstream use | Add persistent/tamper-verifiable receipt storage, signed or authority-backed authorization decisions, CLI pre-runner refusal convergence, developer MCP ticket/receipt convergence, promoted real runner transport, manual-takeover execution, and rollback/recovery integration before authorization can be a dependable production upstream. | `PROM-T0001` to `PROM-T0004` completed; remaining blockers continue through durable evidence/store, runner transport, and CLI/API promotion tasks | open; not promoted in `INIT-0291` |
| GAP-003 | Durable artifact, provenance, and evidence packages | `chem_compute_core`, `chem_compute_ops` | `PROM-T0005` provides the versioned authorized local artifact-store adapter; `PROM-T0006` adds persisted provenance/result lineage; `PROM-T0007` adds the versioned provenance-bound evidence document/store; `PROM-T0008` persists the trusted four-engine smoke backfill; `PROM-T0026` adds the credential-free retained S3/MinIO profile and official-boto3 adapter with isolated real version/checksum/retention/refusal/exact-rollback evidence, preserved v1 failure, and clean v2 acceptance | Qualify shared verified-TLS S3/MinIO with least privilege, HA/replication, backup/restore, durable authorization/provenance authority, production migration, and operations. Local immutable/backfill evidence plus one loopback MinIO lifecycle are not shared-production readiness. | `PROM-T0027`, then `PROM-T0028` promotion review; shared production operations remain a blocker if not proven there | open; local persistence/backfill completed in `INIT-0292` to `INIT-0295` and isolated retained S3/MinIO reached L5 candidate in `INIT-0313`, with no claim release or production promotion |
| GAP-004 | Event bus, queue, lifecycle replay, and recovery state | `chem_compute_ops` | `PROM-T0009` provides versioned durable transport, `PROM-T0010` provides authorization-gated direct-read replay, `PROM-T0011` provides hash-bound recovery reconstruction and resume-only reentry, and `PROM-T0012` adds the ops-owned authorization-gated durable pull consumer. The final v3 local run proved refusal before connect, exact consumer configuration, external effect-receipt readback before ACK, NAK/redelivery, restart deduplication, bounded shutdown, least-privilege ACLs, and exact adapter-owned rollback. | Add a production durable idempotency/effect-receipt store, authoritative-state reconciliation, shared TLS/HA broker deployment and operations, actual authorized recovery dispatch, and corresponding dependable-upstream promotion evidence. Local loopback consumer evidence remains transport/effect handling only and is not shared-production readiness, authoritative state, recovery execution, or scientific success. | `PROM-T0012` completed; remaining blockers require a future GAP-004 promotion slice after shared runner/storage integration in `PROM-P006` and `PROM-P007` | open; local transport, replay, recovery reconstruction, and consumer slices completed in `INIT-0296` to `INIT-0299`; dependable-upstream promotion denied with explicit blockers |
| GAP-005 | Research decision package to TaskGraph mainline | `chem_compute_campaign`, `chem_compute_knowledge` | `PROM-T0013` provides provenance-bound intake/scoring, `PROM-T0014` provides explicit scientific decisions, `PROM-T0015` provides `chem_compute_campaign.research_decision_task_graph.v1`, and `PROM-T0016-001` promotes only the deterministic typed compiler/admission behavior for internal downstream implementation and preflight use | This scoped mainline gap is complete. Live/durable source and policy authority, approved scientific decisions, persistent TaskGraph/TaskCenter services, final-input approval, authorized engine validation, claim release, and production readiness remain explicitly outside this promotion and continue under their owner gaps and later promotion records. | completed through `PROM-T0016` | closed by `INIT-0303`; internal compiler/admission contract only, with no scientific, execution, claim-release, or production promotion |
| GAP-006 | Literature/source retrieval, quality gate, and claim binding | `chem_compute_lit`, `chem_compute_knowledge` | local source-quality and draft-claim evidence from `PLAN-B002` and `PLAN-B003` | Add real or recorded-fixture source retrieval, citation/evidence persistence, rejection policy, and claim binding. | `SYS-T0025` to `SYS-T0028` | closed by `INIT-0229` |
| GAP-007 | Structure preparation, conversion, reference states, and units | `chem_compute_core` | common contracts from `PLAN-B006`; `PROM-T0017` adopts the locked lazy pymatgen/RDKit/ASE/Pint path; `PROM-T0018` adds `chem_compute_core.structure_scientific_validation.v1`; `PROM-T0019` adds hash-bound positive H2 job `41472` and incomplete-job `41300` reference-state fixtures with enforced evidence ceilings; `PROM-T0020` adds `chem_compute_core.final_input_approval.v1`, complete-decision VASP/Gaussian submit preflights, candidate-owned canonical/coordinate/method bindings, MD system+protocol hashing, ML frozen-dataset retention, and shared VASP/Gaussian/MD/ML consumption gates. | Bounded v1 acceptance is satisfied: cross-engine input candidates cannot be approved without candidate ref/content SHA-256, candidate-owned structure/method refs, typed conversion, topology, units, reference-state, reconstructed method-engine/digest, calibration, explicit research-decision refs, and all four passing shared gates; same-ID structure/method/dataset mutation and cross-engine method relabeling fail. Broader calibration, authoritative ref resolution/persistence, materialized file-byte equality, actual input materialization, engine qualification, and scientific correctness remain under storage and engine production gaps. | `PROM-T0017` to `PROM-T0020` | closed in `INIT-0307` at `fixture_validated` / `candidate` contract scope; no dependable-upstream, scientific-production, final-materialization, claim-release, or capability promotion claim |
| GAP-008 | Production remote runner abstraction | `chem_compute_core`, `chem_compute_ops` | v1 shared `RunnerPort`; frozen exact SSH/Slurm profile/OpenSSH binding; ticket-first scope defenses and no engine bypass; local coherent lifecycle/failure refs; authorized current-source completion job `41482` and owned-cancelled job `41483` on idle `cn8`; logs, six hashes, 19 receipts, rich accounting, execution JSONL, manifest sha256 `48214347b99364b0b651a48789766efd8a5c0b1f9945645d7cf9e0ca6b7ec4dc`; bounded internal promotion `PROM-T0024-001` for exact-profile submit/poll/log/checksum/owned-cancel actions. | Bounded runner transport gap is closed. Persistent cross-process run/receipt authority, restart takeover, byte staging/transfer/storage, recovery dispatch, credential lifecycle, multi-cluster/sustained operation, engine science, artifact/claim release, and production deployment remain explicit downstream task preconditions and are not silently absorbed into this capability. | none; downstream `PROM-P007` to `PROM-P014` retain their own gates | closed by `INIT-0311`; internally promoted transport only, no production or scientific promotion |
| GAP-009 | VASP production chain | `chem_compute_vasp` | `SYS-T0038` to `SYS-T0042` local engine chain; `SYS-T0079` remote smoke job `41299`; `PROM-T0029` authorized final-input materialization; `PROM-T0030` versioned product-evidence ceiling; `PROM-T0031` final current-source v7 job `41546` with exact source/materialized/remote hashes, Slurm `COMPLETED`/`0:0`, real parsing and qualification, ten durable readbacks, manifest sha256 `60a75551cc9de00dc2bb86c20a21a022e702223c61e5ea525048b24ae7d30dbd`, and audit sha256 `77131e8dab61cabc3a6ecd7b4e91f33ba2a8cb5af4a669c269c11573908850c7`; `PROM-T0032-001/002` bounded internal promotions for `IF-0157` and `IF-0158`. | The bounded exact-chain gap is closed for separately authorized internal two-atom Si `relax` materialization and evidence-composition mechanics. General VASP calibration, other systems/task families, NEB barriers, shared persistent authority/stores, production isolation, restart/recovery, sustained monitoring, scientific success, claims, external release, and `promoted_production` remain explicit independent preconditions and cannot cite this closure as evidence. | none; later campaign, NEB, production-state, monitoring, science, and release tasks retain independent hard gates | closed by `INIT-0348`; exact Si-relax chain only at `promoted_internal` / `internal`, with no general scientific or production promotion |
| GAP-010 | Gaussian production chain | `chem_compute_gaussian` | `SYS-T0043` audit, `SYS-T0044` explicit in-memory GJF renderer, `SYS-T0045` no-dispatch runner handoff, `SYS-T0046` artifact-bound fixture parsing/thermochemistry boundary, `SYS-T0047` review-only fixture recovery policy, `SYS-T0080` authorized remote H2 smoke job `41300` with collected/parsing/single-point gate/checkpoint evidence; `PROM-T0033` checkpoint postprocess candidate (`IF-0177`); `PROM-T0034` thermochemistry evidence package candidate; `PROM-T0035` authorized cluster qualification job `42953` with H2O Opt+Freq, normal termination, SSH/SLURM transport, complete artifact collection (7 files), parser integration ready, thermochemistry extraction validated, checkpoint evidence available, execution record `B:\Chem_Compute\evidence\prom-t0035-execution-record.json`. Engineering validation passed ✅ (Gaussian 16 execution, runner transport, artifact handling, parser readiness, evidence assembly). Production scientific use blocked ❌ (small basis 6-31G(d), single molecule fixture, no ensemble validation, no production basis sets, no parser integration tests, claim ceiling `internal_review`). | Extend to production-level basis sets (def2-TZVP or larger); implement ensemble validation (≥3 molecules covering different chemical spaces); add parser integration tests with real artifact replay; integrate durable artifact/provenance/evidence persistence; validate mechanism/TS/IRC qualification when needed; prove scientific correctness and repeatability before production readiness. | `PROM-T0033` to `PROM-T0036` | **partial_block**; engineering qualified (FIXTURE), production blocked; commits: de6afb3, f3a9328, 49845c9 |
| GAP-011 | MD production chain | `chem_compute_md` | Historical PROM-T0037–0040 engineering evidence retained. TASK-0269 / TEST-0882 adds current-source bounded daily Slurm job 43750 and hash-verified collection; TASK-0283 / TEST-0883 adds actual 11-point Potential XVG analysis, metadata-preserving workbench curve and browser snapshot updates; TASK-0306 / TEST-0907 adds actual normalized atom-pair RDF from an existing trajectory through a single research analysis step, verified collection, independent spherical-shell/density oracle and fixed workbench curve; no new simulation. | Historical PROM acceptance scope (1000 ps + 3 replicates), statistical trajectory qualification, other dedicated analyses and production persistence remain open; no universal threshold or scientific-profile change. | `PROM-T0037` to `PROM-T0040`; TASK-0269; TASK-0283; TASK-0306 | **partial_block**; bounded daily/plot engineering chain integration validated / candidate; no scientific promotion |
| GAP-012 | ML production chain | `chem_compute_ml` | `SYS-T0053` audit, `SYS-T0054` local dataset/feature freeze, `SYS-T0055` deterministic training/evaluation package, `SYS-T0056` registry/active-learning bridge, `SYS-T0057` review-only recovery policy, `SYS-T0082` authorized local scikit-learn training smoke, `PROM-T0041` model registry adapter, `PROM-T0042` external evaluation ingestion with 5 validation gates, and `PROM-T0043` authorized production training (3 models, deterministic hashes, contamination check passed) are implemented: frozen dataset refs, model artifact/feature/dataset/metric records, external evaluation with dataset provenance/contamination/generalization/calibration gates, real local model training evidence, MODEL_PREDICTION evidence level, INTERNAL_REVIEW claim ceiling, and complete execution manifest are available | Bounded internal promotion `PROM-T0044` granted `engineering_qualified` / `internal` status. Remaining blockers for production: durable PostgreSQL/S3/Qdrant persistence, production dataset/model qualification standards, claim release gates, cross-engine integration, active learning real closed-loop, independent experimental validation, operational support (versioning/rollback/monitoring/HA), and production promotion. | `PROM-T0041` to `PROM-T0044` | partial; dataset freeze closed in `INIT-0254`, training/evaluation package closed in `INIT-0255`, registry/active-learning bridge closed in `INIT-0256`, recovery policy closed in `INIT-0257`, authorized local training smoke added in `INIT-0281`, model registry adapter closed in `PROM-T0041`, external evaluation ingestion closed in `PROM-T0042`, authorized production training closed in `PROM-T0043`, bounded internal promotion granted in `PROM-T0044` with explicit production blockers; production-ready status requires persistence/qualification/release/integration/validation/operations |
| GAP-013 | Cross-engine campaign orchestration | `chem_compute_campaign` | PROM-T0045 提供队列消费者/运行器分发器协议和内存实现（8项测试通过）；PROM-T0046 提供 CampaignQueueOrchestrator 和端到端重放演示（VASP→Gaussian依赖链验证、任务生命周期、证据收集）；PROM-T0047 评估能力状态为 `engineering_validated` / `candidate`；TASK-0331 增加受限 SQLite 本地跨实例恢复、完整性拒绝和并发事务边界；TASK-0332 增加显式单 campaign/graph 重启对账、runner 当前事实读取和 evidence coverage fail-closed；TASK-0336 增加 ready-task 原子 claim、冲突 fail-closed、失败释放和未决 claim 重启处置 | 已完成工程验证（协议、内存实现、集成测试、端到端演示、本地 SQLite 恢复、显式重启对账和本地重复 dispatch 防护）。生产阻塞项仍包括：(1)共享 PostgreSQL/NATS 持久队列 (2)持久化运行器注册表 (3)分布式协调和接管 (4)共享故障恢复 (5)监控告警 (6)真实引擎运行器集成 (7)授权验证 (8)生产级负载测试 (9)外部 runner submit 幂等键与 claim 人工处置。SQLite 和重启对账只用于本地开发/单用户恢复，Campaign 队列编排仍不可用于生产环境。 | `PROM-T0045` 至 `PROM-T0047`、`TASK-0331`、`TASK-0332`、`TASK-0336` 已完成当前工程切片；后续需要共享持久化、分布式、故障恢复、监控和真实引擎集成 | **partial**; 工程验证扩展到本地持久恢复、显式重启对账和 claim 防重（candidate），生产阻塞（未晋升至 production）；提交: eebef98, 472f97c |
| GAP-014 | Durable storage profiles and migrations | `chem_compute_core`, `chem_compute_ops`, `chem_compute_knowledge` | versioned PostgreSQL, retained S3/MinIO, and Qdrant contracts/adapters; authorization-before-secret/client; isolated real migration/write/read/retention/rebuild/snapshot/rollback evidence; preserved PostgreSQL v1/v2, MinIO v1, and Qdrant v1/v2 failures; zero final container/listener/volume/credential residue; bounded internal promotions `PROM-T0028-001` to `PROM-T0028-003` for exact-profile, fresh-ticket downstream use. | Bounded adapter-readiness gap is closed. Shared verified TLS, least privilege/credential rotation, HA/failover/replication, pooling/load, backup/restore, monitoring, durable authorization/state/provenance authority, production migration/data, cross-store consistency/recovery, Qdrant embedding/semantic quality, artifact/claim release, and production operations remain explicit downstream task preconditions and are not silently absorbed into these capabilities. | none; downstream `PROM-P008` to `PROM-P014` retain their own materialization, real-compute, scientific, model, workflow, release, and production gates | closed by `INIT-0315`; PostgreSQL, retained S3/MinIO, and Qdrant are internally promoted exact-profile adapters only, with no shared-production, semantic-quality, scientific, claim-release, or production promotion |
| GAP-015 | Operator-facing CLI/API workflows | `chem_compute_cli`, cross-package | `PROM-T0048` to `PROM-T0050` verify the mission-to-evidence CLI surface, decision review, run observe/logs/collect/cancel, artifact and provenance inspection, claim review, campaign dry-run, projection, repair admission, and actionable denial guidance; status remains `integration_validated` / `candidate`. TASK-0334 adds registry-backed built-in plugin inventory and inspect metadata, still limited to local engineering discovery. | Production-ready Codex-led workflow still needs durable authority/state, direct integration with the promoted production runner profile, restart/recovery and manual-takeover coordination, and sustained end-to-end validation. The existing CLI capability uses local fake-runner scope; real runner access remains a separate route. | `PROM-T0048` to `PROM-T0050` completed as verification/blocking decisions; production readiness remains open | open; operator functions exist at candidate/internal-review scope, not as one dependable production workflow |
| GAP-016 | Reports, projections, wording, release decisions, and negative results | `chem_compute_ops`, `chem_compute_knowledge` | `PROM-T0051` to `PROM-T0052` verify release-decision models, evidence-level wording limits, negative-result routing, and report projection guards; status remains `integration_validated` / `candidate`. | Persistent report/evidence stores, external peer-review integration, production scientific validators, an authorized claim-release/publication path, and sustained end-to-end validation remain absent. Existing decisions explicitly block claim release and external publication. | `PROM-T0051` to `PROM-T0052` completed as verification/blocking decisions; production release remains open | open; internal report qualification exists, but no dependable scientific claim or external release workflow |
| GAP-017 | Production acceptance packs | cross-package | fixture evidence from `PLAN-B015`, audit evidence from `PLAN-B016`, selector-gap audit from `SYS-T0074`, focused selector tool from `SYS-T0075`, completed research-decision payload fixture library from `SYS-T0076`, and evidence-class policy from `SYS-T0077` | Add replayable fixture packs, end-to-end payload library, and regression selectors for every production chain. | `SYS-P019` for real validation | closed by `INIT-0276`; acceptance packs are local evidence only, with real-compute validation and promotion remaining under `GAP-018` and `GAP-019` |
| GAP-018 | Authorized real-compute validation wave | cross-package | `SYS-T0078` prepared VASP, Gaussian, MD, and ML authorization packets; `SYS-T0079` recorded actual VASP commands, retry failure, Slurm job `41299`, resource usage, collected artifact hashes, parser receipts, `vasp_acceptance_check=accepted`, and product-level family qualification blockers; `SYS-T0080` recorded actual Gaussian readiness/stage/submit/monitor/collect/parse/gate/checkpoint/record evidence for Slurm job `41300`; `SYS-T0081` recorded actual MD/GROMACS materialize/submit/monitor/collect/record evidence for jobs `41301`-`41305`; `SYS-T0082` recorded an authorized local ML training/evaluation run with model, metric, prediction, model-card candidate, runtime, and manifest hashes | No remaining validation-wave task in `SYS-P019`; keep all evidence below promotion until `SYS-P020` audits product refs, durable evidence packages, qualification gates, persistence, and promotion decisions. | `SYS-T0083` promotion-readiness audit | closed by `INIT-0281`; promotion and production-readiness gaps continue in `GAP-019` |
| GAP-019 | Capability promotion and production readiness closeout | cross-package | `SYS-T0083` audit, `SYS-T0084` bounded internal promotion, `SYS-T0085` production runbook, and `SYS-T0086` final plan/queue closeout are complete; the queue has no available or blocked tasks | No remaining task in the human-curated system-completion queue; keep non-promoted scientific-production and release surfaces bounded by the evidence ceilings until a future plan explicitly opens new production tasks. | none in `AGENT_SYSTEM_COMPLETION_QUEUE` | closed by `INIT-0285`; full system-completion queue closed, with scientific-production limitations still recorded |

## Execution Checklist

| Item | Action | Completion standard | Verification method | Status |
|---|---|---|---|---|
| SYS-P001-A | Inventory completed `PLAN-B001` through `PLAN-B016` evidence maturity. | Every completed batch has one maturity classification and stable evidence refs. | `TASK_LOG.md` maturity inventory cites `TEST-####` and `INIT-####` refs. | completed |
| SYS-P001-B | Record production gaps by capability package. | Each gap row lists owner, current maturity, missing production behavior, next SYS task, and status. | `tools/check_text_files.py docs/execution/PRODUCTION_GAP_LEDGER.md`. | completed |
| SYS-P001-C | Keep false-completion guard active. | Repository verifier requires the system completion plan, system queue, and production gap ledger while preserving `AGENT_EXECUTION_PLAN` as design coverage only. | `tools/verify_repo_contracts.py`. | completed |
| SYS-P001-D | Release the next production implementation windows. | `SYS-P002` and `SYS-P003` first tasks are available after `SYS-P001` completion. | `tools/check_structured_files.py docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json`. | completed |

## Acceptance Record

| Requirement | Evidence | Status |
|---|---|---|
| Completed `PLAN-B001` through `PLAN-B016` rows are classified by evidence maturity. | `TASK_LOG.md` section `SYS-P001 reality audit and production gap ledger`. | accepted |
| Production gaps separate system completion from design coverage closure. | This ledger maps `GAP-001` through `GAP-019` to `SYS-T0005` through `SYS-T0086`. | accepted |
| False completion is blocked by repository checks. | `tools/verify_repo_contracts.py` checks system completion artifacts and this ledger. | accepted |
| No production completion, real compute validation, or capability promotion is claimed by this audit. | All gap rows remain `open` and no row is classified as `real validation` or `promotion`. | accepted |
| Open production gaps have a next-stage promotion queue. | `AGENT_PRODUCTION_PROMOTION_QUEUE.json` maps every currently open gap to `PROM-T0001` through `PROM-T0052`, with hard gates for authorization, real compute, shared writes, scientific defaults, dependency adoption, claim release, and capability promotion. | accepted |

## TASK-0333 VASP AIMD温度观察 / 2026-10-27

已关闭受限工程展示缺口：OUTCAR 中明确的 `T=`/`temperature T=` 记录现在进入来源绑定的 VASP 分析结果和工作台曲线，支持中途快照、来源替换、无效值拒绝和空快照清空。TEST-0934 记录 60 项源码回归、静态检查和仓库契约通过。

仍开放：真实 AIMD 运行、恒温器正确性、热平衡、采样充分性、热力学收敛、温度统计/不确定度、科学资格、claim release、共享生产持久化和生产晋升。该切片不关闭任何通用 VASP 或整体科研系统 gap。

## TASK-0335 / INIT-0442 / 2026-10-27

- 已关闭的局部缺口：并行 campaign queue/runner 状态和 produced evidence 现在可通过可选 sink 自动进入 project-local workbench derived projection，减少重启后手工衔接。
- 仍开放的生产缺口：共享/权威任务持久化、真实 runner 接管、跨实例事件流、科学结果解析与资格、claim/release、恢复策略和生产就绪仍需独立任务与证据。

## TASK-0337 / INIT-0444 / 2026-10-27

- 已关闭的局部缺口：真实工作台投影现在使用统一 `result_state` 解释 operation、queue observation、authority rebuild、报告和前端状态，区分运行中观察、过期/需复核、未收敛、失败、取消、仅工程验证和内部审查。
- 仍开放：真实 runner/共享事件流、科学资格、claim/release、生产持久化、通用失败恢复和生产晋升；该切片只改派生展示语义，不关闭任何整体生产 gap。
