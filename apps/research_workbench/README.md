# Local Research Workbench

本目录包含可独立运行的**本地项目工作台**及既有只读结果区。项目入口是
`workbench.html`，由 `chem-compute workbench start --detach`
启动的 loopback 服务提供；不必指定项目。首页汇总现有任务库中的项目和任务，
Agent 使用新项目后自动出现在列表；网页也可添加尚无任务的本机目录。可选
`--project` 用于向已运行的入口追加目录，不要求重启。工作台进程独立于
Codex、MCP 和浏览器，日常操作不调用模型。安装副本携带已构建资源，运行时不需要
Node/npm 或公网。

文件页完整使用 JupyterLab 4.5.0 standalone FileBrowser/FileEditor 组件，保留目录
导航、文本标签页、新建、上传、下载、复制/移动、重命名、删除及检查点。autosave、
kernel/session 和 Jupyter 网络服务禁用。草稿按项目保留；显式保存才写入真实项目，
带文档最初加载的 `base_sha256`，并可与磁盘并排查看。外部/Agent 修改引起冲突时
保留草稿，允许重新读取或另存；保存前 metadata GET 不会偷换文档 base。

结构页完整使用 WEAS 0.2.10 原生 UI、操作搜索、几何操作和 Undo/Redo。文件解析、
格式写回、site mapping、版本核对与回读校验由后端科学 adapter 完成。WEAS 的轻量
文件导入/导出入口禁用，项目结构只通过“打开结构/保存结构/另存为”接缝读写。
相机、颜色和周期显示不改变输入；保存后 Undo 会产生一份新草稿。参数页保留原文、
未知字段与注释，不应用未声明科学默认值。不能无损表达的来源显示具体 blocker。

任务页使用同一项目 authority 展示输入 revision、检查/准备、operation handle、
精确作业的调度器状态、资源/时长、日志、回收、解析及历史。申请、分配、已观察用量
分开，缺失显示 `Not provided`；科学资格独立显示。尚未绑定有效检查或配置的任务
不能提交。现有配置区可选择当前项目范围、核查配置和只读连接，并通过既有范围入口
明确记录新配置；不需要 Agent 在线。服务端继续执行已接收操作，关闭页面不取消作业。

结果页在单实例 iframe 中复用本目录原 `index.html` / `app.js` 的任务/结果/结构/图表，
Plotly 与 3Dmol 均为随包本地资源。`/results/index.html?project=<id>&task=<id>&api_base=/`
明确绑定项目与任务，原只读入口与固定离线报告继续兼容。

开发在本目录运行 `npm ci --no-audit --no-fund`、`npm run build`、`npm test`。
`npm run test:integration` 使用真实上游组件和内存 mock 验证 adapter，不能替代后端
科学和集群验收。可选的 `tests/workbench-live.cjs` 仅在显式指定 loopback URL、
外置 evidence 和该 evidence 下的隔离测试项目时执行真实本地 UI 验收，不提交远端作业。
版本、少量 adapter 修正、构建与完整版权说明见 [THIRD_PARTY.md](./THIRD_PARTY.md)，
发布文件与 hash 以 `workbench-assets/asset-manifest.json` 为准。

## Legacy read-only projection entry

The existing result page remains a read-only projection. For a real read-only
projection, start the bundled loopback service from the repository root:

```bash
python tools/serve_research_workbench.py \
  --projection /path/to/project/projection.json \
  --static-root apps/research_workbench \
  --port 4173
```

Portable snapshots also include these four runtime assets and verify their
hashes before dispatch. On the target computer, use
`python -I /path/to/snapshot/launch.py --workbench --projection /path/to/project/projection.json`.
The launcher selects its bundled static directory and reuses the same ops
server; it does not register an MCP, install libraries, or start a daemon.
Project data and development tests are excluded from the static payload.

同一个工作台可在侧栏切换多个科研项目。启动时重复传入 `--projection`，
每项对应一个明确指定的项目投影，最多 32 项；不自动扫描磁盘：

```bash
python tools/serve_research_workbench.py \
  --projection /path/to/project-a/projection.json \
  --projection /path/to/project-b/projection.json \
  --static-root apps/research_workbench
```

便携快照的 `launch.py --workbench` 同样支持重复的 `--projection`。这些参数由
Codex 根据已知项目路径组织，用户无需手工生成项目编号。侧栏汇总各项目的进行中、
需关注或不可读状态；选中后任务、图、结构、来源和报告只展示该项目。切换立即清空
上个项目视图、关闭旧事件连接并作废迟到响应；不恢复上个项目的任务选择或缩放。
未选中项目的文件变化也会更新侧栏摘要。文件缺失或损坏不回退其他项目或演示数据；
切换到不可读项目为空视图，文件恢复后自动重读。当前项目断线时仍按既有规则保留
该项目的上次结果并标为过期。

