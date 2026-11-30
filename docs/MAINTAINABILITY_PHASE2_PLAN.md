# Chem Compute 第二阶段可维护性优化方案

本方案针对第一轮重构后的实际代码，继续完成入口职责迁移、依赖解耦、业务流程化简和测试隔离。目标是让准备、提交、观察、回收、解析、恢复和工作台展示都能够独立维护和验证。

执行基线为分支 `codex/maintainability-refactor`、提交 `0073c4849974caa7b90730f7802e03c3ceee6e3c`。第一轮方案见 `docs/MAINTAINABILITY_REFACTOR_PLAN.md`，其中的产品兼容、科学默认值、授权、安装和回退要求继续有效。本方案接续第一轮未达到的完成目标，补充更具体的交付条件。

## 一 当前结论

第一轮已经显著缩小 VASP 和结构服务文件，并提供了安装验证和实际操作证据，应保留这些成果。不过，R00 至 R12 有对应提交，并不等于第一轮的最终职责目标已经达到。

`chem_mcp_server.py` 仍有 16025 行、331 个顶层函数、275 条顶层 import 语句。空行只有 1125 行；函数定义覆盖 14375 行，import 语句覆盖 505 行。它仍然直接实现 Gaussian 提交、任务生命周期、项目提交与状态、收集物化、研究编排和 VASPKIT 操作。删空行或压缩导出不能解决这些职责问题。

当前后台共享动作在非原生任务分支中仍动态导入主入口；两个业务模块也直接反向导入主入口。工作台投影和 VASP output source 的拆分还通过修改模块全局名称来保留旧实现环境。下一轮必须处理这些依赖，不能只把剩余代码迁到更多文件。

本轮属于现有能力的结构整理和维护问题修复。继续使用现有包、执行端口、任务数据库、项目布局、工具协议和安装入口，不新增计算能力、运行框架、服务、数据库或授权设施。

## 二 全项目基线

只统计 Git 跟踪的 Python 文件；运行代码范围为 `packages/*/src` 和 `tools/mcp`。行数包含空行、注释及目录声明，不包含个人 skill 源码、包测试、锁文件和第三方前端构建产物。

| 指标 | 第一轮前 | 当前 |
| --- | ---: | ---: |
| 包源码 Python 文件 | 393 | 401 |
| 包源码行数 | 169256 | 169710 |
| MCP Python 文件 | 114 | 202 |
| MCP 行数 | 97268 | 102552 |
| 上述运行文件合计 | 507 | 603 |
| 上述代码合计 | 266524 | 272262 |
| 超过或等于 1000 行的文件 | 50 | 52 |
| 超过或等于 2000 行的文件 | 12 | 8 |
| 超过或等于 5000 行的文件 | 3 | 1 |

文件增加 96 个、代码净增 5738 行，说明第一轮主要完成了职责提取，总代码和重复维护成本仍需继续审查。增加文件或行数本身不证明结果变差，也不能作为已改善可维护性的充分证据。

当前 52 个达到 1000 行的文件分布为：`ops` 11 个、VASP 8 个、core 6 个、campaign 5 个、Gaussian 2 个、ML 2 个、MD 1 个、CLI 1 个、MCP 16 个。knowledge 和 literature 暂未出现这类文件。后续按职责复核所有这些文件，对每个给出拆分、化简或保留结论，不对全部文件机械使用同一行数门槛。

### 当前主要热点

| 位置 | 当前规模 | 需要解决的具体问题 |
| --- | --- | --- |
| `tools/mcp/chem_mcp_server.py` | 16025 行 | 启动入口仍实现多类业务；34 个顶层函数达到 100 行，14 个达到 200 行 |
| `tools/mcp/mcp_catalog.py` | 1496 行 | `compute_router_tools` 1355 行，多类工具目录集中 |
| `tools/mcp/servers/vasp_catalog.py` | 1525 行 | `tools` 1424 行，输入、观察、提交和解析声明集中 |
| `tools/mcp/servers/structure_catalog.py` | 758 行 | `tools` 709 行，来源、建模、检查及分子工具声明集中 |
| `tools/mcp/mcp_remote_catalog.py` | 945 行 | `remote_cluster_tools` 682 行，调度器、命令和引擎专属工具混合 |
| `tools/mcp/project_vasp.py` | 1189 行 | `project_vasp_tools` 591 行，多个业务动作藏在目录工厂的闭包内 |
| `ops.project_task_tracking` | 包装函数 535 行 | 搬迁后仍混合上下文恢复、重复提交、调用、记账、监控和投影 |
| `ops.project_task_events` | 事件函数 427 行 | 状态归约、数据准备和存储副作用混合 |
| `ops.project_task_actions` | 动作工厂 766 行 | listing、reconcile、cancel、adjust_queue、recover 等动作藏在同一闭包内 |
| `ops.workbench_projection_store` | 更新函数 413 行 | 存储模块继续组织科学展示、状态解释和多类结果更新 |
| `tools/mcp/project_background.py` | 2629 行 | 配置、恢复、轮询、事件判断和投递接线集中 |
| `tools/mcp/servers/gaussian.py` | 2585 行 | 工具目录、输入、日志、批处理和分析混合 |
| `campaign.research_decision` | 3485 行 | 路线生成函数 926 行，分类函数 297 行 |
| `campaign.autonomous_orchestration` | 2795 行 | 研究编排与默认步骤集中；冻结能力也需保持清楚归属 |
| `ops.workbench_projection` | 2698 行 | 模型、图表、资格解释、身份核对与结果合并仍混合 |
| `tools/mcp/vasp_submission_factory.py` | 3067 行 | 配置、类型、profile、服务装配和兼容输出来源接线集中 |

