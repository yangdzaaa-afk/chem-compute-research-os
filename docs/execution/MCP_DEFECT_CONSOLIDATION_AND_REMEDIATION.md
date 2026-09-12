# MCP 缺陷去重归并与修复设计

## 文档定位

本文件是当前 Chem Compute 项目内关于 VASP MCP 缺陷的权威归并与修复设计基线。它归并跨计算任务重复出现的控制面问题，规定实现边界、解锁顺序和验收条件；它不是计算授权、远端执行记录、科学结论或能力晋级记录。

原始证据保持在其既有位置且不得被本文件覆盖。任务状态以 `docs/execution/TASK_REGISTRY.md` 为准，真实执行证据以 `docs/execution/TEST_EVIDENCE.md`、`docs/execution/COMPUTE_RUN_REGISTRY.md` 和对应授权文件为准。

## 证据范围

| 证据 | 作用 | 归并方式 |
|---|---|---|
| `D:\SYSTEM\Desktop\tmp\zzh\3-agcu-mcp-observation-ledger-20260802.md` | 3-AgCu 主观察台账，包含 MCP-3AGCU-005 至 MCP-3AGCU-009 的相关历史根因与绕过 | 作为历史根因、绕过和未满足验收条件的来源 |
| `D:\SYSTEM\Desktop\tmp\zzh\3-agcu-mcp-unblock-requirements-20260802.md` | 3-AgCu 的既有解锁条件 | 作为相容的任务级验收条件，不替代本文件的通用设计 |
| `D:\SYSTEM\Desktop\tmp\zrt\gaussian_automation_workfiles\evidence\mcp_neb_continuation_submission_gap_20260811.v1.json` | Cu/Fe CI-NEB continuation 的当前 P0 阻塞证据 | 作为 MCP-CONS-001 的主场景证据 |
| `D:\SYSTEM\Desktop\tmp\zrt\gaussian_automation_workfiles\evidence\authorization_ticket_artifact_scope_gap_20260814T013826Z.json` | 授权票据工件落点越界证据 | 作为 MCP-CONS-003 的主场景证据 |
| `D:\SYSTEM\Desktop\tmp\zrt\gaussian_automation_workfiles\evidence\mcp_monitor_snapshot_gap_20260808.v1.json` | 聚合监控在单一来源缺失时整体失败的证据 | 作为 MCP-CONS-004 的主场景证据 |
| `D:\SYSTEM\Desktop\tmp\zyy\project_evidence\mcp_defects_20260729.json` | 跨项目历史缺陷索引 | 只引用与本文件相同根因的 `MCP-DEFECT-001`、`002`、`009`、`028`、`035`、`048`；不把其余问题并入本次范围 |

## 去重规则

1. 不按工具名或某次调用的报错文本计数；按使规范提交或可靠观测无法成立的最小根因计数。
2. 同一根因在不同任务中出现的票据、项目根、manifest 或作业 ID 只保留为场景证据，不创建平行修复链。
3. 已有操作绕过不等于程序修复。只有当前源码、安装运行时和适用的真实授权验收均有证据时，才可标为已关闭。
4. 网络/VPN/SSH 传输故障、已知文件名误判和根目录清单截断不属于本文件的三个主问题；它们继续留在原观察台账中。

## 合并后的缺陷

### MCP-CONS-001：CI-NEB continuation 缺少不可变 staging 与可提交引用

| 项目 | 结论 |
|---|---|
| 优先级 | P0，阻塞当前 Cu/Fe CI-NEB continuation 的规范提交 |
| 根因 | 现有规范提交入口只接受 `submission_locator` 和 `submission_ref`，但没有公开 MCP 服务把 continuation 的多图像输入拓扑封存为不可变输入包、写入项目级签名解析记录并返回这两个值。 |
| 重复来源 | 当前 NEB gap；历史 `MCP-DEFECT-001/002`；3-AgCu 的 MCP-3AGCU-007。它们都是“输入通过审核到 locator/ref-only submit 之间没有受控桥梁”的不同场景。 |
| 不应合并的相邻项 | 过期或跨项目 runtime、以及异构 manifest 的隔离，属于 MCP-CONS-002；不能用一个普通 continuation staging 调用掩盖它们。 |
| 当前源码事实 | `VaspNebContinuationStagingService` 现已把端点 `POSCAR` 与内部 `CONTCAR` 封存为根文件加 `NN/POSCAR` 的内容寻址布局，并由 MCP 的 `stage_vasp_neb_continuation` 以预览或授权本地写入方式暴露。`VaspNebExecutionInputApprovalV1` 已定义 NEB 输入批准契约；受控的 `prepare_vasp_neb_continuation_submission` 与 `issue_vasp_neb_continuation_submission` 已将批准 continuation 写入项目签名 authority，并通过 `SignedStructureReviewStore.bind_vasp_submission` 产生不可变 request/ref。安装运行时、独立不可变后端和真实提交闭环仍未验收。 |

