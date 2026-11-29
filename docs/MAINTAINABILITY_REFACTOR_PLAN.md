# Chem Compute 可维护性优化实施方案

本方案供执行优化的 agent 使用。目标是让准备、提交、查看、回收、分析和续算各有明确的实现位置，使一次日常修改只需要验证相应流程。实施顺序为：建立可复现基线，拆开职责混杂的接入层，归并重复的日常执行流程，最后完成安装副本和真实操作验收。

方案基于 2026 年 11 月 30 日的源码提交 `469cf299f274b2af3306065b7f98697eaf6a3acf`。执行时以当前用户指令、当前源码及适用的 `AGENTS.md` 为准；先核对基线差异，再继续实施，保留期间新增的用户修改。

## 一 优化范围和交付目标

本轮优先解决四件事：

1. MCP 主入口承担业务实现，导致修改集中、依赖难以定位。
2. MCP、工作台和后台 worker 对同一日常操作仍存在不同的组织方式。
3. 任务存储、执行包装、工具声明、展示投影混在一起，验证范围被放大。
4. 测试依赖入口私有函数和其他测试模块，拆分时容易同时破坏大量测试。

优化沿用现有包、项目目录、数据库、执行端口和插件机制。保持 `chem-compute` 为唯一公开 CLI，保持现有 Codex MCP 配置和启动入口。功能冻结继续适用；本轮不增加计算能力、服务、数据库、执行系统或授权流程。

分成两类提交执行：

- **结构迁移提交**：移动实现、调整依赖和测试归属，保持可观察行为一致。
- **行为简化提交**：归并重复路径、替换通用手写实现或删除已确认无用的分支，明确列出差异并分别验证。

不要在一次迁移中同时改变科学默认值、资源选择、任务身份、返回字段和数据库结构。发现影响用户的实际故障时，单独复现、修复并提交，再回到迁移。

## 二 已确认的规模和问题

统计只针对 Git 跟踪的文件，Python 行数包含空行、注释和接口声明。`packages/*/src` 与 `tools/mcp` 分开统计，不包含个人 skill 的源码。锁文件、许可证、测试夹具不作为业务代码膨胀的证据。

| 范围 | Python 文件数 | 行数 | 说明 |
| --- | ---: | ---: | --- |
| `packages/*/src` | 393 | 169256 | 核心、引擎、运维等包源码 |
| `tools/mcp` | 114 | 97268 | MCP 运行代码及相关工具 |
| 包内测试 | 592 | 229994 | 测试规模单列 |

源码包与 MCP 合计 266524 行。MCP 最大的三个文件合计 50282 行，占 MCP 层的 51.7%。

| 当前文件 | 行数 | 已确认的维护问题 |
| --- | ---: | --- |
| `tools/mcp/chem_mcp_server.py` | 29897 | 473 个顶层函数，混合协议、目录发现、项目流程、远端操作、结果分析和兼容入口 |
| `tools/mcp/servers/vasp.py` | 14352 | 339 个顶层函数，工具声明、输入编译、预检、远端准备和其他 VASP 处理混合 |
| `tools/mcp/servers/structure.py` | 6033 | 数据源、结构读写、表面吸附、几何检查、RDKit 桥接混合 |
| `packages/chem_compute_ops/src/chem_compute_ops/project_task_store.py` | 3014 | 任务存储、事件变更、调用包装和工具声明混合 |
| `packages/chem_compute_ops/src/chem_compute_ops/workbench_projection.py` | 3434 | 投影构建、状态更新、不同引擎的图表转换混合 |
| `packages/chem_compute_ops/src/chem_compute_ops/project_authorization.py` | 2623 | 授权模型接线、范围核对、记录与工具声明集中 |
| `packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py` | 3485 | 研究模型、目标分类、路线生成、评分和一致性检查集中 |
| `tools/mcp/vasp_submission_factory.py` | 3191 | 受控执行配置、配置读取和服务装配集中 |
| `packages/chem_compute_core/tests/test_project_mcp_router.py` | 11510 | 多类路由及业务测试集中，还是其他测试的辅助函数来源 |

尤其需要处理的函数：

- `_project_facade_vasp_prepare`：947 行，覆盖本地准备、上传、读回、NEB 接线和预检。
- `_project_facade_collect`：662 行，包含多引擎收集编排。
- `daily_vasp_submit`：756 行，日常提交的多个步骤集中。
- `project_task_call`：511 行，包装执行、恢复上下文、记录和监控。
- `project_task_tools`：874 行，任务工具目录与处理接线集中。

也有无需仅因行数而拆分的文件。`chem_compute_core/__init__.py` 的 1304 行主要是导出；`contracts.py` 的 2837 行包含大量模型定义。这类文件低于接入层业务函数的优先级。前端 `apps/research_workbench/src` 的最大文件为 572 行，本轮保持现有 UI 模块划分，验证后端行为衔接即可。

