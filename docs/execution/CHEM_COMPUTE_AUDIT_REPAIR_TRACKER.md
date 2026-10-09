# Chem Compute Research OS 审查修复跟踪

> 状态：进行中  
> 建立时间：2026-09-29  
> 审查基线：`e8ef5ffc5efa8f8c9a06b94063920dc15ebfcb5a`  
> 用途：逐项确认方案、修复、验证并勾选。全部项目完成后删除本文件。

## 使用规则

1. 本文件只记录审查结论和修复状态，不作为科研证据、生产授权或 claim-release 记录。
2. 用户确认整套夜间修复方案后，按依赖顺序自动推进；不再为每个子项目重复索要确认。遇到真实集群提交、取消、删除、覆盖或其他不可逆副作用时，仍必须停下并取得该动作的明确授权。
3. 每个项目内部顺序固定为：
   `失败测试 -> 最小修改 -> 聚焦验证 -> 记录证据 -> 勾选 -> 进入下一项`。
4. `integration_validated` 只表示指定窄范围真实后端链路通过；不得外推为通用科学成功。
5. `fixture`、`fake`、`dry-run`、`source-backed`、`parser success`、`scheduler completed` 和文件哈希一致都不能单独关闭修复项目。
6. 全部项目达到关闭条件后，先确认仓库无本轮遗留改动，再删除本文件。

## 2026-10 实用化策略校正

本轮将“能否执行”和“结果质量如何”分开处理。严格控制继续保留在会产生副作用的操作上：远端写入、文件传输、提交、取消、覆盖、删除、清理、越界资源和越界路径仍必须受项目范围约束；通用命令仍不得绕过引擎专用提交入口。

日常计算不再使用“生产级准备/晋级”等等级作为普通执行入口的前置条件。旧字段只为历史数据兼容读取，不得再阻止辅助科研计算。新的用户可见结果应说明：

- `execution_allowed`：是否满足路径、授权、资源和副作用安全条件；
- `quality_status`：输入或输出的数值与科学检查状态；
- `scientific_warnings`：未收敛、虚频、采样不足、模型外推等需要人工判断的风险；
- `evidence_level`：计算输出、解析输出、辅助证据或人工复核结果。

用户只确认一次项目范围和资源边界，MCP 自动生成内部授权票据、执行尝试、输入哈希和生命周期记录。用户不需要手写或反复查看这些内部字段。查看和只读预检不应被票据阻塞；准备、物化和提交在项目授权范围内自动派生内部记录；取消、覆盖、删除和清理仍需要针对具体对象的明确确认。

本策略校正不等于放开真实集群副作用。本轮夜间自动修复只修改源码、测试和文档；不自动提交、取消或删除真实集群作业，不覆盖已有远端目录，不把开发验证写入仓库根目录，也不重新安装已卸载的本机 MCP。

## 2026-10-08 夜间 Goal 总方案确认

本轮采用 `docs/superpowers/plans/2026-10-08-chem-mcp-practical-repair.md` 作为原始审查项与新增 MCP 使用阻塞的统一执行方案。用户要求整批按依赖顺序推进，不逐项确认。夜间执行允许修改本轮源码、测试和文档，允许本地验证、隔离远端只读探测及无覆盖风险的输入 stage/readback 验证；不允许提交正式计算、取消、删除或覆盖真实集群作业，不允许修改其他项目或把真实执行证据写入源码仓库；不重新安装或注册本机 MCP。

## 当前总体结论

- 当前结论：若干指定窄范围有真实工具或后端证据；通用入口和多引擎流程仍有未闭合问题，必须按具体任务和证据逐项说明。
- 日常不设置“生产级准备/晋级”状态。对每次计算分别报告能否安全尝试、是否完成执行、质量检查与科学提醒、证据来源和已知限制。
- VASP、Gaussian 有窄范围真实执行证据；MD 只有 10 步玩具轨迹；ML/MLIP 只有 prescreen/developer-tool 边界。
- 结构建模能够生成候选和执行部分 preflight，但尚未形成候选到真实后端复算的科学闭环。
- ResearchDecisionPackage -> TaskGraph -> TaskCenter/StateCenter 的本地工程链路存在；R-03 已在本机持久化 MCP action 与节点的执行过程，但共享生产权威、集群执行和科研资格仍未验证。
- 报告 projection 仍来自 dry-run，明确禁止发布科研结论和 claim-release。

## 能力基线矩阵

