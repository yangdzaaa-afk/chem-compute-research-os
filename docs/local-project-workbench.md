# 本地 Chem Compute 项目工作台

工作台由 `chem-compute workbench` 启动，是普通的本地常驻程序。一个入口汇总多个 Agent 会话使用的项目和任务；项目目录不绑定启动进程。网页保存到当前项目的真实文件；Agent、命令行和网页继续使用同一组文件及现有项目任务 authority。浏览器、Codex 和 MCP 关闭后，以 detached 模式启动的服务继续运行。日常操作不调用模型，也不需要模型 API key。

工作台的计算操作支持日常 `assist` / `reproducible`；`controlled` 保留原有正式工作流，不通过原生日常 adapter 绕过其既有检查。

## 启动与停止

本机已有运行配置时，直接启动常驻入口；项目列表从现有任务 authority 自动发现：

```sh
chem-compute workbench start --detach
chem-compute workbench status
chem-compute workbench open
chem-compute workbench stop
```

日常可直接运行 `chem-compute workbench open`：已有服务时打开原地址，服务未运行时自动启动空的常驻入口并打开首页。服务重启优先使用上次保存的端口；也可用 `--port` 显式指定。

使用便携安装副本时，等价入口是：

```sh
/absolute/python -I /absolute/install/launch.py --cli workbench start --detach
```

manager 布局将 `launch.py` 换成既有的 `launch_active.py`。这些入口不改变 Codex MCP 配置。前台运行可省略 `--detach`，按 Ctrl+C 停止。MVP 不安装 LaunchAgent，也不注册开机服务。

服务只绑定 `127.0.0.1`；启动回执给出 URL，可用 `--port` 指定端口。运行身份、PID、配置和服务日志在 evidence 根的 `workbench/` 下；停止命令先核对 health 中的服务名、实例 ID 和 PID，无法确认时不发信号。同一运行配置再次启动会复用当前进程；可选的 `--project /absolute/research-project` 只是向正在运行的工作台加入项目，不要求停止服务或换启动目录。

启动时会读取已有本机 `chem-compute` 运行配置中的白名单字段（任务库 DSN/schema、evidence、PGPASSFILE 和引擎后端），同时尊重显式 shell 环境和 profile 的覆盖；读取普通配置文件不要求 Codex/MCP 进程在线。模型 API key 和其他插件凭据不导入。这样现有 MCP 使用 PostgreSQL 时，工作台也使用同一任务 authority，不静默另开 SQLite。没有该配置的电脑可用 `--profile` JSON 的 `environment` 提供相同白名单设置，或直接设置相应环境变量。开发隔离验证可用 `--no-host-profile` 禁用本机配置继承。

服务实例同时核对产品运行版本；升级后不能误复用仍加载旧代码的进程。项目目录身份保存在原 authority 中，停止后把目录替换成同名新目录会被拒绝关联旧任务，需为新项目使用独立路径。

## 多项目与多个 Agent 会话

首页是“全部项目”及跨项目任务总览。Agent 在同一任务 authority 中使用新项目后，工作台会自动发现并更新列表；不需要 Agent 向网页发送消息，也不依赖聊天 ID、Codex 在线或工作台由该会话启动。多个会话使用同一路径时汇合到同一项目，不同路径下同名项目按完整路径区分；相同任务名在不同项目中分别显示。

在网页中进入项目后，文件、结构、参数和任务都作用于该项目。切换项目或返回总览保留每个已打开项目的浏览器草稿，不重建编辑器或静默保存。任务总览读取已有状态记录，不因刷新首页而提交计算、取消作业或查询全集群。

同一项目内，各任务沿用自己绑定的引擎、目标、资源与授权范围。最新任务或网页选中的项目默认配置用于准备后续任务，已有任务的查看、回收和取消继续使用各自的记录。

尚未有计算记录的已有项目，可在网页“添加项目”输入本机绝对目录。空工作台也能正常打开。添加只登记目录并连接原文件与任务 authority；不复制工程、不新建平行任务库。项目目录不可访问、已移走或身份改变时，列表显示具体不可用状态，其他项目继续可用。