当前没有证据支持删除整个 campaign、授权或受控执行子系统。精简候选需要核实公开入口、动态引用、历史数据读取和实际使用路径，不能用行数或静态零引用单独决定。

## 三 可以复用的现有实现

优先复用下面的接口和实现，避免在拆分中建立第二套基础设施。

| 现有位置 | 当前用途 | 优化中的用途 |
| --- | --- | --- |
| `chem_compute_core.project_ports` | `ProjectEnginePort`、`ProjectApplicationPort` | 保留已有项目和引擎调用接口 |
| `chem_compute_core.project_engine` | `NativeProjectEngine` 及共享项目动作处理 | 复用共同动作，保持引擎专属处理在引擎包 |
| `chem_compute_ops.project_application` | 日常项目应用服务 | 逐步承担 MCP、HTTP、worker 共用的日常流程 |
| `chem_compute_ops.project_execution` | 文件与调度器执行接线 | 复用上传、提交、观察、收集等实现 |
| `chem_compute_campaign.project_workbench` | `build_project_engines` | 在装配时提供各引擎实现 |
| 各引擎的 `project_engine.py` | 四引擎原生项目适配器 | 增量接入已有路径，不扩大支持范围 |
| `chem_compute_ops.project_task_store`、`task_record_storage` | 当前任务和事件持久化 | 保留同一任务事实来源和事务边界 |
| `chem_compute_ops.daily_execution` | 日常提交和队列约束 | 保留既有提交和不确定状态处理 |
| `servers/vasp_modeling_tools.py` 等已有拆分模块 | 按职责提供 VASP 工具 | 沿用聚合方式，继续迁出 `servers/vasp.py` 的剩余职责 |
| `tools/mcp/runtime_parity.py`、`runtime_probe.py` | 源码与安装副本核对 | 用于每阶段安装验收 |

当前 `_shared_project_application_result` 已将部分原生文件任务委派给 `ProjectApplication.execute_action`；历史编译、复杂恢复和受控流程仍走原路径。这是已有迁移切口，不能把所有旧路径直接切到能力更窄的原生适配器。

## 四 目标职责和依赖方向

MCP、HTTP、worker、CLI 是不同的入口。它们负责协议、参数接收和结果交付；日常业务步骤由共享项目服务组织。受控模式继续保留当前执行链，先做结构拆分，保持当前支持范围。

```mermaid
flowchart TD
    MCP[MCP 日常入口] --> APP[现有 ProjectApplication]
    HTTP[工作台 HTTP 入口] --> APP
    WORKER[后台 worker] --> APP
    CLI[现有 CLI 项目入口] --> APP
    APP --> TASKS[现有任务存储与事件记录]
    APP --> PORT[ProjectEnginePort]
    PORT --> ENGINE[注入的四引擎适配器]
    ENGINE --> EXEC[现有执行端口和 ProjectExecutionRuntime]
    EXEC --> IO[本机进程 SSH 和 Slurm]
    CONTROLLED[MCP 受控入口] --> CHAIN[现有受控执行链]
```

这是运行时调用关系图。静态导入仍遵循仓库边界：

- `core` 提供公共模型、端口、共享运行时和注册，不导入引擎、`ops` 或 `tools`。
- 四个引擎各自依赖 `core`，不互相导入，也不导入 `ops`、`tools`。
- `ops` 实现任务存储、传输、进程和调度器操作，通过注入的引擎端口工作，不导入引擎包。
- `campaign` 沿现有规则组合引擎，不承担数据库、SSH 或引擎解析器实现。
- MCP 宿主和现有 CLI 装配位置组合上述实现，不向生产包反向注入对入口模块的依赖。
- 科学解析器和判据归引擎。工作台消费引擎返回的结构化结果或现有适配器，不在投影层复制科学算法。

新文件只在职责确实需要分离时创建。文中未存在的新模块名均为建议，执行前先找同职责实现，优先扩展现有模块。不要创建通用工作流框架、覆盖所有功能的运行时上下文对象，或大量只有转发作用的小文件。

## 五 必须保持的行为

结构迁移的验收以这些可观察行为为准：

1. 当前可见工具名、别名、参数 schema、返回 schema、排序、profile 和模式选择保持兼容。目录版本只因明确的 schema 语义变化而改变；构建提交号和源码哈希可以随源码变化。
2. `assist`、`reproducible` 的日常操作继续复用当前项目授权，不增加研究决策包或重复确认。`controlled` 保持已有约束及当前能力。
3. `execute=false`、`dry_run=true` 的副作用语义保持一致，不能因共享入口调用而提前上传、提交或写入本应仅预览的记录。
4. `task_id`、`run_id`、作业 ID、输入身份、事件顺序、数据摘要和产物归属保持一致。一次动作只由一个位置负责相应记账和监控注册。
5. 相同请求重试不重复提交；提交回复不确定时保持原有核对流程，不能通过再次提交消除不确定状态。
6. 本机同步计算完成后，任务状态、结果摘要和产物记录继续正确落库。
7. 输入发生变化时，原有失效判定、恢复、续算和版本关系保持一致。
8. 本机和远端目录布局、同名不同内容冲突处理、原始产物保留规则保持一致。
9. 执行成功、产物回收、解析完成和科学资格仍分别报告。解析成功不自动升级为科学成功。
10. 科学默认值、单位、原子顺序、固定约束、电荷、自旋、能量约定和收敛判据不在结构迁移中修改。
11. 历史数据库、已准备任务和后台任务可以在新进程中继续读取、核对和恢复；不能仅验证新建任务。
12. 源码和安装副本均能启动并被 Codex 调用；安装更新保持原配置和入口。