| 领域 | 当前状态 | 不得误判为 |
|---|---|---|
| VASP | 有窄范围真实运行证据；通用任务链仍需逐任务验证 | 未验证任务族的结果 |
| Gaussian | 有窄范围真实运行证据；通用任务链仍需逐任务验证 | 未验证的 TS/IRC/ensemble 结果 |
| MD | 有短运行/工具证据；长采样和统计质量尚未逐项验证 | 统计充分的动力学结论 |
| ML/MLIP | 有候选预测工具；权重、适用范围和下游复算需逐模型验证 | DFT/Gaussian/MD 等价结果 |
| slab/表面/吸附/缺陷/掺杂/NEB | 部分候选建模可用；真实计算结果需按任务族核验 | 未经真实后端复算的能量、能垒、形成能 |
| phonon/弹性/缺陷形成能 | 尚未完成可追溯的任务族闭环 | 已验证的频率、弹性或形成能结论 |
| 文献 | 可检索部分来源；证据链需逐条核对 | 未核实来源的结论 |
| 知识/claim | 有工程检查；用户复核和证据链需单独验证 | 自动发布的科研结论 |
| 报告 | 可生成部分报告；输入/输出证据需核验 | 只凭渲染成功形成的结论 |

## 修复清单

### R-01 安装运行时路径和环境漂移

- [x] 状态：已完成（本机路径发现与安装副本冷启动已验证）
- 严重级别：阻塞
- 当前问题：安装副本中的 MD、结构、报告工具会把“程序安装目录”误当成“本机科学计算环境目录”，因此指向不存在的 Python。当前电脑实际使用的是另一处本地环境；换电脑时路径也会不同。
- 证据：`md_engine_profile`、`structure_python_probe` 返回 `FileNotFoundError: [WinError 2]`；安装目录下没有对应 Python。
- 拟议关闭条件：安装时明确使用当前电脑已经配置好的本地科学环境；源码和安装副本不写死某个盘符或用户名；没有配置或路径失效时立即给出清楚错误，不再自行猜测；新进程能启动，MD/结构/报告本地检查成功。
- 需要用户确认的方案：修改安装器和启动 wrapper，使其使用每台电脑自己的本地环境配置；在本机验证时使用当前电脑的实际路径，但不把该路径写进通用源码或跨电脑默认值；完成 cold-start installed-copy 验证，不修改无关项目。
- 用户确认：`[x]` 2026-09-29；用户补充确认大型 VASP/Gaussian/MD 计算在集群执行，本机只承担轻量工具和准备工作。  
- 修复验证：`[x]`
- 证据位置：
  - `tools/mcp/install_local_codex_mcp.ps1`：安装器按显式路径、`CHEM_COMPUTE_PROTOCOL_PYTHON`、当前电脑 `PATH` 顺序发现 Python，并对发现到的 `python.cmd` 执行 `--version` 检查；没有可用入口时明确报错。
  - `tools/mcp/install_local_codex_mcp.ps1`：当 `PATH` 返回的是会清空 `PYTHONPATH` 的 `python.cmd`/`python.bat` 时，读取其实际调用的 `python.exe`，并把真实解释器写入 wrapper；不会再把 launcher 本身作为 MCP 进程解释器。
  - `tools/mcp/chem_mcp_shared.py`、`tools/mcp/chem_mcp_server.py`：科学环境只从本机显式环境变量或当前 Python 的已识别环境标记推导；不再从安装目录猜测 `.venv-main`，无法识别时明确报错。
  - 验证命令：`B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py packages/chem_compute_core/tests/test_project_mcp_installer.py`，结果 `13 passed`。
  - 验证命令：`B:\Chem_Compute\.venv-main\Scripts\python.exe tools/mcp/runtime_parity.py D:\SYSTEM\Desktop\chem_compute_codex_workspace\tools\mcp C:\Users\yangz\.codex\mcp\chem-compute-project-mcp\tools\mcp --python B:\Chem_Compute\.venv-main\Scripts\python.exe`，同步后结果 `status=match`、`source_file_count=81`、`installed_file_count=81`、`process_version_match=true`；安装副本 wrapper 实际使用 `B:\Chem_Compute\.venv-main\Scripts\python.exe`。
  - 本机配置同步：安装器以 `-UpdateConfig -ConfigProfile router` 执行后，`C:\Users\yangz\.codex\config.toml` 中只保留一个受管理的 `chem-compute` 配置块，命令使用当前电脑解析出的 `B:\Chem_Compute\.venv-main\Scripts\python.exe`；其他 MCP 配置未纳入本项修改。
  - 验证命令：`B:\Chem_Compute\.venv-main\Scripts\python.exe work\TASK-0206\installed_compute_discovery.py`，结果安装副本新进程 JSON-RPC 启动成功，VASP 和 remote-cluster 工具发现成功。
  - 安装副本结构/报告/MD 轻量探测：`structure_profile`、`structure_python_probe`、`report_render_profile`、`md_engine_profile` 均通过新进程调用；结构库 `ASE 3.29.0`、`pymatgen` 可导入，报告工具使用本机 Python。`md_engine_profile` 明确返回 `can_promote_to_success=false`；本机没有 OpenMM/GROMACS/LAMMPS 执行后端，真实 MD 后端按用户部署边界留到 R-07 的集群只读验证。
  - 代码质量验证：`ruff check`、`ruff format --check`、`compileall` 和 PowerShell safety check 均通过；修复后的安装器测试再次为 `13 passed`。

#### R-01.1 多项目会话的授权目录隔离

