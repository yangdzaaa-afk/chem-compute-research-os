# Chem Compute Agent 与 MCP 实际使用问题及优化方案

## 文档状态

本文记录真实 Codex 会话、当前源码、外部协议与本轮验证。第十节列出源码实现、已验证入口和未验收项目。修复验收使用本地源码、测试替身和独立启动的 MCP 进程。作业 `44820` 的终态与回收产物另外作为指定历史任务的实机证据。作业号账本以用户补充核对为准，MatterSim 启动器故障为 `44814`（`cn8`），SevenNet 为 `44812`（`cn6`），旧记录中的 `44813` 仍是待复核编号。

2026-11-26 最新交付基线为提交 `c7c333624da78f14e4cf92103b520fbd2ccf78f3`：5.10 P0–P2 源码修复与聚焦测试已完成，隔离工程 smoke 已执行；第十节保留 MCP 公共入口限制、未完成的广计划项目及科学资格边界。

本文的目标是让 Chem Compute 的日常任务能够连续完成建模、输入修正、准备、提交、监控、回收和科学资格判断。方案沿用仓库已有任务记录、输入身份、提交防重放、作业接管和后台监控能力，改动集中在 Agent 的任务续接、工具发现与输入复用、预检一致性和历史作业衔接。

本版已经把原独立的“日常工作流减步修复方案”合并进来。后续执行者以本文为唯一执行计划，第二份独立计划不再作为交接入口。本文同时保留历史会话证据、源码核查、科学资格边界和面向日常操作的最短产品路径。

## 前置执行协议

### 代码读取必须采用组合路径

涉及源代码实现、调用关系、入口路由、影响范围或测试覆盖时，执行者必须结合两个开发 MCP 与 shell 读取源码。

- **Serena** 用于符号概览、声明、实现、引用、局部函数体和精确定位。
- **Code Review Graph** 用于调用者、被调用者、导入关系、测试覆盖、执行流和影响范围。
- **shell** 用于 `rg`、`sed`、`git diff`、配置、字符串、注释、文档、命令输出和 MCP 工具无法表达的原文上下文。

三者是分工关系。执行者不需要把同一个文件或函数用三套工具完整读取，也不需要把三路结果分别写成用户可见证据。先根据问题选择最小读取范围，再用另一工具补足缺失的关系或原文。代码关系问题优先查 Graph，符号和函数体优先查 Serena，纯文本和精确上下文优先用 shell。涉及产品实现的代码核查至少要让两个开发 MCP 都参与导航或交叉确认，shell 用于读取最终原文和 diff。

如果某个开发 MCP 因索引陈旧、仓库路径大小写、服务未连接或返回错误而不可用，执行者应继续使用另一个开发 MCP 与 shell 推进，不得把工具故障当作停止产品工作的理由。只有缺失的关系信息确实影响修改判断时，才把具体缺口记录为待复核项。纯 Markdown、配置、日志或用户明确要求的文本核对可以直接用 shell，不为形式调用代码 MCP。

读取结果用于快速定位和减少上下文，不要求生成额外审计报告。最终改动仍必须回到原始源码、相关测试和实际执行结果核对。

### 真实集群验证是默认验收步骤

凡是修改涉及远端路径、提交脚本、调度器、资源解析、文件传输、状态读取、回收、监控或 MCP 远端执行的代码，完成本地聚焦测试后必须做一次真实隔离验证。当前用户授权覆盖 `yzw-cluster` 上用户 `gengzi` 的 `/home/gengzi/yzw` 树。执行者可以在该树下自由选择新的唯一子目录作为验证目录，不需要再次索要同一授权。

真实验证按以下顺序执行。

1. 用只读方式确认远端身份、`/home/gengzi/yzw` 归属、目录冲突和调度器节点状态。
2. 从调度器中选择当前确认处于 `IDLE`、健康、可运行且没有已有运行任务的节点。排除 `DOWN`、`DRAIN`、`FAIL`、`UNKNOWN`、关机节点、维护节点、已有任务节点和任何用户未授权的节点。节点选择可以由 Agent 根据实时空闲情况决定，并记录实际节点和选择原因。
3. 在 `/home/gengzi/yzw` 下创建本任务唯一隔离子目录。不得覆盖既有文件、目录、作业或共享数据。所有上传、执行、提交、回收和清理都限制在该子目录以及本任务创建的作业内。
4. 使用最小可行资源执行真实 smoke。记录实际入口、命令、节点、绝对路径、job ID、调度器状态、退出码、stdout/stderr 摘要、产物 hash 和清理结果。证据写入仓库外的 `CHEM_COMPUTE_EVIDENCE_ROOT`。
5. 验证完成后清理本任务创建的目录和作业，保留脱敏的执行记录。不得取消、重排、读取或修改其他任务。

MCP 拒绝、工具 schema 不完整、已安装副本陈旧、项目 facade 暂时不可用、需要改用 SSH/shell、担心远端步骤复杂，均不是跳过真实验证的理由。MCP 无法继续时，在同一授权和隔离目录内使用直接 SSH、shell、scp 或调度器完成验证，并明确记录入口是 fallback。只有实时调度确认没有任何符合条件的空闲健康节点、远端身份或授权根无法确认，或目标任务确实不涉及远端执行时，才可以不做本轮真实集群验证。此时必须记录具体 blocker 和下一次可执行条件，不能用笼统的“环境原因”代替。

真实 smoke 的成功只证明产品入口、远端执行和产物链路按预期工作，不代表科学收敛或科学资格通过。真实验证不应触碰已经运行的任务、正在使用的节点、关机节点或共享生产目录。

## 一、结论摘要

当前问题由四个层面共同产生。

| 层面 | 已观察到的现象 | 当前判断 |
| --- | --- | --- |
| Codex 会话 | Cu111 精简回执子阶段发生 5 次压缩，全线程发生 17 次。历史 Ag111 最近 9 个回合发生 23 次压缩 | 压缩是确定发生的现象。现有记录不足以证明自动压缩阈值异常 |
| Agent 调用策略 | 重复查询 schema、重复执行 prepare、运行大量 shell、输入修正后停在中间阶段 | 这是当前最直接的上下文放大因素，也是任务终点丢失的主要来源 |
| MCP 接口 | 工具目录较大、发现入口不一致、prepare 与 submit 的资源检查不完全一致、旧作业缺少索引时不能直接进入取消流程 | MCP 放大了 Agent 的重复操作，并在执行前后暴露不同错误 |
| 代理续接链路 | 曾出现 `function_call_output requires call_id` | 这是 CC Switch 或代理续接层的独立故障，需要单独统计和复现 |

精简回执已经降低了单次 MCP 输出体积，但没有覆盖 schema 重复发现、完整结构重复传输、prepare 重复执行、压缩后下一步丢失和终态混淆。下一阶段应优先让 Agent 始终知道当前任务的目标、输入版本、阶段、下一步动作和已有作业，再减少工具调用体积。

## 二、真实会话证据

### 2.1 Cu111 精简会话

用户提供的 Cu111 链接是已经启用精简回执后的真实会话。以“重新开始继续”为起点统计，记录显示有 11 个回合、5 次上下文压缩、63 次 Chem Compute 调用、33 次 `chem_compute_list_tools`、13 次 `chem_compute_project_prepare`、15 次 `chem_compute_call_tool` 和 183 次 shell 调用。33 次工具发现涉及 29 种参数组合，其中 4 次是参数完全相同的重复查询。

用户补充的同一原线程全量重抓记录包含 120 个回合、17 次 `contextCompaction`、210 次 MCP 工具调用和 1,015 次 shell 命令。按工具名统计，`list_tools` 68 次、`call_tool` 69 次、`project_prepare` 13 次、`background_monitor` 28 次、`automation_update` 21 次。回合状态中记录了 6 个 `interrupted`、1 个 `inProgress`、111 个 `completed`，其余 2 个状态未在补充证据中列出。全线程和“重新开始继续”子阶段保留各自的统计范围。

这一统计说明回执精简已经生效，剩余负担主要来自发现、准备和 shell 编排的重复。部分 `project_prepare` 参数携带完整 POSCAR，因此结构文本同时进入请求内容和后续推理上下文。当前在线 VASP 工具域的 `summary` 实测约 47 KB，按名称查询单个完整 schema 约 1.7 KB。

会话中反复发现了 `remote_slurm_queue`、`preflight_vasp_submission_strategy`、`remote_job_detail`、`remote_vasp_progress`、`vasp_validate_input_set`、`vasp_input_bundle_compile`、`vasp_task_family_check` 和 `vasp_compute_task_audit` 等工具。第一次准备通过后仍继续进行完整队列、详情和进度查询，清理 POSCAR 速度段后又重新进入准备和发现流程。

用户的目标是提交纯 Cu 对照和四甲基吡啶修饰 Cu 的优化任务。用户随后要求固定底部四层并清理 POSCAR 速度段，这些操作属于同一批输入的修正。Agent 一度把清理动作当作本轮终点，汇报“只清理，没有提交”，用户再次指出需要继续提交。这个错误说明局部输入修改没有绑定到原始交付目标和下一步动作。

用户补充的会话核对将 `cn8` 上缺少 `mpirun` 的 MatterSim 启动失败关联到 `44814`。旧稿的 `44813` 是待复核的早期记录，脚本退出码 `97` 与该作业号的对应关系也待调度账单确认。SevenNet 作业 `44812` 在 `cn6` 进入 VASP 主循环，随后长时间停在第一次离子步的 SCF，用户之后要求停止高频轮询。此前摘要还记录过 `44808` 和 `44809`。各提交尝试仍需结合项目任务记录、提交回执和 Slurm `sacct` 对账。