对外兼容范围包含现有工具协议、公开 Python 导出、安装启动方式和历史记录格式。测试对私有函数 `monkeypatch` 的传播方式不是必须永久保留的产品接口；同次迁移中应把相应测试接到真实实现或现有执行端口，并继续验证原业务行为。

## 六 迁移时已经确认的特殊问题

**任务动作由函数名推导。** `project_task_call` 使用 `handler.__name__.rsplit("_", 1)[-1]`。搬迁和包装时先保留函数名及 `wraps` 行为；需要改成显式 action 时，单独修改内部调用接口并覆盖原有 prepare、submit、status、collect、analyze 行为，不能用批量重命名顺带处理。

**模块别名会共享状态。** `project_tasks.py`、`chem_mcp_shared.py`、`task_record_storage.py` 使用 `sys.modules[__name__] = _implementation`。替换前确认模块身份、导入时配置、线程上下文和测试 patch 的位置。不得把共享状态复制成两个模块实例。

**模块重载涉及类型身份。** 当前加载器刻意避免清除领域包，防止同一类型出现两份。拆分后用新进程和实际对象验证，不扩大 `sys.modules` 清除范围。

**记账已经存在双入口保护。** `ProjectApplication.call` 会包装任务记录；`execute_action` 供已经被 MCP 包装的路径使用。迁移中明确谁负责包装，防止双重写事件、双重注册监控或遗漏记录。最终日常入口应收敛到一个受支持的应用调用边界；内部无包装调用只供已明确拥有事务边界的位置使用。

**测试模块互相充当工具库。** 当前测试中有 116 处 `from test_project_mcp_*` 导入语句，且 115 个测试文件的文本提到 `chem_mcp_server`。这些数字不等于覆盖率。先把复用辅助代码归入既有 `_mcp_test_helpers.py` 或对应职责的测试辅助模块，消除对巨型测试文件的导入依赖。

**安装复制存在路径规则。** portable installer 会复制包 `src` 和 `tools/mcp`，同时忽略以点开头的路径。新增运行模块不能藏在不会被安装的目录中。所有迁出文件都需要安装清单和新进程 import 验证。

**运行版本有入口文件哈希回退。** 当前 `runtime_server_version` 在没有来源提交号时使用主入口文件字节生成版本。实现迁出后，不能让业务模块变化而版本识别保持不变。优先利用现有安装清单和 runtime parity 的内容身份，分别核对构建身份、实际运行文件和工具 schema 版本，不再建立一套版本登记。

**持久格式可能依赖类型位置。** 合同模型、动态加载路径、schema 定义和序列化名称应先保持原位置或稳定导出。`verify_repo_contracts.py` 当前还直接检查 `contracts.py` 中部分类的存在；不能移动类型后删除检查以获得通过。

## 七 任务顺序

按 R00 至 R12 执行。同一时段先完成一个职责边界；每个任务可以拆成数个独立提交。机械搬迁允许产生较大的行数差异，但同一提交只承担一个清楚的职责迁移。行为简化与科学实现替换另行提交。

| 阶段 | 任务 | 完成后的用户收益 |
| --- | --- | --- |
| 第一阶段 | R00 至 R03 | 入口和远端基础操作可以独立定位、测试和安装 |
| 第二阶段 | R04 至 R08 | 准备、提交、回收、分析和任务记录各自有明确归属 |
| 第三阶段 | R09 至 R12 | 多入口共用日常流程，工作台和安装副本通过验收 |

### R00 建立当前行为基线并解除测试模块依赖

**前置条件**：读取当前及相关子目录 `AGENTS.md`，检查工作区和基线提交差异。

**改动位置**：优先限定在测试辅助模块及调用它们的测试。盘点信息和执行输出放在仓库外证据根，不建设新的登记系统。

**具体工作**：

- 重算文件、函数规模；确认已安装副本的绑定位置和布局，仅读取必要配置，记录版本而不复制密钥。
- 导出当前 daily/full 工具目录、别名、schema、模式差异和主要操作结果，作为后续对比基线。
- 记录新进程启动、工具发现的耗时和可选依赖加载情况，后续在相同环境比较，避免拆分后提前加载模型权重或引入查询目录时的网络访问。
- 从 `test_project_mcp_router.py` 提取可复用的 loader 和 fixture，修改其他测试的导入来源，保持测试的原断言。
- 通过既有测试建立正常操作、预览、重试、不确定提交、历史恢复和本地同步完成的基线。缺口只补能验证具体行为的测试。
- 记录候选共享流程的当前入口、支持范围和调用者；不要直接认定原生适配器已经覆盖历史流程。