目录函数长，并不等于算法复杂度同样高。目录的主要目标是让工具声明随其职责维护；业务函数的主要目标是减少分支耦合、隐式状态和副作用混合。两者分别验收。

### 已确认的依赖缺口

| 位置 | 当前行为 | 所需改变 |
| --- | --- | --- |
| `project_host.shared_project_action` | 非原生任务时 `importlib.import_module("chem_mcp_server")` | 已有复杂任务在应用装配时接入相应实现，后台动作不回到启动入口 |
| `servers.vasp_input_contracts.vasp_materialize_input_bundle` | 从主入口导入 `materialize_vasp_input_bundle` | 直接调用迁出的物化服务或已注入的执行端口 |
| `servers.ml_state_reconciliation._transport_profile` | 从主入口导入 `remote_cluster_profile` | 从已有 profile/运行配置实现获取信息 |
| `workbench_projection_store.py` | 尝试从 projection 模块向 `globals()` 回填 91 个候选名称，并忽略 F821 | 模型、纯函数和存储单向依赖，使用显式 import |
| `vasp_submission_output_source.py` | 按调用方 factory 向 `globals()` 绑定 28 个名称，并忽略 F821 | 共享类型只定义一次；调用依赖显式传入，不覆盖模块环境 |
| `_mcp_router_helpers.py` | 缓存一个进程内宿主模块；不同测试还会用其他名字加载同一入口 | 定义统一加载和可清理的测试生命周期，验证模块及 resolver 不污染后续测试 |

项目测试中仍有 116 个文件通过 523 条 import 语句引用其他 `test_*` 模块。它们不全是错误，但共享 fixture 与测试执行单元未分开，扩大了测试顺序依赖。`test_project_mcp_router.py` 仍有 11336 行，也应按实际行为拆分。

第一轮报告中，VASP submission 组合测试有 1 个失败和后续 fixture error。它在 R10 提交 `a6475614` 上也出现，只能证明问题早于 R11，不能证明重构前的 `469cf299` 就存在。本次已得到相关组合失败、单独运行通过的对照，具体结果见末节。第二轮需继续最小化并定位，不用单模块运行或排除失败用例作为最终通过依据。

## 三 主入口剩余代码的迁移去向

下面按当前物理片段分组，是迁移定位范围；片段中的空行、兼容调用和模型引用不等同于需要重写的业务行数。执行时使用符号名和调用关系，不依赖本方案的行号。

| 剩余职责 | 当前范围和规模 | 迁移方向 |
| --- | --- | --- |
| Gaussian 远端提交、资源、脚本、恢复 | 约 9546 至 12726 行，3181 行 | 科学输入和资源解释归 Gaussian；SSH、调度及文件操作复用 ops；适配接线沿用 Gaussian server 和已有 daily 模块 |
| 传输、VASP/Gaussian staging、收集和物化 | 约 12727 至 14757 行，2031 行 | 复用已有 transfer、project execution、输入物化和收集模块，按输入输出职责分开 |
| 调用和生命周期各阶段 | 约 1102 至 2235、2482 至 2972、4203 至 6496 行，合计约 3919 行 | 调用适配、生命周期阶段、来源解析和资格响应分别定位；继续使用当前 lifecycle 记录与模型 |
| 项目 prepare、status、submit 和兼容包装 | 约 2973 至 4202 行，1230 行 | 现有项目应用服务及专项策略；明确日常和 controlled 的调用选择 |
| campaign、研究及参数建议 | 约 6497 至 8285 行，1789 行 | 已有 campaign 模块及对应 MCP 适配，保持冻结能力和公开工具 |
| VASPKIT、VTST 及通用尾部工具 | 约 14758 至 16025 行，1268 行 | 专项适配器、引擎纯处理及已有运行工具；保留当前可用能力 |
| SDK 上下文、配置、旧 runtime、文本整理和注册 | 其余片段 | 协议、装配、对应辅助模块；主入口最终只启动和保留少量稳定导出 |

