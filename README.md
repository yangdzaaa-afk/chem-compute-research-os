# Chem Compute

这是给 Codex 调用的计算化学工具开发仓库。当前优先完善实际使用中的输入准备、检查、提交、进度查询、结果回收和解释。使用说明见 [日常计算流程](docs/MCP_DAILY_USE.md)，安装说明见 [跨电脑独立安装](docs/MCP_PORTABLE_INSTALL.md)。真实项目和运行记录保存在开发仓库之外。VASP 标签可按名称或功能查阅。 [INCAR 标签参考](docs/usage/VASP_INCAR_TAG_REFERENCE.md)

面向 Codex 的安装入口是 `python tools/codex_install.py`，支持 `check`、`install` 和 `verify` 三个动作。`verify` 核对安装清单、文件哈希和运行依赖导入，不表示 MCP `initialize`/`list_tools` 握手已完成；便携安装 smoke 单独执行该握手。它只安装当前项目程序，缺失 Python 库只提示用户处理，不安装集群软件、不修改 Codex 全局配置。

完整 workspace 和科学 extras 的依赖锁定与主 CI 使用 Python 3.12（`>=3.12,<3.13`）。MatGL 1.x 与当前 Qdrant 客户端在 Python 3.13 及以上的 NumPy 要求互不兼容。便携 MCP 核心使用独立的 `portable-requirements.lock`，其 Python 3.13/3.14 安装验收不代表完整 workspace 或所有科学 extras 支持这些版本；模型专用环境继续按各自登记使用。

安装后可以通过 MCP 项目入口完成日常操作；命令行的 `chem-compute project <action> --request /absolute/path/request.json` 调用同一独立运行环境，manager 路径按 `--manager-root`、`CHEM_COMPUTE_MANAGER_ROOT`、平台默认路径的顺序解析。便携副本可用 `python -I /absolute/path/manager/launch_active.py --cli project tasks --request /absolute/path/request.json`。旧 `chem-compute run` 是开发用模拟运行器，帮助信息已明确标示。项目参数、写入许可和预算检查在两种入口中相同。

本地网页工作台使用 `chem-compute workbench open` 打开，服务自动独立常驻，汇总同一任务库中多个 Agent 会话使用的项目和任务；网页内进入或添加项目，无需按项目重新启动。工作台直接读写真实项目文件并使用同一任务历史，无需 Codex、MCP 或模型在线。文件编辑、结构、参数、检查准备、提交监控及结果入口见 [本地工作台说明](docs/local-project-workbench.md)。

本机已安装模型通过 `~/.config/chem-compute/local-models.json` 登记；可用 `CHEM_LOCAL_MODELS_CONFIG` 指定其他配置，安装目录的 `config/local-models.json` 优先于用户默认路径。配置的 `handoff_path` 指向安装事实 JSON，`models` 保存原有模型的本地路径、哈希和环境映射，`config_sha256` 保存 AIMNet2 配置哈希。`chem_compute_ml.local_catalog.configuration_from_handoff` 可从交接清单生成此配置；权重和环境保留在原位置，安装器不复制模型或改动 Codex 配置。

通过 `chem_compute_call_tool(server="mlip", tool="mlip_runtime_profile", arguments={"execution_site":"local"})` 查看本机目录，不加载模型。`mlip_score_structure`、`mlip_relax_short` 和 `mlip_select_model_weight` 同样支持 `execution_site="local"`；省略时保留原有远端语义。评分和短优化接受项目内的绝对 `structure` 路径，分子显式给出 `charge`、`multiplicity`；`weight_ref` 绑定精确权重，MACE 的 `head` 仅允许本地 checkpoint 实际包含的头。`all_frames=true` 对同组成构象逐帧评分，复用一次模型加载，返回相对能量和从零开始的帧排序。调用默认预览，`dry_run=false` 执行，真实执行须设置仓库外的 `CHEM_COMPUTE_EVIDENCE_ROOT`。

本机自动分流使用 `chem.local-model-routing.v1`：普通分子选择 AIMNet2，开壳层选择 NSE，超出元素覆盖转到 OrbMol；Pd 模型需要 `solvent_reference="cpcm_thf"`，RXN 仅接受中性 H/C/N/O。材料按 `reference_level="pbe"|"r2scan"` 选择 MATPES，相应表面/界面候选可用 `purpose="surface"|"interface"` 选择 PET-MAD。所有新本机路径使用已验收的 CPU 参数和独立环境，单个请求只加载所选权重。

日常项目入口也可调用本机评分：`chem_compute_project_submit` 保留必填的 `task_id` 和项目路径，使用 `engine="ml"`、`backend="local"`，在 `parameters` 中传入 `structure`、可选 `weight_ref`、电荷和自旋；`operation="relax_short"` 另需新的 `output` 路径。`execute=true` 执行，短优化最多 50 步并返回是否收敛。现有 `chem_compute_project_structure_screen` 的 `local_mlip` 增加 Orb、UPET 及 MACE `variant="mp"`、`head`、`dtype`；原有未指定参数的默认值保留。

`gaussian_prepare_conformers`（`server="gaussian"`）使用已安装 xTB/CREST，在项目下新的 `workdir` 中执行有界优化/构象搜索。必须给出 `structure`、`project_root`、`workdir`、`charge`、`multiplicity`；默认预览，`dry_run=false` 执行。输出 `candidates.extxyz` 可直接交给本机 `mlip_score_structure(all_frames=true)` 重排；可选 `gaussian_route` 导出候选 `.gjf`。保存各阶段命令、退出码、收敛/正常终止检查和日志哈希；这些结果用于构象准备和预筛。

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
env_vars = [
  "CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY",
  "CHEM_COMPUTE_NOMAD_ACCESS_TOKEN",
]