**验证起点**：`test_mcp_runtime_parity.py`、`test_codex_install_interface.py`、`test_daily_project_flow.py`；修改 loader 时加上实际受影响的测试模块。

**完成条件**：测试不再需要从巨型测试文件获取 loader；原基线结果可复现；下一任务不必通过导入整份路由测试来构造宿主。

### R01 分离 MCP 协议和工具目录

**依赖**：R00。

**改动位置**：`chem_mcp_server.py` 中的 stdio 协议、目录发现、profile 过滤、schema 和工具注册；可建立职责明确的 `mcp_protocol.py`、`mcp_catalog.py`，或复用现有同类模块。

**具体工作**：迁出声明和协议适配；注册表显式引用 handler，保持 `ToolSpec` 及现有 schema 生成方式。主入口逐步收缩到解析启动参数和启动既有服务，本阶段先保持业务 handler 所在位置。同步检查迁出模块的运行内容身份，避免只对变薄后的入口文件取哈希。保持当前可选依赖的加载时机，不在此阶段重写业务。

**验证起点**：`test_project_mcp_catalog.py`、`test_mcp_runtime_parity.py`、`test_project_mcp_portability.py`。

**完成条件**：新进程完成 initialize、tools/list 和至少一次现有只读工具调用；目录对比无非预期差异。声明移出后不得在主入口保留另一份目录定义。

### R02 明确宿主装配和执行依赖

**依赖**：R01。

**改动位置**：主入口加载器、`project_tasks.py`、后台启动接线以及现有应用装配位置。

**具体工作**：在宿主装配时提供实际需要的 executor、transfer、任务接口和引擎端口。优先使用已有 callable、`TaskIntegrations` 和项目端口。迁出的模块不能反向导入主入口。分批去掉依赖入口全局变量的接线；模块别名按第六部分逐个处理。

**验证起点**：`test_daily_project_flow.py`、`test_database_task_records.py`、`test_portable_workbench_delivery.py` 和受影响的后台监视测试。

**完成条件**：新模块无需 `chem_mcp_server` 即可导入和构造；两份独立项目上下文不串数据；不通过包含数百项属性的对象复制原入口全局环境。

### R03 迁出远端传输和调度器基础操作

**依赖**：R02。

**改动位置**：主入口的远端文件操作、上传下载、收集清单、命令执行包装；优先复用 `ops.project_remote_inputs`、`project_execution`、`remote_observation`、`remote_artifact_manifest`、`ssh_slurm_runner` 及现有 MCP 适配模块。

**具体工作**：按文件传输、调度器观察、脚本执行分开迁移。先确认当前不同调用路径的语义差异，再合并真正等价的基础实现。通用操作归共享执行实现；引擎专用命令和科学解释继续留在相应引擎或适配器。

**验证起点**：`test_project_mcp_remote.py`、`test_project_mcp_remote_mutation_security.py`、`test_runner_port_contracts.py` 及已触及的 runner/transfer 测试。

**完成条件**：远端操作模块不依赖 MCP 入口；本机与远端路径域、授权范围、原文件冲突、哈希及退出码行为一致。按已有任务授权完成隔离文件的上传、读回、下载验收；若该范围未获授权，先完成本地和封装验证，明确保留远端验收项。

### R04 拆开 VASP 准备和日常提交

**依赖**：R03。

**改动位置**：`_project_facade_vasp_prepare`、`project_vasp.py`、`servers/vasp_daily.py`，以及既有 VASP 输入和提交实现。

**具体工作**：

- 按输入意图解析、输入编译、NEB 适配、远端准备、读回核对、提交预检分离步骤。
- 复用 `chem_compute_vasp.input_compile`、`daily_inputs`、现有 NEB 模块；不要在 MCP 模块复制科学默认值。
- 将 `daily_vasp_submit` 分成可独立验证的既有业务步骤，保留一个清楚的顺序协调函数。
- 保持 reviewed script、jobsub、原生输入和历史提交路径的既有能力；明确选择条件。

**验证起点**：`test_project_mcp_vasp_inputs.py`、`test_project_mcp_vasp_input_integrity.py`、`test_vasp_daily_submission_regressions.py`、`test_daily_vasp_publication_mcp.py`、`test_vasp_daily_neb_inputs.py`，以及对应引擎输入测试。

**完成条件**：VASP prepare 和 submit 不再由主入口实现；预览不提交；输入变化、重试和不确定提交行为保持；至少一个已授权的小型 VASP 作业经安装版原入口完成提交、观察和回收。

### R05 拆开 Gaussian MD 和 ML 项目操作

**依赖**：R03，沿用 R04 得到的边界方法，保持每个引擎分开提交。