- [x] 状态：已完成（重启后的实际 Chem MCP 调用验证通过）
- 问题：全局 Codex 配置曾把所有 `chem-compute` 会话固定到 `D:\SYSTEM\Desktop\tmp\zrt\gaussian_automation_workfiles`，导致不同项目会话共用同一票据目录。
- 修复：删除当前 `C:\Users\yangz\.codex\config.toml` 中固定的 `CHEM_COMPUTE_EVIDENCE_ROOT` 和 `CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT`；保留按当前项目目录生成 `.chem-compute\evidence\authorization_tickets` 的代码路径；安装器不再允许用 `-EvidenceRoot` 或 `-AuthorizationTicketRoot` 把某个项目路径嵌入全局安装，并由回归测试覆盖旧固定路径清理。
- 验证：安装器与项目隔离聚焦测试 `15 passed`；PowerShell safety check、Ruff、编译通过；安装器以 `config_updated=false` 同步了本机安装副本，runtime parity 为 `status=match`、`process_version_match=true`；当前全局配置和已安装 wrapper 均不再包含 `zrt` 授权路径。
- 使用边界：已经运行的旧 MCP 进程仍可能保留启动时的旧环境变量，必须重启对应 Codex 会话后才会读取新配置；新会话按各自工作目录隔离票据和证据。B 盘已有证据未删除、未迁移。
- 追加验证（2026-10-05）：同时清理 Windows 用户环境变量 CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT，并清理备用 on-demand-mcp.toml；源码副本和已安装副本在两个临时项目目录启动的新进程均按各自目录生成证据/授权目录，未出现 zrt 路径。现有旧进程不强制终止，需重启对应 Codex 会话后才可完成运行中进程验证。
- 收尾验证（2026-10-05）：重启后通过当前 chem-compute 路由调用 authorization_profile，项目 A/B 分别返回各自的 .chem-compute\evidence\authorization_tickets，两个结果均无 zrt，路由实际执行成功。

### R-02 禁止模拟 runner 进入真实派发

- [x] 状态：已完成（已阻止模拟状态/证据进入真实派发路径）
- 严重级别：阻塞
- 当前问题：`ssh_slurm_runner_adapter.py:173` 将状态写成 `RUNNING`；`postgresql_runner_registry.py:280` 仍传 `ticket=None`。
- 证据：代码注释为 `Would come from actual poll` 和 `TODO: Resolve request.authorization_ref`。
- 拟议关闭条件：真实派发路径拒绝该 adapter；授权票据由请求引用解析；submit/status/logs/collect/cancel 均来自真实后端或明确的开发验证 executor；禁止伪造 evidence refs。
- 用户确认：`[x]` 2026-09-29；用户确认开始修改 R-02，并明确 VASP/Gaussian/MD 大型计算在集群执行，本机只做轻量开发验证。
- 修复验证：`[x]`
- 修改内容：
  - `packages/chem_compute_campaign/src/chem_compute_campaign/ssh_slurm_runner_adapter.py` 不再自行创建授权、执行包、输入包、运行状态或证据引用；只接受已经解析的授权和完整的 `ExecutionPackage`、`MaterializedInputBundle`、`CollectionPackage`，并把提交、状态、日志、取消和收集全部委托给底层 `RunnerPort`。
  - 适配器现在保存真实 `RunHandle` 和最后一次真实状态；容量只统计尚未结束的作业；文件收集只返回底层返回的真实 `artifact_id`。
  - `packages/chem_compute_core/src/chem_compute_core/postgresql_runner_registry.py` 新增授权票据解析入口。引用无法解析时，在数据库查询和 runner 调用前直接拒绝；解析成功后校验 `run.submit`、目标环境、runner profile 和资源提示，并把由票据生成的授权传给 runner。
- 验证命令与结果：
  - `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py packages/chem_compute_campaign/tests/test_ssh_slurm_runner_adapter.py packages/chem_compute_core/tests/test_postgresql_runner_registry_authority.py -q`：`4 passed`。
  - `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py packages/chem_compute_ops/tests/test_ssh_slurm_runner.py -q`：`22 passed`；既有底层 SSH/SLURM runner 的真实接口契约未回归。
  - `B:\Chem_Compute\.venv-main\Scripts\ruff.exe check packages/chem_compute_campaign/src/chem_compute_campaign/ssh_slurm_runner_adapter.py packages/chem_compute_campaign/tests/test_ssh_slurm_runner_adapter.py packages/chem_compute_core/src/chem_compute_core/postgresql_runner_registry.py packages/chem_compute_core/tests/test_postgresql_runner_registry_authority.py`：通过。
  - `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall -q packages/chem_compute_campaign/src/chem_compute_campaign/ssh_slurm_runner_adapter.py packages/chem_compute_core/src/chem_compute_core/postgresql_runner_registry.py`：通过。
- 证据等级与边界：本轮为本地工程验证，底层 runner 使用内存记录 executor 测试调用方向；没有连接集群、没有提交作业、没有产生远端文件，也没有证明 VASP/Gaussian/MD 的科学结果或生产可用性。

