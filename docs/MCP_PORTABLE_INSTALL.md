# MCP 跨电脑独立安装

本机同时用于项目开发和 Chem Compute 日常使用。源码仓库仅用于开发；日常运行应使用仓库外的独立安装副本和运行环境。本文记录安装布局与操作方式；仅检查或规划不代表已经安装依赖、创建运行副本或注册 MCP 客户端。

开发仓库只用于修改代码。安装目录保存程序，实际项目目录保存任务，外部证据目录保存授权和执行证据。这三个目录应分开；程序会拒绝把源码或安装目录及其子目录当作实际项目。

### 本机 macOS 目录规划

在本机使用默认账户目录变量 `$HOME`，建议按以下职责放置文件，所有 Chem Compute 文件均位于源码仓库之外：

| 内容 | 本机路径 | 用途 |
|---|---|---|
| `uv` 命令 | `$HOME/.local/bin/uv` | 管理 Python 版本、工作区和锁定依赖 |
| uv 管理的 Python 3.12 | `$HOME/.local/share/uv/python/` | 开发与运行环境共用的基础解释器；不在该解释器中直接安装项目依赖 |
| uv 下载缓存 | `$HOME/Library/Caches/uv/` | 可重建的下载和构建缓存 |
| 开发虚拟环境 | `$HOME/Library/Application Support/ChemCompute/environments/dev-py312/` | 安装全部 workspace 包和开发工具，服务源码开发与测试 |
| MCP 管理目录 | `$HOME/Library/Application Support/ChemCompute/manager/` | 保存当前/上一发行版本指针和管理入口 |
| MCP 程序发行副本 | `$HOME/Library/Application Support/ChemCompute/releases/<版本或提交号>/` | 保存安装器从源码生成的独立、可核验程序副本 |
| MCP 运行虚拟环境 | `$HOME/Library/Application Support/ChemCompute/environments/runtime-py312/` | 只安装运行锁文件依赖，供已安装副本启动 |
| 可选科学环境 | `$HOME/Library/Application Support/ChemCompute/environments/<能力名>-py312/` | 按需隔离结构、缺陷、声子、ML 势或渲染依赖；互斥 extras 使用不同环境 |
| 实际研究项目 | `$HOME/Documents/ChemCompute/projects/<项目名>/` | 保存用户输入、任务材料和项目输出 |
| 执行证据 | `$HOME/Documents/ChemCompute/evidence/<项目名>/` | 保存真实执行授权、运行记录和收集证据，与程序和源码分离 |

### Manager root 路径契约

`chem-compute project <action>` 按显式 `--manager-root`、环境变量
`CHEM_COMPUTE_MANAGER_ROOT`、当前平台默认路径的顺序解析 manager root。显式参数和环境变量
都支持 `~` 展开；文档及 Codex 注册建议使用绝对路径。平台默认值如下：

| 平台 | 默认 manager root |
|---|---|
| macOS | `$HOME/Library/Application Support/ChemCompute/manager/` |
| Linux | `${XDG_DATA_HOME:-$HOME/.local/share}/chem-compute/manager/` |
| Windows | `%LOCALAPPDATA%\ChemCompute\manager\`；缺少 `LOCALAPPDATA` 时使用 `%APPDATA%`，再缺少时使用 `%USERPROFILE%\AppData\Local` |

为兼容旧安装，若平台默认目录尚不存在，而 `$HOME/.local/share/chem-compute/` 中已有
`active-release.json` 或 `launch_active.py`，resolver 会继续使用该旧目录；不会自动搬迁或改写
release。若平台默认目录已经存在，即使里面尚无 active pointer，也不会静默切回旧目录。
`--manager-root` 优先级最高，可显式选择旧目录或其他位置。

基础 Python 可由开发和运行环境共用，但两套虚拟环境不要合并：开发环境依赖随源码变化，运行环境则对应一个固定程序发行副本。可选科学库按实际功能增加，不放入通用运行环境。用户数据和执行证据不放进程序安装目录、虚拟环境或开发仓库。

## 安装

### Codex 安装接口

Codex 应优先调用仓库根目录的 `tools/codex_install.py`，而不是拼接多条安装命令。该接口只管理当前 Chem Compute 项目：它检查 Python 和项目运行依赖、复制独立项目副本、验证安装清单，并以文本或 JSON 返回下一步。它不会安装 VASP、Gaussian、Slurm、MPI、GROMACS、ML 软件，不会自动安装缺失的 Python 库，也不会修改 Codex 全局配置。

先检查目标电脑：

```text
python tools/codex_install.py check --json
```

如返回 `missing_python_dependencies`，接口只提示用户安装锁定清单中的依赖；命令不会由接口自动执行。Python 库由用户按实际环境决定是否安装。

安装当前项目的独立副本：

```text
python tools/codex_install.py install \
  --install-root "/absolute/path/to/chem-mcp" \
  --json
