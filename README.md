# Chem Compute

这是给 Codex 调用的计算化学工具开发仓库。当前优先完善实际使用中的输入准备、检查、提交、进度查询、结果回收和解释。使用说明见 [日常计算流程](docs/MCP_DAILY_USE.md)，安装说明见 [跨电脑独立安装](docs/MCP_PORTABLE_INSTALL.md)。真实项目和运行记录保存在开发仓库之外。

面向 Codex 的安装入口是 `python tools/codex_install.py`，支持 `check`、`install` 和 `verify` 三个动作。它只安装当前项目程序，缺失 Python 库只提示用户处理，不安装集群软件、不修改 Codex 全局配置。

安装后可以通过 MCP 项目入口完成日常操作；命令行的 `chem-compute project <action> --request /absolute/path/request.json` 调用同一独立运行环境。便携副本可用 `python -I /absolute/path/manager/launch_active.py --cli project tasks --request /absolute/path/request.json`。旧 `chem-compute run` 是开发用模拟运行器，帮助信息已明确标示。项目参数、写入许可和预算检查在两种入口中相同。

## macOS 快速上手（本机已验证）

用已有的科学环境运行安装器，不新建虚拟环境：

```bash
~/Python/environments/main-py312/bin/python tools/codex_install.py install --install-root ~/Chem_Compute/mcp
```

Codex 配置（`~/.codex/config.toml`）：

```toml
[mcp_servers.chem-compute]
command = "/Users/yangz/Python/environments/main-py312/bin/python"
args = ["-I", "/Users/yangz/Chem_Compute/mcp-c0c0c75/launch.py", "--server", "compute"]
startup_timeout_sec = 120
tool_timeout_sec = 300

[mcp_servers.chem-compute.env]
CHEM_COMPUTE_EVIDENCE_ROOT = "/Users/yangz/Chem_Compute/evidence"
CHEM_COMPUTE_EXECUTION_MODE = "assist"
CHEM_COMPUTE_TOOL_PROFILE = "daily"
```

`CHEM_COMPUTE_TOOL_PROFILE = "daily"` 只向 Codex 暴露 11 个日常工具（准备、提交、查进度、回收、分析、取消等），其余工具仍可通过 `chem_compute_call_tool` 调用；不设置或设为 `full` 时暴露全部 49 个。

远端调用时传入项目的 `remote_root`（例如 `/home/<user>/yzw/<project>`）即可，不再必须设置全局 `CHEM_REMOTE_PROJECT_ROOT`。Gaussian、VASP、GROMACS 的准备、提交、查进度、回收、分析和取消已在 yzw-cluster 空闲节点上实测通过。

源码位于 exFAT 外置盘时，`uv sync` 需加 `--link-mode=copy`；pypi.org 不通时使用 `--index-url https://pypi.tuna.tsinghua.edu.cn/simple`。修改源码后需重新安装到新的 `--install-root`（安装器不覆盖已有副本），再更新 Codex 配置路径。

## 目标形态

本仓库被定义为一个 greenfield monorepo：

- 不保留旧 import 路径。
- 不保留旧 CLI。
- 统一使用 `chem-compute` 新 CLI。
- 允许系统性重新设计科学工作流。
- 日常计算默认使用 `assist`，不要求先建立完整科研决策和审批系统；远端写入复用项目范围，由程序派生操作票据并记录执行。路径、资源、输入、防覆盖和防重复提交保护继续生效。
- `controlled` 用于需要完整科研治理的工作；计算成功与科学结论通过验证是不同的判断。
- 开发记录与验证按实际修改范围维护。

## 技术基线

- Python: `>=3.11,<3.13`，本机推荐 3.12。
- Package manager: `uv` workspace。
- CLI: Typer。
- Schema/model: Pydantic v2。
- 日常 MCP 调用不要求先部署数据库、对象存储、向量库或消息系统。大型科研平台的部署选项仍保留在相关架构文档中。
- 本机开发环境和日常运行环境应放在源码仓库外；目录规划见 `docs/MCP_PORTABLE_INSTALL.md` 和 `docs/24_DEVELOPMENT_BOOTSTRAP.md`。