自动发现读取配置中的 PostgreSQL authority，或本机已配置 evidence 下的 SQLite authority。SQLite 只检查既有 `daily-tasks/authority.sqlite3` 与 `projects/<id>/daily-tasks/authority.sqlite3` 布局，不扫描整块磁盘。不在该任务库或配置 evidence 中的目录须添加一次；不同数据库或独立隔离环境不会被当作同一任务库。无本机配置时，先显式设置仓库外的 `CHEM_COMPUTE_EVIDENCE_ROOT` 及适用任务库参数。

## 文件、结构与参数

三维页的显示预设、周期选择、图片导出、候选构建与场数据操作见 [三维结构工作台](weas-structure-workbench.md)。

左侧目录、文本编辑器和文档标签完整复用 JupyterLab standalone FileBrowser/FileEditor。未保存 buffer 留在浏览器中，真实文件仅在显式保存时改变；autosave、kernel、session、terminal 均关闭。项目切换保留各自已经打开的编辑器和草稿。

每个文档保存时携带加载版 SHA-256。服务在共享项目锁中核对版本，原子替换后回读 hash；另一个网页或 Agent 已经修改文件时返回 conflict，保留当前 buffer 与磁盘版，用户可比较、另存或显式重新读取。目录重命名、删除、checkpoint restore 和结构保存使用同一历史输入保护规则。普通外部编辑器不遵守共享锁，变更由文件扫描、前后 stat/hash 与提交前复核发现；恢复版本保存在外置 evidence。数据库暂时失败时，回执明确区分文件已经保存和版本记录未完成，重启时核对补全。

结构窗口完整复用 WEAS 的原生视图、几何操作和 Undo/Redo；科学格式读写由后端 ASE/pymatgen/现有引擎 parser 负责。视角、颜色和周期显示范围不改变输入。结构修改先形成未保存草稿，保存时核对 source hash、元素/站点映射、坐标、晶胞、PBC 与原格式元数据，再回读验证。no-op 保留原字节。

VASP POSCAR 的非正交晶胞、负/三分量 scale、Direct/Cartesian 和 Selective dynamics 按适配器已验证范围处理；现阶段保留元素和站点顺序。原子增删、替换或重排无法同步全部按原子属性时会返回具体 blocker。带额外块的晶胞变换也需要显式映射。Gaussian 仅编辑可明确识别的 Cartesian geometry，保留 route、Link0、charge/spin、connectivity、Gen/GenECP 和 Link1 容器；Z-matrix、checkpoint geometry 等保留原文编辑。完整支持范围由 API 的 `editable`、`blockers` 和 metadata 给出。

参数表单显示文件现有值及单位，不套用未声明的科学默认值。VASP 表单保留未知 INCAR tag 和注释；Gaussian 表单保留输入容器；MD/ML 参数只覆盖现有可识别格式。始终可打开原始文本核对。

## 检查、提交与继续下一轮

在任务页从项目现有输入创建任务：VASP 选择 POSCAR 所在源目录，Gaussian 选择 `.gjf/.com`，GROMACS 选择已准备的 `.tpr`，MLIP 选择既有 manifest。高级操作参数使用现有 Chem Compute 字段，输入版本、检查、调度状态、解析状态与科学资格分别显示。

准备操作先按既有布局 allocator 建立新的 `03_计算/<run>`，固定完整输入清单和 SHA-256，运行检查并记录 input revision。提交使用这份固定 bundle；检查后的源文件、资源或配置发生变化会使检查过期。已封存运行目录的所有写入口都保护历史，下一轮使用新 run 和明确的父计算/产物来源。

“恢复 / 下一轮”可选本次原始输入或已回收的最终结构。VASP 最终结构来自 hash 已核验的 CONTCAR，核对元素顺序与约束后原样作为子 POSCAR；Gaussian 使用 cclib 完整最后几何，经同一容器 adapter 回写原 GJF/COM。最终结构路线直接建立新的已检查、已封存子任务，并记录父 calculation/input revision、来源 artifact hash 和子输入身份。缺少完整几何或不能无损映射时返回具体 blocker；电子重启仍使用原有专用路线。

远端配置通过启动参数 `--profile /absolute/profile.json` 指定，也可在网页选择同项目已经存在的 lease、检查范围和运行只读连接探测。profile JSON 的 `defaults` 放已有 backend/target/remote_root/resources 等配置，`projects` 可按项目绝对路径覆盖。