**改动位置**：主入口的相应准备、提交和状态流程，`project_gaussian.py`、相应 `servers` 模块、四引擎现有 `project_engine.py`。

**具体工作**：通用任务上下文和执行步骤交由既有项目服务，科学输入和结果解释交给引擎；分清本机同步计算与远端调度。Gaussian 资源、检查点和多步骤输入保持既有语义；MD 保持单位和采样状态；ML 保持模型环境、权重身份、本机完成状态及产物记录。

**验证起点**：`test_project_mcp_gaussian.py`、`test_gaussian_daily.py`、`test_project_mcp_md.py`、`test_project_mcp_mlip.py`、`test_project_mcp_mlip_daily_submit.py`、各引擎现有适配器测试。

**完成条件**：每个引擎的准备、提交、状态都有明确实现归属；不把一套引擎的输入假设引入另一套。完成已授权的最小 Gaussian/MD 路径及小型本机模型操作验收；ML 验证不扩展为训练任务。

### R06 拆开回收 解析和科学评估

**依赖**：R04、R05。

**改动位置**：`_project_facade_collect`、各引擎 analyze helper、现有 collection/parser/qualification 模块。

**具体工作**：将产物选择、传输、身份核对、解析调用和科学评估分开。复用已有 collected source 和 parser receipt；保持工程结果与科学结论的层级。主入口只转交请求和适配返回值。

**验证起点**：`test_project_mcp_postprocess.py`、`test_project_mcp_gaussian_postprocess.py`、`test_collected_structure_identity_mcp.py`、`test_vasp_submission_local_parse.py`、各引擎对应输出解析测试。

**完成条件**：同一操作从 MCP 和相应引擎调用得到一致的科学结果；同内容复用和不同内容冲突保持；失败、未收敛及输出不全仍分别报告；解析和资格评估不会重复提交或改写原输入。

### R07 收缩 VASP 和结构服务适配文件

**依赖**：R04、R06。

**改动位置**：`servers/vasp.py`、`servers/structure.py` 及已经存在的专项模块。

**具体工作**：

- VASP 工具按输入、提交预检、运行观察、结果处理和专项分析聚合；沿用现有 `vasp_*_tools` 模式。
- 结构工具按来源接入、通用读写、表面吸附、几何检查和分子桥接划分。
- VASP 专属结构算法优先归 `chem_compute_vasp`；跨引擎分子结构处理依照现有模型和所有权放置，避免把 RDKit 等专属依赖扩散到 core。
- 首轮只搬迁当前手写解析和几何代码。库替换按 R11 单独验证。

**验证起点**：`test_project_mcp_structure.py`、`test_project_mcp_vasp_modeling.py`、`test_materials_project_mcp.py`、`test_structure_optional_dependencies.py`、结构与建模的引擎测试。

**完成条件**：两个 server 文件负责聚合和轻量适配；工具目录和 schema 无非预期差异；结构身份、原子顺序、固定约束和可选依赖行为保持一致。

### R08 拆分任务存储和授权接线

**依赖**：R02、R04、R05、R06。

**改动位置**：`ops.project_task_store`、`project_authorization` 及当前任务应用模块。

**具体工作**：

- 分离存储访问、事件更新、动作编排和工具目录，保持当前数据库路径、schema 和事务边界。
- 提取 `project_task_tools` 的声明，任务应用逻辑不依赖 `ToolSpec` 目录。
- 明确动作类型、一次执行对应的记账和监控所有者，处理按函数名推导 action 的耦合。
- 授权解析、范围检查和记录分别定位；保持当前用户授权解释和最新范围同步规则，不重建授权体系。

**验证起点**：`test_database_task_records.py`、`test_daily_project_flow.py`、`test_project_daily_resubmit.py`、`test_submission_lifecycle_identity.py`、`test_dispatch_submission_uncertainty.py`、既有授权回归测试。

**完成条件**：同一任务的并发、重试和恢复结果一致；不丢事件、不多提交、不双记账；历史任务能够读回；无需迁移用户数据库即可完成本阶段。

### R09 拆分工作台投影

**依赖**：R06、R08。

**改动位置**：`ops.workbench_projection` 及现有 `workbench_adapter.py`、`workbench_fields.py`。

**具体工作**：分离投影模型、任务状态重建、操作结果更新及各类图表转换。复用引擎适配器给出的科学结果；投影层负责展示组织。保持原始任务和事件为事实来源，保持投影可重建。前端只在后端接口调整确实需要时配套修改。

**验证起点**：`test_workbench_projection.py`、`test_workbench_currentness.py`、`test_workbench_task_scope.py`、`test_workbench_application_http.py`、对应图表和引擎 workbench adapter 测试。

**完成条件**：投影重建、失效判断和科学结果引用保持；工作台与 MCP 对同一任务的状态和产物一致。触及前端时运行其 typecheck 和受影响的现有测试，不做 UI 重设计。

### R10 归并多入口的日常业务流程

**依赖**：R04 至 R09；这是行为简化阶段，按操作分开提交。

