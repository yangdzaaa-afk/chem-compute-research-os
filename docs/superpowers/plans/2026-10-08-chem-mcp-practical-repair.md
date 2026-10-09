# Chem Compute MCP 实用化修复计划

> **给夜间自动执行的 Agent：** 按任务顺序执行；每个任务先补失败测试，再做最小修改，再跑聚焦验证。除非涉及真实集群提交、取消、删除或覆盖，否则不再向用户逐项索要确认。

**目标：** 保留远端计算的安全边界，同时让用户只确认一次项目范围，MCP 自动完成内部授权、准备、提交、观察和收集记录，不再要求用户手写内部票据，也不把“生产级准备”当作普通探索计算的入口。整个修复批次按依赖顺序自动推进，不逐项等待确认。

**架构：** 将“是否允许执行”和“结果质量如何”拆成两条线。项目租约负责目录、集群、引擎、资源和有效期；MCP 在租约内自动生成内部 ticket、attempt、action、输入哈希和生命周期记录。科学检查只产生可见警告和报告，路径越界、无项目授权、资源超限、覆盖、删除、取消和调度器绕过仍然硬阻塞。

**技术栈：** Python、现有 `tools/mcp` router/domain servers、`chem_compute_core` 持久 authority、SQLite 本地权威、SSH/SLURM runner、ASE/pymatgen/现有引擎适配器、PowerShell 安装器、pytest、Ruff、`compileall`。