### R-03 持久 TaskGraph 节点到 MCP action 的绑定

- [x] 状态：已完成（MCP execution action 已与持久 TaskGraph 节点及生命周期记录绑定）
- 严重级别：阻塞
- 修复前问题：TaskGraph 能保存决策引用和哈希，但没有把具体 MCP action、attempt、submission、job、artifact、parser、qualification 持久绑定到节点。
- 证据：原始 `TASK-0214` / `TEST-0794` 只证明节点级 admission；后续提交 `8de57a8` 和 `TEST-0821` 补齐 MCP action 与节点绑定、生命周期持久化、重建恢复和漂移拒绝。
- 关闭条件：每个 execution action 绑定 `task_node_ref`，在同一持久权威中记录完整生命周期；重建 authority 后可以 replay 并拒绝漂移。已由本地工程测试验证，不代表集群或科研结果验证。
- 用户确认：`[x]` 2026-09-29；用户确认开始修改 R-03，并明确 VASP/Gaussian/MD 大型计算只提交集群，本机只做轻量开发验证。
- 修复验证：`[x]` 2026-09-29
- 修改内容：
  - 新增 `ExecutionAttemptRecord`、执行动作类型和阶段转换规则，记录 `prepare → submit → observe → collect → parse → qualification`，并允许明确记录 `fail`、`cancel`、`block`。
  - `PersistentTaskAuthority` 在同一 SQLite 权威存储中保存执行尝试历史、TaskGraph 节点、授权、输入哈希、运行号、调度作业号、artifact、parser receipt 和 qualification 引用；重建数据库连接后仍可恢复历史，并拒绝节点、授权、输入、阶段顺序、作业号和绑定漂移。
  - MCP router 在 execution-facing action 调用处理器前要求完整 execution binding 和持久执行记录写入能力；缺少记录能力、缺少绑定、错误阶段或持久绑定不一致时不运行处理器。处理器完成后才写入对应生命周期阶段；生命周期无法持久化时返回明确错误，不伪装为成功。
  - 错误详情只在确实存在时返回 `exception_code` 和生命周期信息，保持原有错误响应的兼容性。
- 验证命令与结果：
  - `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py packages/chem_compute_core/tests/test_project_mcp_router.py packages/chem_compute_ops/tests/test_persistent_task_authority.py`：`81 passed`。
  - 3 项定向回归测试通过：只读工具的 `decision_context` 不传给处理器；授权读回成功但缺少生命周期写入能力时拒绝执行；持久 authority 中没有执行记录写入接口时拒绝执行。
  - 覆盖缺少 execution binding、错误阶段顺序、绑定漂移、完整六阶段生命周期、SQLite 重启后历史恢复、错误节点拒绝和 scheduler job 冲突拒绝。
  - `B:\Chem_Compute\.venv-main\Scripts\ruff.exe check packages/chem_compute_core/src/chem_compute_core/execution_lifecycle.py packages/chem_compute_ops/src/chem_compute_ops/persistent_task_authority.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_persistent_task_authority.py tools/mcp/chem_mcp_server.py packages/chem_compute_core/tests/test_project_mcp_router.py`：通过。
  - `chem_compute_core/__init__.py` 的 Ruff `RUF022` 在当前文件和 R-03 修复前基线 `8de57a8^` 上都可复现，确认是本项改动前已存在的排序问题；本项未整理无关导出顺序。
  - `B:\Chem_Compute\.venv-main\Scripts\python.exe -m compileall -q packages/chem_compute_core/src/chem_compute_core/execution_lifecycle.py packages/chem_compute_ops/src/chem_compute_ops/persistent_task_authority.py tools/mcp/chem_mcp_server.py packages/chem_compute_core/tests/test_project_mcp_router.py packages/chem_compute_ops/tests/test_persistent_task_authority.py`：通过。
  - `git diff --check`：通过。
- 证据位置：`packages/chem_compute_core/src/chem_compute_core/execution_lifecycle.py`；`packages/chem_compute_ops/src/chem_compute_ops/persistent_task_authority.py`；`tools/mcp/chem_mcp_server.py`；`packages/chem_compute_core/tests/test_project_mcp_router.py`；`packages/chem_compute_ops/tests/test_persistent_task_authority.py`。
- 证据等级与边界：本轮是本机隔离 SQLite 的工程验证，没有 SSH、SLURM、远端写入或科研作业；不证明 VASP/Gaussian/MD 科学结果、集群后端可用性、生产权威部署或 `promoted_production`。`chem_compute_core/__init__.py` 中原有的 `RUF022 __all__` 排序问题仍未纳入本项修复。

### R-04 Gaussian 决策绑定输入写入集群并读回核验