```

安装完成后验证：

```text
python tools/codex_install.py verify \
  --install-root "/absolute/path/to/chem-mcp" \
  --json
```

三个动作都不会注册 MCP。若将来确实要让某个 Codex 客户端使用该副本，再由用户明确执行客户端自己的注册步骤；安装接口不提供隐式注册入口。

返回结果保留所调用虚拟环境的 Python 路径；Codex 可直接使用 `launch_argv`、
`verify_argv` 和依赖提示中的 `argv` 参数数组。文本命令按当前系统引用空格和特殊字符，
Windows 使用 PowerShell 字面量参数。源码目录不完整时检查不会报告就绪；验证超过
120 秒或启动失败时返回结构化诊断。缺少依赖属于待处理提示，不等于副本文件已损坏。
`check` 检查 Python 范围和依赖发行包是否存在，不能替代安装后的清单与导入验证；
它不证明所有可选科学软件或其版本已经兼容。`verify` 会分别报告源码完整性
(`source_integrity_status=not_checked`)、安装清单结构和文件哈希
(`manifest_integrity_verified`、`installed_integrity_verified`)及运行依赖导入；它不会重新比较
当前源码树，也不会执行 MCP `initialize`/`list_tools` 握手。成功的 `status=verified` 只表示
安装副本清单、文件哈希和指定运行依赖导入验证通过，`runtime_handshake_status` 仍为
`not_checked`。清单记录来源提交和 dirty 状态，但不带数字签名。

本机 Mac 同时可以作为开发机和程序用户机。开发工作使用源码仓库外的开发虚拟环境；日常使用按上方目录规划建立独立安装副本和运行环境。安装接口仍不会修改 Codex 全局配置；需要在 Codex 中使用时，再由用户明确完成客户端注册步骤。实际 Windows/Linux 安装应在相应目标系统上验证。

### 安装副本中的科研工作台

新副本包含工作台的 HTML、CSS 和 JavaScript，文件纳入同一份哈希清单；开发测试、
临时投影和真实项目结果不随程序打包。工作台复用已有只读服务，启动时明确选择项目
生成的投影文件：

```text
"/path/to/venv/bin/python" -I "/path/to/chem-mcp/launch.py" --workbench --projection "/path/to/project/projection.json" --port 4173
```

Codex 也可以取安装结果中的 `workbench_argv`，追加 `--projection` 和绝对路径后调用。
服务默认只监听 `127.0.0.1`，运行期间网页可在浏览器或应用内网页面板打开；停止该进程
即停止服务。接口不自动启动服务或打开客户端面板。已有旧副本需要生成包含此入口的
新副本，禁止直接修改旧副本绕过清单。它不会把真实结果带进安装目录。

需要 Python 3.12 或 3.13。先在源码仓库之外准备 Python 虚拟环境，使用该环境的 Python 运行安装器：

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
args = ["-I", "/absolute/path/to/chem-mcp/launch.py", "--server", "compute"]
startup_timeout_sec = 120
tool_timeout_sec = 300
```

Windows 的解释器通常位于独立环境的 `Scripts/python.exe`。客户端配置中的绝对路径是这台电脑的安装位置，不是源码内的固定默认值。换电脑应重新建立 Python 环境并安装依赖；移动安装目录后应更新客户端入口路径，不要跨系统复制虚拟环境。