服务新增只含安全摘要的 `/projects`。`/health`、`/projection.json`、`/report.html`
和 `/events` 接受同一个 `project` 查询编号；未指定时保持原默认项目，空、未知或
重复编号明确拒绝。编号由服务映射到启动配置，API 不接受任意文件路径，也不返回
投影路径。页面 URL 保留所选编号，可用于重开该服务中仍配置的项目；同一解析后
绝对路径跨重启和配置重排保持编号，搬动路径会产生新编号。

固定离线报告仍是单个项目的快照，隐藏项目切换且不连接实时服务。多项目入口只聚合
已配置的只读展示，不负责发现项目、跨项目资源调度、持续后台计算或多用户共享服务。

真实项目连接服务后，侧栏的“保存整个项目报告”可下载当前阶段的独立 HTML。
它在内存中读取一次校验通过的投影，复用同一科研图、任务筛选和结果说明，
并内嵌 Plotly 和固定版本 3Dmol.js；离线打开不访问 CDN、集群或工作台服务，不再接收更新。
已记录的分子/周期结构可继续旋转、缩放和按任务/版本切换，原始结构、版本/hash及
开源许可均保留。交互查看需要浏览器支持 WebGL；结构显示不代表几何或科学检查合格。
在线工作台也复用随程序携带的 3Dmol.js 2.5.5，避免结构查看依赖 CDN。
无效或演示投影不导出，已有过期提示、空点和用途边界原样保留。

Codex 也可调用公开命令（输出文件的父目录须已存在）：

```bash
chem-compute ops report \
  --projection /path/to/project/projection.json \
  --static-root /path/to/program/apps/research_workbench \
  --output /path/to/reports/stage-001.html
```

输出必须是新文件；程序拒绝覆盖和软链接输出路径。报告可下载完整投影 JSON、
图形精确数据 CSV、结果记录 CSV 和带生成时间/版本/哈希的报告记录。

“结果范围”在当前与来源待核查、历史结果之间切换，网页和固定离线报告使用
同一套组件。计算身份来自已登记任务事件，不随查询的操作编号变化；新输入、
作业或明确设置产生新的身份。未知来源有明确标注，不与当前点拼线；历史曲线
按计算来源分别绘制。这个标识只表达已记录的来源版本，不证明方法适用、收敛
或输入输出一致，也不持续监测未登记的文件变化。每任务界面至多保留最近 32 条
历史检查说明；详细事件仍在原任务证据目录，表格保持现有 256 行窗口。
CSV 保留任务、序列、空值、误差、单位和来源；以公式字符开头的文本加单引号，
完整原值保留在 JSON。报告保存全部任务，页内仍可按任务筛选。

VASP、Gaussian 和 GROMACS 曲线解析现绑定实际读取的文件字节。远端解析只读取
本次收集清单内的文件，目录残留不补入；缺失、哈希/大小不符或解析期间原文件变化
会阻止本次数字进入工作台。解析器使用独立临时副本，单文件上限 128 MB；大轨迹
的收集身份可流式校验，不受此解析副本上限约束。本地显式导入保持可用，但不声称
文件由某个作业生成。已有图在新解析失败时仍保留，不能当成本次成功结果。

运行中的单个 VASP/Gaussian 作业，在 Codex 活动会话调用项目状态查询时，默认尝试
读取一次中途输出（`include_intermediate=false` 或 `include_progress=false` 可关闭）。
该路径适用于 `assist`/`reproducible`，不对未知、等待、结束状态或多个作业编号猜测归属，
也不改变 `controlled` 流程。复用已有只读收集与解析，每次独占新目录，每文件最多
8 MB、每次远程调用最多 15 秒；文件正在变化、缺失或超限时提示本次不可用，保留此前
观察供查看。任务仍由调度器状态决定，中途解析不释放资源位或推进下一计算阶段。

能量和完整结构会更新已有图、表和查看器，标为“中途观察”；同一标量图仅保留本次
快照中的点，终态分析替换临时点，文件来源不会套用到较早的点。中途能量不会自动成为
自由能台阶，也不证明优化收敛或结果适用。状态查询需要会话继续调用，此功能不启动
后台监控。MD/ML 中途结果、轨迹/密度/NEB 动画仍不在本适配范围内。

结构视图默认跟随当前查看任务的最新输出，其他任务的新快照不会抢走视图。主动从
下拉框、图点或结果行选择某次结构后，刷新保留该快照；勾选“跟随最新”即可恢复。
观察快照带独立序号及“最新”标记，切换任务或计算版本后恢复默认跟随。