不能把以上 7 类各搬成一个新的大文件。每次迁移一个可独立验证的职责，先找到已有实现，再决定是否需要新文件。

## 四 目标架构

```mermaid
flowchart TD
    ENTRY[chem_mcp_server 启动入口] --> BOOT[显式宿主装配]
    BOOT --> PROTO[MCP 协议]
    BOOT --> CAT[按职责聚合的工具目录]
    BOOT --> APP[现有项目应用服务]
    HTTP[工作台 HTTP] --> APP
    WORKER[后台 worker] --> APP
    APP --> ACTION[原生和专项动作实现]
    ACTION --> ENG[现有引擎端口与科学实现]
    ACTION --> IO[现有传输 任务存储和调度端口]
    CONTROL[受控工具适配] --> LIFE[现有受控生命周期实现]
    LIFE --> ENG
    LIFE --> IO
```

图示为调用关系，静态 import 继续遵循现有包边界。ops 不导入引擎实现；引擎不导入 ops、兄弟引擎或 tools；core 不承担专属科学实现。宿主或已有允许的组合层在构造时提供端口。不要通过把大量代码迁入 core 消除表面循环。

所有业务模块不再导入启动入口，包括静态 import、`importlib`、`getattr` 和运行时模块回调。宿主装配引用业务模块，兼容导出引用实际定义，依赖只向下。

工具目录使用现有 `ToolSpec` 机制，按项目动作、生命周期、研究、输入、观察、收集及分析分组。每组和相应 handler 靠近维护，顶层目录只聚合。继续提供相同工具名、schema、别名、profile 和模式；不增加配置 DSL、生成器或另一套注册系统。

原生和历史复杂任务可以保留不同策略，它们应该共享任务动作边界、记录和执行端口。统一入口不表示强行用一个函数处理全部引擎。`controlled` 继续走已有独立规则，不能通过降级模式获得兼容。

## 五 不再继续增加的迁移包袱

1. 不通过 `globals()`、`vars()`、`exec`、复制模块字典或 `FunctionType` 重建原文件的运行环境。远端脚本自身确需 `exec` 的既有实现与此规则无关。
2. 不增加包含所有宿主属性的 Context、万能 service locator 或几百项的 handler 字典。已有目录可继续使用小范围 callable 映射，业务模块只接受自己用到的依赖。
3. 不为保留测试的私有 `monkeypatch` 位置而让业务代码回调入口。测试应 patch 真正的依赖端口。公开、已文档化或持久化依赖的接口照常兼容。
4. 不使用 `from ... import *`、动态全量导出或隐式属性转发来达到入口行数目标。必要的公开兼容符号通过显式导出指向同一实现。
5. 不以模块文件变短代替函数化简；迁移后的业务协调应能直接读出顺序、分支和副作用边界。
6. 不把不相关的模型、日志格式和权限范围统一成一个大对象。内部动作可以使用已有模型或小型具名值，公开字典协议保持兼容。
7. 不修改科学默认值、单位、输入顺序、固定约束、授权含义或历史 schema 来减少分支。

## 六 实施任务

下面的 P00 至 P14 为第二轮任务。每个任务可以分多个提交，但每次只迁移或化简一个职责；机械移动与行为修改分开。一个任务完成后继续后续任务，最终根据验收条件判断是否完成，不能仅凭存在对应提交勾选。

### P00 重新建立验收基线并修复已知测试污染

**优先级最高。** 在当前提交核对源码、安装绑定和公开工具目录；导出 daily/full、模式及 alias 的结构化对比基线。补充同一进程、不同导入顺序和新进程的对照。

复现 VASP submission 组合测试的首次失败。追踪 loader 缓存、`sys.modules` 别名、resolver、service 配置及 fixture teardown；最小化触发顺序后修复。优先使用已有 fixture 的生命周期和上下文清理，不在每个测试后清空全部模块或重载领域包。

把复用 fixture 从 `test_*` 文件提取为不收集的测试辅助模块。本阶段先处理 VASP submission 和 host 相关测试，后续各职责迁移时处理其对应辅助代码。保留业务断言和收集数量，禁止用新增 skip、deselect 或只改单独运行方式掩盖问题。

**验证起点**：`test_vasp_submission_factory.py`、`test_vasp_submission_materialized_source.py`、`test_vasp_submission_offline_source.py`、`test_vasp_submission_outputs.py`、`test_vasp_submission_local_parse.py`、`test_vasp_submission_output_parse.py`、`test_project_mcp_vasp_neb_continuation.py`。先用最小失败序列，再用完整相关组合和逆序验证。

**完成条件**：已知顺序失败消除；同一相关组合不排除用例即可运行；导入和结束时的宿主状态有明确归属。无法复现时继续最小化和记录具体结果，不能将猜测写成根因。