#### 设计

在 `chem_compute_vasp` 增加受限的 `VaspNebContinuationStagingService` 及其 MCP 门面 `stage_vasp_neb_continuation`。该服务不是通用远端复制器，也不新增提交接口；它只为已经识别的 NEB continuation 生成现有规范提交入口所需的项目级引用。

输入必须同时绑定：

- 已批准的 `VaspNebExecutionInputApprovalV1`、项目结构审查、方法和参数决策、授权及 runner profile；
- 原起点的根输入谱系，包括 `INCAR`、`KPOINTS`、POTCAR 策略/哈希、`NEB_IMAGES.manifest.json` 和 submit script，且不暴露 POTCAR 内容；
- 只读采集的 continuation 几何谱系：端点 `00/POSCAR` 与 `05/POSCAR`，内部图像 `01..04/CONTCAR`；
- 明确的 continuation 变换记录：内部图像的源 `CONTCAR` 被复制为新 staging 中同一图像目录的 `POSCAR`，源哈希、目标哈希和图像 ID 全部写入 manifest；
- 已批准的 CI-NEB 参数事实。`IMAGES=4`、`LCLIMB`、`SPRING`、`IBRION`、`POTIM`、`IOPT`、`EDIFFG` 和 `NSW=240` 必须与决策/原输入精确绑定，不能由调用者临时覆盖或形成新的科学默认值。

服务必须验证图像编号连续、端点/内部图像数与 `IMAGES` 一致、每个几何的元素顺序和原子数一致、晶胞/选择性动力学兼容、所有必需文件哈希精确匹配，并对缺失、重复、路径逃逸、意外文件、INCAR 漂移、审核过期或任何签名不匹配 fail-closed。输出使用既有 `SubmissionInputManifest` 和 `VaspNebExecutionInputApprovalV1` 表达根文件与 `NN/POSCAR` 布局；只有 staging/readback/批准全部通过后，才写入 `vasp_resolved_submission` 并通过 `SignedStructureReviewStore.bind_vasp_submission` 绑定不可变请求，返回 `submission_locator` 与 `submission_ref`。

远端写入、SCP、SSH、`sbatch` 和直接调用 `submit_canonical_vasp_task` 都不属于本服务。后者仍是唯一可以提交作业的入口。

### MCP-CONS-002：提交 runtime 与 authority 未按项目/请求隔离

| 项目 | 结论 |
|---|---|
| 优先级 | P0，MCP-CONS-001 完成后仍会阻塞跨项目或异构 manifest 的安全提交 |
| 根因 | 已安装 runtime 曾绑定旧 NEB namespace 并过期；单个可变全局 profile 又不能安全承载多个不同 manifest。 |
| 重复来源 | 历史 `MCP-DEFECT-009/048`；3-AgCu 的 MCP-3AGCU-006/008。它们都是“提交运行时不是请求级不可变权威”的表现。 |
| 当前源码事实 | `build_vasp_submission_service` 能解析项目级签名 authority，并从固定项目路径读取请求级签名 runtime profile index；安装 runtime 只提供签名基础配置，具体 `remote_namespace`、manifest、request/ref、campaign/task、授权和 runner 绑定来自选中的不可变 profile。现有 TASK-0206 已把安装 runtime、独立隔离后端和真实 NEB 验收作为独立 L3 门。 |

#### 设计

保留安装 runtime 作为签名的基础服务配置，但引入只读的项目/请求级提交 profile 选择层。每个 `vasp_resolved_submission` 必须精确绑定 project root、request ID、源 manifest、staged manifest、远端 namespace、对象 namespace、authorization、runner profile、隔离权威和有效期。服务只能从签名索引解析该 profile，不能接受调用者传入的 `approved=true`、namespace 或可变全局 profile 覆盖。

同一项目的 28 份异构 manifest 必须同时可解析，每份请求拥有不可重用的 manifest-derived namespace 和 request-to-ref 绑定。旧 profile 不得被原地替换；过期、跨项目、跨 manifest、重复 request、重复作业或 resolver/readback 不一致均必须在 transport 前阻断。

### MCP-CONS-003：授权票据工件落点仅靠调用约定，未成为程序边界

| 项目 | 结论 |
|---|---|
| 优先级 | P1，阻止新票据在未批准路径写入，但不取代 MCP-CONS-001 的 P0 解锁 |
| 根因 | `authorization_create_ticket` 当前直接解析调用方提供的 `ticket_root` 并创建目录。后续一次正确指定 workfiles 根目录只是操作性缓解，未证明路径约束已由程序执行。 |
| 重复来源 | `authorization_ticket_artifact_scope_gap_20260814T013826Z.json`；历史 transfer/materialization 票据路径问题只在其与该根因一致时引用。 |

