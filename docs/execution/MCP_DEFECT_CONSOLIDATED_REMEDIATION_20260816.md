# MCP 缺陷合并修复与关闭记录（2026-08-16）

## 权威范围

本文件是以下三条 MCP 缺陷的项目内合并关闭记录。原始证据仍保持不可变，本文件只去重归并问题、修复设计和验收事实。

上位依据为 `D:\\SYSTEM\\Desktop\\tmp\\zzh\\3-agcu-mcp-observation-ledger-20260802.md` 和 `D:\\SYSTEM\\Desktop\\tmp\\zzh\\3-agcu-mcp-unblock-requirements-20260802.md`。原始证据位于 `D:\\SYSTEM\\Desktop\\tmp\\zrt\\gaussian_automation_workfiles\\evidence`，包括下表列出的三个 JSON 记录。

| 合并项 | 原始记录 | 唯一问题 | 状态 |
| --- | --- | --- | --- |
| NEB 续算提交链 | `mcp_neb_continuation_submission_gap_20260811.v1.json` | 缺少内容寻址的 NEB 续算 staging 及受控的 `submission_locator` / `submission_ref` 生成链。 | 已关闭：源码与安装副本均验收通过。 |
| 授权票据落点 | `authorization_ticket_artifact_scope_gap_20260814T013826Z.json`、`mcp_authorization_ticket_root_gap_20260824T0117Z.v1.json` | 票据可默认写入安装副本，或因运行时未注入批准根策略而完全无法创建；两者都必须由同一个批准根目录策略约束。 | 已关闭：源码、安装副本、Codex MCP 运行时配置均验收通过。 |
| 批量监控快照 | `mcp_monitor_snapshot_gap_20260808.v1.json` | 一个监控来源缺失会使整批只读快照失败，并丢弃已取得的观测。 | 已关闭：源码与安装副本均验收通过。 |

这三项分别属于输入与提交可追溯性、授权产物边界和只读观测降级。它们不重复，也不能互相替代。

## 设计

### 1. NEB 续算提交链

- 行动：`stage_vasp_neb_continuation` 以内容哈希和固定 NEB 拓扑创建或预览本地 continuation staging；`prepare_vasp_neb_continuation_submission` 只消费签名的 NEB 输入批准和根目录受限的票据；`issue_vasp_neb_continuation_submission` 从签名准备记录生成规范 `submission_locator` 与 `submission_ref`。
- 完成标准：端点 `00/05`、内部 image 的 `CONTCAR -> POSCAR` 谱系、CI-NEB `INCAR` 关键参数、`POTCAR` 摘要及输入清单发生漂移时必须阻断；有效且签名的输入批准和票据存在时，能够持久化准备记录与提交引用。
- 验证方法：staging、批准、准备、签发、提交门禁及提交服务的定向回归；所有路径均断言 `submission_performed=false`，不会通过通用 SSH 或调度器入口提交。
- 状态：源码关闭。该修复没有自动批准输入，也没有以调用方布尔值、裸对象或未签名哈希代替科研决策、参数理由和结构复核。

### 2. 授权票据落点

- 行动：授权 MCP 将 `ticket_root` 绑定到明确批准的根目录策略，写入、读取和预览都验证真实路径、子目录范围及票据内根目录绑定。
- 完成标准：默认安装目录不是可接受回退；越界路径、伪造路径、符号链接逃逸和票据根目录篡改均在任何远程动作前失败。
- 验证方法：票据创建、根目录篡改、未配置默认根、路径逃逸、符号链接和伪造票据路径的回归。
- 状态：源码关闭。Windows 不支持目录符号链接时，该单项检查按平台能力跳过，不降低其他路径约束。

### 3. 批量监控快照

- 行动：快照汇总补齐预期来源覆盖；缺失来源被编码为带 `monitor_source_missing` 的失败 frame，已返回的队列、节点、作业或进度 frame 保持可用。
- 完成标准：结果报告为 `partial`，而不是把整批变为无信息的失败；来源级失败与成功观测可审计并同时返回。
- 验证方法：模拟一个来源缺失但队列观测已取得，断言队列结果保留且缺失来源被显式标记。
- 状态：源码关闭。该机制不会伪造缺失数据，也不会把 scheduler 状态升级为科学成功。

## 执行清单

- [x] 读取三条原始缺陷记录、主台账和配套解锁条件，确认没有把历史 workaround 当成修复。
- [x] 以当前仓库源码核对 NEB staging、签名批准、提交准备和签发的调用链。
- [x] 核对票据根目录策略和监控 frame 覆盖逻辑。
- [x] 完成 NEB 核心回归、票据路径回归、监控降级回归、最终输入与提交门禁回归，以及提交服务的耐久与失败保留回归。
- [x] 完成不改动 Codex 配置的本地安装副本双次确定性预检、同步和新进程只读工具发现。
- [x] 更新本节和下方验收记录的安装副本哈希与结果。

## 验收记录

### 源码验收