### P01 去掉两个迁出模块的动态名称注入

**依赖**：P00。

处理 `workbench_projection_store.py` 和 `vasp_submission_output_source.py`。共享模型和异常从单一实际定义导出；纯转换函数放到被两个上层共同依赖的位置；存储和 source recovery 显式导入或接收所需依赖。

VASP recovery 可按已有操作拆成读取配置、解析原 authority、选择 runtime、构造只读读取器几个小依赖。不要把 28 个 factory 符号整包复制到一个大对象。factory 保留兼容入口，委派实际实现；真实公开类型的两个 import 路径必须引用同一类。

**验证起点**：P00 的 submission 测试，以及 `test_workbench_projection.py`、`test_workbench_currentness.py`、`test_workbench_application_http.py`。增加两套独立配置交错调用的针对性验证，确认依赖不会因为前一次绑定而串用。

**完成条件**：这两个模块没有名称回填、调用时全局重绑定和用于掩盖未定义依赖的 F821 文件级豁免；无相互反向 import；旧数据、旧导出、类身份、schema 和只读行为保持兼容。

### P02 完成工具目录按职责分组

**依赖**：P00，可与 P01 顺序衔接。

处理 `mcp_catalog.py`、`mcp_remote_catalog.py`、`servers/vasp_catalog.py`、`servers/structure_catalog.py` 和 Gaussian 目录。沿用现有 `ToolSpec` 和 schema helper，分成与业务职责匹配的小目录函数或已有专项模块；顶层只组合。

将 `project_vasp_tools` 和 `project_task_actions` 闭包中的业务与目录装配分开。目录阶段先提供稳定 callable，不在这里重写 advance、recover 等动作行为。不得复制一套新的工具目录，profile 仍从同一目录选择。

**验证起点**：`test_project_mcp_catalog.py`、`test_mcp_runtime_parity.py`、`test_project_mcp_portability.py`，加上对应工具 schema 测试。

**完成条件**：目录顶层通常不超过 100 行；单组声明通常控制在 500 行内，超出时按实际职责拆分。目录内容、排序、模式行为和 schema 语义保持；源码版本变更与 schema 语义版本分别处理。

### P03 完成 Gaussian 提交和恢复迁移

**依赖**：P00、P02。

从主入口迁出约 3181 行的 Gaussian 区域。按资源与 Link0 对照、纯脚本生成、提交前检查、提交与确认、状态观察、恢复与 provenance 分开。优先复用 Gaussian `daily_inputs`、`preflight`、`project_engine`、`servers.gaussian_daily` 和现有 ops 执行实现。

先保留日常和历史 canonical 路径的不同语义。确有重复的解析或渲染逻辑单独对比后归并，明确处理 Slurm/PBS、资源策略、输入命名和检查点恢复。

**验证起点**：`test_project_mcp_gaussian.py`、`test_gaussian_daily.py`、`test_gaussian_recovery_ledger.py`、`test_project_mcp_inline_submit.py`，以及引擎输入、恢复测试。

**完成条件**：主入口不生成 Gaussian 脚本、不选节点、不构造恢复记录；644 行的 canonical submit 流程拆成可单独验证的业务步骤；两个路径仍通过原工具调用，重试与提交不确定状态保持。

### P04 完成 staging 收集和物化迁移

**依赖**：P01、P03。

处理主入口约 2031 行的传输、收集和物化区域。复用 `mcp_transfer`、`mcp_collection_files`、既有 VASP/Gaussian collection、物化及输入 staging 实现；区分通用传输、引擎文件选择和结果身份。

迁出 `materialize_vasp_input_bundle` 后修改 `servers.vasp_input_contracts` 的反向导入。把 profile 获取定位到现有配置实现，修改 `servers.ml_state_reconciliation` 的反向导入。按模块单一所有权保留现有 capability 对象身份，不在多个文件重新创建同名 sentinel。

**验证起点**：`test_project_mcp_remote.py`、`test_project_mcp_remote_mutation_security.py`、`test_vasp_submission_materialization.py`、`test_daily_project_flow.py`、相应引擎 collection 测试。

**完成条件**：主入口不读写产物、不上传下载、不组织物化；518 行的 collector 和 344 行的 materialize 函数已化简；两个静态反向导入消失；冲突、哈希、只读、重试、部分传输失败及目录规则保持。

### P05 拆开统一调用和生命周期业务

**依赖**：P02、P03、P04。

将 `invoke_mcp_tool` 的协议适配、模式与上下文建立、实际 dispatch、生命周期前置及完成记录分别定位。将 real-run 的 plan、preflight、submit、status、collect、parse、qualify、record、cancel 按阶段迁移到已有生命周期适配和应用实现。