#### 设计

计算授权模型仍由 `chem_compute_core` 拥有，MCP authorization server 只做受控门面。新增批准工件根策略：调用方只能提供已注册的根标识，或提供经策略验证且位于批准 workfiles 根下的子目录；不得把任意绝对路径当作写入权威。

同一策略必须覆盖 `authorization_create_ticket`、`authorization_check_ticket` 和 `authorization_record_execution`：规范化路径后验证 containment，拒绝路径逃逸、reparse/symlink 路径和 ticket path 与登记根不一致的请求，并在返回值中记录 root policy ID。为保留测试隔离性，测试可注入临时批准根；生产设置只能由签名运行时或明确项目配置解析。

### MCP-CONS-004：聚合监控没有把单源故障稳定投影为部分结果

| 项目 | 结论 |
|---|---|
| 优先级 | P2，不阻止规范提交，但影响一次性观察证据的完整性 |
| 根因 | 历史 `remote_vasp_monitor_snapshot` 在个别来源缺失或解析异常时整体失败，导致操作方只能拼接分项只读结果。 |
| 重复来源 | `mcp_monitor_snapshot_gap_20260808.v1.json`；历史 `MCP-DEFECT-028/035`；3-AgCu MCP-3AGCU-002。 |
| 当前源码结论 | 当前 `remote_vasp_monitor_snapshot` 已按来源保留失败信息，并对可用来源返回 `partial`；即使远端批处理本身失败，只要已有来源帧可读，也会把传输投影为 `partial` 并保留 `monitor_transport` 失败来源。`test_remote_vasp_monitor_snapshot_keeps_partial_sources_and_sacct_fallback` 与 `test_remote_vasp_monitor_snapshot_keeps_observed_frames_when_batch_fails` 已通过。`TEST-0771`、`TEST-0772`、`TEST-0773` 与最终 `TEST-0774` 已在新授权下刷新安装副本并复核同一 `partial` 语义；这仍不等于实时远端验收。 |

#### 设计

不新增第二条监控实现。维持一个有界 snapshot transport，要求每个来源包含 status、failure class、时间域和 required 标志；任一必需来源失败时整体为 `partial`，其余成功队列、节点、作业、进度和日志仍可用。现有分项只读调用继续作为安装运行时未验证前的操作绕过，而不是长期替代接口。

## 架构归属与禁止项

| 边界 | 责任 |
|---|---|
| `chem_compute_core` | 计算授权、gate、manifest/签名绑定、runner port、路径与错误契约的通用规则 |
| `chem_compute_vasp` | CI-NEB continuation 拓扑、INCAR 决策绑定、图像输入转换、VASP-specific staging 和提交前科学输入门 |
| `chem_compute_ops` | 签名 authority store、持久状态、独立隔离验证、受请求绑定的 SSH/SLURM adapter |
| `tools/mcp` | 只暴露已治理的 preparation/staging/submit/monitor 门面，不保存平行 runner、工件库或授权逻辑 |

禁止事项：恢复 `remote_stage_vasp_input_bundle` 作为可写入口；用 generic SSH/SCP/`sbatch` 绕过；创建全局可变 manifest profile；让调用者设置批准布尔值或任意 ticket root；在日志、manifest 或 MCP 返回值暴露 POTCAR 内容；把 scheduler 成功、监控成功或 parser 成功称为科学成功。

## 实施顺序

| 项目 | Action | Completion standard | Verification method | Status |
|---|---|---|---|---|
| R1 | 实现并暴露受限的 NEB continuation staging | 对指定 00/05/01..04 场景生成内容寻址分层 manifest 与完整变换谱系；本地写入要求配置批准根内且绑定的票据，且不执行远端写入或提交 | 当前源码 RED/GREEN：正确 fixture、IMAGES 漂移、元素漂移、根外伪造票据阻断和根内绑定票据写入均通过；prepare/issue authority bridge 已有源码测试。独立安装副本已完成当前源快照的只读 discovery/preview；签名 profile、独立不可变后端、远端 staging 与真实提交仍待后续门控 | Source staging and authority bridge passed; installed read-only preview verified; production acceptance pending |
| R2 | 实现项目/请求级签名 runtime profile 解析 | 28 份异构 manifest 可并存且不通过全局 profile 切换；跨项目/跨 namespace/ref/campaign/task/ticket-runner 替换、未来生效或重复绑定均被拒绝 | current-source profile-selection、manifest isolation、stale/future runtime、duplicate request/ref/job/namespace 和 selector signature/readback mismatch 测试 | Source implementation and focused tests passed; installed runtime parity/discovery verified; independent immutable-backend acceptance pending |
| R3 | 强制票据工件根策略 | 票据创建、检查和执行记录只能落在批准 workfiles 根；无副作用地拒绝越界 | 允许批准子目录；拒绝默认 Codex 根、兄弟目录、`..`、reparse/symlink 和伪造 ticket path 的测试 | Source passed; installed schema/discovery verified; full ticket workflow acceptance pending |
| R4 | 验证已安装监控运行时的 partial 语义 | 安装运行时与当前源码一致；单源失败保留可用来源和结构化错误 | current-source 与安装 wrapper 的无副作用 discovery/call；必要时在授权只读观察中复核 | Source and installed runtime verified; real remote observation remains pending |
| R5 | TASK-0206 的安装与真实 NEB 接受 | 只有 R1-R3 和确定性 preflight/授权均满足后，规范提交链可接受一次新 continuation | 两次字节一致 preflight、精确授权、安装 readback、唯一 submit、job-start manifest 验证、逐图像监控、收集、解析和资格审计 | Blocked by R1-R3 and TASK-0206 gates |