```json
{
  "defaults": {
    "backend": "remote",
    "target": "configured-ssh-alias",
    "remote_root": "/absolute/user-owned-project",
    "resources": {
      "nodes": 1,
      "ntasks": 1,
      "partition": "configured-partition",
      "walltime": "00:10:00",
      "mem": "1G"
    }
  }
}
```

上述值是配置格式示例，使用时填写当前项目的实际范围。程序、module、launcher、MPI 和 jobsub 入口从启动 profile 选择；网页高级参数可修改输入和范围内资源，不接收任意可执行程序或 shell 脚本。网页新建范围调用既有 `authorization_create_project_lease`，生成新 ID 并保留旧记录；不建立另一套授权系统。服务复用本机 SSH 配置和 agent，不保存 SSH 密码或把私钥/POTCAR 正文发到浏览器。

prepare/submit/collect/analyze 等长操作返回 operation ID，网页断开不会取消服务端动作。提交回执未知时进入待核对，不能据网页超时重复提交；重启读取原 operation 和 task history，再核对原 job。取消本地观察与取消集群作业是不同动作。

## 监控与结果

服务仅轮询现有任务登记的精确 job ID，不扫描全集群作业。普通 worker 不使用 Codex thread、wakeup 或模型。默认每 30 秒采样，最多每轮处理 16 个任务并轮换，失败指数退避至 300 秒；跨进程共享观察锁和采样记录，避免多个网页各自 SSH。默认监控期限 24 小时，到期暂停观察并显示 stale，不改变集群作业状态。可继续手动状态查询。

历史任务若已登记旧版 MCP background monitor，工作台保留其历史并显示 `legacy_monitor_not_adopted`，提供显式状态读取；不会仅凭 registered 记录推断旧进程仍活跃，也不停止或自动接管原 worker。新工作台原生提交默认由独立服务观察，不创建 Codex worker。

Slurm 字段按来源区分申请资源、已分配资源与已观测用量；缺失字段显示 `Not provided`。队列中消失不会被解释为完成。日志具有来源、采样时间、hash 与截断标记，未知总步数的优化只显示已观察步数，不用 walltime 或最大迭代数伪造完成百分比。

回收只使用明确 artifact allowlist，传输后核对 hash，解析引用对应 input/run/output identity。普通项目原始输出保留在 `03_计算/<run>`，authority、执行记录、恢复版本与操作状态在外置 evidence。结果区复用原 research_workbench，投影 schema 保持 `chem_compute.ops.research_workbench.v1`。作业完成、解析成功与科学资格分别呈现。

GROMACS 的已准备 TPR 路径不等于完整 system builder；修改 `.mdp/.gro/.top/.itp` 后需要重新生成并绑定 TPR。MLIP manifest 路径不代表所有 ML training 生命周期均可用。界面只启用对应已有可信 handler 的操作，未接入范围返回具体 blocker。

第一版独立 VASP 路线要求本地完整 POSCAR/INCAR/KPOINTS/POTCAR，并覆盖静态与常规优化；远端 VASPKIT 生成 POTCAR、NEB 和高级 restart 保留既有专用路线。MLIP 仅接现有 manifest 的远端 CPU 批次，准备时绑定可取得的 structures 和物理 weight 文件 hash；不能取得权重文件身份的 packaged alias 会明确阻塞。

## 离线资源和更新

JupyterLab、WEAS、Three.js、Plotly、3Dmol、字体及语言 chunks 均随安装本地分发，运行时不访问 CDN，也不运行 Node/npm。确切版本、上游 commit、许可与构建说明见 [组件说明](../apps/research_workbench/THIRD_PARTY.md)。安装器按 asset manifest 逐项复制和校验；`node_modules`、开发测试和科研项目不进入分发包。

产品源码修改后按既有 `tools/codex_install.py install --install-root <当前绑定安装目录> --overwrite` 同步，并执行 `verify`；manager/release 布局沿用现有 upgrade/activate 流程。更新时先显式停止本工作台服务，安装完成后再从新副本启动，已有任务历史和输入不随产品更新迁移。

旧只读报告入口 `launch.py --workbench --projection ...` 继续保留，新的可写项目工作台使用 `--cli workbench`。
