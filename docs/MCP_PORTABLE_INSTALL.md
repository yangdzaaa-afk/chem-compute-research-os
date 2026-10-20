# MCP 跨电脑独立安装

开发仓库只用于修改代码。安装目录保存程序，实际项目目录保存任务，外部证据目录保存授权和执行证据。这三个目录应分开；程序会拒绝把源码或安装目录及其子目录当作实际项目。

## 安装

需要 Python 3.11 或 3.12。先在源码仓库之外准备 Python 虚拟环境，使用该环境的 Python 运行安装器：

```text
python tools/mcp/install_portable_mcp.py --install-root "/absolute/path/to/chem-mcp"
python -m pip install --require-hashes -r "/absolute/path/to/chem-mcp/requirements.txt"
python "/absolute/path/to/chem-mcp/launch.py" --verify-install
```

Windows 路径可以使用 `C:/...`；macOS/Linux 使用 `/...`。目标目录必须尚不存在，不能位于源码仓库中。命令中的 `python` 应始终是同一个独立环境的解释器。安装器不复制虚拟环境、凭据、开发机配置、历史审计资料或真实项目数据，也不会修改 Codex 全局配置。缺少科学软件时，仍可启动 MCP；需要该软件的具体工具应单独配置。

安装后通过以下入口运行；源码仓库可以移动或移除：

```text
python /absolute/path/to/chem-mcp/launch.py --server compute
```

安装目录中的 `mcp-config.json` 提供 MCP 客户端连接片段。Codex 配置使用其中同样的 `command` 和 `args` 值，例如：

```toml
[mcp_servers.chem-compute]
command = "/absolute/path/to/environment/bin/python"
args = ["/absolute/path/to/chem-mcp/launch.py", "--server", "compute"]
startup_timeout_sec = 120
tool_timeout_sec = 300
```

Windows 的解释器通常位于独立环境的 `Scripts/python.exe`。客户端配置中的绝对路径是这台电脑的安装位置，不是源码内的固定默认值。换电脑应重新建立 Python 环境并安装依赖；移动安装目录后应更新客户端入口路径，不要跨系统复制虚拟环境。

安装目录包含 `install-manifest.json`，记录来源提交、源码是否有未提交修改、包版本、程序文件大小与 SHA-256。启动器每次启动都检查清单；文件缺失或内容改变会拒绝启动。清单用于检查副本完整性，不是发布者数字签名。`mcp-config.json` 是本机连接配置，不参与文件哈希检查，移动目录后可调整它。

核心依赖使用带版本和分发文件哈希的通用锁定清单，适用范围为 Python 3.11/3.12。当前工具注册方式使用 MCP SDK 1.x，依赖范围明确限制为 `mcp>=1.28.0,<2`；SDK 2.x 需要另行迁移，不能直接升级。开发者修改运行依赖后，应更新 `tools/mcp/portable-requirements.in`，再用 `uv pip compile ... --universal --python-version 3.11 --generate-hashes` 重新生成 `portable-requirements.lock`。安装器会检查声明依赖是否与输入清单一致。

随包提供 `docs/MCP_DAILY_USE.md` 和 `skills/` 中的五个计算技能；不打包开发工作流提示词。科学可选依赖按当前包声明导出到 `requirements-extras/`，例如结构建模、声子与可视化。只安装实际任务所需的文件；这些可选集合尚未锁定，也不代表对应平台或科学流程已经验收。Gaussian 的可选 cclib 解析器仍需在指定的科学 Python 环境中单独配置。

## 项目和远程配置

这些变量在 MCP 客户端环境中设置，不需要写进源码。项目目录必须存在，证据目录必须在开发仓库和安装目录之外。

| 配置 | 含义 |
|---|---|
| `CHEM_COMPUTE_PROJECT_ROOT` | 实际项目目录；也可按调用传入 `project_root`，或在独立项目目录启动 |
| `CHEM_COMPUTE_EVIDENCE_ROOT` | 真实执行前必须显式配置的外部证据目录 |
| `CHEM_REMOTE_SSH_TARGET` | 本机 SSH 配置中的目标别名；没有个人集群默认值 |
| `CHEM_REMOTE_PROJECT_ROOT` | 远程允许访问的绝对项目目录；缺失时拒绝路径访问 |
| `CHEM_REMOTE_PROFILE_ID` | 可选远程配置名称，默认 `remote-cluster` |
| `CHEM_COMPUTE_COMMAND_SSH` | 可选本机 SSH 程序覆盖；其他命令也可用 `CHEM_COMPUTE_COMMAND_<大写名称>`，横线替换为下划线 |
| `CHEM_COMPUTE_MAIN_PYTHON` | 可选科学 Python；未设置时使用启动 MCP 的 Python |
| `CHEM_COMPUTE_RUNTIME_ROOT` | 可选额外科学环境目录；普通安装无需设置 |
| `CHEM_COMPUTE_DEFECTS_PYTHON`, `CHEM_COMPUTE_MD_POST_PYTHON`, `CHEM_COMPUTE_PYPROCAR_PYTHON` | 可选独立科学环境解释器 |
| `CHEM_MLIP_RUNTIME_ROOT`, `CHEM_MLIP_REMOTE_ROOT` | 可选远程机器学习势环境和运行目录；后者默认是前者的 `runs` 子目录 |
| `CHEM_MLIP_MATGL_LIBRARY_PATH` | 特殊 MatGL 安装需要时显式指定动态库目录 |

旧变量 `CHEM_REMOTE_YZW_SSH_TARGET` 的显式配置仍可读取；新变量优先。旧审计文件不再决定实际执行的程序路径。本机命令默认按当前系统 `PATH` 查找，Windows 由标准库处理可执行扩展名；可选环境使用对应系统的 `bin` 或 `Scripts` 布局。

本轮验证包括 macOS 上的独立安装、移动目录后启动、清除 `CHEM_*` 和 `PYTHONPATH` 后的工具发现、安装副本模块来源检查、目录隔离和只读 SSH。Windows 路径布局有回归覆盖，尚未在真实 Windows 主机重新安装验收。没有提交科学计算、更新远程运行脚本、发布科学结果或提升能力等级。

实现依据为 Python 官方的 [命令查找](https://docs.python.org/3.12/library/shutil.html#shutil.which)、[虚拟环境布局](https://docs.python.org/3.12/library/venv.html)和[解释器信息](https://docs.python.org/3.12/library/sys.html)。