**改动位置**：`ProjectApplication`、宿主装配、MCP 项目 handler、HTTP 服务和 `project_worker.py`。

**具体工作**：

- 为 prepare、submit、status、collect、analyze、recover 逐项列出入口和能力差异。
- 同语义的任务动作共享既有应用服务；对原生适配器未覆盖的历史或专项流程，通过现有应用接线调用已拆开的实现。
- 保持当前请求选择和历史任务恢复选择，不能因路径归并扩大或缩小支持范围。
- worker 从共享应用服务获得动作，不再回头导入 3 万行主入口。
- 每归并一个操作，删除该操作已经失去调用者的重复实现；不长期保留两份活跃逻辑。

**验证起点**：`test_daily_project_flow.py`、`test_project_mcp_inline_submit.py`、`test_database_task_records.py`、`test_workbench_application_http.py` 及相应 worker/monitor 测试。

**完成条件**：同一日常动作有一个业务编排所有者。MCP、工作台和 worker 分别通过自己的入口验证该实现，任务身份、事件和产物保持一致。受控模式保持既有独立路径，不通过降级到日常模式获得通过。

### R11 整理剩余公共代码和确认可精简项

**依赖**：R10。

**改动位置**：仍被日常流程频繁修改的 `core.runtime_support`、大型初始化或工厂模块，以及已确认的重复实现。

**具体工作**：

- 把共享进程、路径和传输功能按现有模块边界定位；核查 core 中 VASPKIT 等专属包装的归属，避免把迁出的代码继续堆入 core。
- 对仍影响日常修改的 `vasp_submission_factory.py` 分离配置读取与服务装配，保持签名格式、配置兼容和受控执行行为。
- `research_decision.py`、`autonomous_orchestration.py` 等冻结模块先核对当前调用及维护需求。涉及日常流程的部分按模型、分类、路由和评分分开；独立且未被触及的冻结部分保持原状，明确列出保留原因。
- `contracts.py` 和纯导出文件可以保留较长形式。只有明确的修改耦合或加载问题才迁移模型，迁移时保持 schema 和历史序列化兼容。
- 对通用 POSCAR 解析、坐标处理等评估 ASE/pymatgen 复用。先列出当前特殊行为，用既有数据和针对性边界样例比较，再单独替换。原子次序、约束等项目特有校验继续保留。
- 删除实现前同时检查静态引用、字符串和动态加载、公共导出、安装脚本、后台入口及历史数据读取。静态未找到引用只能作为线索。

**验证起点**：实际修改模块对应的领域测试；涉及合同或受控工厂时运行合同、factory 和受控路由测试；引入库替换时运行真实解析和结构往返测试。

**完成条件**：保留模块有清楚职责；删除项有调用和兼容核对依据；科学实现替换具有对比结果。没有为了降低总行数而缩减功能或删掉关键测试。

### R12 完成入口收缩和最终验收

**依赖**：R11。

**具体工作**：

- 清除已无调用者的临时兼容转发，保留仍属于产品接口的公开导出。
- 按第八部分复核全部行为矩阵，完成第九部分安装及真实操作验收。
- 检查迁出的模块是否反向导入入口、是否出现循环依赖及重复事实来源。
- 汇总前后规模、各流程实现位置、测试范围、真实作业和剩余限制。
- 只更新受本轮实际实现影响的现行使用或架构文档；不更新 `docs/execution/` 的历史台账。

**完成条件**：源码、安装副本和实际入口均通过验证；阶段成果可独立回退；工作区只保留有意变更；最终报告区分执行、回收、解析和科学资格。

## 八 分层验证和行为矩阵

每次先运行最窄、能证明改动正确的测试。目录或宿主接线变化时增加 MCP 新进程验证；业务归并时增加跨入口验证。新测试优先覆盖已有缺口，不为转发函数逐个编写镜像测试。

| 场景 | 应保持的结果 | 主要适用任务 |
| --- | --- | --- |
| daily/full 目录发现和别名 | 工具、schema、模式和排序兼容 | R01、R02、R07、R12 |
| prepare/submit 预览 | 保持预览副作用语义，不提交作业 | R03 至 R08、R10 |
| 完整输入直接提交 | 沿用已确认资源和输入，返回可信作业身份 | R04、R05、R10 |
| 相同请求重试 | 复用已确认结果，不重复提交 | R04、R05、R08、R10 |
| 提交回复丢失 | 保留不确定状态并核对原作业 | R03、R04、R08 |
| 本机同步模型计算完成 | 结果、完成状态和产物正确记账 | R05、R08、R10 |
| 输入变化和续算 | 原准备失效，保留原任务和恢复关系 | R04、R05、R08 |
| 新进程恢复旧任务 | 读取原数据库并继续使用原身份 | R02、R08、R10、R12 |
| 产物再次回收 | 同内容复用，不同内容报告冲突 | R03、R06、R10 |
| 失败或未收敛输出 | 执行、解析和科学结论分别正确 | R06、R07、R09 |
| 结构往返 | 元素及原子顺序、晶胞、固定约束保持 | R04、R07、R11 |
| MCP 后由工作台或 worker 继续 | 同一任务、同一记账来源，不注册两份监控 | R08 至 R10 |
| 安装副本在新进程中调用 | 无漏装模块，不依赖源码目录或当前 cwd | 每次接线迁移、R12 |
| controlled 原调用 | 保持原约束、来源、状态和恢复格式 | 触及的受控模块、R12 |