- [x] 状态：已完成本项输入传输闭环验证；不代表 Gaussian 运行或科学资格通过
- 严重级别：原阻塞已解除；科学运行链仍单独审查
- 当前结论：已批准的 Gaussian `input.gjf` 在外部证据根下生成，并通过当前源码的 `chem-compute` 路由上传到 `yzw-cluster` 的隔离项目目录；远端逐文件读回后，文件名、145 字节长度和 SHA-256 均与本机一致。MD/ML 以及 VASP 其他任务族仍未完成。
- 关闭证据：有效票据 `B:\Chem_Compute\evidence\authorization_tickets\auth.task-0231-gaussian-project-20261005-v2.yaml`；远端目录 `/home/gengzi/yzw/gaussian/projects/chem_compute_r04_gaussian_20261005`；清单 `B:\Chem_Compute\evidence\TASK-0231\r04_gaussian_20261005\remote_stage_manifest_v2.json`；外部执行记录 `B:\Chem_Compute\evidence\authorization_tickets\auth.task-0231-gaussian-project-20261005-v2.execution.jsonl`。
- 本项边界：只证明批准输入字节的本机物化、受控上传和远端读回核验；没有启动 Gaussian，没有提交调度作业，没有收集或解析 Gaussian 输出，也没有科学资格、报告、claim-release 或生产晋级。
- 用户确认：`[x]` 2026-10-04
- 修复验证：`[x]` 2026-10-05；当前源码新进程初始化成功，远端目标目录原先为空，上传后仅包含 `input.gjf`，远端读回 `145` 字节和 SHA-256 `45d0138ac316c4c1a221445ef47c268960285b6bc6a0bfa09b819245650d350f`。
- 修改内容：
  - 最终渲染的 `input.gjf` 必须重新绑定到最终输入批准清单；旧的预览审批入口不再混用最终文件清单。
  - 新增 Gaussian 隔离物化接口：只允许在授权根目录下写入新的目录，写入后逐字节读回并记录大小和 SHA-256；不允许启动 Gaussian、提交作业或声明科学结果。
  - `remote_stage_gaussian_bundle` 现在拒绝本机和远端已有目标目录，远端解包后逐文件读回 `relative_path`、`byte_size` 和 `sha256`，并与上传前期望值逐项比较；缺失、大小不一致或哈希不一致返回 `BLOCK`。
  - 验证证据：`TEST-0822`（25 个聚焦测试、Ruff、格式、编译、仓库契约和 diff 检查）与 `TEST-0827`（当前源码新进程、有效票据、真实远端上传/读回和外部执行记录）。
  - 外部根目录说明：本次只在调用进程显式使用 `B:\Chem_Compute\evidence`，没有把它写入全局 Codex 配置，也没有把任何项目固定到 `D:\SYSTEM\Desktop\tmp\zrt`。
  - 证据位置：`docs/execution/TEST_EVIDENCE.md` 的 `TEST-0822`、`TEST-0827`；`docs/execution/TASK_LOG.md` 的 `TASK-0231`。

### R-05 VASP 科学任务族闭环

- [ ] 状态：修复中（R-05-1 slab + 吸附真实输出闭环）
- 严重级别：高风险
- 当前问题：slab、表面终止、吸附、覆盖度、缺陷、掺杂、替位、NEB、phonon、弹性和缺陷形成能主要停留在候选或工程验证。
- 证据：VASP profile 的 qualification ceiling 为 `engineering_validation`；不提交作业、不写远端目录；USPEX/CALYPSO/AIRSS 未实现。
- 拟议关闭条件：每个任务族独立完成输入、真实 VASP、输出解析、科学资格、artifact/provenance/evidence、报告和下游消费；不得用 Si relax 外推。
- 用户确认：`[x]` 2026-10-06
- 修复验证：`[ ]` R-05 总项仍未完成
- 已完成子项：`[x]` R-05-1 真实输出读取、三套能量核对、哈希/收敛/结构阻断、吸附能分析和 `vasp_real_adsorption_qualify` MCP 入口；证据 `TEST-0828`、`TEST-0829`。
- 已完成子项：`[x]` 远端 VASP 输出收集后逐文件读取远端 SHA-256，并与本地收集文件逐项比对；哈希不一致时阻断清单生成；证据为聚焦远端收集安全测试。
- 已完成子项：`[x]` 集群 VASP 只读探测在模块加载失败时立即失败，不再吞掉 `module load` 错误；当前 `yzw-cluster` 的 `VASP/6.2.1` 经新进程探测可找到 `/opt/pub/softwares/vasp.6.2.1/bin/vasp_std`；证据 `TEST-0831`。
- 未完成子项：`[ ]` 使用集群真实 VASP 完成 clean slab、isolated adsorbate、slab + adsorbate 三个最小作业；从同一方法和项目目录受控收集三套真实输出；用真实输出完成资格判定。
- 证据位置：`TASK-0232`；R-05 总项只有在未完成子项也通过后才勾选。

### R-06 Gaussian 通用科学闭环