共用执行状态和返回 helper 只保留一份，继续用现有 `ExecutionAttemptRecord`、parser receipt 和 qualification 模型。保持 daily 和 controlled 的实际能力、来源绑定和历史恢复，不新增状态机框架。

随职责迁移，将 11336 行的路由测试按目录发现、调用与模式、生命周期、日常动作和研究适配分开，保留测试内容与断言。辅助代码由公共测试模块提供，目录调整后更新实际测试选择器，不能删除难以搬迁的回归用例。

**验证起点**：`test_project_mcp_router.py`、`test_submission_lifecycle_identity.py`、`test_canonical_parser_mcp.py`、`test_dispatch_submission_uncertainty.py`、`test_mcp_request_thread_binding.py`。

**完成条件**：主入口不决定阶段转换、不写 lifecycle 记录、不实现解析和资格流程；预览不会提前执行；执行状态、来源、解析、科学资格保持独立；已迁出的阶段无需导入主入口即可构造测试。

### P06 真正打通日常应用边界和后台任务

**依赖**：P03 至 P05。

完成残留 `_project_facade_prepare`、status、submit 和 structure-screen 的编排迁移。通过现有 `ProjectApplication` 的引擎端口及 action 接线接入已经拆开的专项实现，构造时明确选择原生或历史策略。

`project_host.shared_project_action` 不再通过 `importlib` 回到入口。MCP、HTTP 和 worker 按支持范围使用同一任务动作语义，保留相应展示适配。接入顺序按 prepare、status、submit、collect、analyze、recover 分别提交；不要求所有入口提供当前不存在的能力。

**验证起点**：`test_project_application.py`、`test_mcp_host_composition.py`、`test_project_task_continuation.py`、`test_workbench_application_http.py`、`test_daily_project_flow.py`、`test_project_mcp_inline_submit.py`。

**完成条件**：非原生/历史任务也能通过共享边界继续，不加载启动入口；确认一个动作只由一个位置记账和注册监控；一入口创建任务，另一入口按当前支持范围读取、继续和恢复原身份。

### P07 迁出研究编排和专项运行工具

**依赖**：P05、P06。

迁出主入口剩余 campaign、research、参数建议、文本整理、legacy、local/WSL runtime、VASPKIT/VTST 逻辑。前者使用现有 campaign、method advisor 和来源质量实现；后者使用已有各专项适配器和执行端口。主入口不再保留对应业务实现。

冻结能力的迁移以保持当前行为为目的，不能删除公开工具来缩短目录，也不借迁移扩展功能。通用小 helper 归已存在的责任模块，禁止出现新的万能 utils 文件。

**验证起点**：`test_project_mcp_misc.py`、`test_project_mcp_postprocess.py`、`test_text_hygiene.py`、相关 campaign、research、local-runtime 测试。执行前根据实际符号确认测试名称和选择器。

**完成条件**：主入口只剩启动、装配和必要兼容符号；每项仍可从原工具发现和调用；不运行相关功能时不提前载入模型、访问网络或创建项目记录。

### P08 收缩启动入口和兼容表面

**依赖**：P02 至 P07。

把 SDK 请求上下文、线程绑定和 authority 配置接入现有协议、装配模块。`chem_mcp_server.py` 保留稳定启动路径，显式导出确需兼容的 `build_tools`、version 等符号。产品 handler 和目录从实际实现构造。

识别仍被产品、安装脚本、动态引用和外部文档使用的旧导出；私有测试 patch 点迁移到真实依赖。暂时必要的公开兼容模块可以保留，但不实现业务、不回调主入口、不全量复制命名空间。

**完成条件**：主入口不超过 800 行，且只做启动、装配和显式兼容导出；该数字不能靠压缩排版、生成文件或另建巨型宿主规避。所有业务静态及动态反向导入为零。若未达到，明确报告未完成，不能以兼容困难作为完成理由。

### P09 化简任务动作 跟踪和事件更新

**依赖**：P00、P06，建议在 P08 后统一复核。

将 tracking 的上下文恢复、请求同一性、重复提交处理、实际动作调用、事件提交、监控和投影交接拆成明确步骤。正常调用路径显式提供已有 `action_name`，函数名推导只作为确有调用者的兼容入口，不能控制内部新流程。

事件处理先在内存计算候选更新，再在原锁和事务内保存；不改变 CAS、事件顺序、历史读取或失败处理。取消、核对、恢复及队列调整分别作为可测动作，目录工厂只绑定它们。失败或不确定提交后的记账仍要保存真实执行事实。

**验证起点**：`test_database_task_records.py`、`test_project_task_continuation.py`、`test_project_daily_resubmit.py`、`test_dispatch_submission_uncertainty.py`、任务相关 PostgreSQL 测试在有现成 DSN 时运行。