**依据：** 当前仓库审查基线、`TASK-0233` readiness、现有 R-01 至 R-24 问题记录；外部设计参考包括 [MCP 当前授权规范](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)、[MCP 安全最佳实践](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)、[AiiDA provenance](https://github.com/aiidateam/aiida-core)、[Slurm sbatch](https://slurm.schedmd.com/sbatch.html) 和 [ASE/材料计算工作流索引](https://mle4217-5219.matsci.dev/high-throughput/codes)。MCP 规范将本地 `stdio` 与 HTTP OAuth 授权区分；本方案使用项目级操作租约，不新增 OAuth 服务或运行时依赖。外部项目只用于设计参考。

## 全局约束

- 用户确认的是项目范围和资源边界，不需要填写 `ticket_id`、`attempt_ref`、`input_sha256` 等内部字段。
- 项目授权覆盖用户确认的项目周期或明确结束日期，可撤销；不得因为单次任务完成或固定的 7/30 天期限而要求重新填写票据。项目授权仍绑定当前项目、指定集群、指定引擎、远端根目录、资源上限和允许操作；每次具体操作的内部记录由 MCP 自动派生。
- 授权、执行记录和计算证据写入配置好的仓库外证据根，并在其中按规范化后的项目身份隔离。优先读取当前机器已配置的 `CHEM_COMPUTE_EVIDENCE_ROOT` 或项目认可的本机配置；缺少配置时给出可理解的诊断，不得退回项目目录、当前目录或 `D:\SYSTEM\Desktop\tmp\zrt`。
- 查看、日志、状态和只读预检不要求复杂执行票据；准备、物化、提交、收集自动派生内部记录。
- 取消、覆盖、删除、清理、路径越界、资源超限和通用 `sbatch`/`qsub` 绕过继续硬阻塞。
- VASP、Gaussian、MD 大型计算继续在集群执行；本机只负责轻量准备、路由、检查和结果收集。
- 夜间批处理不提交、取消、删除或覆盖真实集群作业，不修改其他项目，不输出密钥，不把真实执行记录写入源码仓库根目录。
- 用户此前要求卸载本机 Chem MCP；本计划不重新安装、不重新注册、不改 Codex MCP 配置。以当前源码启动新进程验证。若后续用户明确要求重新安装，再单独执行安装与重启检查。
- `production_ready`、`promoted_production`、`publication_ready` 只保留兼容读取和历史报告用途，不再作为普通执行入口门禁。
- 用户可见状态统一为：`execution_allowed`（能否安全执行）、`quality_status`（数值/科学检查结果）、`scientific_warnings`（需要人工判断的风险）、`evidence_level`（输出证据强度）。
- 不得把 parser success、scheduler completed、fixture、fake runner、dry-run 或哈希一致解释成科学成功。

## 阶段总览

| 阶段 | 对应审查项 | 夜间结果 |
|---|---|---|
| A | R-12、R-14 | 状态术语和门禁职责分开，旧生产字段不再阻塞普通计算 |
| B | R-01.1、R-12 | 每个项目自动发现自己的目录并建立项目授权租约 |
| C | R-03、R-12 | MCP 自动生成内部授权和生命周期字段，调用方只传科学输入 |
| D | R-12、R-14 | 查看/准备/运行/管理四类风险分开，错误能直接告诉用户怎么处理 |
| E | R-04、R-05、R-06、R-07、R-08 | 先准备和读回输入，再做预检；已有目录可用；不再出现物化与预检死循环 |
| F | R-05、R-06、R-07、R-08、R-09 | 统一项目级 `prepare/submit/status/collect` 入口，VASP/Gaussian/MD/ML 共用外层体验 |
| G | R-05 至 R-11 | 科学结果变成警告和报告，不能误称科研结论 |
| H | R-13、R-14 | 源码、安装副本、新进程和旧进程可诊断，路径和密钥问题可发现 |
| I | R-05 至 R-10、R-17 | 只做最小本地验证、远端只读探测，以及条件允许时在新建隔离目录中进行输入 stage/readback；不提交调度作业、不选定或写入用户计算目录 |
| J | 全部 | 测试、文档、源码新进程验证、按本轮归属提交并形成夜间收尾报告；不重装本机 MCP |

## 新增问题与修复任务对照

以下新增问题来自本轮源码调用链审查；状态在 `CHEM_COMPUTE_AUDIT_REPAIR_TRACKER.md` 中逐项勾选，不以计划写完或测试通过代替完成。

- [x] **R-15 项目入口仍受旧授权门禁阻断：** `project_submit`/`project_collect` 必须先验证真实项目租约，再自动派生内部记录；不允许伪造 `project_lease` 引用。（任务 2、3、4、6）
- [x] **R-16 项目身份与路径不够实用：** 能可靠识别当前 Codex 项目时默认使用该目录；多项目隔离；移除固定 `zrt` 回退。（任务 2、8、9）
- [ ] **R-17 VASP 输入准备闭环待验证：** 当前工作树已包含并注册 `vasp_materialize_input_bundle` handler；仍需核验新源码 router 的真实工具发现、授权范围内 staging、读回和完整 preflight 顺序。（任务 5）
- [ ] **R-18 目录规划与校验规则不一致：** 项目内合法的旧目录可继续使用；目录名不同只提示，不放松项目归属和路径边界。（任务 5）
- [x] **R-19 router 字段转发和错误结构不一致：** 修复嵌套 preflight 参数丢失、调用输入与 handler 实收不一致、空错误码和 Gaussian 提交回归。（任务 3、4、9）
- [x] **R-20 任务引用语义混用：** 分清任务图节点、计算运行和逻辑任务编号，确保自动绑定指向真实可执行节点。（任务 3）
- [x] **R-21 Gaussian 自动授权链未闭合：** 项目范围内提交与收集使用真实租约派生内部票据，不能要求用户手填；测试必须覆盖 REVIEW/BLOCK 分界和参数透传。（任务 3、4、6）
- [x] **R-22 MD/ML 项目入口缺失：** 只暴露当前存在的操作并如实探测后端；未配置时明确报告，不返回假成功。（任务 6）
- [x] **R-23 authority 失败与运行时漂移难诊断：** 提供可读原因及源码版本、模块路径、解释器、工作目录等信息；磁盘安装副本一致不能冒充旧进程已加载新代码。（任务 8、9）
- [ ] **R-24 授权数据、证据与密钥落点风险：** 权威数据写仓库外证据根并按项目隔离；仓库内现有数据库先查明来源，不擅自删除；密钥只迁移引用、不打印或提交。（任务 2、8、9）

## 任务 1：统一状态和门禁职责

**文件：** `tools/mcp/chem_mcp_server.py`、`tools/mcp/servers/authorization.py`、`tools/mcp/servers/vasp.py`、`tools/mcp/servers/gaussian.py`、`tools/mcp/servers/md_engine.py`、`tools/mcp/servers/ml.py`、相关 schema 和聚焦测试。

**操作：**

- 找出所有将 `production_ready`、`promoted_production`、`publication_ready`、`can_promote_to_success` 当作执行阻塞条件的分支。
- 将执行门禁改为只检查项目授权、项目归属、路径、资源、覆盖/删除风险和后端可用性。
- 项目入口返回的 `execution_allowed` 必须由真实租约验证、路径/资源检查和委托预检结果决定；不能直接把用户传入的 `execute=true` 当作许可，也不能把未收敛等科学警告自动改成安全阻塞。
- 保留旧字段出现在兼容输出中，但在新结果中增加四个用户可读字段，并明确它们互不替代。
- 将未收敛、虚频、采样不足、ML 外推、结构距离异常放入 `scientific_warnings`，除非属于输入非法或安全越界，不得直接阻止探索计算。

**验证：** 增加“科学警告存在但租约/路径/资源有效时 `execution_allowed=true`”和“路径越界或无真实租约时，即使科学状态正常仍为 `execution_allowed=false`”测试；运行受影响 MCP router 测试和 Ruff。

## 任务 2：项目目录发现和项目授权租约

**文件：** `tools/mcp/servers/authorization.py`、`tools/mcp/chem_mcp_shared.py`、安装器/wrapper、授权 schema、授权测试。

**操作：**

- 以当前 Codex 会话工作目录作为项目身份；解析真实路径后拒绝越界和不一致的符号链接路径。不同会话项目必须拥有不同的授权和证据子目录。
- 内部授权记录写入已配置的仓库外证据根下的项目隔离目录；本机有 B 盘证据配置时沿用它，不写入源码仓库，不创建跨项目共用的固定票据目录。
- 新增项目租约入口：输入只包含项目路径、目标集群、允许引擎、远端根目录、资源上限、项目结束日期或生命周期策略和停止条件。
- 项目租约覆盖完整项目的多次准备、提交、观察、收集和重跑；默认结束点由用户确认的项目周期决定，不设置未经用户要求的 30 天硬上限。记录授权人/来源、创建和结束时间、撤销状态、项目根、远端根、资源范围和允许操作。
- 长期未活动租约可以提醒检查；项目范围未变且仍在确认周期内时，不要求用户重新填写内部票据。范围变化、项目关闭、过期或撤销后停止派生新操作票据。
- 同一项目后续操作复用真实存在且仍有效的租约；不能根据项目摘要哈希伪造授权引用。租约过期、撤销、项目路径变化或集群/资源超范围时自动拒绝。
- 保留旧 `authorization_create_ticket` 的兼容读取，但不再把内部字段作为用户入口的必填项。

**验证：** 用两个临时项目目录建立两个租约，确认仓库外证据目录完全分开；测试项目周期结束、撤销、符号链接越界、资源超限、证据根缺失诊断，以及 `zrt` 路径不再被默认选中。

## 任务 3：内部授权和生命周期字段自动生成

**文件：** `tools/mcp/chem_mcp_server.py`、`tools/mcp/execution_authority.py`、`packages/chem_compute_core/src/chem_compute_core/execution_lifecycle.py`、`packages/chem_compute_ops/src/chem_compute_ops/persistent_task_authority.py`、对应测试。

**操作：**

- 在 router 进入执行类工具前，先解析并验证确实存在的持久项目租约，再根据租约、工具名、当前输入和任务引用自动生成 `authorization_ref`、`attempt_ref`、`action_kind`、`input_refs`、`input_sha256`、`idempotency_key`。
- 用户没有传这些字段时自动补齐；用户传入时只允许作为一致性校验，不能覆盖项目租约范围。
- 明确区分 `task_node_ref`、`run_ref`、`logical_task_id`，并提供统一映射，不再把逻辑任务 ID 当 TaskGraph 节点 ID。
- 处理重复调用时复用幂等记录，不重复创建不可追踪的 attempt。
- authority 初始化失败不得静默吞掉；错误必须说明项目目录、证据目录、数据库、源码路径、Python 解释器和下一步修复动作。

**验证：** 调用一个只提供科学输入的 VASP/Gaussian 工具，确认返回的内部字段已生成且写入持久 authority；重启 SQLite 后可恢复；字段缺失、阶段乱序和绑定漂移仍被拒绝；错误信息不再只显示“授权失败”。

## 任务 4：按风险分层路由

**文件：** `tools/mcp/chem_mcp_server.py`、`tools/mcp/execution_authority.py`、各 domain server 的工具元数据和 router 测试。

**操作：**

- 将工具分为查看、准备、运行、管理四类。
- 查看类包括能力探测、状态、日志、输入预览、只读 preflight；不要求复杂用户票据。缺少写权限配置不能阻断只读诊断。
- 准备类包括本地物化、远端 staging、输入读回；自动使用项目租约并记录文件清单。
- 运行类包括专用引擎提交、观察和收集；在租约范围内自动生成内部授权，但仍检查引擎、项目、资源、作业归属。
- 管理类包括取消、覆盖、删除、清理；必须针对具体对象再次确认并检查归属，不能由普通项目租约无限放开。项目授权不能被解释为取消、覆盖或删除授权。
- 通用 shell 继续拒绝直接 `sbatch`/`qsub`；增加简单的项目级专用提交入口作为替代。

**验证：** 同一项目租约下，查看和输入预览不再被票据字段阻塞；准备和提交可以自动生成内部记录；取消、删除、覆盖和越界资源仍返回明确阻塞；通用 shell 绕过测试继续通过。

## 任务 5：修复输入准备、远端 staging 和 preflight 顺序

**文件：** `tools/mcp/servers/vasp.py`、`tools/mcp/servers/gaussian.py`、`tools/mcp/servers/md_engine.py`、`tools/mcp/servers/ml.py`、远端传输 helper、相关测试。

**操作：**

- 固定顺序为：本地生成 -> 本地快速检查 -> 远端 staging -> 远端逐文件读回 -> 完整 preflight -> 可选提交。当前工作树已出现 VASP staging handler 与工具注册；修复重点是验证整条调用链而不是重复添加同名入口。
- 预检不得要求远端已经存在尚未 staging 的 `INCAR/KPOINTS/POSCAR/POTCAR` 或 Gaussian/MD/ML 输入。
- 所有引擎统一提供最终输入字节包、文件名、大小和 SHA-256；远端读回只验证本次允许写入的隔离目录。
- 已有目录只要属于当前项目、元数据和输入归属可核对就允许；非标准名称改为 warning。路径越界、重复逻辑任务、归属不明、覆盖已有文件仍阻塞。
- 不把 VASP 现有闭环扩大解释成 Gaussian、MD、ML 已完成；各引擎分别记录实际状态。

**验证：** 用空的远端隔离目录验证 staging 后 preflight 能读取输入；用已有合法目录验证 warning 放行；用越界目录、重复任务和已有文件覆盖尝试验证阻塞；确认本地和远端清单逐项一致。

## 任务 6：统一项目级引擎入口

**文件：** router facade、`packages/chem_compute_campaign` 的项目执行服务、VASP/Gaussian/MD/ML plugin、CLI/MCP schema 和测试。

**操作：**

- 提供面向用户的 `project_prepare`、`project_submit`、`project_status`、`project_collect` 入口，输入只包含项目、任务、引擎、结构/参数和资源边界。当前工作目录能可靠识别时默认使用它；识别不可靠时才提示用户选项目，不要求用户填写内部授权字段。
- 入口内部调用已有 domain handler，不复制 runner、CAS、artifact、authority 或 parser。
- `project_submit` 只能选择专用引擎 runner；不能接收任意 shell 命令。
- 本机只生成输入、检查依赖和提交意图；VASP/Gaussian/MD 的大型计算继续交给集群。
- 保持旧工具可用，逐步把旧工具包装到统一入口，不一次性删除旧字段和旧名称。

**验证：** 为 VASP、Gaussian、MD、ML 各做一个 source-backed 最小调用，确认能生成内部记录和明确的后端状态；没有后端时返回“后端未配置”而不是伪造成功；CLI 与 MCP schema 一致。此任务只修统一入口与如实诊断，不等于补齐 MD 长采样、ML 训练或不存在的集群后端。

## 任务 7：科学警告、报告和证据分层

**文件：** `packages/chem_compute_ops` 报告 projection、各引擎 qualification/parser、knowledge/claim 入口、报告测试。

**操作：**

- 报告至少分成：执行是否完成、输出解析、数值检查、科学警告、证据来源和限制说明。`execution_allowed=true` 只说明在项目授权和安全边界内可以尝试执行，不代表数值收敛或科学判断通过。
- 未收敛、虚频、采样不足、模型外推等科学质量问题可以作为警告展示，不应自动阻止用户进行明确的探索性后续计算；但它们不能被静默当作合格结果，也不能自动作为下游可信输入或进入 claim-release。文件损坏、输入不完整、结构无法解析、路径越界和权限不足仍是硬阻塞。
- 任何缺少真实输入/输出/解析来源的结果只能标记为工程检查或辅助证据，不能自动进入 claim-release。
- 文献结果必须记录来源链接、抓取时间、来源类型、提取内容和人工复核状态；metadata 不得直接变成结论证据。
- `claim-release` 和 peer-review 继续只消费持久 artifact/provenance/evidence/qualification；这不阻止用户查看探索性报告。
- 删除或改写“生产级准备”作为日常用户入口的文案，改为“可执行/有警告/待后端验证”。

**验证：** 用一个 parser 成功但未收敛的样例，确认报告允许查看但带 warning；用缺少输入哈希的样例，确认只能输出限制报告；用完整持久证据样例，确认才可进入现有 claim-review 流程。

## 任务 8：多项目、多进程和安装副本诊断

**文件：** `tools/mcp/runtime_parity.py`、`chem_mcp_server.py` 诊断工具、Skill/README 和测试；安装器只做只读检查，不更改当前卸载状态。

**操作：**

- 新增运行时诊断：源码路径、版本、提交号、模块路径、文件哈希、Python 解释器、工作目录、进程启动时间和配置来源。
- 新源码进程通过 `tools/list` 和最小 `tools/call` 报告实际加载版本；旧进程明确提示需要重启，不把磁盘 parity 当作内存代码一致。安装副本只做只读盘点；依照用户此前卸载要求，不自动重装、重新注册或覆盖本机 Codex 配置。
- 测试 Windows 绝对路径、Linux 路径、相对路径、符号链接、无 `--chdir`、两个项目并行和旧进程漂移。
- Skill 只引用真实工具名和当前 schema；重复或过时入口标为迁移别名，不作为第二权威。

**验证：** 源码新进程可报告源码路径、模块哈希、版本和工作目录；本机已卸载的安装副本保持未安装状态，不改 Codex 配置；两个临时项目在仓库外证据根下的授权目录互不相同；不出现 `D:\SYSTEM\Desktop\tmp\zrt` 默认路径。

## 任务 9：密钥、路径和测试契约

**文件：** 本机配置模板、provider/secret 读取代码、路径策略、`test_compute_router_sanitizes_handler_exception` 及新增跨平台测试。

**操作：**

- 发现明文 Materials Project API key 时不得打印、提交或写入测试输出；按安全方式迁移为环境变量/凭据引用，并验证提供方能读取，不在源码或计划文档中保存密钥值。
- 对 ticket root、evidence root、project root 做同一套规范化、越界检查和项目隔离；证据根配置不存在时诊断并停止真实写入，不得回退到仓库内目录或固定的 `zrt` 目录。
- 统一异常返回结构；`exception_code` 为空时不返回，避免测试和调用方把空字段当成有效错误码。
- 不把当前电脑的 B 盘 Python 或项目路径写进通用源码默认值；安装器优先使用本机显式配置和 PATH。

**验证：** 运行 secret 扫描、路径越界测试、异常响应回归测试、Ruff、`compileall` 和 PowerShell safety check。

## 任务 10：引擎能力缺口盘点与防止误报

**文件：** R-05 至 R-10 涉及的 VASP/Gaussian/MD/ML/structure/literature/knowledge 模块和相应文档。

**操作：**

- VASP/Gaussian/MD/ML：只核实本轮实际涉及的 router、输入、后端探测、结果读取和警告链；不能因为 facade 返回成功就声称真实引擎可用。
- 将 slab/吸附/缺陷/掺杂/NEB/phonon/弹性、Gaussian IRC/TS、MD 长采样、ML 训练与模型权重来源、结构搜索和 VASP 复算、文献追溯与报告消费分别登记为能力缺口。每项标明是否可调用、是否真实后端、已验证到哪一步和下一项最小验证动作。
- 本夜间批次不从零补造缺失的科学后端、不安装大型科学软件、不提交真实计算；对已有工具只修复 MCP 入口和报告边界。真正补齐引擎/科学工作流作为后续独立能力任务，避免把空接口或后端未配置伪装成完成。
- 文献和知识的来源必须可追踪；报告可供探索查看，但未经人工复核和持久证据绑定不得释放为科研结论。

**验证：** 每个领域至少一个 source-backed 输入/解析/警告测试；可连接的集群后端只做用户项目隔离的只读探测或最小输入验证，不提交正式计算。

## 任务 11：收尾、同步和夜间边界

**文件：** `TASK_REGISTRY.md`、`TASK_LOG.md`、`TEST_EVIDENCE.md`、`CAPABILITY_REGISTRY.md`、`CHEM_COMPUTE_AUDIT_REPAIR_TRACKER.md`；不更改本机安装副本。

**操作：**

- 每个阶段完成后勾选实际验证，不用“代码存在”代替验证。
- 将 R-01 至 R-14 的状态改成实用化语义：已可调用、仅本地验证、已连接后端、待真实运行、未知；不再把“生产级准备”作为普通入口状态。
- 用源码入口和源码新进程完成验证；不重装、不重新注册、不覆盖本机 Codex 配置。旧进程不强制终止。
- 仅提交确认属于本轮的源码、测试和必要文档；不提交外部 evidence、密钥、远端作业记录、授权数据库或项目临时数据。
- 若配置和测试全部通过，再进行普通 Git 提交和非强制远端推送；若推送失败只记录，不重复修改权限或强推。

**验证：** 受影响聚焦测试、Ruff、`compileall`、PowerShell safety check、源代码 MCP 新进程 `tools/list`/最小 `tools/call`、项目隔离 smoke。确认无真实集群提交、取消、删除或覆盖。按用户先前要求尝试普通 Git 提交和推送，不强推、不改写远端历史；只纳入本轮变更。

## 明确不在本次夜间 Goal 内的事项

- 不自动提交 VASP、Gaussian、MD 或 ML 的真实集群作业；可在无覆盖风险的隔离目录验证输入传输和读回。
- 不取消、删除、覆盖任何已有远端文件或作业。
- 不把某一次 Si、Gaussian 或短 MD 结果外推成普遍科研结论。
- 不强行让所有任务达到所谓“生产级”；只判断工具是否能安全执行、输出是否可解析、科学风险是否被明确报告。
- 不重建 code-review-graph；沿用前面已经完成的图谱工作，以当前源码和 Serena 符号结果为准。
- 不删除审查跟踪文档，直到原审查项和本轮新增 MCP 使用阻塞的实际修复均完成并有证据；达到完成条件后按用户要求自动删除本地修复跟踪文档，不再额外逐项索要确认。

## 夜间完成判据

夜间 Goal 可以自动连续推进，直到出现以下任一情况：

1. 当前阶段代码、测试和文档已通过，进入下一阶段；
2. 发现需要真实集群副作用、用户项目选择或不可逆操作，保留现状并报告，不自行执行；
3. 发现源码与用户已有未提交改动冲突，停止覆盖并报告具体文件；
4. 只剩真实科学计算、长采样、科研资格或 claim-release 证据，这些另行安排，不阻塞工具层修复。

最终报告必须用中文说明：做成了什么、对实际使用有什么帮助、哪些仍需集群或人工判断、验证通过了什么、是否提交/推送，以及哪些能力仍不能作为科研结论。