- [ ] 状态：待方案确认
- 严重级别：高风险
- 当前问题：历史 H2/H2O Opt+Freq 属于窄范围 internal review；通用 TS、IRC、QST、ensemble、高基组、checkpoint/formchk 和生产资格未闭合。
- 证据：`gaussian_profile` 当前返回 `scientific_gate_status=not_evaluated`、`publication_ready=false`、`can_promote_to_success=false`。
- 拟议关闭条件：按任务族补齐 route、charge/spin、basis、solvent、SCF/geometry/frequency/imaginary-mode/thermochemistry 判据及持久报告链。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-07 MD 长采样和统计资格

- [ ] 状态：待方案确认
- 严重级别：阻塞
- 当前问题：只有 10 步 Argon 玩具轨迹；没有长采样、平衡、独立重复、block averaging、autocorrelation、uncertainty 和扩散统计。
- 证据：`TEST_EVIDENCE.md` 的 MD 记录为 11 帧、1 ps、`FIXTURE` 级；当前安装 MD probe 还存在路径错误。
- 拟议关闭条件：真实 GROMACS/OpenMM 后端完成隔离长采样，保存 trajectory/restart/checkpoint，完成 RDF/MSD/diffusion/energy/temperature/pressure 和不确定度判据。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-08 ML/MLIP 真实运行、适用域和下游复算

- [ ] 状态：待方案确认
- 严重级别：高风险
- 当前问题：权重和 runtime 已登记，但 live probe 会被 `authorization_ticket_required` 阻断；没有独立测试集、不确定性、外推检测和系统性 VASP 复算。
- 证据：`mlip_runtime_profile` 明确声明 `MLIP prescreen/developer-tool evidence only`，`can_promote_to_success=false`。
- 拟议关闭条件：建立 ML 专用安全入口，记录模型/权重 provenance、数据集、误差、适用域和不确定性；所有科研结论必须经过 DFT/MD/Gaussian 下游验证。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-09 结构建模候选到后端复算

- [ ] 状态：待方案确认
- 严重级别：高风险
- 当前问题：结构工具能列出 slab、adsorbate、defect、dopant、supercell、NEB 等工具，但当前安装 Python 不存在，且输出未自动进入真实后端复算和科学判据。
- 证据：`structure_profile` 返回 36 个工具和失效安装路径；`structure_python_probe` 返回 `launch_error`。
- 拟议关闭条件：修复 runtime 后，对真实 POSCAR/CIF/SMILES 输入完成候选落盘、重复消除、排序、preflight、VASP/Gaussian/MD 复算和结果回写。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-10 文献、知识和 claim evidence

- [ ] 状态：待方案确认
- 严重级别：高风险
- 当前问题：Crossref live metadata 可调用，但 source artifact、质量筛选、冲突解析、持久 evidence、claim graph 和 peer review 未形成闭环。
- 证据：`literature_crossref_work` 成功返回 DOI metadata；`knowledge_claim_check_claim_boundary` 对 `proves` 返回 `needs_review`；router 总体 `can_promote_to_success=false`。
- 拟议关闭条件：每个文献来源有可追踪 source artifact、质量等级、提取记录、证据绑定和 claim review；claim-release 只能消费持久资格证据。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-11 报告和 claim-release 只能消费真实证据

- [ ] 状态：待方案确认
- 严重级别：阻塞
- 当前问题：报告层从 dry-run payload 构造 projection，并明确禁止发布和科学结论。
- 证据：[projection_surface.py](D:/SYSTEM/Desktop/chem_compute_codex_workspace/packages/chem_compute_ops/src/chem_compute_ops/projection_surface.py:124) 至 `:168`：`report_publication_allowed=false`、`claim_release_performed=false`。
- 拟议关闭条件：报告输入必须来自持久 artifact/provenance/evidence/qualification；缺任一关键证据时只能输出 engineering summary 和 limitations。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-12 开发验证模式与产品授权门禁分层

- [ ] 状态：待方案确认
- 严重级别：阻塞
- 当前问题：generic remote、MD remote smoke、MLIP live probe 在 handler 执行前因产品 authority 缺失而停止。
- 证据：`decision_authority_required`、`authorization_ticket_required`；这不是科学失败，而是验证入口设计阻塞。
- 拟议关闭条件：增加隔离的 `developer_validation` 模式，允许只读/低资源 probe 使用独立 receipt；真实副作用、正式证据和 claim-release 仍必须走产品授权。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-13 MCP、Skill 和运行进程一致性

- [ ] 状态：待方案确认
- 严重级别：中风险
- 当前问题：磁盘副本 parity 已通过，但当前多代 MCP 进程的内存代码版本未核验；code-review-graph MCP 未暴露，只能使用 CLI。
- 证据：安装 manifest 81/81 匹配；`code-review-graph` CLI 图谱与 HEAD 对齐；当前会话只有 Serena MCP 工具。
- 拟议关闭条件：增加进程内 source path/version/hash 诊断；新进程 cold start 后重新 `tools/list`/最小 `tools/call`；Skill 加载状态有可验证 receipt。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

### R-14 安全、路径隔离和测试契约