对比可使用现有 fixtures、持久化记录和确定性执行端口。只对明确非身份字段归一化，例如本次观察时间；任务、输入、来源和内容摘要不能从比较中笼统删除。源码版本等预期变化应单独说明。

建议命令形式如下。路径、选择器和证据根由执行 agent 按当前阶段填写，保留本机共享 Python 环境，不执行默认 `uv sync`。

```bash
CHEM_COMPUTE_TEST_PYTHON=/Users/yangz/Python/environments/main-py312/bin/python \
  /Users/yangz/Python/environments/main-py312/bin/python \
  tools/run_focused_tests.py --no-install <本阶段测试文件或 node id>

/Users/yangz/Python/environments/main-py312/bin/python \
  -m ruff check <本次改动的 Python 文件>

/Users/yangz/Python/environments/main-py312/bin/python \
  tools/verify_repo_contracts.py
```

实际运行时为测试指定仓库外的临时目录、cache 和 `CHEM_COMPUTE_EVIDENCE_ROOT`。不要把示例占位符作为真实 shell 参数执行。依赖检查先读 `/Users/yangz/Python/AGENT-INVENTORY.md`。

适用的 `AGENTS.md` 明确要求额外检查时执行对应检查；子目录的旧流程同时写有 follow root first，历史 ledger 更新要求按根目录当前的归档规则处理。默认不运行全仓 pytest、全仓 pre-commit 或全量索引重建。扩大测试范围必须有跨模块改动、失败或未消除疑点作为依据。

## 九 安装和真实操作验收

每个产品源码阶段在聚焦测试通过后按仓库流程提交，并更新当前已绑定安装副本；不要另建一套 Codex 配置作为最终交付。

```bash
/Users/yangz/Python/environments/main-py312/bin/python \
  tools/codex_install.py install \
  --install-root "<从当前绑定配置确认的安装根目录>" --overwrite

/Users/yangz/Python/environments/main-py312/bin/python \
  tools/codex_install.py verify \
  --install-root "<同一安装根目录>"
```

当前目标若为 manager/release 布局，沿用其现有升级和回退流程。不要把某份 README 的示例路径当作当前绑定路径。安装验收还应包括新进程 MCP initialize、目录发现及相应业务调用；verify 成功与科学计算成功分别报告。

真实计算按已有 Chem Compute runbook 执行。当前会话或项目授权覆盖的必要验证继续执行，不重复索要已授权事项；执行前确认适用目标、用户专用路径和资源范围。每次使用唯一隔离目录，证据写到仓库外，记录入口、命令、作业 ID、退出码、产物 hash 和清理结果。

| 路径 | 最小验收内容 | 所证明的范围 |
| --- | --- | --- |
| 文件和调度器操作 | 本任务隔离文件上传、读回、下载；本任务作业观察 | 传输、身份和状态处理 |
| VASP | 已授权的小体系准备、提交、观察、回收和解析；触及 NEB 时增加已有 NEB 验证 | 该路径的真实执行和解析 |
| Gaussian | 小分子最小计算、回收和日志解析 | Gaussian 输入、执行和解析衔接 |
| MD | 已有小体系的短运行及相应分析回收 | 执行和单位、产物衔接，不证明长时间采样充分 |
| 本机 MLIP | 既有模型和本地权重的小体系能量、力或已支持短操作 | 模型调用、同步完成和结果记账 |
| 多入口延续 | 一个入口创建任务，另一个入口读取或继续操作 | 共用任务、事件和产物身份 |

使用 MCP/CLI 验证产品封装。已授权情况下 MCP 专属故障可按仓库规则用直接 SSH 继续计算，但此结果只证明直连路径，不能填充 MCP 封装验收。没有适用授权的远端项目保持待验收状态，继续完成不依赖该授权的本地工作。

## 十 完成指标

职责归属和行为验收是主要指标，行数用于观察收缩程度。以下数字是工程目标，不是机械拆文件的硬规则，也不承诺删除某个比例的总代码。