[mcp_servers.chem-compute.env]
CHEM_COMPUTE_EVIDENCE_ROOT = "/Users/yangz/Chem_Compute/evidence"
CHEM_COMPUTE_EXECUTION_MODE = "assist"
CHEM_COMPUTE_TOOL_PROFILE = "daily"
```

结构来源的密钥只通过 MCP 进程环境变量读取，不会从聊天内容、项目文件或
`.env.example` 自动加载。需要在启动 Codex 的 shell 中设置值，并在 MCP 配置中
把变量列入白名单；下面只使用占位符，不要把真实值写入仓库或提交记录：

```bash
export CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY="<your-materials-project-key>"
export CHEM_COMPUTE_NOMAD_ACCESS_TOKEN="<optional-nomad-token>"
```

```toml
env_vars = [
  "CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY",
  "CHEM_COMPUTE_NOMAD_ACCESS_TOKEN",
]
```

也可以在 `[mcp_servers.chem-compute.env]` 中为本机 MCP 进程直接配置变量，
但该值会成为本机 Codex 配置的一部分；不要将包含真实密钥的配置文件复制到仓库。
Materials Project 查询没有配置 `CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY` 时会结构化阻断；
COD 公开 CIF 和 JARVIS-DFT 的公开 `JVASP-*` CIF 不需要密钥；NOMAD 公共记录通常可不配置 token，需要授权的记录才使用
`CHEM_COMPUTE_NOMAD_ACCESS_TOKEN`。修改配置后重启 Codex。

`CHEM_COMPUTE_TOOL_PROFILE = "daily"` 只向 Codex 暴露 12 个日常工具（准备、提交、查进度、回收、分析、取消和后台监控等），其余工具仍可通过 `chem_compute_call_tool` 调用；不设置或设为 `full` 时暴露全部 50 个。

远端调用时传入项目的 `remote_root`（例如 `/home/<user>/yzw/<project>`）即可，不再必须设置全局 `CHEM_REMOTE_PROJECT_ROOT`。历史授权运维 smoke 记录覆盖了若干具体路径：Gaussian H2 单点 job `41242`/`41300`（`TEST-0580`/`TEST-0682`）、VASP Si 弛豫 job `41249`（`TEST-0583`），以及 GROMACS 2022.2 的 10-step toy Argon job `41305`（`TEST-0683`）。这些记录证明对应历史版本和限定任务的执行、解析或基础 gate 检查，不证明所有引擎的准备、提交、观察、收回、分析和取消流程均已端到端通过，也不证明当前源码/安装副本一致、生产就绪或科学结论成立。归档命令、job、产物摘要和限制可从历史 `docs/execution/TEST_EVIDENCE.md` 与 `COMPUTE_RUN_REGISTRY.md` 查阅：`git show eb10183a11994178a0d5081a563a51277fc35806:docs/execution/TEST_EVIDENCE.md`（`TEST-0580`/`TEST-0583`）及 `git show b64f86291317ce048af63bca96cacf540f8cfe10:docs/execution/TEST_EVIDENCE.md`（`TEST-0682`/`TEST-0683`）；同两个 commit 的 `docs/execution/COMPUTE_RUN_REGISTRY.md` 保存对应运行登记。

源码位于 exFAT 外置盘时，`uv sync` 需加 `--link-mode=copy`；pypi.org 不通时使用 `--index-url https://pypi.tuna.tsinghua.edu.cn/simple`。修改源码后可对当前已绑定的 Chem Compute 副本使用 `--overwrite` 直接覆盖安装；它只接受带 `install-manifest.json` 的既有副本，并在失败时恢复原目录。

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

- Python: `>=3.12`，本机推荐 3.12。
- Package manager: `uv` workspace。
- CLI: Typer。
- Schema/model: Pydantic v2。
- 日常 MCP 调用不要求先部署数据库、对象存储、向量库或消息系统。大型科研平台的部署选项仍保留在相关架构文档中。
- 本机开发环境和日常运行环境应放在源码仓库外；目录规划见 `docs/MCP_PORTABLE_INSTALL.md` 和 `docs/24_DEVELOPMENT_BOOTSTRAP.md`。

## 开发与本地验证

开发规则见根 `AGENTS.md`。测试和检查使用仓库外的 `main-py312` 环境：

```bash
PY=~/Python/environments/main-py312/bin/python
$PY tools/verify_repo_contracts.py
$PY tools/run_focused_tests.py -- packages/chem_compute_core/tests/test_daily_project_flow.py
$PY -m ruff check tools packages
```

`chem-compute-vasp` 的 `modeling` 与 `ml-relax` extras 依赖互斥，不能装在同一环境；ML relaxation 使用独立环境（本机为 `mace-py312`）。

## 文件层级

```text
AGENTS.md          # Codex 开发规则
docs/              # 使用说明、架构与契约文档；docs/execution 已移除（历史在 git 中）
schemas/           # JSON Schema 契约
packages/          # uv workspace packages
tools/             # MCP 服务、安装器、仓库契约校验
prompts/           # 给 Codex 的提示词
examples/          # 示例 campaign、plugin、授权文件
```