- [ ] 状态：待方案确认
- 严重级别：高风险
- 当前问题：本机配置存在明文 Materials Project API key；evidence/ticket root 为固定跨项目路径；router 有一项异常字段断言漂移。
- 证据：[config.toml](C:/Users/yangz/.codex/config.toml:175)、[config.toml](C:/Users/yangz/.codex/config.toml:177)、[config.toml](C:/Users/yangz/.codex/config.toml:191)；`test_compute_router_sanitizes_handler_exception` 预期与当前 `exception_code=None` 返回不一致。
- 拟议关闭条件：secret 全部迁移到安全引用；路径按项目显式注入并拒绝越界；修正返回契约或测试，并补 Windows/Linux/相对路径/符号链接/无 `--chdir`/安装漂移测试。
- 用户确认：`[ ]`  
- 修复验证：`[ ]`  
- 证据位置：

## 2026-10 新发现的 MCP 使用阻塞

这些项目来自其他计算会话的实际调用问题和本轮源码核对。修复状态必须由调用结果和测试证据更新；本地数据库、真实证据或密钥不得提交到仓库。

### R-15 项目提交/收集没有复用真实项目授权

- [x] 状态：已修复并通过源码验证；远端提交/收集入口统一检查真实项目租约。
- 严重级别：阻塞
- 当前问题：已关闭项目级入口的租约缺失和伪造引用问题；真实集群提交仍未执行。
- 拟议关闭条件：只确认一次项目范围；项目入口验证真实租约后自动派生内部票据和生命周期记录。没有真实租约、超项目范围或超资源上限时仍明确阻止。
- 验证证据：当前项目默认路径、无租约远端提交阻断、Gaussian 租约派生、越界目录拒绝和自动绑定不伪造 `project_lease` 的 source-backed 测试；当前聚焦回归见 `TEST-0832`。

### R-16 项目目录发现和会话隔离不足

- [x] 状态：已修复并通过源码验证；未提供路径时使用当前工作目录或 `CHEM_COMPUTE_PROJECT_ROOT`。
- 严重级别：高风险
- 当前问题：已关闭默认固定路径问题；符号链接和跨平台远端路径仍需后续专项验证。
- 拟议关闭条件：有明确工作目录时自动识别；两个不同项目的授权、任务和证据彼此隔离；不使用 `D:\SYSTEM\Desktop\tmp\zrt` 作为默认路径。
- 验证证据：当前工作目录解析、任务目录越界阻断、双项目 authority 隔离及无固定 `zrt` 回退测试；当前聚焦回归见 `TEST-0832` 和 `TEST-0833`。

### R-17 VASP 远端输入准备闭环待验证

- [ ] 状态：工程实现和 source-backed 入口验证完成；受控远端 staging/readback 尚未执行，暂不关闭真实闭环。
- 严重级别：阻塞
- 当前问题：handler 和工具注册已出现在当前工作树；端到端授权 staging、逐文件读回及完整 preflight 顺序仍未由此证明。远端 preflight 曾在输入尚未 staging 时就要求读取远端输入。
- 拟议关闭条件：新源码 `tools/list` 可发现入口，并能按顺序完成本地生成和快速检查 -> 受控 staging -> 逐文件读回 -> 完整 preflight；禁止覆盖远端已有文件；不提交作业。
- 验证证据：缺文件时明确报告应先 staging；本地隔离目录已完成四文件物化、逐文件 SHA-256 读回和目标目录存在阻断，source-backed 新进程预检明确返回 `input_staging_required` 及完整执行顺序。没有精确用户项目目录时只做 source-backed/local 验证，不声称真实远端验证完成；真实远端 staging/readback 仍保持未关闭。

### R-18 现有合法目录被 canonical 名称规则误拒绝

- [x] 状态：已修复并通过 source-backed 验证；非标准但归属明确的旧目录不再仅因名称被拒绝。
- 严重级别：高风险
- 当前问题：目录规划器与 canonical checker 对旧有项目目录采用不同规则。
- 拟议关闭条件：属于当前项目、任务元数据可核对且路径未越界时允许使用旧目录名并显示提示；归属不明、重复任务、越界和覆盖仍阻塞。
- 验证证据：合法旧目录、重复逻辑任务、越界目录和覆盖尝试的正反测试。

### R-19 Router 参数转发和异常返回结构不一致

- [x] 状态：已修复并通过源码验证；Gaussian 参数透传、精确命令授权和异常结构回归通过。
- 严重级别：阻塞
- 当前问题：已关闭本轮发现的嵌套参数、精确收集命令和空异常字段问题。
- 拟议关闭条件：传入的业务字段按明确规则完整送达 handler；异常字段稳定且不把空值当错误码；Gaussian 提交测试按真实必填字段通过。
- 验证证据：Gaussian 提交/收集参数透传、越界租约拒绝、异常路径、项目 facade 和当前聚焦回归见 `TEST-0832`。

### R-20 TaskGraph 节点编号与计算任务编号混用