| 指标 | 当前情况 | 目标 |
| --- | --- | --- |
| MCP 主入口 | 29897 行且实现大量业务 | 通常控制在 300 至 800 行，仅启动、装配和必要的公开兼容导出 |
| VASP/structure server 入口 | 14352/6033 行 | 通常每个不超过 500 行，负责聚合和适配 |
| 混合职责运行文件超过 5000 行 | 3 个主要热点 | 这些热点全部消除 |
| 一般业务模块 | 规模不均且职责混合 | 常见范围 200 至 800 行；超过 1200 行检查职责是否仍单一 |
| 业务协调函数 | 多个超过 500 行 | 常见流程能直接读出步骤；超过 200 行检查是否混合可独立验证的职责 |
| 日常动作业务实现 | 多入口和历史路径并存 | 每个动作一个编排所有者，专项策略有明确选择条件 |
| 状态与监控记录 | 依赖多层包装避免重复 | 每类副作用有单一所有者，跨入口测试证明 |
| 测试辅助代码 | 从大型测试文件导入 | 共用辅助模块，不导入其他 test 文件作为工具库 |
| 模块依赖 | 部分状态靠入口全局和模块替换连接 | 显式依赖；业务模块不反向导入宿主入口 |
| 日常修改范围 | 一个入口汇集多类需求 | 普通流程修改集中于对应业务和引擎模块；共享合同变化另论 |
| 验证成本 | 尚无可重复的阶段比较 | 在相同环境记录聚焦测试的选择范围和耗时，比较同类修改 |

目录/schema 声明、稳定导出、模型定义和夹具可以有合理的长度例外。每个例外说明实际职责；不得压缩排版、隐藏生成代码或搬到另一个巨型文件来达到数字。

不增加新的审批或登记体系。必要的依赖边界检查沿用现有 verifier；只为本轮已经出现的具体回归补充小范围检查。

## 十一 提交 回退和完成记录

每个任务的交付应包含：具体用户操作、迁出的职责、目标模块、接口和行为差异、聚焦验证结果、安装验证结果、真实验证结果及剩余项。提交说明和最终汇报作为执行记录，不创建新的历史执行台账。

结构迁移尽量保持用户数据库和持久格式不变。需要迁移时，从该结构任务中分离，提供兼容读取和独立回退方法。回退使用针对本轮提交的 revert，不 reset 用户工作。安装回退沿用既有安装器或 manager 流程。代码回退不代表撤销已经提交的真实作业；按实际作业状态核对，只操作本任务创建的资源。

临时兼容转发在创建时注明调用者和退出条件；对应入口、后台调用和安装副本均迁移并验收后删除。公共兼容 API 继续按产品要求保留，不能为了入口行数擅自移除。

不应把下面情况当作阶段完成：

- 入口行数变少，但新业务模块仍反向导入入口，或使用一个巨型对象访问原来的所有全局变量。
- 同一业务仍存在两份活跃实现，只增加了一层转发。
- 通过减少断言、跳过失败测试、放宽科学条件或把执行状态改成成功获得通过。
- 仅在源码进程中验证，未更新安装副本，或没有启动新进程验证导入。
- 仅跑通新任务，旧任务和不确定提交恢复已经无法使用。
- 把直连计算、封装验收、解析和科学资格合并成一个成功结论。

## 十二 可直接交给执行 agent 的任务说明

> 请读取 `docs/MAINTAINABILITY_REFACTOR_PLAN.md` 和当前适用的 `AGENTS.md`，执行其中的 R00 至 R12。目标是降低 Chem Compute 日常操作的修改和验证成本，并保持当前产品行为与科学默认值。
>
> 先核对当前提交与方案基线的差异，保护已有修改。从 R00 开始，按依赖顺序逐个完成任务；每次只迁移一个职责，机械搬迁和行为简化分开提交。沿用现有项目接口、任务存储、引擎适配器、执行端口和安装流程，不增加框架或治理设施。
>
> 不要停在另一份重构建议。每个任务完成必要实现、聚焦测试、改动文件 Ruff、仓库合同检查及适用的安装和实际操作验证，再进入下一任务。沿用已授权的计算范围，不重复要求确认；超出范围的操作明确记录具体缺项，并继续独立工作。
>
> 特别处理按函数名推导 action、模块别名与类型身份、双重记账、重复提交、后台任务恢复、安装漏装模块和跨入口身份一致性。不要用削弱断言、删除能力或扩大原生适配器支持声明来满足验收。
>
> 最终提供各日常流程的实现位置、前后规模、提交列表、测试与安装结果、真实作业证据及保留限制。保持现有 Codex MCP 配置和入口，不更新 `docs/execution/` 的归档记录，清理本任务临时资源。

## 十三 本次方案的验证基线

方案编制时运行以下三个现有测试文件，共 **101 passed**，耗时 **5.55 秒**：

- `packages/chem_compute_core/tests/test_mcp_runtime_parity.py`
- `packages/chem_compute_core/tests/test_codex_install_interface.py`
- `packages/chem_compute_core/tests/test_daily_project_flow.py`

`tools/verify_repo_contracts.py` 通过。测试使用 `/Users/yangz/Python/environments/main-py312/bin/python` 和仓库外临时目录，未修改产品源码、安装副本或 Codex 配置，未提交远端作业。

这组结果是优化前的聚焦基线。各阶段需按实际改动补齐相应行为矩阵和实际操作验收，不能将本次 101 项结果代替整个优化的验收。