- NEB staging、输入批准和提交引用：29 项通过。
- 授权票据根目录：14 项通过；1 项因当前 Windows 环境不支持目录符号链接而跳过。
- 部分监控来源保留：1 项通过。
- 最终输入批准和提交门禁：25 项通过。
- 提交服务的正常、重放、job-start 校验、漂移阻断、未知结果和证据失败保留覆盖：分组共 29 项通过。该测试文件包含有意的耐久/回放等待，整组一次运行超过本地单命令时限；拆分选择器后均为通过。
- `git diff --check`：通过。

### 安装副本验收

- 状态：通过，已关闭。
- 授权：`examples/compute_authorizations/auth.mcp-local-install-20260816-v1.yaml`；执行记录：`auth.mcp-local-install-20260816-v1.execution.jsonl`。
- 双次预检：报告字节一致，`preflight_sha256=50532fd49c09e91b33e0c872df09b61018474b92e9f953a423273ab0a88119b3`；绑定源码提交 `e1923eb8128886b4071f79bb6cf260d5451c0fb0`。
- 同步结果：安装清单 `C:\\Users\\yangz\\.codex\\mcp\\chem-compute-project-mcp\\install-manifest.json`，SHA-256 为 `71c4b8a648417443a26cabb4c6f67d938b3e4f254bfa2cd5c50c7e47606f1b24`，包含 372 个文件。
- 新进程只读发现：VASP server 暴露 56 个工具，`stage_vasp_neb_continuation`、`prepare_vasp_neb_continuation_submission`、`issue_vasp_neb_continuation_submission` 均存在；无远程副作用。
- 配置保护：未传递 `-UpdateConfig`；`C:\\Users\\yangz\\.codex\\config.toml` 前后 SHA-256 均为 `7aed2619fb944f168e67a1f2541be2dee97f5e84763db9377e5cb7be5a852184`。

### 保留边界

本记录关闭的是上述 MCP 软件缺陷，不是原始 Cu/Fe CI-NEB 计算的科学结论或生产提交批准。原始证据中超过 `EDIFFG=-0.03` 的 image 力仍需在新的、未过期的计算授权下，经过输入资格、结构复核、规范提交预检、调度器与 image 级监控、采集、解析和资格判定后单独处置。`publication_ready=false`，`scientifically_successful=false`，且没有能力晋级、主张发布或结果放行。

## 2026-08-24 授权根策略运行时修复

### 设计

- 行动：将 `CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT` 作为安装器的受管配置输入；安装时校验目标为已存在的真实目录且不是 reparse point，并将同一值注入 Codex 的 `chem-compute` 环境块及独立 wrapper。未提供该值时，授权服务继续保持安装副本默认根拒绝的 fail-closed 行为。
- 完成标准：重启后的 MCP 进程能够读取批准根目录，`authorization_profile` 返回有效 `ticket_root_policy_id`，新票据只能写入该根目录，并可完成票据检查和副作用预览。
- 风险边界：本修复只改变本地授权票据根策略的运行时注入，不批准任何计算输入，不调用远端队列、节点、日志、staging、提交或对象存储工具。

### 执行清单

- [x] 核对目标目录存在、为真实目录且无 reparse point。
- [x] 更新 `tools/mcp/install_local_codex_mcp.ps1`，同步 wrapper 与 Codex MCP 环境配置。
- [x] 同步 `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp`，并持久化用户环境变量。
- [x] 重启旧的本地 `chem_mcp_server.py --server compute` 进程，使新配置生效。
- [x] 通过重启后的 Chem Compute MCP 路由完成四步本地验收。

### 验收记录

- 目标根目录：`D:\SYSTEM\Desktop\tmp\zrt\gaussian_automation_workfiles\authorizations`；属性为真实目录，`ReparsePoint=false`。
- `authorization_profile`：`status=ok`，`ticket_root_exists=true`，`ticket_root_policy_id=authorization-ticket-root.v1:5738f63d20fe7ffa`。
- `authorization_create_ticket`：通过 MCP 路由创建 `mcp-auth-root-20260824-router-v1.yaml`，路径位于批准根目录内。
- `authorization_check_ticket`：`status=authorized`，`command_allowed=true`，`target_allowed=true`，`expired=false`。
- `authorization_side_effect_preview`：`status=ok`，`side_effect_level=P2_local_or_unknown`。
- Codex 配置更新前 SHA-256：`b8718929fc24303e9682f086087a76d108cce3386392b289de3dc0cb9b5de966`；更新后 SHA-256：`a80291a35b8c758dbf6c096b365de8caa0b95fda9f388c457527dd4127ef99d2`。变更仅为受管 `chem-compute` 环境块中的授权根变量。
- 安装副本清单：`C:\Users\yangz\.codex\mcp\chem-compute-project-mcp\install-manifest.json`，SHA-256 为 `c2711bf03571d2f93c12a0ae414ee1085e01f2d8ecf7753231467b4cea4913d5`；安装器同步成功。源码授权回归为 `13 passed, 1 skipped`，跳过项仅为 Windows 目录符号链接能力限制。
- 远端动作：未调用 SSH、SLURM、队列、节点、日志、staging、提交或对象存储；原始缺陷记录中的 fail-closed 边界保持有效。