- [x] 状态：已通过 authority 与生命周期 source-backed 验证；三类引用由 authority receipt 分别校验。
- 严重级别：高风险
- 当前问题：入口现在使用 authority receipt 的 `task_node_ref` 绑定真实可执行节点，`logical_task_id` 只参与运行尝试标识；未知节点和漂移会在入口阻断。
- 拟议关闭条件：入口明确解析三种引用并绑定到真实可执行节点；错误引用在入口处给出可读诊断，不拖到 authority 完整性检查才失败。
- 验证证据：TaskCenter 可执行节点校验、错误节点拒绝、持久生命周期重建恢复和绑定漂移测试；当前聚焦回归见 `TEST-0832`。

### R-21 Gaussian 提交和结果收集未完整使用项目租约

- [x] 状态：已修复并通过源码验证；项目租约为 Gaussian 提交和收集派生内部票据，精确绑定收集命令。
- 严重级别：阻塞
- 当前问题：已关闭本条要求的提交与收集路径；未运行真实集群提交或文件传输。
- 拟议关闭条件：项目范围内的正常提交准备和结果收集不要求用户手写内部票据；越界集群/目录、无真实租约和禁止操作仍被挡住。
- 验证证据：`test_project_mcp_router.py` 与 `test_authorization_ticket.py` 105 项通过；新增越界租约路径测试 1 项通过；提交、收集均使用真实项目租约派生票据，底层精确命令授权通过；`ruff check` 和 `compileall` 通过。未提交作业、未传输文件。

### R-22 MD/ML 缺少统一项目入口或真实后端说明

- [x] 状态：已修复并通过 source-backed 验证；MD/ML 入口只调用已存在的后端探测/批处理操作。
- 严重级别：中风险
- 当前问题：已关闭入口缺失和假成功问题；MD 长采样与 ML 模型科学验证仍是独立后续工作。
- 拟议关闭条件：统一入口能返回能力探测和当前受支持操作；没有后端就显示未配置，不伪造运行/结果。真实长采样和模型推理单独按具体后端验证。
- 验证证据：MD 预检/状态、ML runtime profile/批处理入口、缺输入和不提升成功测试；当前聚焦回归见 `TEST-0832`。

### R-23 权威失败和运行进程漂移难以定位

- [x] 状态：已修复并通过源码验证；诊断补充源码路径、哈希、版本、解释器、工作目录、进程号和启动时间。
- 严重级别：中风险
- 当前问题：已关闭诊断信息缺失；当前 Chem MCP 已卸载，不做安装副本或旧进程同步验证。
- 拟议关闭条件：诊断给出项目路径、外部证据配置状态、数据库、Python、模块路径、版本/哈希和工作目录；源码新进程能完成 `tools/list` 与最小调用。
- 验证证据：authority 缺失/错误配置、运行时字段和源码 MCP 子进程路由测试；`TEST-0834` 新源码进程列出 32 个工具并返回 `evidence_root_not_configured` 诊断；遵守用户已卸载本机 MCP 的要求，不重装、不改 Codex 配置。

### R-24 仓库内授权数据库、固定证据根和密钥配置风险

- [ ] 状态：待查明并修复；仓库存在未跟踪 `.chem-compute/evidence/decision_records/authority.sqlite3`。
- 严重级别：高风险
- 当前问题：持久 authority/evidence 可能写进源码仓库；不同项目可能落入共享固定路径；本机 Materials Project key 曾被报告为明文。
- 拟议关闭条件：真实 authority/evidence 使用已配置的仓库外证据根并按项目隔离；现有数据库先查明来源和用途，不擅自删除；密钥绝不打印或提交，并迁移到安全引用后验证读取。
- 验证证据：两项目根路径隔离测试、证据根缺失时明确报错、不回退到仓库或 `zrt` 路径；当前源码显式外部证据根双项目探测均返回 `status=ready` 且 authority 数据库位于各自 B 盘证据根，临时根已清理；仓库内空数据库只读核验为两张 durable-state 表且均为 0 行，文件保留，来源仍未知；本轮未读取或打印任何密钥。

## 关闭和删除条件

只有同时满足以下条件，才能删除本文件：

- [ ] R-01 至 R-24 全部完成并有实际验证证据；需要真实集群输入/输出的项目不得用 source-backed 测试代替。若科学能力缺失，本轮可以先完成工程实现，但在真实后端运行验证前必须保留“未验证”，不能勾选关闭。
- [ ] 已确认的整套夜间修复方案完整执行；不要求用户逐项重复确认。
- [ ] 没有项目仍停留在“已修复但未验证”。
- [ ] 没有把工程 smoke、fixture、parser 或 scheduler 结果误标为科学成功。
- [ ] 当前仓库工作树无本轮未解释的改动。
- [ ] 达到上述条件后，按用户要求自动删除本修复跟踪文件及配套夜间计划，不再额外索要删除确认。

删除前最终结论必须重新回答：VASP、Gaussian、MD 长采样、ML/MLIP、结构建模、输入到报告闭环、科研结论许可和 `promoted_production` 许可。