**完成条件**：535 行包装、427 行事件函数和 766 行动作闭包不再保留整体业务；协调主干通常控制在 100 行左右，每个独立业务步骤能脱离 MCP 进行测试；重复提交、历史任务、并发和投影失败的语义保持。

### P10 拆分后台监视业务

**依赖**：P06、P09。

将 `project_background.py` 的配置和注册、持久恢复、snapshot 获取、事件判定、去重、投递适配分开。继续使用已有 monitor storage、notifications 和 scheduler snapshot。科学事件计算归相应引擎处理，后台模块负责何时观察和如何推进。

不新增消息服务或调度器；不因为重构向用户或其他人额外发送消息。验证使用现有测试投递端口，实际监视只观察本任务已授权资源。

**验证起点**：`test_project_background.py`、`test_submit_background_followup.py`、`test_monitor_notifications.py`、`test_mcp_request_thread_binding.py`、`test_workbench_independent_monitor.py`。

**完成条件**：事件判断可用固定 snapshot 直接测试；轮询不重复注册、重复通知或重放提交；重启后按原记录恢复；模块不再承载 2629 行的全部后台职责。

### P11 化简工作台模型 状态解释和图表更新

**依赖**：P01、P09。

沿 P01 的单向依赖继续拆分：模型、结果状态与资格解释、身份和版本核对、图表转换、投影合并、存储各有位置。复用现有引擎 `workbench_adapter`、`workbench_fields`；ops 不直接导入引擎，通过现有适配接线获取科学结果。

将 413 行 `_operation_projection_update` 拆成无 IO 的结果构造步骤，由 store 承担加锁和落盘。保留投影可重建、分析来源、临时观察与最终结论、失败状态和历史图表身份。

**验证起点**：`test_workbench_projection.py`、`test_workbench_currentness.py`、`test_workbench_failed_status.py`、`test_workbench_task_scope.py` 及对应图表、引擎 adapter 测试。

**完成条件**：projection 与 store 无双向依赖，状态解释和图表转换不依赖模块别名回填；修改一种图表不需要修改其他引擎或启动入口；前端接口保持兼容。

### P12 化简 VASP 编译与提交工厂

**依赖**：P01、P04、P08。

继续化简 `servers.vasp_input_compiler.vasp_input_bundle_compile`、`project_vasp` 和 3067 行的 submission factory。编译按解析意图、纯输入构建、来源与参数说明、写入和读回分开；factory 按稳定类型、配置 IO、profile 选择、服务装配和专项 NEB 接线分开。

保留签名内容、配置格式、类型身份、历史记录读取和能力范围。P01 已消除的动态命名空间不得再次引入。存在多种输入策略时保留选择依据，不能用一套输入默认值覆盖原行为。

**验证起点**：P00 的 submission 组合、`test_project_mcp_vasp_inputs.py`、`test_project_mcp_vasp_input_integrity.py`、`test_vasp_daily_submission_regressions.py`、NEB 相关测试。

**完成条件**：编译协调能看清顺序且可独立测试；factory 只有清楚的装配职责，配置和纯模型不依赖宿主；旧配置和已运行任务继续恢复。

### P13 完成所有包的维护热点复核

**依赖**：P08 至 P12；其中稳定独立模块可按实际依赖先处理。

在前述工作完成后重新统计全项目，对尚存 1000 行以上文件逐一判断；继续修整下列已确认热点。

- campaign：将研究模型、目标分类、路线生成、评分和实际编排分开。926 行路线函数与 332 行默认步骤按已有引擎和目的拆分，冻结功能不扩展。
- Gaussian：沿 P03 拆分 2585 行 server，将工具声明、原生输入、日志分析和批处理接线放到对应模块。
- MD：1691 行 `daily_runtime.py` 按已有引擎操作与分析职责复核，处理混合的 GROMACS 请求计划、执行和采样结果解释，保持单位及采样判据。
- ML：复核 1467 行 `mlip_runtime.py` 的目录、模型调用、结果比对和记录边界，复用当前模型环境及本地权重，不扩展训练或下载行为。
- core：复核 1990 行 `runtime_support.py` 的进程、路径、远端 snapshot 和专属 VASPKIT 包装；通用实现保持公共，专属接线不继续沉入 core。
- CLI：复核 1549 行 `main.py` 的命令声明、worker 行为与 profile 接线；保留唯一公开 CLI 和现有参数。
- ops：检查剩余授权、结构 review store、runner、文件 store 等较长模块。数据库事务、平台实现或职责单一的大类可以保留，但说明其单一责任和独立验证方式。
- knowledge、literature 及前端：核查实际跨包依赖和受影响协议，未发现维护热点时保持当前模块，不为了目录整齐改动。

`contracts.py`、纯导出模块和稳定 schema 可以作为长度例外；不能用这个例外保留混合业务文件。每个保留结论写入本次最终报告或现有文档，不另建登记系统。