## Codex 启动方式

以上是开发工作区。将 MCP 作为工具在任意电脑独立使用，请参阅 [跨平台独立安装说明](docs/MCP_PORTABLE_INSTALL.md)。安装后的运行不依赖本仓库所在位置或历史 B 盘路径。

1. 在 Codex 中打开该目录作为项目。
2. 第一个提示建议使用：`prompts/CODEX_START_HERE.md`。
3. 开发环境使用本机配置的独立 Python；历史 Windows 环境 `B:\Chem_Compute` 只是一个可选位置。macOS/Linux 使用本机环境，不要求 Windows 盘符。
4. 开工前先运行快速上下文门，例如：

```powershell
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\start_task_context.py --capability-id capability.research.question_intake
```

5. Codex 每次执行前必须阅读根 `AGENTS.md`、`docs/ARCHITECTURE_MAP.md`、`docs/execution/TASK_REGISTRY.md` 和 `docs/03_CODEX_EXECUTION_PROTOCOL.md`。
6. 对具体任务，优先读取 `TASK_REGISTRY.md` 中该任务的 required reading pack，而不是全量读取所有架构文档。
7. 所有架构判断以任务路由、相关契约文档、相关 package `AGENTS.md` 和 ADR 为准。

## 本地验证

```powershell
B:\Chem_Compute\.tools\bin\uv.cmd sync --all-packages --dev
B:\Chem_Compute\.venv-main\Scripts\python.exe tools\verify_repo_contracts.py
B:\Chem_Compute\.venv-main\Scripts\python.exe -m pytest
B:\Chem_Compute\.venv-main\Scripts\ruff.exe check .
B:\Chem_Compute\.venv-main\Scripts\mypy.exe packages
```

`chem-compute-vasp` 的 `modeling` 与 `ml-relax` extras 依赖互斥，不能在同一环境同时安装。需要某一组可选能力时，单独同步对应 extra；ML relaxation 建议使用独立环境：

```bash
uv sync --package chem-compute-vasp --extra modeling
UV_PROJECT_ENVIRONMENT=/path/to/chem-compute-ml-relax uv sync --package chem-compute-vasp --extra ml-relax
```

如果没有安装 uv，可先使用：

```bash
python -m pip install uv
```

macOS 使用仓库外的 Python 环境时，可执行：

```bash
export PATH="$(python3 -m site --user-base)/bin:$PATH"
uv python install 3.12
export UV_PROJECT_ENVIRONMENT="$HOME/Library/Application Support/ChemCompute/environments/dev-py312"
uv sync --locked --all-packages --dev
```

macOS 上运行启动上下文检查时，需要把设计树路径传给脚本：

```bash
uv run python tools/start_task_context.py \
  --design-root /Volumes/SSD/System/Desktop/ChemCompute_终态设计文档树 \
  --capability-id capability.research.question_intake
```

## 文件层级

```text
AGENTS.md                         # Codex 根规则
docs/ARCHITECTURE_MAP.md          # 文档路由入口
docs/execution/TASK_REGISTRY.md   # 路线图、任务状态、读取包和验收标准
docs/                             # 架构、契约、执行规范、ADR、登记账本
schemas/                          # JSON Schema 契约
packages/                         # uv workspace packages
tools/                            # 仓库契约校验与登记辅助脚本
prompts/                          # 给 Codex 的稳定提示词
deploy/                           # 真实部署参考配置
examples/                         # 示例 campaign、plugin、授权文件
.github/                          # CI 与 PR 模板
```

## 重要原则

本仓库不是“先分阶段迁移”的旧项目复制计划，而是 Codex 后续所有实现任务都必须遵守的 **目标架构与工程宪法**。后续任务从 `docs/execution/TASK_REGISTRY.md` 推进，不能绕过这些架构边界。