图形、能量点和分析数值可含 `analysis_id`、`input_identity`、`output_identity`、
`output_origin`；文件身份仅含安全文件名、SHA-256、字节数。解析身份由计算、输出、
来源、解析契约与选项共同生成；同一次计算重复分析相同字节保持稳定。状态查询保留
绑定，新计算清空旧绑定。图下及数值表可展开查看，刷新保留同一来源的展开状态。
离线报告复用这些信息，图形 CSV 也保留对应列。旧投影默认空字段并标注来源待核查，
新字段需配套当前服务和网页。哈希一致只证明字节身份，不证明作业生成关系、输入
参数实际生效、收敛或科学资格。

这是结果审阅快照，不是原始文件备份或正式科学报告发布。它不跟随来源路径读取
原始文件，未打包完整输入/输出/日志和方法参数；已有来源引用仅作为追溯标识。
结构原文和三维查看器已打包；原始计算证据与科学资格仍需核查。

The service binds to `127.0.0.1`, validates the projection schema, serves
`/health`, `/projection.json`, `/report.html`, and `/events`, and never runs an engine or writes
authoritative task state. The page can be opened directly, but it waits for a
real projection and shows an unavailable state when none is present; it never
creates illustrative tasks, structures, values, or figures. Historical
projections may still declare `projection_state: "demo"`, which remains a
compatibility label rather than a product fallback. The page uses Plotly.js
for scientific charts and 3Dmol.js for the structure viewer; the application
code owns only the workbench state, task aggregation, and links between result
points and source structures.

The page first checks the local service and then tries an optional
`projection.json` beside `index.html` using the
`chem_compute.ops.research_workbench.v1` schema. A connected service with a
missing or invalid projection shows an unavailable state; it does not silently
replace real work with the fixture. The service sends an update event when the
projection file changes, so partial results appear without generating a new page
or chart implementation.

Gaussian molecular preparation now supplies the complete checked initial XYZ model once the prepared input is bound. Daily Gaussian analysis reuses cclib's complete last observed geometry and XYZ writer; VASP analysis carries CONTCAR from the same verified output snapshot. The operation adapter accepts bounded inline `visualization_structures` (`role`, `format`, `data`, `source_name`) only with the corresponding input/output file identity. It never opens a path from presentation data. Structure IDs bind task, calculation, role, original file hash and displayed data, and result rows/free-energy points link to that exact structure. New Gaussian analysis records use parser contract `chem.compute.gaussian.text-summary.v2`.

“查看结构” switches initial and observed models without recreating the viewer. The existing task and history selectors apply to structures as well. Incomplete or unbound geometry is omitted with a notice; no atoms are silently truncated (XYZ preview limit: 10,000 atoms and 2 MB). A missing viewer or failed model leaves other figures and results usable. These are observed geometries, not scientific acceptance; remote intermediate snapshots still require an active session to collect/analyze them. Offline reports retain structure text and identities but do not bundle the 3D viewer.

The sidebar starts at “全部任务”. Selecting a task filters its figures, result
rows, and structures together. Optional `task_ids` on figures, series, points,
and structures identify ownership; a point's explicit ownership overrides its
container. Historical data without ownership remain visible under all tasks
with a notice. The operation adapter assigns stable engine/task identities and
keeps unrelated absolute-energy observations in separate figures. Ownership
alone does not establish scientific comparability or a shared reference state.

Incremental updates retain the selected task, expansion state, Plotly zoom and
legend state, and the camera for an unchanged structure. Removed tasks reset
the view to all tasks; a workspace change resets the previous selection. A
disconnected service marks retained data stale. When the bundled chart library is
unavailable, native SVG retains missing categories and breaks lines at absent
values; it does not replace Plotly's interactive controls or SVG export.

The output layer follows publication-style figure conventions: a white figure
surface, explicit axis names and units, restrained line weights, direct state
labels, a stable series legend, and SVG export. The surrounding task navigation
is intentionally lightweight so it does not visually compete with the figure.
Additional result families should add a reusable renderer against the same
projection instead of generating page code per result.

结果说明将操作进度、现有输出证据和后续检查分别显示。全部任务默认收起说明，选中
任务后展开；原始诊断、来源和记录时间仍可查看。已知 MD 统计未评估仅作信息，未知
诊断、错误和未收敛仍提示复核；Gaussian 虚频按稳定态或过渡态目的判断。该展示层
不设置收敛阈值，也不根据正常终止或调度完成自动认定科学成功。