同时复核测试目录的归属：引擎科学单元测试归对应引擎，ops 存储和动作测试归 ops，MCP 协议与跨包接线测试保持集中可发现。每处理一个业务簇就移出其复用 fixture，不继续通过其他测试文件加载执行环境。未触及的历史测试可按独立维护批次整理，最终报告说明仍存的依赖及其影响，不能把 523 条测试互导入都视为同一类问题。

**完成条件**：所有存量大文件有当前依据的处理结论；混合职责的运行文件不再超过 2000 行；没有大于 300 行的业务协调函数未经处理。必要例外仅限职责单一、断言明确且有实际验证的实现，不能由执行 agent 自行将未完成任务改名为例外。

### P14 验证最终版本并交付

**依赖**：P00 至 P13。

在最终源码上复核目录、导入、动作所有权、测试组合、历史任务恢复及安装副本。选择 VASP 准备、Gaussian 提交、产物回收、后台恢复和单类工作台图表五个代表流程，说明未来修改应定位到哪些模块、运行哪些测试；不能仍要求修改主入口。

已迁移执行接线的流程，在最终版本或其内容未再改变的确切版本上通过安装版入口完成适用的最小真实操作。此前阶段的计算可用于回放原产物和旧任务，不可代替修改后的提交或传输接线验证。

**完成条件**：通过第七节全部必要条件，逐项说明允许的未验证外部条件。最终提供提交、前后规模、各操作实现位置、测试范围、安装新进程和真实操作证据；分开报告执行、回收、解析和科学资格。

## 七 最终完成条件

以下条件用于本次成果验收，沿用现有检查和测试，不建设新的治理系统。

| 维度 | 完成条件 |
| --- | --- |
| 启动入口 | `chem_mcp_server.py` 不超过 800 行，只含启动、装配及必要显式兼容导出 |
| 业务依赖 | 业务模块不静态或动态导入主入口；后台专项任务也符合 |
| 动态共享环境 | P01 两个热点没有模块全局回填及对应 F821 豁免；独立配置不串用 |
| 目录维护 | 顶层只聚合，职责组和 handler 就近维护；无 700 至 1400 行的单一目录聚合函数 |
| 业务流程 | 正常协调主干通常在 100 行左右；超过 200 行逐项检查，超过 300 行的混合职责流程必须处理 |
| 全包范围 | 当前及新增的 1000 行以上文件全部复核；混合职责运行文件不超过 2000 行 |
| 多入口 | 日常动作有同一业务所有者；原生和专项策略明确；controlled 保持独立 |
| 任务事实 | 单次记账、单次监控、重试和不确定提交保持；历史数据无需重建即可读回 |
| 测试 | 已知组合顺序失败消除；相关测试在正序、逆序及新进程运行；业务断言和用例收集保持 |
| 私有接口 | 测试主要依赖实际实现和执行端口，启动模块不作为全局 patch 总线 |
| 安装 | 当前绑定副本 install、verify、完整 runtime parity 和 fresh-process MCP 调用通过 |
| 科学一致性 | 相同输入和固定产物的解析、单位、顺序、约束和判据一致，允许差异仅限明确非身份时间及构建信息 |
| 最终版本 | 最近一次影响执行接线的版本具有相应实际验证，未再次改变的组件可复用其确切版本证据 |

不设总代码缩减百分比和新文件数量硬上限，避免删能力或压缩排版。新增文件必须能说明独立职责与调用者；优先扩展已存在的责任模块。若多个新文件只逐层转发，没有隔离可独立测试的责任，应合并或调整边界。

公开工具名、输入输出 schema、alias、profile、现有操作默认值、目录布局、输入摘要及持久化记录兼容继续遵守第一轮约束。schema 声明分组不能修改描述、required、default、annotation 或排序而不报告；确需改行为时另行修复并验证。

## 八 验证方式和交付顺序

每个任务先复现或使用现有对应测试；再迁移，运行最窄可信测试、改动文件 Ruff 和 `tools/verify_repo_contracts.py`。涉及导入、目录或装配时增加新进程验证；涉及共享状态时增加同进程交错和组合验证；触及科学解析或输入时使用固定真实产物及结构往返比较。

本次已知测试顺序问题应当运行相关模块组合，因此比上轮单模块验证更广是必要的；不默认运行全仓 pytest、全仓 pre-commit 或索引重建。PostgreSQL 专项使用现有已配置 DSN，未配置时明确保留该外部验证项，不安装新服务。

对每个阶段的产品源码提交，按当前 `AGENTS.md` 同步已绑定安装副本并 verify。安装布局和路径先从当前配置确认，manager/release 沿用现有升级方式，不照抄示例路径。保持 Codex MCP 配置与启动入口。