安装目录包含 `install-manifest.json`，记录来源提交、源码是否有未提交修改、包版本、程序文件大小与 SHA-256。启动器每次启动都检查清单；文件缺失或内容改变会拒绝启动。清单用于检查副本完整性，不是发布者数字签名。`mcp-config.json` 是本机连接配置，不参与文件哈希检查，移动目录后可调整它。

核心依赖使用带版本和分发文件哈希的通用锁定清单，适用范围为 Python 3.12/3.13。当前工具注册方式使用 MCP SDK 1.x，依赖范围明确限制为 `mcp>=1.28.0,<2`；SDK 2.x 需要另行迁移，不能直接升级。开发者修改运行依赖后，应更新 `tools/mcp/portable-requirements.in`，再用 `uv pip compile ... --universal --python-version 3.12 --generate-hashes` 重新生成 `portable-requirements.lock`。安装器会检查声明依赖是否与输入清单一致。

随包提供 `docs/MCP_DAILY_USE.md` 和 `skills/` 中的六个计算技能，其中 `vasp-calculation-brain` 是 VASP 科学规划与证据审查补充包，包含检索索引和辅助脚本；不打包开发工作流提示词。该技能中的来源资料按其 `NOTICE` 和来源许可说明保留，未完成逐来源再分发审查前仅限本项目内部使用，不得作为公开发行包发布。科学可选依赖按当前包声明导出到 `requirements-extras/`，每组都有版本和分发文件哈希锁，包含结构建模与 Materials Project 的 `mp-api` SDK、缺陷、声子、机器学习势、搜索、结构审查、Gaussian 的 cclib 解析和可视化。MP 工具使用时仍需配置 `CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY`；未安装 SDK 不影响 MCP 启动，`chem_compute_mp_status` 会报告 MP 能力当前不可用。只在隔离科学环境中用 `python -m pip install --require-hashes -r <选择的文件>` 安装实际需要的集合。锁文件不代表对应平台或科学流程已经验收；互斥依赖应保留独立环境。更新包的可选依赖时也要更新 `tools/mcp/portable-extras/` 中对应的 `.in` 与 `.lock`，安装器拒绝过期声明。

### 科学库的平台兼容

结构依赖会根据平台选择 RDKit：Intel Mac 固定使用 `2025.9.3`，其他平台保留 `>=2026.3.4,<2027`。实际版本由锁定清单确定；跨版本比较构象或分子结果时保留对应软件版本，不能将安装兼容解释成科学结果一致。晶体搜索依赖同时包含 `setuptools>=75,<81`，为 PyXtal 0.6.7 提供其仍在使用的 `pkg_resources`。

Intel Mac 开发验证中的 `phonopy==2.48.0` 从官方源码分发包构建时，使用以下包级构建设置解决旧构建参数兼容及 OpenMP 工具链缺失问题：

```text
uv pip install --python /absolute/path/dev-env/bin/python phonopy==2.48.0 \
  --config-settings-package phonopy:cmake.verbose=false \
  --config-settings-package phonopy:build.verbose=true \
  --config-settings-package phonopy:cmake.define.PHONOPY_USE_OMP=OFF
```

这只是该平台和版本的已验证构建方式；其他平台按锁定清单安装，不统一关闭 OpenMP。开发验证环境安装这些库不会安装或注册 Chem Compute MCP。正式计算继续记录实际 Python、科学库和外部计算软件的版本。

独立结构渲染依赖也按平台区分：Intel Mac 使用官方提供安装包的 `ovito==3.11.3`，对应单独的兼容配置 `OVITO_INTEL_MAC_RENDER_PROFILE`；其他平台保留原有 `ovito>=3.15.5,<3.16` 范围与默认 3.15.5 渲染配置。配置结构审查时，程序通过已指定的渲染 Python 探测版本，将同一配置绑定到任务要求和实际渲染后端；未知版本会被拒绝。直接调用双渲染后端时也可以显式传入 `ovito_profile=OVITO_INTEL_MAC_RENDER_PROFILE`。兼容配置保留实际版本和独立标识，仍检查四视图、图像完整性和结构解析一致性，不自动提升正式科研资格。