Gaussian 日常结果说明直接读取日志中观察到的方法/基组、电荷与自旋多重度、
优化和频率标记、热化学温度/压力及八项校正/总量。多段计算保留有界的计算说明历史，
热化学量只取最新阶段、最新温压块，缺项保持空缺。能量图仍显示原始 SCF 总能量，
不会用热化学自由能自动替换；未请求频率的单点任务不因缺少热化学量而误报。
复杂计算说明无法明确识别单一方法/基组时不猜测。工作台和固定报告共用同一结果说明；
已有旧结果需要重新分析原日志后才会获得这些新字段。

新投影在分析阶段增加可选 `result_note`，任务增加 `current_run_id`，操作提示通过
`notice_task_ids` 归属任务。旧投影可读取；新字段需使用同一版本的服务和网页。
后续状态查询保留既有说明，新运行将不同来源的旧说明标为历史记录。正常事件流
重连先读取当前数据；实际读取失败保留上次真实数据、标明过期，并保留更新时间。
初次读取失败不会把内置演示当作真实历史。无数据的结构和自由能面板自动收起。

GROMACS 项目分析在回收并核实 XVG 的哈希后，复用现有时间序列组件展示。
标题、坐标和系列名读取 Grace 头；无头文件明确显示单位未标注，不猜单位或换算。
一个点即可展示，后续完整快照在同一任务、观察量和坐标单位下替换旧点；不同任务、
观察量或单位分别保留。文件不能解析时保留原文件及上次图，并在任务提示中说明曲线
未更新。普通 XY/NXY 支持最多 32 个系列，每系列最多展示 10000 个原始代表点；
大文件保留首尾和极值，并标明总点数与展示点数，不平滑。多数据集和误差列格式暂不
自动绘制。观察曲线不代表统计收敛或科学结论。

图模型的可选字段 `point_update` 默认为 `merge`，保持既有局部点追加行为；
`replace` 表示生产者提供完整曲线快照，连同删除的尾部一起替换。源 XVG 适配器使用
`replace`，前端仍只消费统一投影，不按文件路径读取计算结果。

Projection files should be produced by the project task/evidence pipeline. They
are a read-only presentation layer: `projection_state`, `stale`, `blockers`,
`warnings`, `evidence_refs`, `authoritative_refs`, `result_state`,
`qualification_ceiling`, and the derived `result_explanation`
must be shown as boundaries, not interpreted as scientific success or publication
approval.

`result_state` is a derived presentation boundary. It distinguishes running
observations, review, non-convergence, failure, cancellation, engineering-only
output, and internal review; it does not perform claim release or raise the
scientific qualification ceiling.

`result_explanation` is a versioned, read-only explanation derived from
`result_state`, `qualification_ceiling`, and `next_actions`. It is shared by the
project-local projection, browser workbench, and fixed HTML report. Older
projections without this field are upgraded in memory; the explanation never
raises the scientific qualification ceiling or performs claim release.

Its nested `qualification_basis` records the same projection's qualification
ceiling, evidence and authority references, diagnostic codes, and checks that
remain incomplete. This is an explanation of recorded facts and missing review
work; it is not a scientific evaluator, acceptance decision, or publication
approval.

VASP 项目分析新增 `analysis_kind="dos"`，只读解析收回的 `vasprun.xml`。
`dos_projection` 可选 `total`、`spd`、`element_spd`；最后一种配合 `dos_elements`
指定最多四个元素。复用已有可选建模库 pymatgen，不读取 POTCAR、不计算新能量。
坐标为 E - E_F (eV)，纵轴为 states/eV/cell（所选原子在计算晶胞内的总和）。
自旋通道保留原始数值；同一轨道同色、上下自旋实虚线区分，不镜像、不平滑、不归一化。
图示 E_F=0 参考线，保留来源及输出原始 E_F 数值；该数值沿用原文件的能量参考，
不代表真空能级对齐。各任务各自归零不等于共有绝对能量参考。
投影总和不保证等于总 DOS。多曲线图使用整行图幅；图例、悬停、缩放和 SVG 导出
沿用现有组件，CDN 不可用时仍有带有限刻度和换行图例的原生 SVG。

DOS 解析前后核实 SHA-256，文件最多 128 MB、每系列 10000 点、32 系列，
单幅最多 50000 点；超限明确提示，不暗中丢点。缺少费米能或投影、坏 XML、
非有限值和非共线/SOC 输出暂不绘制本次新图；保留原文件和上次有效图并显示诊断。
该能力是已有输出的解析展示；k 点、展宽、方法及科学资格仍需单独核查。
普通 `output` / `convergence` 分析和旧的 DOSCAR/EIGENVAL 摘要入口保持兼容。