R1、R2 和 R3 分别改变 VASP 公共 MCP 契约、提交 authority 与授权安全边界，必须拆为独立门控任务；不得以同一批次的“都能提交”为由合并验收。R4 在当前源码行为不变时是运行时刷新/验证工作，不应新造监控逻辑。

## 执行清单

- [x] 为 R1 建立 no-write continuation fixture，固定端点、内部 CONTCAR、根输入谱系与预期变换 manifest。
- [x] 实现 VASP-owned continuation staging，复用 `SubmissionInputManifest`；内部图像只执行 `CONTCAR -> NN/POSCAR` 的精确字节复制与谱系哈希，不改变 INCAR 科学参数。
- [x] 以公开 `stage_vasp_neb_continuation` 做 current-source MCP call 测试；预览不建目录，无票据或批准根外伪造票据的本地写入均在建目录前阻断，根内绑定票据仅可完成本地封存。独立安装副本已完成当前源快照的无配置改动 discovery/preview；尚未也不得返回可提交 locator/ref；禁止调用 retired staging、generic SSH/SCP/`sbatch`。
- [x] 为 R2 编写项目、request、manifest、namespace、ticket、runner profile、campaign/task 与有效期的精确绑定测试；不得修改活跃全局 profile。
- [x] 为 R3 使用注入的批准根完成正反向路径测试，确认创建目录前即阻断越界；当前源码和安装副本的 schema/discovery 已复核，完整票据工作流仍待后续验收。
- [x] 完成 R1-R3 后，运行各自受影响包的聚焦测试、Ruff、compile 和 repository contract check；公共契约相关证据已写入任务、测试和变更台账，生产 authority 仍单独门控。
- [x] 在本地安装副本同步前依 TASK-0206 生成并两次验证字节一致的无副作用 preflight，再创建精确本地授权；对象存储、SSH、远端 staging、SLURM 和 VASP 仍需各自独立授权。
- [x] R4 已在源码变更后按 `auth.task-0206-local-runtime-sync-20260828-v5` 完成最终无配置改动的安装刷新与只读 discovery；未新增监控逻辑。

## 验收记录

| 验收项 | 所需结果 | 当前状态 |
|---|---|---|
| continuation 输入完整性 | 多图像 continuation 在不更改科学默认值的前提下得到可读回的内容寻址分层输入包 | Source-level verified; installed read-only preview verified; runtime authority not verified |
| 规范提交引用 | 只有通过 staging/readback/approval 的请求取得不可变 `submission_locator` / `submission_ref` | Source-level verified through the signed prepare/issue bridge; installed runtime and production-authority acceptance pending |
| 项目与异构 manifest 隔离 | 旧 runtime、跨项目 ref、跨 namespace、28 份 manifest 的串用均在 transport 前阻断 | Source-level verified for 28-profile index, exact cross-binding, duplicate/ref/namespace rejection, selector signature and time gates; installed runtime and immutable backend not verified |
| 票据工件隔离 | 票据和执行记录不能写到批准 workfiles 根之外 | Source-level verified; continuation staging also rejects an out-of-root ticket before local write; installed runtime full ticket workflow not verified |
| 聚合监控部分结果 | 当前源码单源失败仍保留其余来源及失败原因 | Source and installed runtime verified; live remote observation remains pending |
| 真实 CI-NEB continuation | 授权、安装、预检、提交、逐图像监控、收集、解析和资格审计均独立记录 | Blocked; no real side effect authorized by this document |

## 本文件的边界

本设计不授权新票据、创建生产签名身份、写对象存储、SSH、远端 staging、Slurm 提交、VASP 计算、删除远端数据或发布科学结论。本轮按用户要求先修改项目仓库，再在本地授权下同步独立安装副本；Codex 配置保持不变，这不构成提交 authority 或真实计算授权。任何后续实现必须遵循 TASK-0206、`docs/14_REAL_COMPUTE_AUTHORIZATION.md` 和对应的任务级授权记录。