用户进一步明确，节点关机、节点故障和节点缺少 `mpirun`/`srun` 启动器属于集群运行环境问题，不是 MCP 故障。MCP 应识别并记录可核验的调度状态、启动错误和故障域。确认旧作业已终态且提交结果已对账后，Agent 可以在现有授权范围内重新选择可用节点，并以同一输入快照重新 prepare/submit；不得自动盲重投，也不得因一个节点故障就判定整个集群不可用。

原始线程中还有一个重要的科学任务边界。MLIP 预弛豫结构被正确区分为 VASP 的初始几何，不能直接称为 DFT 优化结果。后续应继续完成 VASP 优化、输出资格检查和两种表面的配对比较。

来源链接如下。

- [Cu111 精简会话](codex://threads/01a1b501-5b50-7a33-a271-dbfa68a0be57)

### 2.2 Ag111 历史会话

Ag111 旧会话的统计口径与 Cu111 不同。最近 9 个回合有 23 次压缩、388 次 Chem Compute 调用，其中 226 次是工具或服务目录查询，`list_tools` 占 211 次，至少 122 次参数完全相同。这个会话说明重复发现曾经非常严重，不能直接替代 Cu111 精简会话的统计。

同一项目还出现过“用户询问是否已经可以正式计算，Agent 先回答队列状态”的偏移。用户需要的是科学准备和提交资格，回答只覆盖了调度器观察。用户还要求使用已有的本地 VASPKIT，并需要叫停密集轮询。这反映出 Agent 没有先从已有项目资产和当前任务终点出发选择最短路径。

来源链接如下。

- [Ag111 计算会话](codex://threads/01a202c1-18ec-70a1-8417-18dfd4feff76)
- [Cu111 计算会话](codex://threads/01a200fa-f36c-7cb2-a758-a60ecc75fbd7)

### 2.3 Zn、Sn 与项目统筹会话

Zn 续算作业 `44793` 使用 `44717` 的末几何和 `44528` 的旧波函数启动，运行 9 小时 32 分钟，完成 58 个电子步和 0 个离子步，没有写出新的检查点。Agent 当时只订阅终态和通用异常，墙时风险没有及时唤醒会话。用户追问后才完成首轮 SCF 失稳判断。

当前产品已经有墙时风险、停滞和终态事件。Zn 的问题更接近监控设置没有沿用和科学状态解释没有及时绑定，不能简单写成“缺少监控工具”。续算场景还需要把“远端写出检查点”和“大文件回收”作为独立动作记录。

Sn 的历史任务暴露了准备预检与真实执行检查不一致的问题。预览没有指出执行时会选择的授权记录，真实提交多次后才暴露问题。项目统筹还漏算了历史 Gaussian 和金属筛选，把新增任务的 `6/86` 当成全项目进度，说明任务统计没有先读取完整历史和任务边界。

来源链接如下。

- [Zn 表面与自由基吸附诊断](codex://threads/01a21059-c992-7bb2-86f8-7f6796196b6d)
- [历史多金属筛选结果核查](codex://threads/01a21059-cacb-7ad3-9dac-f29cae3f0844)

## 三、全部问题清单

### 3.1 Agent 的任务与状态问题

1. **任务终点没有持久绑定。** Agent 能完成局部文件修正，却没有继续到“两个优化任务完成提交并进入监控”这一交付终点。

2. **压缩后恢复依赖模型主动回忆。** 压缩后没有稳定恢复任务编号、阶段、输入修订号、已有作业、下一步动作和停止条件，模型容易重新扫描项目或停在局部动作。

3. **用户已经给出的授权和目标没有被当作当前任务状态。** 用户后续明确要求提交、继续优化或修正输入时，Agent 仍可能把请求拆成新的局部任务，导致重复确认和重复准备。

4. **任务阶段与科学终态混淆。** “输入通过”“脚本生成”“提交成功”“作业运行”“作业完成”“产物回收”和“科学资格通过”在回执中没有始终分开，早期运行快照容易被误读为完成。

5. **已有结果和资产读取顺序不稳定。** Agent 在历史项目中重新筛选、重新查工具或重新准备，没有先读取已有结构、结果、作业记录、VASPKIT 能力和任务范围。

6. **科学意图在局部判断中漂移。** Cu111 会话曾把修饰层与吸附物之间的近接触当作需要规避的因素，后续才恢复到用户要求的界面建模目标。结构合理性检查需要服从已确认的科学问题，并把疑点作为待审阅事项记录。

7. **错误处理缺少“修正后回到原路径”的动作。** POSCAR 速度段、固定层或资源字段修正后，Agent 没有自动返回准备完成后的提交节点。

8. **重复轮询替代了事件驱动监控。** 用户需要状态变化和健康判断时，Agent 曾运行密集 shell 查询，增加了上下文并降低了任务进展可见性。

9. **监控结论没有回答是否值得继续等待。** 对 SCF 长时间无离子步、无检查点或墙时风险，回执需要同时说明当前状态、进展证据、风险判断和下一步动作。

10. **项目进度统计没有固定口径。** 新增任务、历史任务、失败任务、重试任务和已完成任务未稳定分组，造成 `6/86` 一类的误导性进度。

### 3.2 MCP 工具发现与调用问题

1. **工具 schema 未稳定复用。** 同一任务阶段中重复查询相同工具和参数组合，完整工具目录也被多次装入上下文。

2. **工具目录返回量过大。** VASP `summary` 约 47 KB，模型通常只需要一个工具的 schema 或一组阶段相关工具。

3. **发现入口不一致。** 项目 facade 工具已经暴露，但通过 `chem_compute_list_tools` 查询 `chem-compute` 项目工具会返回 `unknown_server`，容易引发额外的探索和错误重试。

4. **工具分组没有围绕阶段组织。** 建模、输入检查、资源预检、提交、监控、回收和科学分析混在同一目录，Agent 需要反复从大目录中筛选。

5. **完整 POSCAR 重复进入请求。** `project_prepare` 多次携带完整坐标，输入身份和远端文件已经存在时仍然传递大文本。

6. **相同输入的 prepare 不够幂等。** 输入、资源和执行计划没有变化时，Agent 仍反复执行项目准备，产生新的检查和回执。

7. **prepare 预览与执行前检查顺序不一致。** 普通远端 VASP prepare 预览可能在资源校验前返回，真实执行写入暂存文件后才发现节点或核数参数错误。

8. **资源解析结果在预览中不充分。** 固定核数、只指定授权分区的场景仍可能被要求显式节点名单。预览没有明确显示解析出的分区、节点、核数、启动器、授权范围和脚本摘要。

9. **预览与提交没有绑定同一输入和资源快照。** prepare 通过后，submit 仍可能重新解释输入、脚本和资源，导致用户看到的预检结果与实际提交结果不同。

10. **项目工具与通用工具之间缺少清晰路由。** Agent 在项目 facade、领域工具、shell 和远端工具之间来回切换，增加了重复检查和回执拼接。

### 3.3 作业接管、取消和执行环境问题

1. **旧作业缺少本地索引时不能直接取消。** 队列工具能够看到作业和目录，项目取消预检却返回 `task_record_missing`。当前安全边界要求作业必须先建立任务记录。

2. **接管和取消没有形成连续路径。** 已有 `chem_compute_project_adopt` 可以在核对远端账号、精确工作目录和作业归属后建立记录，但 Agent 没有稳定地先接管再取消或对账。

3. **历史作业身份与授权边界容易混淆。** 接管历史作业不能直接被解释为新的授权。现有记录已区分 `history_is_authorization=false`，Agent 需要在回执中保留这一层含义。

4. **集群节点环境错误在输入阶段暴露较晚。** 会话核对显示 MatterSim 作业 `44814` 在 `cn8` 因缺少 `mpirun` 启动失败。输入哈希一致，失败发生在节点运行环境。节点启动器故障应作为集群环境故障被 MCP 识别和报告；确认旧作业终态、输入快照和授权范围后，Agent 可选择授权范围内的其他可用节点继续，不得自动盲重投。`44813` 是早期记录中的待复核作业号，不能作为确定事实。

5. **不同执行入口的证据没有统一回收。** MCP、SSH、shell 和 Slurm 直接操作产生的作业号、路径、退出码、产物 hash 和清理结果没有始终进入同一任务记录。

6. **提交重试必须继续防重放。** 真实执行中出现作业号分歧时，Agent 不能凭“提交没有返回”再次提交。必须先查询队列、锁、任务记录和 Slurm 账单，再决定对账或新建独立尝试。

### 3.4 监控与科学资格问题

1. **墙时风险事件没有始终进入会话决策。** 当前产品有 `walltime_budget_risk`，但 Agent 未总是沿用或订阅该设置。

2. **停滞判断需要结合 VASP 科学进展。** 日志增长不能单独证明计算健康。应同时检查电子步趋势、离子步数、最大力、SCF 是否触顶、检查点时间和剩余墙时。

3. **监控重启后的任务上下文需要可恢复。** MCP 重启后后台 monitor 可以恢复，但 Agent 需要读取已有监控状态和事件，而不是重新创建监控。

4. **提交与科学资格必须分开汇报。** 作业进入队列只能说明提交链路有效，不能说明优化完成、输出完整或结果具有科学资格。

5. **MLIP 预弛豫与 DFT 优化需要明确区分。** 预筛选模型的力收敛只能作为 VASP 初始几何依据，不能作为 DFT 优化结论。

6. **两种表面需要配对计算。** 纯 Cu 与四甲基吡啶修饰 Cu 的吸附、脱附路径、电子结构和热修正必须在同一模型定义与计算设置下比较，不能用单侧吸附能替代脱附能垒。

### 3.5 科学建模、输入质量与结果资格问题

1. **模型身份在会话中发生漂移。** 4-甲基吡啶、未取代吡啶、单分子和多分子覆盖度曾出现在同一研究链路中，模型名称、覆盖度、slab 层数、固定层和输入 hash 没有始终绑定。恢复任务时容易把不同模型的结构或结果接错。

2. **候选结构、MLIP 预弛豫结构和 DFT 优化结构被混用。** `candidate_004.POSCAR` 只能作为几何筛选候选，不能直接称为优化结构。30% 4-MPy 六层模型作业 `44053` 只完成了有限离子步，最大活动原子力仍为 `0.310040 eV/Å`，不能作为 VASP 优化完成的输入。洁净 Cu 有已收敛实例时，也不能推导修饰 Cu 已经收敛。

3. **对照体系状态不对称。** 洁净 Cu(111) 已有合格优化实例，修饰 Cu 没有对应的已验收优化结构时，不能直接开始两套体系的 MD 或能量比较。

4. **初始结构存在局部重叠。** 部分糠醛候选的最近距离约为 `0.9–1.4 Å`。扩大面内晶胞只能降低周期镜像相互作用，不能消除分子与修饰层的局部重叠。无效构型的 MLIP 能量不能进入稳定性排名。

5. **真空变化没有完成收敛验证。** 真空间隔曾从约 `23.07 Å` 调整到 `15 Å`，但尚未完成能量、最大力、偶极修正和真空厚度的收敛对照。几何可读不等于真空参数已经具备科学资格。

6. **配对比较的计算设置发生漂移。** `ISMEAR`、`SIGMA`、`ISPIN`、`MAGMOM`、`EDIFF`、`EDIFFG`、K 点、slab 层数、固定层和真空高度在不同批次中出现差异。差异必须被记录为有意设计，否则吸附能、反应能和动力学比较会混入模型设置变化。

7. **未收敛输出曾被带入后续阶段。** 作业 `43862` 以 walltime 结束，没有正常退出和离子收敛标记，最后活动原子最大力约为 `0.1951 eV/Å`，高于 `0.02 eV/Å` 的验收线。这样的结构只能标记为待验证输出，不能作为 MD 初始结构或优化结果交付。

8. **续算的波函数与几何身份没有绑定。** Zn 作业 `44793` 读入了父作业 `44528` 的 `WAVECAR`，当前几何来自另一作业，运行 57 个 DAV 步仍未收敛，期间出现约五万 eV 的能量跳变，完成 0 个离子步且 `CONTCAR` 为空。文件可读不代表续算物理上匹配，`POSCAR`、`WAVECAR`、`CHGCAR`、父作业和父几何应作为同一续算身份核对。

9. **几何门禁曾漏掉真实输入问题。** MCP-024 的候选中，68 个合法坐标后仍有 `Cartesian` 和全零尾部，NO3 片段接近 x/y 周期边界，交接过程中整个体系还曾沿 z 方向平移约 `9.0000795902 Å`。旧的 `check_geometry.py` 仍返回 `passed_geometry_checks`，没有报告尾部、周期切割、真空高度或整体平移记录。源码后来加入了严格 POSCAR 和周期表示检查，但本项目原入口复验仍需单独完成。

10. **固定层审计曾依赖错误的原子编号假设。** 正式 Cu POSCAR 的原子顺序交错排列，底部两层的 32 个固定 Cu 不是前 32 个原子。约束应由底部层策略生成，再从最终 POSCAR 的 Selective Dynamics 和 z 层分布读回核验。

11. **科学问题曾被局部拥挤判断覆盖。** Agent 一度把修饰层与反应物的近接触简单视为需要删除的结构问题，后来才恢复到研究界面相互作用和反应物吸附的目标。结构门禁应报告距离、周期表示和待审阅问题，让研究意图决定是否保留候选。

### 3.6 跨引擎、部署和证据链问题

1. **远端节点环境不一致。** 会话核对显示 Cu111 的 MatterSim 作业 `44814` 在 `cn8` 缺少 `mpirun`，VASP 未启动。节点关机、节点故障和启动器缺失属于 cluster environment，MCP 的责任是识别、记录和暴露故障；确认作业终态及提交结果后，Agent 可在现有授权的可用节点范围内重新 prepare/submit，不能盲目重投。`44813` 仍是待复核的旧编号。SevenNet 作业为 `44812`，在 `cn6` 进入 VASP 主循环后长时间停在首个离子步 SCF，用户随后要求停止高频轮询。旧作业还出现过 MPI/FFT 初始化阶段的多 rank `SIGKILL/SIGSEGV`，具体根因和续算资格仍待确认。

2. **集群 profile 与提交脚本存在耦合。** `Samsung256`、`Micron128` 等分区和节点类别的启动器、模块、内存和 MPI ranks 不应靠模板隐含推断。曾有脚本只接受一种节点类型或要求显式 nodelist，导致按授权分区调度的预检被阻断。资源计划应显式记录分区、节点候选、核数、启动器、模块和脚本 hash。

3. **项目路径域曾被不同入口解释。** 同一远端根下的 `formal/` 子目录在领域输入校验中可读，项目 facade prepare 却返回 `remote_workdir_outside_project`。这类路径解析差异会把合法输入变成重复准备或 SSH 回退，当前源码已有修复，仍需正式项目入口持续复验。

4. **远端只读工具存在部署副本和 handler 漂移。** 一次 `remote_run_command` 只读探测因安装副本缺少 `RELAXATION_INCAR_TEMPLATE_VERSION` 导入失败。另有状态 handler 缺少 `project_root`、`sstat` 使用站点不支持的字段和远端 XML 解析返回 `remote_root_not_configured` 的记录。Agent 只能改用 SSH/SCP 取证，MCP 回执与真实执行证据需要明确分开。

5. **结果回收入口过窄。** VASP XML 等项目内文件曾因远端读取根未配置被 MCP 拒绝，Gaussian 输入和结果重试也曾受全新目录和文件名规则限制。读回应按文件树、工作目录和 hash 验证，必要时允许已授权的逐文件只读回退，并把回退来源写入同一任务记录。

6. **授权资源映射曾丢失结构化上限。** lease 明确写有 `max_nodes=1` 时，内部授权投影曾出现 `resource_request.nodes=1` 但 `resource_limits.nodes=null`，导致 `authorization_resource_scope_missing`。同一范围的 SSH 提交记录又被 `authorization_record_execution` 的命令白名单拒绝。修复已进入源码，正式项目复验仍需验证 MCP 和 SSH fallback 的证据分类。

7. **无时限授权与 MCP 显式 walltime 门禁冲突。** 用户明确授权分区的 `DefaultTime=NONE` 和 `MaxTime=UNLIMITED` 时，项目 prepare 仍以 `explicit_walltime_required` 阻断。该拒绝没有撤销用户授权，但增加了 SSH 回退、输入重新核对和上下文负担。

8. **Gaussian 与部分 VASP 暂存重试曾不幂等。** 输入已写入远端后，后续阶段失败会因为目标目录已经存在而拒绝同一任务重试。当前源码已经加入“完整文件树和 hash 一致才复用”的安全语义，Gaussian 的正式项目入口复验仍需补齐。

9. **普通操作重复派生授权票据。** 同一项目的准备、提交、状态和产物记录曾产生相近范围的内部票据，票据正文和重复授权检查被带入用户回执。不可变 project lease 和按 lease 追加执行日志已成为修复方向，Agent 仍应避免把内部票据当作用户下一步输入。

10. **执行、回收、解析和科学资格没有统一证据链。** MCP、SSH、SCP 和 Slurm 各自有作业号、路径、退出码和 hash，旧链路中这些事实没有总是汇聚到同一个任务状态。结果可能已经回收，却无法通过 MCP 分析入口完成资格确认，或者状态摘要与底层 `sacct` 冲突。

11. **VASPKIT 能力、封装假设和实际输出曾未完全对齐。** 早期用户实测反馈记录了本机 VASPKIT 1.5.0 task 402 在 64 原子 Cu slab 上的选择菜单及 `POSCAR_FIX.vasp` 输出。此前封装没有稳定绑定绝对工作目录、默认输出文件和已有 Selective Dynamics 约束，固定层审计还把交错排列的底层原子误当成连续编号。源码和本机补丁二进制已有针对性修复；2026-11-26 已通过源码 MCP router 和独立项目 prepare 入口，对正式 Cu64/N1/O3 共 68 原子的隔离副本完成 task 402、底两层策略、原约束保留与精确掩码读回，详见第十节。当前菜单实际显示选择范围至 68，不能继续把 64 写作该补丁二进制的已知当前上限。

本节所列跨引擎实测和修复状态以反馈账本为依据，保留“源码已修复”和“正式项目入口已复验”的区分。[MCP 实测反馈账本](/Users/yangz/Codex/氨基酸电催化机器学习/work/chem_compute_mcp_feedback.md:53)

## 四、已具备能力与问题边界

当前仓库已经实现了多项可直接复用的能力。方案不应另建一套任务状态服务。

| 已有能力 | 代码和测试位置 | 对本方案的用法 |
| --- | --- | --- |
| durable task authority、`latest_task`、`save_task_event`、`hydrate_task` | `tools/mcp/project_tasks.py`，`packages/chem_compute_core/tests/test_project_task_continuation.py` | 作为压缩后恢复的事实来源，保存任务目标、输入身份、作业和事件 |
| 输入 snapshot、hash 和 input identity | `tools/mcp/project_tasks.py` | prepare、submit、修正和回收使用同一输入版本链 |
| 提交 reservation、`submit_intent` 和 reconciliation | `tools/mcp/project_tasks.py` | 阻止不确定提交后的盲目重提 |
| 任务并发保护、CAS、事件回放幂等和文件锁 | `tools/mcp/project_tasks.py`、`packages/chem_compute_ops/src/chem_compute_ops/event_replay.py` | 让重复调用返回已有结果或明确要求对账 |
| 历史作业接管 | `tools/mcp/project_vasp.py` | 先核对作业归属和精确工作目录，再建立项目记录 |
| 后台 monitor、恢复、墙时风险、停滞和终态事件 | `tools/mcp/project_background.py`、`packages/chem_compute_core/tests/test_project_background.py` | 统一提交后的状态观察和 MCP 重启恢复 |
| VASP 阶段推进 | `tools/mcp/project_vasp.py` | 读取上一阶段 input/output identity，创建新阶段目录，不覆盖历史结果 |

现有机制的主要缺口在使用链路和入口一致性。Agent 必须主动读取这些记录，MCP 预览与执行必须共用同一套校验，旧作业必须有“发现、接管、对账、取消”的连续入口。

## 五、优化方案

### 5.1 P0 任务终点与压缩后恢复

在每个真实任务开始时生成一份短任务卡，内容只包含用户目标、交付物、授权范围、当前阶段、输入修订号、下一步动作、已有作业、停止条件和待审阅问题。任务卡的事实来源使用现有 `latest_task` 和 `project_task_call` 产生的 durable task record。

每次输入修改、prepare、submit、reconcile、monitor 事件和科学分析都更新任务卡中的下一步动作。输入修正只改变受影响阶段的输入修订号，并保留原始目标和后续交付物。原始任务仍要求提交时，修正完成后自动返回 submit-ready 路径。

在 Codex 支持时使用 `PostCompact` 和 `SessionStart` 的 `source=compact` 生命周期钩子加载短任务卡。钩子只加载任务编号、阶段、下一步动作和输入身份，详细日志通过项目记录按需读取，避免把完整历史重新装入上下文。当前设备是否启用这些配置需要先读取实际配置并做最小验证。

验收要求是压缩后下一回合能够恢复任务编号、阶段、下一步动作、输入修订号和作业号，并且在输入修正后继续原交付路径。Temporal 的可恢复 Activity 模式提供了“坏输入进入等待、收到修正后从原位置重试”的成熟参考，落地时复用仓库已有任务记录即可。来源链接如下。

- [Codex 配置参考](https://developers.openai.com/codex/config-reference)
- [Codex Hooks](https://developers.openai.com/codex/hooks)
- [Temporal Resumable Activity](https://docs.temporal.io/design-patterns/resumable-activity)

### 5.2 P1 Agent 工具发现和调用复用

在 Agent 或 MCP client 层建立会话级 schema cache。缓存键至少包括 server identity、授权 scope、工具名和工具列表版本。工具列表稳定时直接复用，收到 `listChanged`、版本变化或明确刷新请求时失效。工具列表应保持 deterministic order，并使用分页或按名称读取，避免每轮加载完整 VASP summary。

大型工具域应按阶段提供轻量索引，例如 modeling、prepare、submit、monitor、collect 和 analyze。模型先读取阶段索引，再读取一到数个完整 schema。Anthropic MCP connector 的 `defer_loading` 和按工具配置方式可以作为按需加载的外部参考，具体字段是否落地要以 Codex 和当前 MCP client 的能力为准。

在同一任务阶段中，相同 server、tool 和 schema 参数的 discovery 命中率目标设为 95% 以上。正常流程中重复的完整 `list_tools` 应降为 0 次或只在明确的能力变化后发生。MCP 2026-07-28 工具规范已经规定 `tools/list` 支持分页和缓存，并建议稳定排序以改善客户端缓存和模型 prompt cache 命中率。落地前需要核对当前项目 MCP 的协议版本和 SDK 支持范围。来源链接如下。

- [MCP Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [MCP Caching](https://modelcontextprotocol.io/specification/2026-07-28/server/utilities/caching)
- [MCP Pagination](https://modelcontextprotocol.io/specification/2026-07-28/server/utilities/pagination)
- [Anthropic MCP Connector](https://docs.anthropic.com/en/docs/agents-and-tools/mcp-connector)

### 5.3 P1 输入快照、prepare 和 submit 复用

prepare 第一次成功后，把输入 bundle、文件 hash、结构摘要、资源计划、执行脚本摘要和授权范围绑定到任务记录。后续 submit 直接引用这一快照。只有输入内容、资源计划、执行环境或授权范围发生变化时才生成新的 prepare revision。

结构大文件使用一次上传或本地快照加引用的方式传递。工具参数保留结构文件名、hash、snapshot path 或 bundle reference，模型可见回执只返回结构摘要和身份信息。完整 POSCAR 在确需检查时按文件读取，不在每次项目调用中重复展开。

prepare 的预览和执行使用同一套纯校验函数、同一份解析后的资源计划和同一份脚本字节内容。预览必须显示解析出的节点、分区、核数、启动器、模块、可执行文件、授权范围和脚本 hash。资源错误应在任何远端写入前返回。

prepare 与 submit 的验收条件包括同一输入 snapshot hash、同一资源计划 hash、同一脚本 hash 和同一授权范围。输入不变时重复 prepare 返回已有 revision，重复 submit 遵守现有 reconciliation 防重放规则。

### 5.4 P1 输入修正后的阶段推进

把删除速度段、固定底部四层、修正 INCAR 或改变资源字段记录为明确的 input revision。revision 事件包含变更文件、旧 hash、新 hash、变更原因、受影响阶段和下一步动作。

输入修正后只重跑受影响的 prepare、preflight 或 compile 阶段。用户原始目标、已完成阶段、授权和未受影响的资源计划继续绑定。提交前如果已有旧作业或不确定提交，先进入 reconciliation，不能依靠新 revision 绕过已有作业检查。

### 5.5 P2 历史作业发现、接管和取消

当队列中可见作业没有本地 task record 时，项目入口先执行只读身份核对，再提供 adopt 结果。核对字段包括远端用户、job id、精确 workdir、scheduler workdir、项目根和队列归属。接管后写入历史记录，并明确 `history_is_authorization=false`。

取消和调队列操作在 adopt 成功或已有记录时继续使用现有精确匹配。若核对不通过，返回具体 blocker。这样可以保留当前安全边界，同时修复“队列可见、取消入口却找不到记录”的日常断点。

### 5.6 P2 监控、续算和科学资格

提交成功后自动注册后台 monitor，Agent 首次回执只报告作业号、监控状态和下一次事件等待点。后续只在状态变化、墙时风险、停滞、检查点更新、调度器终态或用户请求时唤醒。

VASP monitor 增加面向科学进展的短摘要，包括最近电子步、离子步数、最大力、SCF 是否触顶、最后输出时间、最近检查点时间、剩余墙时和风险判断。对“日志仍增长但没有离子步和检查点”的任务，明确标记为需要诊断，而不是简单报告 running。

提交、作业完成、产物回收和科学资格分别生成独立 receipt。作业运行快照只支持运行判断，不能推导优化完成。MLIP 预弛豫、VASP 优化和后续 MD 初始结构也分别记录来源与资格。

### 5.7 P3 MCP 不可用时的证据统一

在用户授权和路径范围已经覆盖的情况下，MCP 故障可以沿现有 SSH、shell、scp 和调度器路径继续。直接路径使用相同的 task id、input identity、job id、退出码、产物 hash 和清理记录，并明确入口是 SSH 或 scheduler。MCP 封装验收和真实计算科学资格分别报告。

这项工作复用现有执行协议，不增加第二套产品执行入口或新的授权层。

### 5.8 科学输入与结果资格门禁

为每个模型建立不可变的 model identity，至少绑定吸附物名称、覆盖度、slab 层数、固定层策略、晶胞、真空、输入 hash 和计算参数 profile。纯 Cu 与修饰 Cu 只有在各自完成几何优化、输出完整和科学资格检查后，才能共同进入后续 MD 或能量比较。

在 VASP 输入门禁中保留原始结构并生成可追溯的 review 变换。检查声明原子数后的非空尾部、坐标模式、有限坐标、Selective Dynamics、吸附物的 x/y 周期连续表示、最高原子上方真空、最小镜像距离、关键键长和整体平移量。固定层由层数策略生成，再按最终 POSCAR 的实际掩码和 z 层分布核验。

把 MLIP 预弛豫、VASP 结构优化、静态计算和 MD 初始结构作为不同资格状态。VASP 结构必须同时满足正常终止、离子力阈值、电子收敛、CONTCAR/vasprun.xml 完整和输入参数记录完整。续算必须校验 `POSCAR`、`WAVECAR`、`CHGCAR` 与父几何的身份关系，任何不匹配都转入重新初始化或人工审阅。

比较任务在准备阶段锁定 K 点、ENCUT、电子收敛、磁性、色散、偶极、slab 层数、固定层和真空策略。若某个任务有意采用不同设置，差异和比较边界进入 receipt。扩胞、真空调整和吸附构型变换需要保留变换参数与前后 hash，不能把结构可读性检查当成收敛结论。

### 5.9 跨引擎部署和证据链收敛

cluster profile 在 prepare 之前解析并显示分区、节点候选、核数、内存、MPI launcher、模块、VASP/Gaussian 可执行文件、walltime 和脚本 hash。profile 探测失败时明确返回环境 blocker，不能让 Agent 通过重复提交猜测节点差异。

VASP、Gaussian、MD 和 ML 的远端暂存统一使用安全幂等语义。目标目录内文件树、普通文件类型、输入 hash 和远端读回摘要完全一致时复用已有阶段，任何变化、额外文件、链接或路径越界都阻断。项目 facade、领域工具和 SSH fallback 共享同一 task id、input identity、job id、退出码、产物 hash 和入口来源。

为历史作业提供统一的只读发现、owner/workdir 核验、adopt、reconcile、cancel 链路。状态、回收和解析接口需要接受实际注册的项目根和远端根，返回底层 `squeue`、`sacct`、文件和解析器来源。MCP 发生阻断时，SSH/SCP 只能在已有授权范围内继续，并在任务记录中标记为 fallback，不把直连证据包装成 MCP 成功。

授权记录按不可变 project lease 复用，普通项目操作按 lease 追加执行日志。资源上限、排除节点和 walltime 从结构化 lease 解析到提交脚本时保持一致，避免 `max_nodes` 丢失、无时限授权被重复要求或为每个子操作生成内部票据。

### 5.10 日常工作流减步修复主线

前述问题的产品修复应按用户要完成的操作组织。普通输入准备完成后的提交、轻量状态读取和用户要求的回收，不应被拆成 Agent 可见的预演、资格汇报、执行和重复检查回合。服务端继续执行防错与记录工作，只向 Agent 返回当前操作结果和需要处理的阻塞。

#### 5.10.1 产品交互契约

| 用户任务状态 | Agent 交互 | 服务端行为 |
| --- | --- | --- |
| 科学输入缺必要选择 | 一次集中询问缺少的选择，例如结构、覆盖度、Gaussian 方法、MD 力场或系综 | 暂不提交，保存已确定的任务上下文 |
| 输入与执行要求完整，用户要求计算 | 调用一次日常提交操作 | 内部校验输入、授权、路径、资源、重复任务和脚本，提交、记录任务并注册 monitor |
| 用户明确要求查看计划或预览 | 返回影响决策的计划和差异 | 不提交，计划绑定将执行的输入与资源身份 |
| 用户询问进度 | 调用一次轻量状态查询 | 只读调度状态和必要的简短引擎进度，不默认读取中间文件 |
| 用户要求收回结果 | 调用一次回收操作 | 校验来源、文件范围和完整性，完成回收并返回结果摘要 |
| 用户要求收回并解析 | 调用一次组合操作 | 服务端串联现有 collection 与 parse，返回一份结果摘要 |
| 提交结果仍无法确认 | 返回真实不确定状态和下一步 | 服务端先做一次有界对账，仍未知时不重提 |

输入 hash、授权范围、路径所有权、资源解析、队列去重、提交锁、脚本生成、事件记录和 monitor 注册属于执行实现，应在服务端完成并留档。Agent 只在科学选择缺失、用户明确要求预览、异常恢复或资格判断时停下来。

普通提交使用统一的紧凑回执。

```json
{"status":"submitted","task_id":"...","job_id":"..."}
```

```json
{"status":"already_running","task_id":"...","job_id":"..."}
```

```json
{"status":"blocked","task_id":"...","blockers":["..."]}
```

```json
{"status":"uncertain","task_id":"...","next_action":"reconcile"}
```

如 monitor 已注册，可附上紧凑 monitor 状态。正常回执不展开脚本全文、内部票据、完整输入 hash、每项检查资格、完整队列快照或工程证据。完整记录继续写入 task record 和执行日志，只有用户要求诊断、操作被阻断或显式要求 `receipt_detail=full` 时才展开。

`submitted` 只表示调度器已返回可信 job ID。`completed`、`collected` 和 `scientifically qualified` 必须继续分开，不能由提交成功推导。

#### 5.10.2 保留的安全边界和必要停点

必须保留 project lease、路径范围、输入读回及 hash、资源限制、重复任务判断、reservation / submit lock、提交时竞态复核、Slurm job ID、任务事件和 monitor 注册。只有完成输入、资源和执行目标同一性确认的重复请求可以复用已有 job ID。提交响应丢失、作业身份冲突或锁与调度器不一致时仍须 reconcile。

以下情况不能强行折叠成一键提交。

- 表面结构、吸附位点、覆盖度、slab 层数、固定层或候选结构未选定。
- Gaussian method、basis、charge 或 multiplicity 不完整。
- MD 力场、系综、积分器、温控、时间步长或运行长度未确定。
- ML 数据集、模型、资源或停止条件未确定。
- NEB、phonon、campaign、候选筛选、主动学习、训练、独立评估或科学资格判定。
- 执行后输入身份变化、提交状态未知、目标路径冲突或调度证据相互矛盾。
- 用户明确要求预览、审计、比较计划或资格判断。

服务端参数来源和科学依据仍需记录，但普通 assist / reproducible 任务不应被要求在聊天中逐项解释内部授权、hash、队列和资格检查，也不能因减步而改变科学默认值。

#### 5.10.3 P0 修改日常路径与正常回执

1. 更新 `docs/MCP_DAILY_USE.md`、VASP/Gaussian/MD runbook 和项目 route。已有输入的普通计算直接调用 `chem_compute_project_submit(execute=true)` 或对应引擎的一次提交入口。`execute=false` 只用于用户要求预览、科学决定待定、诊断或显式受控审查。提交成功取得 job ID 后不强制立即调用 status、queue、detail 或 progress。
2. 统一 VASP、Gaussian、MD 的 `submitted`、`already_running`、`blocked`、`uncertain` 映射。同一 task、input identity、资源和执行目标已有确认 job ID 时直接返回该 job ID，只有响应丢失或冲突才返回 `uncertain`。
3. 修改 `_project_facade_projection` 和 MCP 出口 reducer，使 VASP、Gaussian、MD、MLIP 的日常成功回执只含 status、task ID、job ID 或结果摘要，以及确有需要的 blocker。内部 details、执行证据、授权记录和质量记录继续持久化。
4. 统一引擎层、项目 facade 和 task event 的状态枚举。`submit_daily_script` 的成功 `status="submitted"` 不能因按 `status == "completed"` 判断而被记录成失败。
5. VASP 单次提交复用同一轮冲突检测和资源计划 scheduler snapshot，保留提交锁内的精确队列和输入身份复核，以处理观测间的并发变化。

#### 5.10.4 P1 打通已确定输入到提交的一次调用

1. 已有远端输入直接沿用 `chem_compute_project_submit(execute=true)`，不再为普通任务单独运行 preview 或 prepare。
2. 用户提供完整本地输入或完整建模参数并明确要求“生成并计算”时，由项目 facade 在一个 operation 内复用现有 `prepare / stage / submit` handlers。只有公开 schema 无法表达该操作时才增加最小 facade 入口，不建立第二套授权、状态或执行系统。Agent 不传回完整 `preparation_plan`，也不在连续调用中重复嵌入 POSCAR。
3. 结构选择、覆盖度和候选筛选仍保留必要选择停点。候选选定且参数完整后，以稳定 candidate identity 或本地 bundle reference 继续准备和提交。
4. preparation revision 绑定 `input_snapshot_hash`、`resource_plan_hash`、`script_hash` 和 project lease identity。身份不变时重复 prepare 复用已有 revision，身份变化时新建 revision，最终提交边界仍重新验证必要身份。
5. 速度段、Selective Dynamics、INCAR 等输入变更记录旧新 hash、修改原因、受影响阶段和 next action。原目标是提交时，修正完成后回到 `submit_ready`。已有 job 或 uncertain 状态仍先 reconcile。

#### 5.10.5 P1 统一状态、回收和工具发现

1. `chem_compute_project_status` 默认做轻量真实观察，返回状态、job ID、观察时间和必要风险。`include_intermediate` 默认关闭，OUTCAR、OSZICAR、CONTCAR、详情和深度进度只在用户明确请求或诊断需要时读取。
2. 用户明确要求回收时，单次 collect 调用执行已有安全校验和传输。用户明确要求“收回并解析”时，服务端串联 collect 与 parse 并返回一份紧凑摘要。单独收集预览保留给用户明确要求查看文件清单的场景。
3. 默认工具 profile 使用日常项目 facade 与当前阶段需要的工具。完整目录和原子工具只在显式 full / 诊断时提供。工具列表保持稳定排序，按名读取并复用 `schema_version` / `not_modified`，按 modeling、prepare、submit、status、collect、analyze 提供阶段索引。日常路由不引导 Agent 手工拼接 queue、preflight、script、reconcile 和 monitor。
4. 已生成或已上传结构使用有 hash 的 local bundle、candidate reference 或 preparation revision。模型可见摘要只报告结构身份和必要科学信息，完整文件与 hash 保存在服务端。

#### 5.10.6 P2 引擎特定聚合修正

1. **GROMACS。** `md_engine_gromacs_run(operation="submit", execute=true)` 已能在一个 handler 内准备计划并提交。调整 schema 和 MD runbook，用户明确提交时不先调用 preview 或 `md_system_preflight`。后者只检查 reference 是否声明，不能作为系统可运行证明，应改为准确描述或从日常主流程隐藏。
2. **MLIP。** 增加服务端批处理组合入口，内部生成 manifest 后执行，一次返回 manifest identity、任务数和状态摘要。旧 manifest 两阶段工具保留给显式续跑、恢复和查看 manifest。
3. **ML training。** `ml_train_prepare_inputs`、evaluation preview 和 training manifest 当前不会训练或 dispatch，当前后端也没有普通训练提交终点。保留只读语义并修正文案，不把 preview 标记为训练完成或提交成功。
4. **候选筛选。** 保留用户选择停点，选择完成后用稳定 candidate identity 传递选中结果，避免 Agent 复制大型结果并重新解释参数。

#### 5.10.7 具体修改位置和复用入口

- 项目工具 schema、route、回执与操作 handler：`tools/mcp/chem_mcp_server.py`。
- VASP route、advance 和 batch 组合：`tools/mcp/project_vasp.py`。
- task intent、prepare revision、重复提交与 reconcile：`tools/mcp/project_tasks.py`。
- VASP 日常提交与 scheduler snapshot：`tools/mcp/servers/vasp_daily.py`、`tools/mcp/servers/vasp.py`。
- Gaussian 日常提交：`tools/mcp/servers/gaussian_daily.py`。
- 共用远端脚本提交边界：`tools/mcp/daily_execution.py`。
- GROMACS operation：`tools/mcp/servers/md_engine.py`。
- MLIP manifest 与批次运行：`tools/mcp/servers/mlip.py`。
- 日常操作说明：`docs/MCP_DAILY_USE.md` 与 `.codex/skills/chem-*-real-compute-runbook/SKILL.md`。

优先复用 `project_vasp.advance(submit_next=true)`、`project_batch`、`md_engine_gromacs_run(submit)`、MLIP 单结构一次调用和现有项目提交链，不能复制第二套远端执行器或任务状态服务。

#### 5.10.8 P0–P2 测试和用户验收

先用 fake scheduler / remote runner 和现有聚焦测试验证；本轮不运行生产科研目标计算。源码改动通过目标聚焦测试、改动文件 Ruff 和 repo contract 后，在已有授权覆盖的隔离测试目录执行最小工程 smoke，只验证提交、状态读取、回收和解析链路，不据此判断科学资格。

必须覆盖以下行为。

- 已暂存的 VASP、Gaussian、MD 普通提交一次调用得到 job ID 和 `submitted`。
- 明确预览不触发提交，仍返回影响用户决策的计划。
- 同身份已知 job 直接返回已有 job ID，提交响应丢失或结果冲突进入 `uncertain`，不会自动重提。
- 输入不完整返回可行动 blocker，不生成虚假的审计流程。
- 完整新输入在一次 facade 调用内完成 stage 与 submit，input snapshot 一致且不重复传大结构。
- 输入修订使原任务回到 `submit_ready`，已有 job 或 uncertain 仍先 reconcile。
- 提交成功在引擎事件、项目事件和公共回执中始终是成功状态。
- 同一 VASP submit 复用一份资源决策 snapshot，提交锁并发保护仍生效。
- 默认成功回执不含大段 details、脚本、资格证据和重复 next-step 引导，显式 full receipt 仍可取详情。
- 默认 status 不读中间产物，显式请求后才读取。
- collect-and-parse 在一次调用内使用现有两阶段并返回聚合结果。
- GROMACS submit 不因默认 recipe 额外要求 preview 或 `md_system_preflight`。
- MLIP 批次组合入口一次完成 manifest 和执行，旧 manifest 恢复路径继续可用。
- ML training preview 不被标记为已训练或已 dispatch。
- daily discovery 默认不返回完整工具目录，显式 full profile 仍可取完整目录。

用户验收指标如下。

| 指标 | 目标 |
| --- | --- |
| 已有完整输入的普通提交 | 1 次 MCP 调用，成功立即得到真实 job ID |
| 用户未要求 preview 的普通提交 | 0 次单独 submit preview 调用 |
| 提交成功后的固定后续检查 | 0 次，除非用户要求状态或 monitor 发出事件 |
| 同身份已有 job 的重复提交 | 不新提交，直接返回已有 job ID |
| 未知提交状态 | 不自动重提，明确 `uncertain` 并进入有界 reconcile |
| 正常成功回执 | 只含操作结果所需字段，完整审计留在 task record |
| 输入和资源身份不变的重复 prepare | 复用已有 preparation revision |
| 需要用户科学决策的流程 | 仍能停在单一、明确的选择问题 |
| ML training | 没有真实执行后端时不得宣称完成或提交 |

## 六、实施阶段与验收

本节的五个阶段是验证和交付顺序。第五节 5.10 的 P0、P1、P2 是产品修复优先级。执行时先完成 P0 的日常路径和回执，再完成 P1 的一次调用、状态、回收和工具发现，最后完成 P2 的引擎聚合与历史作业链路。五个阶段用于分别建立基线、验证恢复、验证调用复用、验证提交链路和进行隔离 smoke，不产生第二套产品流程。

### 阶段一 复现实测和观测基线

在隔离测试目录重放 Cu111 的“输入修正后继续提交”、Ag111 的重复发现、Zn 的长 SCF 监控和旧作业 adopt/cancel 四条路径。记录每个阶段的工具发现次数、重复 schema 次数、prepare 次数、请求字符数、回执字符数、压缩点、任务恢复字段和终态分类。

### 阶段二 任务卡与压缩恢复

接入现有 task record 的短恢复摘要和 Codex compact 生命周期钩子。先做只读恢复测试，再做输入修正后的连续 prepare、submit 和 monitor 测试。该阶段不改变科学默认值和资源选择。

### 阶段三 工具发现和输入快照复用

实现 schema cache、按阶段索引和输入 snapshot reference。用 Cu111 与 Ag111 的同类任务比较 discovery 命中率、完整目录调用次数、POSCAR 参数字节数和 p95 回执大小。

### 阶段四 prepare、submit 和历史作业链路

抽取共享资源预检和脚本 materialization，绑定 preview 与 execute 的输入、资源和脚本 hash。补齐 adopt 后 cancel/reconcile 的连续入口，并覆盖固定核数和仅指定授权分区的资源场景。

### 阶段五 监控和真实验收

在用户授权的隔离测试区域验证提交、后台监控恢复、墙时风险、停滞判断、产物回收和科学资格分层。验收记录必须区分只读探路、真实执行、MCP/CLI 封装验收、回收解析和科学资格。

同一阶段还要使用真实候选复核 POSCAR 尾部、周期边界、固定层、真空和结构变换记录，使用一个几何不匹配的续算输入验证 `WAVECAR`/`CHGCAR` 门禁，使用一个环境缺少 `mpirun` 的节点验证失败分类，并覆盖 Gaussian/VASP 远端目录安全重试和历史作业 adopt/cancel。

量化验收目标如下。

| 指标 | 目标 |
| --- | --- |
| 同一阶段相同工具 schema 的 discovery 命中率 | 不低于 95% |
| 输入和资源快照不变时重复 `project_prepare` | 0 次新增准备 |
| prepare 到 submit 的输入 identity | 完全一致 |
| prepare 到 submit 的资源计划和脚本 hash | 完全一致 |
| 压缩后恢复字段 | task id、stage、next action、input revision、job ids 全部恢复 |
| 输入修正后的重复提交 | 不发生，或被 reconciliation 明确拦截 |
| 历史作业接管 | owner、精确 workdir、scheduler workdir 和 job id 全部核验后成功建记录 |
| MCP 重启后的后台 monitor | 已有 active monitor 可恢复，终态事件不重复 |
| 终态报告 | 明确区分 submitted、running、completed、collected 和 scientifically qualified |
| 结构参数传输 | 大文件一次上传或快照引用，后续调用只传身份和摘要 |
| 模型身份 | 覆盖度、slab、固定层、真空、参数 profile 与输入 hash 全部可追溯 |
| 几何门禁 | 非空尾部、周期切割、真空、最小距离、固定掩码和整体变换均有明确结果 |
| 续算资格 | `POSCAR`、`WAVECAR`、`CHGCAR` 与父几何不匹配时阻断或要求重新初始化 |
| 环境失败分类 | MPI、模块、可执行文件、资源、walltime、SCF 和科学不收敛分别归类 |
| 执行证据 | MCP、SSH、SCP、Slurm 的入口、作业、路径、退出码和产物 hash 可对账 |

## 七、需要单独复核的事实

1. **Codex 压缩阈值。** 当前历史日志证明压缩发生，但不能仅凭 5 次或 23 次压缩推断阈值异常。应读取本机实际生效的 `model_auto_compact_token_limit`、scope、post-turn compaction 和 hooks 配置，再做一次有记录的最小测试。

2. **Cu111 作业号。** 早期摘要出现 `44808/44809`。用户补充的会话核对确认 SevenNet 为 `44812`，MatterSim 启动器失败为 `44814`（`cn8`，缺少 `mpirun`）。旧稿中的 `44813` 仍待用 `latest_task`、提交回执和 `sacct` 复核，不作为确定作业号或退出码证据。

3. **MCP 协议缓存能力。** MCP 规范支持分页、缓存和 `listChanged`，但当前 Codex client、当前 Chem Compute server 和已安装 SDK 是否完整支持这些字段仍需源代码或最小集成测试确认。

4. **当前项目 facade 路由。** `unknown_server` 的发现错误需要用当前源码入口重新复现，区分客户端路由问题、工具注册问题和已安装副本陈旧问题。

5. **Zn 科学诊断阈值。** 需要用已保存的 OUTCAR、OSZICAR、检查点时间和 Slurm 记录复核首轮 SCF 停滞的判定规则，避免把一次任务观察直接推广为所有 VASP 任务的通用阈值。

## 八、方案取舍

方案优先修复 Agent 能否沿着已确认目标完成任务，再压缩工具目录和请求内容。已有 durable task authority、输入 identity、submission reconciliation 和 background monitor 能够承载恢复、幂等和监控事实，因此采用它们可以减少状态分叉和重复治理。

按需工具发现和 schema cache 可以显著减少上下文，但需要处理授权 scope、工具列表变化和客户端版本差异。输入 snapshot reference 可以减少完整 POSCAR 重复传输，但必须保留可验证 hash 和快照路径，避免只保留模型摘要。

监控摘要需要增加科学进展字段，但仍应把诊断结果作为观察和资格信号，不能直接替代领域科学判断。Codex Hooks 可以帮助压缩后加载短恢复摘要，但它们不能替代项目任务记录，也不能解决 CC Switch 的 `call_id` 续接错误。

## 九、结论

Cu111 精简回执子阶段仍出现重复发现、重复准备、完整结构传输和任务终点丢失。全线程重抓记录提供了更长时间范围的工具调用和压缩次数。Ag111 旧会话记录了更密集的重复发现。Zn、Sn 和历史作业案例暴露出任务恢复、预检一致性、监控解释和项目统计的跨引擎问题。

本轮已按这条最短路径完成 5.10 的 P0、P1、P2 日常工作流修复：任务恢复、一次调用提交、重复 job 复用与 uncertain reconcile、统一回执和事件状态、VASP scheduler snapshot 复用、轻量 status、collect+parse、按阶段工具发现、输入与候选引用、GROMACS submit 和 MLIP batch 均已落到源码和聚焦回归。真实验收仍把提交、完成、回收和科学资格分开报告；历史统计、科学收敛和跨任务资格工作继续按下表保留为未完成项。

## 十、本轮源码与验收记录

下表百分比按方案列出的行为和验证范围估算，满分包含有关的真实工作流复验。当前交付基线为 `fix/daily-gaps` 的 `c7c333624da78f14e4cf92103b520fbd2ccf78f3`：39 个文件（其中 34 个 Python 文件）已提交，27 个直接相关测试文件共 979 passed、70 个既有 ASE 弃用警告；改动文件 Ruff、repo contract 和 `git diff --check` 均通过。真实隔离工程 smoke 使用 `CHEM_COMPUTE_EVIDENCE_ROOT=/Users/yangz/Chem_Compute/evidence/optimization-20261126`，6 个自有作业均为 `COMPLETED 0:0`，57 个回收文件 hash 已核对，4 个隔离远端根已清理。工程 smoke 只证明链路可运行，不等于 VASP、Gaussian、MD 或 MLIP 的科学资格。

| 方案条目 | 完成度 | 已验证路径和源码 | 未验收路径或具体限制 |
| --- | ---: | --- | --- |
| 5.10 P0–P2 日常工作流交付 | 100%（源码与聚焦测试）；工程 smoke 完成 | 已完成一次调用提交、已知 job 直接复用、真正 uncertain 才 reconcile、统一提交回执和事件状态、VASP scheduler snapshot 复用、task-only status/collect 恢复、collect+parse、按阶段工具发现、Gaussian 实际 `input_file`/默认 bundle 身份、候选 sidecar、历史作业发现/adopt/reconcile/cancel facade、GROMACS submit、MLIP batch 及 ML training 无后端时的准确只读语义。27 个测试文件 979 passed；真实作业 `44830`（MLIP）、`44831`（VASP）、`44832_0`（array fallback）和 `44833`（Gaussian）完成并回收，证据见 `REAL_CLUSTER_SMOKE_REPORT.md`。 | native array 公共入口仍返回 `reviewed_slurm_script_requires_individual_submission`；MLIP batch MCP assist 仍要求 `execution_mode_requires_controlled`。两条路径均已在授权隔离目录通过 SSH/SRUN fallback 验证，但不能写成公共 MCP 入口全通。历史生产目录/真实数组映射和科学资格不在本行验收结论内。 |
| 3.1.1–3，3.1.7，5.1 | 80% | `chem_compute_project_tasks` 从现有任务事件恢复目标、终点、阶段、下一步、输入修订号和作业号。任务续接回归覆盖重载、改输入后的提交和已有作业时转对账。仓库 hook 使用 `SessionStart` 的 `compact`，模拟 SDK 测试按会话 ID 恢复短卡。本机 Codex 0.171 App Server 识别 hook，返回 `untrusted`。 | 桌面会话实际触发 compact、已安装副本和有效压缩阈值待复验。CC Switch 的 `call_id` 错误属于独立代理行为。 |
| 3.1.4，3.4.4 | 85% | 任务卡区分 prepared、submitted、running、completed、collected、scientifically qualified。VASP、Gaussian、MLIP 和 array fallback 的真实隔离作业均取得调度终态；源码回归覆盖统一回执、回收、解析和已确认 `FAILED`、`TIMEOUT`、`CANCELLED` 终态在后续 running 读取中保持不降级。 | 各引擎真实科学计算、科学资格和完整研究闭环仍未验收。 |
| 3.1.5，3.1.10 | 30% | 现有项目任务列表和任务卡可先读历史记录，按会话恢复减少跨项目串用。 | 尚未以完整 Cu、Ag、Sn 历史资产核对项目统计。不同状态、尝试、历史结果与筛选总数的全项目口径尚未统一。 |
| 3.1.6，3.5.11 | 40% | POSCAR 输入、化学键和周期表示的检查与科学评估分开。任务卡可以保留待审阅问题。 | 尚未重放实际修饰界面并核验研究意图延续。 |
| 3.1.8–9，3.4.1–3，5.6 | 75% | `project_background.py` 自动给路径已绑定的单 VASP 作业选择进展采样，回执覆盖电子步、离子步、最大力、NELM、检查点和剩余墙时。测试覆盖停滞、墙时、重启和终态去重。 | 动态数组仍按通用 Slurm 观察，真实 Codex 唤醒和 Zn 日志阈值未校准。 |
| 3.2.1–4，3.2.10，5.2 | 80% | `chem_compute_list_tools` 支持项目 facade 按名读取、六阶段索引、版本复用和刷新。源码 stdio 实测 VASP prepare 索引 7 项，固定 schema 查询返回 `not_modified=true`，完整目录仍保持稳定排序。`authorized_nodes` 已进入 prepare plan、submit schema 和提交回执。 | 当前 MCP SDK 1.28.0 协商 2025-11-25，原生发现公布 `listChanged=false`。Codex 自动持有版本、真实会话 95% 命中率和回执 p95 待测。 |
| 3.2.5–6，5.3 输入复用 | 80% | 现有 `local_bundle_dir`、POSCAR 路径、Gaussian 实际 `input_file`、默认 bundle 和 candidate sidecar 均可传引用并参与 identity/hash；VASP 已准备输入匹配时重复 prepare 跳过写入，真实 VASP/Gaussian/candidate smoke 完成暂存、读回和 hash 核验。 | inline POSCAR 编译、远端 VASPKIT 与 NEB 的复用仍依原有暂存路径，实际 Cu/Ag 请求体积和科学输入复用收益待测。 |
| 3.2.7–9，3.6.2，5.3 资源和脚本 | 80% | 普通 VASP 在写入前解析提供的资源，并在预览显示候选节点、分区、rank、启动器、模块、可执行文件和脚本哈希。聚焦回归比较准备到提交的输入、资源、脚本和租约范围，拒绝漂移。 | 不附资源参数的建模预览仍可用。真实节点环境、应用侧部署和跨引擎脚本复用待验收。 |
| 3.3.6，5.4 | 85% | 任务修订记录旧新哈希、原因和下一步动作。模拟调度测试覆盖确定性预检失败后续提、补改 POSCAR 后重新绑定到独立租约范围内目录，以及已有作业或不确定提交时转对账。 | Cu111 实际修正和提交的完整重放待验收。 |
| 3.3.1–3，5.5 | 85% | 同一 facade 串接历史作业的只读发现、adopt、reconcile 与 cancel。测试核验 owner、job ID、应用及调度 workdir，覆盖同目录其他作业和取消范围不足。 | 真实 squeue/sacct 和历史数组目录映射待验收。 |
| 3.3.4，3.6.1 | 90% | 准备回执显示计划启动器、模块、可执行文件和资源；生成脚本在启动节点检查 launcher、可执行文件和指定的 MPI 库。旧的 `44823` launcher 缺失故障仍被准确归类为 `cluster_environment`，新 VASP `44831`、array fallback `44832_0`、MLIP `44830` 和 Gaussian `44833` 在隔离目录完成工程 smoke。 | native array 公共 reviewed 入口仍需逐项提交，MLIP batch MCP assist 仍需 controlled fallback；异构节点自动选择和科学资格仍未验收。 |
| 3.3.5，3.6.10，5.7 | 90% | SSH/SRUN fallback 通过既有 `chem_compute_real_run_record` 核对授权记录、输入身份、Slurm 作业与项目任务；VASP、Gaussian、MLIP 和 array smoke 的回收产物均复算 SHA-256，57 个文件与远端一致，四个隔离远端根按记录清理。 | GROMACS/MD 专项远端传输和跨引擎真实科学资格仍待验收；fallback 证据不冒充公共 MCP facade 已全通。 |
| 3.4.5–6，3.5.2–3 | 35% | 已有输入身份、输出来源和独立科学评估，验证未达力阈值、SCF 未收敛与结果缺失。 | MLIP、DFT 与 MD 的配对资格尚未在原项目验收。 |
| 3.5.1，3.5.6，5.8 模型身份与比较 | 60% | 显式声明的吸附物、覆盖度、slab 与固定层、晶格、真空和方法版本随经核验的输入哈希保存，VASP 准备、提交及科学评估复核同一身份。测试拒绝替换方法版本和原地修改 K 点。 | 跨任务的配对参数自动锁定、真实覆盖度和层策略复核、下游 MD 配对仍待验收。 |
| 3.5.4，3.5.9–10，5.8 几何 | 65% | POSCAR 解析检查非空尾部与坐标，领域入口读取最终 Selective Dynamics 掩码。周期几何评估保留原始输入、变换来源和哈希。 | Cu111、NO3 和原 MCP-024 候选的数据复验待完成。 |
| 3.5.5 | 0% | 已有几何真空量度。 | 尚未执行真空厚度、能量、力和偶极策略的收敛对照；本轮工程 smoke 不属于科学收敛计算。 |
| 3.5.7–8，5.8 续算与资格 | 75% | 绑定 checkpoint 和父输入、错误几何回归、正常终止、活动原子力及最后 SCF 检查均可本地验证。科学入口增加完整 `vasprun.xml` 检查和哈希，要求 XML 的任务可设 `require_vasprun_xml`。 | 旧流程仍支持 OUTCAR-only。真实 Zn checkpoint、实际 XML 和最终 MD 初始结构待确认。 |
| 3.6.3，3.6.5，3.6.8，5.9 暂存 | 80% | VASP、Gaussian、MLIP 和 candidate sidecar 已在隔离目录完成暂存、读回、hash 核验和受限回收；Gaussian `44833` 的一次 `collect(parse=true)` 返回 `parser_status=ok`、正常终止和 SCF 摘要，VASP `44831` 完成受限 collect。 | GROMACS/MD 专项暂存和跨引擎统一传输仍待真实验收；工程解析摘要不等于科学资格。 |
| 3.6.4 | 95% | 源码 MCP 新进程通过 stdio 握手，按阶段发现和固定 schema 查询正常。最新真实工程路径包含 MLIP `44830` 的 status/collect、VASP `44831` 的 submit/reuse/status/collect、array fallback `44832_0` 和 Gaussian `44833` 的一次 submit/collect+parse；回执 schema、task-only `project_root` 恢复和输入身份问题均有聚焦回归。 | native array 公共 reviewed 入口和 MLIP batch MCP assist 的能力限制仍在；安装副本同步、站点 `sstat`、远端 XML 读根和科学资格仍待通过隔离范围实机验收。 |
| 3.6.6–7，3.6.9，5.9 授权 | 65% | 现有 lease 继续覆盖普通操作。顶层和嵌套 resources 共存时保留 `UNLIMITED`，已在正常入口测试。 | 当前实际站点 lease、跨引擎排除节点和无时限授权的执行账单待验收。 |
| 3.6.11 | 100%（本项工程验收） | 用户本机 VASPKIT 1.5.0 经源码 MCP router 的本地 PTY 入口完成真实 Cu64/N1/O3 共 68 原子的 POSCAR task 402 重放。三组隔离案例均退出码 0：保留交错的 32 原子底层固定掩码、从无约束副本重新生成完全相同的掩码、以及在原固定掩码上保留额外 `F T T` 单方向约束。菜单实际读回显示可选择至第 68 个原子；输出几何、晶胞、元素顺序和完整 Selective Dynamics 标记均逐项核验。源码 `chem_compute_project_prepare` 还通过 task 402 在隔离 bundle 中按 `bottom_layers(layer_count=2)` 重新生成并完成 POSCAR 策略审计，临时 VASPKIT sidecar 清理，正式源 POSCAR 未修改。 | 原始 task 402 用户补丁的独立构建来源尚未找到；验收依赖已安装二进制路径与 SHA-256。真实验证证明当前源码入口与该二进制对这一 68 原子结构及给定掩码工作，不推断补丁内部改动原因，不扩展为全部 VASPKIT 菜单、桌面已安装 Chem Compute 副本、VASP 计算或科学资格通过。 |

历史基线提交 `ed9130b` 的两组聚焦测试（407 和 48 项）、Ruff、Git diff 检查、仓库契约及临时安装副本握手记录继续保留，但不覆盖本轮交付。用户层和仓库层配置中仍未发现显式的数值或布尔压缩覆盖，生效的模型默认阈值及真实压缩后的桌面回合尚未测定。

本轮源码入口与隔离集群证据已完成更新。只读探路确认 `yzw-cluster` 的 `gengzi` 身份、专用根归属、节点健康和已有作业排除；实际 smoke 固定到实时空闲健康的 `cn2`，所有任务均位于用户专用隔离根。作业 `44830`（MLIP batch）、`44831`（VASP project facade）、`44832_0`（array fallback）和 `44833`（Gaussian project facade）均为 `COMPLETED 0:0`；`44828`、`44829` 为辅助 MLIP runtime 证据。VASP 重提交返回 `submission_reused=true` 且无副作用，Gaussian 一次 collect+parse 返回 `parser_status=ok`。`final-remote-observations.json` 记录作业、路径、命令、退出码和 57 个逐一 SHA-256，`cleanup.json` 记录四个隔离远端根的清理结果；完整报告为 `/Users/yangz/Chem_Compute/evidence/optimization-20261126/REAL_CLUSTER_SMOKE_REPORT.md`。

公共 native array reviewed 入口仍返回 `reviewed_slurm_script_requires_individual_submission`，MLIP batch MCP assist 仍返回 `execution_mode_requires_controlled`。按当前授权，分别用源码 fallback 和 SSH/SRUN 在同一隔离范围完成了工程验证；这两个结果只证明 fallback 链路可用，不能写成公共 MCP 入口已无能力限制。早期源码 MCP 作业 `44824` 的 `PENDING`/取消记录保留为调度保护和状态恢复证据，不替代本轮已完成作业的终态证据。所有 smoke 均只证明工程链路，未证明科学资格。

### VASPKIT task 402 真实固定层重放

本轮已补做真实验证，原“本轮未运行用户 VASPKIT 补丁二进制，也未重放真实固定层结构”状态已过时。此前将“未定位到”说成“本机没有”的判断也已纠正。用户本机命令 `/Users/yangz/.local/bin/vaspkit` 指向 `/Users/yangz/.local/opt/vaspkit-1.5.0/bin/vaspkit`，实测版本 `VASPKIT Standard Edition 1.5.0 (01 Jan. 2024)`，SHA-256 `e8457cf8afcbccf3d81ce0e4bf9dc8667fd0c687c991146cf91691787663f551`。通过 `CHEM_COMPUTE_COMMAND_VASPKIT` 将验证固定到该绝对二进制路径。

真实输入为用户项目 `/Users/yangz/Codex/氨基酸电催化机器学习/work/AgCu_NO3RR_20261122/formal/Cu-NO3-bridge-00-a000/POSCAR`，SHA-256 `4ffac0549ec7d9ccf0ceaba287e13d8e997d9f93e1357f22c161ca9792ee3d87`。同目录 `structure_rebuild_receipt.json` 将 64 个 Cu 基底原子绑定到验收洁净面并记录 `fixed_Cu_count=32`、`mobile_Cu_count=32`；四个 NO₃ 原子可动。固定的 Cu 索引交错分布，未以连续“前 32 个原子”替代策略。独立验证 evidence root 为 `/Users/yangz/Chem_Compute/evidence/vaspkit-402-replay-20261126-ykollg/`，其中 `identity.json`、`checks.json`、三组 task 402 回执、`inside-project-prepare.json` 和 `inside-project-checks.json` 保存入口、版本、路径、输入/输出 hash、PTY 输出与逐项核验。

三组直接 task 402 重放和一次源码 MCP 项目准备均在本机隔离副本执行；正式 POSCAR 和 VASPKIT 二进制未修改。真实工程结果确认 task 402 可在该 68 原子结构中写出 `POSCAR_FIX.vasp`，其固定掩码、几何、晶胞及元素顺序符合预期，退出码均为 0。此项只验证用户给定输入上的 VASPKIT/MCP 工程链路，不代表随后 VASP 作业运行或科学资格已经通过；补丁原始构建脚本/独立源码未定位，故不对补丁内部修复机制作结论。

### 已有作业 44820 的终态与产物

事件 `607ef219a1d64396819474402ddbacce` 引用的不可变快照已复算，SHA-256 为 `930afac1346f7deef81b2b49017ba23c83f01d6884922b045539bfe0ac19baac`。快照记录 `yzw-cluster` 作业 `44820` 在 `cn11` 以 `COMPLETED 0:0` 结束，且事件字段 `scientific_success=false`。本轮只读复核时活动态 `scontrol show job` 已返回 `Invalid job id`，Slurm accounting 的 `sacct` 仍确认 allocation、batch 和 VASP step 均为 `COMPLETED 0:0`。`events.jsonl` 原始行仍显示 `handled=false`，但同一目录的 `handled.jsonl` 已有对应 event_id 回执，因此不重复 acknowledge。

任务 `si-static-srun` 的 `OUTCAR`、`OSZICAR`、`CONTCAR` 和 `vasprun.xml` 已回收。持久化记录中 retained manifest 的本地和远端 SHA-256 一致，分别为 `OUTCAR` `e98dd515…`（49,180 bytes）、`OSZICAR` `90ecc992…`（1,204 bytes）、`CONTCAR` `7400752f…`（512 bytes）和 `vasprun.xml` `9495d60f…`（40,247 bytes）；输入身份也已记录。早期评估响应曾报告另一组 `analysis_id` 和 `scientific_qualification_passed=true`，这只能作为当时返回的解析证据，不能单独替代后续权威任务记录。

任务目录持久化的事件依次为 collect、analyze、assess。早期主记录 `01795636164426630000-553173738f944a16afd963cefe82a478.json` 曾出现 `qualification_ceiling=not_qualified`、缺少 `scientific_qualification_passed` 和完整 `assessment` payload，但同时写入 `lifecycle_stage=scientifically_qualified`，属于记录字段失配。后续不可变 assess 记录 `01795644724119777000-27689acd64c84963b76e6000ce05c3df.json` 已持久化 `status=accepted`、`scientific_qualification_passed=true`、`qualification_ceiling=engineering_validation`、完整的输入与输出身份、`analysis_id=analysis.75ebc87aad849a2d027a778558881557e452d7529d9a340095e570472f2e1740`、`output_origin=local_import` 和解析契约 `chem.compute.vasp.output.v2`。通过当前源码入口重建的工作台投影为 `completed` / `engineering_only`，且 `needs_attention=false`。因此本案例可确认调度终态、四个产物的回收与 hash、输入输出身份和工程验证层级；`publication_ready=false` 仍成立，工程验证通过不等于发布资格或完整科学结论。记录中没有足够证据确认先前评估是否经过在线 MCP/gRPC dispatch，本轮没有调用旧的在线进程。