当前锁定的渲染依赖要求 macOS 14 或更新版本；Linux x86_64 的已验证解析目标为 glibc 2.34 或更新版本。跨平台预解析应设置准确的系统下限：`uv` 默认按 macOS 13 解析，检查本清单时需对该命令设置 `MACOSX_DEPLOYMENT_TARGET=14.0`。完整依赖包含从源码构建的纯 Python 包，不应对整套清单强制使用 `--only-binary :all:`。这些是可选渲染环境的要求，不是主程序或远端计算软件的统一系统要求。

渲染审计保留虚拟环境中的 Python 启动路径，避免解析软链接后丢失该环境的库。不同虚拟环境即使共享同一个基础 Python，也不能相互替代。开发测试默认使用当前 Python；如渲染库位于独立环境，通过 `CHEM_COMPUTE_RENDER_PYTHON` 指定对应解释器，不再依赖 Windows 开发机的固定路径。

## 诊断、升级与回滚

安装副本带有 `manage.py`。管理目录、每个不可变发行目录和 Python 环境都在开发仓库之外。首次启用或升级先建立新的发行目录和对应环境，再执行：

```text
python /absolute/path/release/manage.py diagnose --release /absolute/path/release --python /absolute/path/env/bin/python
python /absolute/path/release/manage.py activate --manager-root /absolute/path/manager --release /absolute/path/release --python /absolute/path/env/bin/python
```

诊断逐项核对文件哈希，再在新进程检查运行依赖。启用时保存当前与上一发行的路径和解释器，并以独占锁保护原子指针切换。相同发行重复启用不改变回滚目标；损坏副本或异常链接被拒绝。下一次启动才使用新副本，已经运行的客户端需要重新载入。回滚会再次验证上一副本：

`diagnose`、`activate`、`rollback` 的运行错误在 stdout 返回 JSON，字段包括稳定的
`status`、`error_code` 和可行动的 `repair_hint`，错误时退出码为 2 且 stderr 不输出 traceback；
成功退出码为 0。manifest schema、`source_commit`、`source_tree_dirty` 缺失或不支持会返回独立
错误码。manager diagnose 和 Codex `verify` 都不证明 MCP 握手。

```text
python /absolute/path/release/manage.py rollback --manager-root /absolute/path/manager
```