最终实际操作继续遵循适用的 Chem Compute skills 和当前授权：只使用已确认的用户专用目录、唯一任务子目录和必要最小资源；证据写入仓库外 `CHEM_COMPUTE_EVIDENCE_ROOT`，记录命令、入口、作业、退出码、产物 hash 和清理。MCP/CLI 封装验收与授权范围内的直连执行分开报告。

每个任务报告具体完成条件，不只报告代码行数和测试数量。源码迁移后，说明删除了哪种反向依赖或重复实现，以及一个日常问题现在应到哪里修改。

建议分三次主要验收：

1. P00 至 P02：先确认测试稳定、动态共享环境消除、目录不再形成维护热点。
2. P03 至 P08：确认主入口全部业务迁出且不超过 800 行，后台不再回到入口。
3. P09 至 P14：确认全项目业务流程、公共模块、测试和安装的维护边界成立。

每次验收通过后继续后续任务，不增加逐阶段用户批准步骤。用户明确要求暂停、目标或授权范围发生变化时按最新指令处理。

## 九 给执行 agent 的说明

> 读取 `docs/MAINTAINABILITY_PHASE2_PLAN.md`、第一轮方案和当前适用的 `AGENTS.md`。基于 `0073c484` 之后的实际仓库执行 P00 至 P14，先保护当前用户修改并核对基线差异。
>
> 本轮首先修复已知测试组合顺序问题和迁出模块的动态名称回填，然后迁完主入口中的 Gaussian、传输、生命周期、项目动作、研究与运行工具职责，最后化简任务、后台、投影和各包热点。
>
> 不再以完成某个编号、出现对应提交或大文件行数下降作为全项目完成依据。必须逐项通过第七节的完成条件，尤其是主入口不超过 800 行、业务无直接或动态反向导入、两个 globals 注入热点消除、相关测试组合可运行、最终执行版本有相应验收。
>
> 沿用现有应用接口、ToolSpec、引擎端口、任务持久化、调度器和安装流程。保持公开工具、科学默认值、授权含义、历史记录和项目目录兼容。结构搬迁、业务化简、实际故障修复分别提交，不新增框架、配置语言、服务或治理层。
>
> 按依赖持续实施，保留各阶段成果并运行相应聚焦验证。提交产品源码后同步当前绑定安装副本，验证 fresh process 和 runtime parity。真实操作沿用当前适用授权，不重复确认已经授权事项；确切外部阻塞记录后继续独立工作。
>
> 最终用中文报告：每个必要条件是否满足、各日常流程修改位置、剩余大文件的处理依据、源码与安装版本、提交、测试组合、真实操作、科学资格和剩余限制。未满足的完成条件保持未完成，不用新增 skip、压缩排版、通配导出、动态命名空间或删除能力规避。

## 十 本次分析范围

本方案的统计和结论来自当前 Git 跟踪源码、Python AST、实际 import 与动态加载代码，以及当前提交的依赖图。依赖图不能完整追踪装饰器、字符串和动态分派，所以静态零调用没有用作删除依据。目录长度与业务复杂度分别分析。

本次只交付分析及方案，未改变产品实现、安装配置或科学默认值，也未提交新的远端计算。针对先前报告的测试组合问题，复核结果与本方案一同交付；后续执行仍以最小复现定位根因。

本次在当前提交将 `test_vasp_submission_factory.py` 和 `test_vasp_submission_outputs.py` 放在同一进程运行，结果为 71 passed、136.34 秒。因此当前证据不支持“任意多模块组合都会失败”的判断，P00 必须核对完整触发序列。

下面三个选择器按此顺序在同一进程中运行，使用 `-x --tb=short`，得到 24 passed、1 error，耗时 75.10 秒：

```text
packages/chem_compute_core/tests/test_vasp_submission_materialized_source.py
packages/chem_compute_core/tests/test_vasp_submission_offline_source.py
packages/chem_compute_core/tests/test_vasp_submission_outputs.py::test_original_terminal_submission_is_read_without_replay
```

错误发生在 `test_vasp_submission_offline_source.py::test_materialized_builder_reads_original_state_without_transport` 的 `outputs_case` fixture；`case.original.runner_result` 为 `None`，访问 `run_handle` 时抛出 `AttributeError`，尚未执行末尾的 original-terminal 测试。

将该失败用例在新进程单独运行，结果为 1 passed、5.56 秒。另外，收集原报告中的七个测试模块、只选择 original-terminal 用例时也通过。这些结果支持执行顺序或共享状态影响 fixture 的判断，但尚未确定是哪一处状态未还原，不能直接归因于某个产品模块。

`tools/verify_repo_contracts.py` 在本轮分析时通过。所有测试使用已有 `main-py312` 环境和仓库外临时目录，未修改测试或产品源码来取得上述结果。