把 MCP 客户端的入口固定为 `/absolute/path/manager/launch_active.py`，保留 `-I` 和 `--server compute`；后续升级只需切换管理指针。Codex 支持 `codex mcp add chem-compute --env CHEM_COMPUTE_EVIDENCE_ROOT=/absolute/path/evidence -- /absolute/path/env/bin/python -I /absolute/path/manager/launch_active.py --server compute`，配置后按客户端提示重新载入。不要把真实项目或集群设成源码中的默认值。官方说明见 [Codex MCP 配置](https://developers.openai.com/codex/mcp)。安装器本身不会修改客户端配置，注册需明确执行该步骤。

命令行的 `chem-compute project <action> --request /absolute/path/request.json [--manager-root /absolute/path/manager]` 使用同一已安装 MCP 项目入口，支持准备、提交、状态、回收、分析、列任务、取消、核查和恢复。未提供 flag 时也可用 `CHEM_COMPUTE_MANAGER_ROOT`；两者都未设置时采用上方平台默认与旧路径回退规则。便携副本也可直接运行 `python -I /absolute/path/manager/launch_active.py --cli project tasks --request /absolute/path/request.json`；JSON 中仍需明确项目范围，写入仍检查许可。`chem-compute run` 仅为开发模拟，不生成真实计算证据。

持续验证脚本 `tools/portable_install_smoke.py` 检查新安装、目录移动、启用、切换、回滚、临时 HOME 默认路径、安装副本完整性和真实协议工具发现。自动工作流覆盖 macOS/Windows/Linux 的 Python 3.12/3.13；每个平台必须在对应 runner 实际完成后才能报告通过，macOS 结果不代表 Windows 行为。

## 项目和远程配置

这些变量在 MCP 客户端环境中设置，不需要写进源码。项目目录必须存在，证据目录必须在开发仓库和安装目录之外。

| 配置 | 含义 |
|---|---|
| `CHEM_COMPUTE_PROJECT_ROOT` | 实际项目目录；也可按调用传入 `project_root`，或在独立项目目录启动 |
| `CHEM_COMPUTE_EVIDENCE_ROOT` | 真实执行前必须显式配置的外部证据目录；目录不存在时首次记录会创建 |
| `CHEM_REMOTE_SSH_TARGET` | 本机 SSH 配置中的目标别名；没有个人集群默认值 |
| `CHEM_REMOTE_PROJECT_ROOT` | 远程允许访问的绝对项目目录；缺失时拒绝路径访问 |
| `CHEM_REMOTE_PROJECT_ROOTS` | 可选 JSON 对象，为多个 SSH target 分别配置绝对项目根；未命中时回退到 `CHEM_REMOTE_PROJECT_ROOT` |
| `CHEM_REMOTE_PROFILE_ID` | 可选远程配置名称，默认 `remote-cluster` |
| `CHEM_COMPUTE_COMMAND_SSH` | 可选本机 SSH 程序覆盖；其他命令也可用 `CHEM_COMPUTE_COMMAND_<大写名称>`，横线替换为下划线 |
| `CHEM_COMPUTE_MAIN_PYTHON` | 可选科学 Python；未设置时使用启动 MCP 的 Python |
| `CHEM_COMPUTE_RUNTIME_ROOT` | 可选额外科学环境目录；普通安装无需设置 |
| `CHEM_COMPUTE_DEFECTS_PYTHON`, `CHEM_COMPUTE_MD_POST_PYTHON`, `CHEM_COMPUTE_PYPROCAR_PYTHON` | 可选独立科学环境解释器 |
| `CHEM_MLIP_RUNTIME_ROOT`, `CHEM_MLIP_REMOTE_ROOT` | 可选远程机器学习势环境和运行目录；后者默认是前者的 `runs` 子目录 |
| `CHEM_MLIP_MATGL_LIBRARY_PATH` | 特殊 MatGL 安装需要时显式指定动态库目录 |

多集群环境可按 SSH alias 配置不同项目根，例如：

```bash
export CHEM_REMOTE_PROJECT_ROOTS='{"cluster-a":"/home/user/projects/chem-a","cluster-b":"/scratch/user/projects/chem-b"}'
```

键可用 SSH alias 或已配置的标准化 SSH 目标；标准化后重复的键、非绝对路径、路径穿越和无效 JSON 都会被拒绝。调用时显式提供 `remote_root` 可只覆盖该次请求。`remote_cluster_profile`、`remote_task_layout_profile`、`remote_task_path_plan`、`remote_vasp_progress`、`remote_vasp_monitor_snapshot` 和 `remote_tail_file` 按 target 选根，并继续拒绝目标根以外的路径。`remote_slurm_queue` 收到 `user` 时在远端运行 `squeue -u <user>`；成功的空结果会报告 `no_jobs`。

旧变量 `CHEM_REMOTE_YZW_SSH_TARGET` 的显式配置仍可读取；新变量优先。旧审计文件不再决定实际执行的程序路径。本机命令默认按当前系统 `PATH` 查找，Windows 由标准库处理可执行扩展名；可选环境使用对应系统的 `bin` 或 `Scripts` 布局。

本轮验证包括 macOS 上的独立安装、移动目录后启动、清除 `CHEM_*` 和 `PYTHONPATH` 后的工具发现、安装副本模块来源检查、目录隔离和只读 SSH。Windows 路径布局有回归覆盖，尚未在真实 Windows 主机重新安装验收。没有提交科学计算、更新远程运行脚本、发布科学结果或提升能力等级。

实现依据为 Python 官方的 [命令查找](https://docs.python.org/3.12/library/shutil.html#shutil.which)、[虚拟环境布局](https://docs.python.org/3.12/library/venv.html)和[解释器信息](https://docs.python.org/3.12/library/sys.html)。
