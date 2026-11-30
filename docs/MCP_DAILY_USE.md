# Codex 日常计算

目标是让 Codex 根据实际任务选择工具，准备输入、检查、提交、观察、回收和解释。默认 `assist`；`reproducible` 也不要求完整科研决策证明。只有明确选择 `controlled` 或正式发布科研结论时才进入完整治理流程。

## 可选的文件存储、检索与缓存

`chem-compute services` 与 MCP 的 `services` 领域使用同一实现。连接信息默认读取
`~/.config/chem-compute/services.json`（`chem_compute.local_services.v1`），也可用
`CHEM_COMPUTE_SERVICES_CONFIG` 或 CLI `--config` 指定文件；兼容本机已有的
`services`、`credentials_file` 配置。凭据仍从受保护文件读取，不导入项目配置。
CLI 复用已有本机配置读取器，继承 Codex 中配置的 evidence/services 路径；显式 shell
环境覆盖本机默认值，因此 CLI 与 MCP 指向同一项目记录，也可显式隔离验证环境。
`connect` 可更新机器连接，`configure` 仅选择当前项目的后端，两者分别执行。
多个连接使用 `profiles.<名称>.<minio|qdrant|redis>`，项目分别用
`minio_profile/qdrant_profile/redis_profile` 引用；未指定时使用 `services` 中的默认连接。

项目默认 `artifacts=local`、`retrieval=local`、`cache=off`，无需运行三个服务。
可独立选择文件 `local/minio/mirror`、检索 `local/qdrant/compare`、缓存 `off/redis`。
配置、文件回执、检索快照及迁移进度复用现有 SQLite durable-state 实现，保存在仓库外
`CHEM_COMPUTE_EVIDENCE_ROOT/services/<项目路径哈希>/`，彼此按项目隔离；不改变现有任务
authority、计算回收目录或正式保留期归档配置。`file-put` 用于持久化用户选定的项目文件，
`file-get` 将已登记副本取回新的项目文件名。镜像模式逐份复制并校验 SHA-256，部分失败返回
`partial` 和成功副本回执，保留来源。普通文件复制不宣称已满足正式保留期归档要求。

```sh
chem-compute services status --project /path/to/project --probe
chem-compute services configure --project /path/to/project --request '{"settings":{"artifacts":"mirror","cache":"redis"}}'
chem-compute services file-put --project /path/to/project --request '{"source":"outputs/report.txt"}'
chem-compute services search-import --project /path/to/project --request '{"source":"reports","format":"documents","activate":true}'
chem-compute services search-query --project /path/to/project --request '{"query":"吸附能","mode":"lexical"}'
```

文档原件保持原位；本地文本检索无需 embedding 服务。文档导入目前接收 UTF-8 文本、
Markdown、JSON/JSONL、YAML 和日志，使用显式版本 `characters-3000-v1` 切分，单文件上限
10 MiB；不自动下载或处理 PDF。新文档生成向量须明确指定 `embedding` 的
`provider=openai`、`model`、`dimension`，及需要时的 OpenAI-compatible `base_url` 和
`api_key_env`。没有模型配置时不调用模型 API。既有 SQLite `chunks/metadata` 索引与
`VectorIndexRecord` JSONL 可保留原向量导入；必须给出原 embedding 的 provider、model、
dimension，SQLite 元数据存在时须匹配。已有模型不能通过所配 API 调用时，语义查询可
提供该模型生成的显式 `vector`，不能用另一模型替换。`mode=semantic` 可生成查询向量，
默认文字查询是 `lexical`；Qdrant 仅承担语义检索，文字检索继续读取保留的本地文本。
`compare` 返回 Qdrant 和本地余弦检索两组结果及命中重合数，不把相似度当作科学证据。
Qdrant 不可用时，`compare` 明确返回 `partial`、失败类型和保留的本地结果；严格
`qdrant` 模式报告错误，用户仍可选择本地模式。不会将未完成的比对写入成功缓存。
Redis 仅缓存检索结果，键隔离到项目及索引版本，按项目 TTL 过期；不可用时继续无缓存查询。
运行租约、任务历史和科学结果不会因此切换到 Redis。

迁移入口按 `migration-plan → migration-apply → migration-verify → migration-activate`
运行，失败可继续 `apply`，切换后可 `migration-rollback`。`plan` 只在外置记录目录保存计划，
不写目标服务、不调用 embedding API；`apply` 保留源、构建副本/新索引但不切换；`verify`
读取目标文件或向量并核验内容；`activate` 再次核验并检查项目配置版本冲突后切换。
`rollback` 恢复之前的配置，保留源、目标副本和旧索引。后续配置已被改动时不覆盖，需先
用 `migration-status` 与 `status` 对照。服务迁移不自动删除任何已有项目文件或数据。

例如，先预览已有本地向量到 Qdrant 的迁移（用真实的原模型标识替换示例字段），再将返回的
`migration_id` 传给 `migration-apply/verify/activate/rollback`：

```sh
chem-compute services migration-plan --project /path/to/project --request '{"kind":"search","source":".kb/design_kb.sqlite","format":"sqlite","settings":{"retrieval":"compare","embedding":{"provider":"original-provider","model":"original-model","dimension":1024}}}'
chem-compute services migration-status --project /path/to/project --request '{"migration_id":"migration.<id>"}'
```

MCP 使用 `chem_compute_list_tools(server="services")` 发现 `services_*` 操作，再通过现有
`chem_compute_call_tool` 路由调用；不需要新增 Codex MCP 配置。`status --probe` 分别显示
连接配置、监听、认证、项目选用状态以及最近一次功能操作的证据；历史操作通过不保证当前
服务持续可用。安装器的 Python 包检查/`verify` 仍只证明程序副本，明确单列服务未检查状态。

## 一次配置

按 [独立安装说明](MCP_PORTABLE_INSTALL.md) 安装。真实项目目录与程序安装、开发源码分开。配置本机外部记录目录 `CHEM_COMPUTE_EVIDENCE_ROOT`，以及自己的 SSH 别名和远端项目根目录。证据目录可以先不存在，首次记录时会在指定位置创建。没有固定的个人集群、Windows 盘符或项目名称。

在首次远端写入前，明确项目、机器、远端根目录、资源上限、时限和授权周期。通过路由中的 `authorization_create_project_lease` 创建一次不可变项目范围；准备、提交、观察、收回和分析在同一范围内复用。每个副作用边界都会重新核对 lease 的目标、引擎、操作、路径和资源，范围之外的写入仍会被拒绝。常规项目流程不再为每个子任务或产物组合生成内部授权票据，执行日志按 `lease_id` 集中追加到租约旁的独立日志文件，租约本身不会被改写。

用户后续在会话中明确调整资源或动作时，以最新适用授权为准，旧票据不构成额外限制。Agent 应使用新 `lease_id` 创建更新后的不可变项目范围，保留旧租约及旧执行日志，后续调用显式传返回的 `lease_path` 为 `project_lease_path`。多份范围并存时不要仅依赖自动发现。资源预算用当前接口可识别的字段（例如 `nodes<=1; ntasks<=104`）表达，数字只是格式示例；资源、时限和并发应来自当前授权或其明确委托的合理选择，不能从示例照抄。旧操作票据仍可供历史调用和记录读取，不能成为新常规项目操作的默认入口。

用户明确委托根据空闲资源灵活选择节点/核数时，Agent 可探查后选择适合任务的有界配置并记录，不必继续保留已被替换的 CPU/分区限制。仅允许更换分区且保留核数上限时，则保留该上限。Agent 自行选过的默认值不等于用户永久上限。已获授权但 MCP 暂不能表达的普通计算，可按项目默认规则经 SSH/shell 继续；实际集群权限、未变更的用户边界及科学验收仍然有效。

本地检查和输入预览不需要这份项目范围。写入本地输入时仍需指定真实项目目录，禁止写出项目或覆盖已有文件。

## 任务记录与空间

首次项目任务前，Codex 先调用 `chem_compute_research_list_plans(project_root)` 查找已有研究目标。
没有对应目标时，先以用户完整原话调用 `chem_compute_research_orchestrate`，使用
`research_question`、明确的 `project_root`、`available_resources` 和 `execute=false` 保存目标及首版计划，
再准备或执行局部任务。目标和计划统一保存在现有 `ResearchPlanStore` 中；完整原文上限为
65536 UTF-8 字节，摘要上限为 1024 字节，`scope_manifest` 上限为 131072 字节，单条记录上限为
2000000 字节。超限显式失败，不截断原文。分类结果只是能力路由提示。

Codex 用 `scope_manifest` 保存比较关系、因果关系、分支、研究深度、排除项、未覆盖范围
`uncovered_scope` 和信息缺口 `blocking_unknowns`；每个分支包含稳定的 `branch_ref`、
`research_question_ref` 和 `question`。局部任务只传 `objective_ref`、`branch_ref`、
`research_question_ref`，`task_intent` 只保存短的局部用途及 `stop_after`。结果事件按引用回写分支，
不把作业完成、收集、解析或局部科学资格当成总目标完成。分支回答用
`objective_update_only=true`、`branch_updates`、`execute=false` 保存结论、证据引用和剩余缺口；
用户暂缓只更新对应分支，并记录 `source="user"` 和 `reason`。用户范围修订保留完整历史及
`goal_revision_source`，agent 改变方法不覆盖用户原话。

compact 恢复卡保留目标引用、摘要、分支计数、任务身份和下一步。换会话时，先按明确项目根目录
列出目标，再以 `objective_ref` 调用 `chem_compute_research_list_plans` 读取完整目标、计划与任务，
不依赖旧会话 ID；多个目标分别选择。读取不提交、不自动续算。先观察现有作业，对不确定提交先
`reconcile`，后续执行继续复用已有 `plan_id`、`parent_plan_id`、`resume_token` 和
`chem_compute_research_continue`。缺少历史关联的任务和计划显示 `legacy_unbound`，不补造原始目标。
`00_项目概览.md` 从这些事实源重建；保留人工正文。若用户编辑了机器区块，先读取并保存为带来源的
用户修订，再将人工指令移到机器区块外后刷新，程序不会静默覆盖这类编辑。

日常任务的完整上下文、准备计划、提交与解析结果保存在现有任务数据库中。
配置 `CHEM_COMPUTE_TASK_AUTHORITY_DSN` 时复用 PostgreSQL，否则使用项目外证据根目录中的
`daily-tasks/authority.sqlite3`。不新增数据库服务。新事件返回 `task_id` 和
`task_record_ref="chem-task://…"`，默认不生成逐事件 JSON；`task_record_path` 只表示真实存在的
历史文件或用户要求的导出文件。旧记录仍可读取，迁移后的旧路径可通过任务读取接口解析。

`chem_compute_project_tasks` 的 `view=summary/full/history` 分别读取续接摘要、完整当前记录和事件。
也可传 `record_ref` 读取指定数据库事件或已迁移的 `chem-file://…` 文档。
新增几何检查、独立科学判断等补充信息使用同一任务的 `view=annotate`，附 `note` 与 `evidence_refs`。
只有明确需要交付文件时，使用 `view=export` 和新建文件的绝对 `export_path`。
不重复生成 `current_run.json`、`submission_review*.json` 或嵌入全部记录原文的缓存。
输入、输出、必要检查点和不可替代的输入快照仍保留为文件。

没有变化的状态查询仅更新当前观察与查询时间；相同输入与原因的连续受阻调用只更新重复次数。
资源、方法、输入、调度状态及科学结论变化会留下事件；实际执行的独立尝试各自保留。
历史事件保存变化和引用，不反复复制整套状态。后台监视的设置、进程身份、心跳、最后观察、
事件、快照及投递/处理状态也保存在同一数据库；轮询不会生成新的快照文件或完整历史修订。
重启通过当前监视状态恢复，`events`/`snapshot`/`acknowledge` 继续读取、核验及处理事件。
进程锁和有界 worker 日志仍留少量文件。

上传只包含引擎实际需要的文件。VASP 普通任务上传四个输入，NEB 加图像 POSCAR，
续算仅加明确选定的检查点；来源 JSON、哈希清单、本机审查记录及 macOS 元数据不上传。
远端读回和启动校验保留；相同输入准备重试复用，已有计算输出的目录继续受保护。
`transfer_summary` 返回计划文件数、实际传输数和字节数、复用数及临时文件清理结果。

历史迁移先导入并按原 ID、时间及字节 SHA-256 核对，再验证脱离旧文件的恢复。
仍被脚本直接读取的文件以及独有科学依据先保留；只清理已验证冗余及其对应的 `._` 伴随项。

## 集群 jobsub 提交

集群提供 `jobsub` 时，通过 `remote-cluster.remote_jobsub` 读取集群当前的软件目录，
预览、生成和提交标准脚本。先以 `action=list` 或 `action=help` 查询。软件、版本和变体
来自远端 `jobsub --list`，MCP 接受目录中的 ID，新增软件和版本无需改本地枚举。
`action=preview` 使用 `--dry-run`，返回原生脚本、文件名、资源和 SHA-256。

```json
{
  "server": "remote-cluster",
  "tool": "remote_jobsub",
  "arguments": {
    "target": "my-cluster",
    "action": "preview",
    "job_name": "surface-relax",
    "jobsub": {"software": "vasp-cpu", "version": "6.3.2-baolu", "variant": "std", "task": 1},
    "resources": {"partition": "Samsung256"}
  }
}
```

参数对应原生命令的 `--task`、`-s`、`-v`、`-k`、`-p` 和 `-J`。省略变体或分区时，
由集群选择默认项。`batch_answers` 可按行传入原生 `--batch` 菜单答案，也可与部分已知参数混用；软件版本菜单
发生变化时重新查询目录，或使用菜单批处理。`command` 可指定集群当前的 jobsub 路径。
`action=generate` 在 `workdir` 生成 `.slurm`、`do.pbs` 和 `jobsub.log`，相当于在该目录
运行原生 jobsub，`workdir` 对应 `-o` / `--output-dir` 的输出目录。`force=true` 对应
`--force`。已存在且哈希相同的完整产物会复用。

`action=submit` 先生成或核对这些文件，再通过 `sbatch --parsable` 提交原生 `.slurm` 文件，
返回作业号和产物哈希。生成与提交需要现有项目范围覆盖目标、引擎、目录、动作和资源。
提交还需要 `input_hashes`，键是任务内输入文件相对名，值是 SHA-256；`protected_outputs`
列出需要保护的输出文件。`script_arguments` 传给脚本，例如 CP2K 的输入文件名。
`expected_script_sha256` 可绑定先前的预览。锁和不确定提交结果沿用现有日常提交机制，
回执不确定时先核查该任务，避免重复提交。

没有指定资源的通用提交使用脚本中的节点、MPI ranks、线程、GPU 和时限。显式 `resources`
通过 sbatch 命令行覆盖相应资源，原生文件保留。授权核对按 MPI ranks × 每 rank 线程数
计算 CPU 数，并计入模板的 GPU 申请。各软件输入和运行结果继续由对应领域工具检查。

日常 VASP 的 `chem_compute_project_prepare` / `chem_compute_project_submit` 同样接受
`jobsub` 对象，准备记录会保留选择并在提交时复用。可在 MCP 环境配置
`CHEM_COMPUTE_VASP_JOBSUB_PROFILES`，值为按 SSH target 索引的 JSON 对象，例如
`{"my-cluster":{"command":"jobsub","software":"vasp-cpu","version":"6.3.2-baolu","variant":"std"}}`。
该目标的普通 VASP 提交将自动使用集群 jobsub；请求中的 `jobsub` 可覆盖版本或软件选择。

## 分子初始结构

Codex 可以用 `structure_from_smiles` 从明确的 SMILES 生成初始结构，输出支持
XYZ、MOL、SDF；未指定格式时按扩展名识别。`optimize=false` 保留嵌入结构，
不运行力场；`embed_3d=false` 生成明确标识的二维布局，不能同时请求三维优化。
默认方案记录为 `rdkit-initial-geometry.v1`：显式氢、ETKDGv3、MMFF94 优先，
仅当整分子 UFF 参数齐备时回退，最多500次迭代。力场能量单位为 kcal/mol。

已有 MOL/SDF 可交给 `structure_mmff_optimize`，保留原拓扑和起始坐标。
XYZ 只含元素和坐标，优化时还须由 Codex 提供 SMILES 拓扑，原子顺序须与 RDKit
读取该 SMILES 并补齐显式氢后的顺序一致；
工具检查元素序列，不自动推断同元素原子的身份对应或键级。缺拓扑时应由 Codex
从原始分子信息补齐，不能任意猜测。`structure_conformer_search` 则明确生成新构象，
仅比较同一力场下已收敛的结果；失败项不会被写成0能量参与筛选。

输出包含具体力场、收敛状态、逐构象结果、几何来源和库版本，已有文件始终保留。
这些是分子初始几何工具；多片段相对位置、质子化/自旋、全局最低构象、量化方法
与计算输入仍需 Codex 按科研问题判断。科研自动入口已可将 SMILES 或已有分子结构
衔接到 Gaussian 输入生成和上传，见下文。运行环境需安装 `structure` 依赖；Intel Mac 使用项目
固定的 RDKit 2025.9.3，不需要在开发机安装注册项目 MCP。

## 中途查看与保存结果

### 直接查看已有量化计算结果

用户可以直接要求“查看已有 VASP 输出的收敛曲线”或“分析已有 Gaussian 日志”。
Codex 在科研自动入口提供真实项目位置，以及 `vasp_output_dir` 或 `log_path`，
程序即衔接一次已有结果分析、来源绑定、科研图、结构和报告。
本地后处理不要求原结构、计算输入、CPU 配额或研究审批链，也不会投递新计算。
已有 DOS/PDOS 输出可选择 DOS 查看，保留已声明的投影和元素设置。
同时查看同一VASP输出的DOS与收敛时，自动复用一次DOS联合解析；保留诊断和OSZICAR离子观察，不重复安排分析或远端收回。
已有F=汇总行自动显示电子自由能F及原始d E两张离子步图，后者含义依计算模式，
不能一概当相邻步能量差，也不能代替电子/力收敛判据。缺失数据留空，步号重置断段；
最多显示末128条记录并保留原步号/来源，完整解析记录仍在结果中。
本次快照没有有效记录时清空当前曲线并说明，避免沿用旧数据。AIMD的T=汇总格式尚不在这两张图的支持范围。

OSZICAR 已写出电子迭代时，即使第一条离子汇总尚未出现，也可显示电子步自由能
`E`、带符号的能量变化 `dE` 和能带能量变化 `d eps`（eV）。复用可选的 pymatgen
解析器，不把这些值当作热化学自由能或自动收敛标准。图中最多显示最近8个电子
循环内的末8个连续段、每循环末128条，保留原始电子步号；缺失留空，循环或步号
重置处断开，截断有明确说明。完整解析结果受8 MB及100000条记录上限约束。
缺库、格式不支持或超限时明确不可用，已有离子解析仍可使用；新快照缺少有效
电子历史时清空当前曲线。解析版本、上游库版本和源文件哈希进入分析身份，
科研请求恢复、工作台及独立报告使用同一份数据。状态查询仍由调度器决定任务
是否运行，中途电子观察不会推进下一阶段或证明科学合格。

远端已有结果沿用有界收回入口，Codex 指定已知机器、目录及文件名单
（Gaussian 指定日志名），无需为只读收回新建计算预算。
项目运行记录仍写在开发源码之外。缺少位置或引擎、来源冲突、多个独立查看目标时，
Codex 应先补齐上下文；明确的新计算继续原准备、提交和观察路线。
解析一个输出并不等于完成跨态反应能、自由能、能带等独立分析，也不表示科学合格。
相同已完成请求恢复保存的结果；源文件更新后，Codex 应发起新的分析请求以查看新内容。

Codex 可启动随程序提供的只读科研工作台，结果到达即更新已有图形。
需要保留当前阶段时，点击侧栏“保存整个项目报告”，或让 Codex 调用
`chem-compute ops report --projection FILE --static-root DIR --output NEW_HTML`。
无需等待全部计算结束，也无需重新写绘图代码。独立 HTML 可离线打开、按任务查看，
并下载精确图形数据和现有来源引用；不会因后续计算变化而改写。
它保留尚未完成、过期和待核查提示，不代表结果已经能够支持论文。
完整方法与原始计算文件仍需另行保留；详细边界见工作台说明。

### Gaussian 多段日志中的当前结果

同一 `.log` 追加了新运行，或优化结束后进入频率等下一步时，日常分析只把
**当前最后一段**的结束状态、能量、频率、方法、热化学、专项输出和结构作为当前结果。
新段没有写出的数据保持缺失；前段的正常结束不能证明当前段完成，也不会借用旧结构。
程序按 Gaussian 启动标记、Link1 步骤标记、显式分隔符或已终止摘录后的新 route 识别边界，
不会把每次 route 重复都当作独立运行。若手动裁剪时删除了这些边界，无法可靠恢复原分段，应使用完整原始日志。

此前段的能量、优化完成和结束状态保存在解析结果的 `log_scope.history` 摘要中，
带原日志行范围，最多保留 64 段并说明截断；`route_history` 同样保留有界的方法历史。
完整的优化加频率日志仍显示最终频率段的真实结果；只完成优化时，频率段继续显示未完成。
这改变了旧的全文件累计解释：旧分析保留原版本，新分析使用更新的解析版本。
结构库只解析当前段，并核对完整源文件摘要，防止读取期间变化后把两份结果拼在一起。

### Gaussian 几何收敛曲线

日志每出现一张几何收敛检查表，工作台就更新最大力、均方根力、最大位移、
均方根位移四条曲线，无需等待计算结束。纵轴是原表值除以该张表实际打印的阈值，
参考线为1；原值、阈值与 Gaussian 打印的 YES/NO 同时列在结果中。
这避免把不同优化坐标的数值误标为 Å 或 eV/Å，也不另设优化合格标准。
打印值有舍入，曲线比值不能替代软件判定；优化完成、驻点性质和科研用途仍需分别核对。

新表只写出部分条目时，缺项留空，不沿用前一张表；无效、重复条目明确提示。
曲线仅显示当前日志段，最多保留最近128张表并提示截断，横轴仍使用原检查序号。
进入新阶段时清除当前旧曲线，此前阶段仅在历史摘要中保留最后一张表。
运行中的 NO 属于进度观察，不会因此把仍运行的作业判为失败。
这些图和最后检查值也进入现有离线报告，保持来源与计算版本绑定。

## MD 辅助统计

普通模式下，能量表摘要、距离直方图和已有 MSD 数组的线性估算无需提供拓扑、力场、方法与采样引用。受控模式仍检查这些引用是否存在，但引用字符串本身不代表证据真实或采样充分。

距离工具返回原始计数，尚未按球壳体积和密度归一化为 RDF。直接 MSD 工具现在要求 Codex 明确提供维数、时间单位、均方位移单位与拟合区间，返回区间内完整原始数据的描述性拟合诊断和 cm²/s 候选值，不再隐含使用三维、无单位全段拟合。输入声明的单位可换算，但源数据单位、周期边界、扩散区、相关性、误差和有限尺寸修正仍需核查，结果不能直接用于正式科学结论。此区别与 [MDAnalysis RDF 文档](https://docs.mdanalysis.org/2.9.0/documentation_pages/analysis/rdf.html)及 [MSD 文档](https://docs.mdanalysis.org/2.9.0/documentation_pages/analysis/msd.html)一致；本工具未因此引入 MDAnalysis 运行依赖。

## 日常调用

输入和执行要求完整、用户已要求计算时，直接调用 `chem_compute_project_submit(execute=true)`。检查、输入身份、授权范围、资源计划、防重复提交、记录和 monitor 注册由服务端完成。用户明确要求预览、科学选择未定或需要诊断时才单独运行 preview。取得可信 job ID 后等待监控事件，不固定追加 status、queue、detail 或 progress 调用。

已有项目入口的 schema 可以直接调用并在同一工作流复用。需要查找域工具时，用 `chem_compute_list_tools` 按工具名或 modeling、prepare、submit、status、collect、analyze 阶段查询相关域；复用 `schema_version`，仅在版本变化或参数错误时刷新。daily 配置默认返回工具名、必填字段和字段清单，需核对完整参数时可定向传 `tool="工具名", detail="full"`。日常成功回执返回 status、task ID、job ID 和必要的 monitor 状态，诊断时可传 `receipt_detail="full"` 查看完整记录。

| 目的 | 接口 | 实际行为 |
|---|---|---|
| 准备和检查 | `chem_compute_project_prepare` | 生成或检查输入；远端准备可传 `execute=true`，不提交作业 |
| 按需预览 | `chem_compute_project_submit` + `execute=false` | 用户要求预览或诊断时检查输入、资源和阻塞原因，使用 `receipt_detail="full"` 查看脚本 |
| 提交 | `chem_compute_project_submit` + `execute=true` | 复用不可变项目 lease，副作用前重新核对目标、路径、引擎、操作和资源，先向租约旁的项目执行日志追加 started，再提交并追加终态，返回作业编号；当前会话可绑定时自动注册 Slurm 后台终态跟进 |
| 查看进度 | `chem_compute_project_status` | 轻量查询真实调度状态；显式 `include_progress=true` 或 `include_intermediate=true` 才读取深度进度或中间产物 |
| 收回结果 | `chem_compute_project_collect` + `execute=true` | 收回声明的产物，检查路径、覆盖和哈希 |
| 收回并解析 | `chem_compute_project_collect` + `execute=true, parse=true` | 在一次调用内回收 VASP 产物或单个 Gaussian 日志，再解析已校验的本地文件 |
| 解释结果 | `chem_compute_project_analyze` | 解析结果并返回观察、科学警告和下一步 |

VASP 常规新任务提交示例，所有路径和软件名均由实际环境确定：

```json
{
  "project_root": "/path/to/research-project",
  "task_id": "static-001",
  "engine": "vasp",
  "backend": "remote",
  "target": "my-cluster",
  "remote_root": "/remote/path/to/project",
  "remote_workdir": "/remote/path/to/project/static-001",
  "task_family": "static",
  "module": "site-specific-vasp-module",
  "resources": {"nodes": 1, "ntasks": 4, "partition": "compute", "walltime": "00:10:00"},
  "execute": true
}
```

已有远端完整的 `INCAR`、`POSCAR`、`KPOINTS`、`POTCAR` 时，以上调用直接检查并提交。POTCAR 来自用户已有的软件环境，回执只保存摘要。需要先生成输入时，使用本地 bundle 引用或已确定的建模参数，避免重复在请求中展开 POSCAR。程序自动保存授权和执行记录。

同一 task、输入和资源已绑定可信 job ID 时，重复提交返回 `already_running` 和原 job ID，不重新投递。只有提交回执丢失或身份冲突等实际不确定状态需要 reconcile；`uncertain` 回执的 `next_action` 为 `reconcile`，不能直接重投。输入修正保留原目标和未受影响的执行设置，准备成功后恢复 `submit_ready`。提交、调度完成、回收、解析和科学资格分别记录。

显式重复 prepare 时，输入、资源计划、脚本和项目 lease 身份不变就复用已有 preparation revision，并在最终提交边界重新校验；身份变化时保存新 revision 与修改原因。选中的候选结构保留 candidate identity 和文件 hash，后续优先传本地 bundle 或结构文件引用。

已选定的远端 MLIP 批次也使用 `chem_compute_project_submit(engine="ml", execute=true)`：提供 `structures` 中的远端结构路径、新的 `manifest_path`，以及 `parameters` 中明确的 `model`、`weight_ref` 和 `operation`（`score` 或 `relax_short`）。服务端在同一次调用内生成 manifest 并执行 CPU 批次，返回 manifest 身份、任务数和结果摘要；同步完成的批次没有 Slurm job ID。旧 manifest 的续跑省略 `structures`，状态和结果读取沿用该 manifest。批次复用项目授权范围；训练 preview 和 training manifest 仍不训练、不 dispatch。

单个日常 VASP 作业已有核验过的 Slurm 脚本时，可传 `reviewed_slurm_script` 的完整 UTF-8 文本及其 `reviewed_slurm_script_sha256`，同时将相同节点名集合传给 `authorized_nodes`。脚本可列出多于 `resources.nodes` 的候选节点，Slurm 按请求节点数从该集合调度。入口核对脚本哈希、资源、分区、候选节点可用性和授权范围后，将原文提交给 Slurm，保留脚本内的物理核、输入哈希和 MPI 启动检查。脚本需使用 `#SBATCH --name=value` 格式显式声明作业名、分区、节点数、任务数、时限和节点名；需要内存时同时声明 `--mem`。此路径仍执行输入完整性、目录和防重复提交检查，启动时的输入检查由已核验脚本提供。

远端准备若在输入写入后被后续预检阻断，可对相同任务和路径重试。入口仅在目标目录恰好包含本次所需输入且每个文件哈希一致时读回并复用；额外文件、符号链接或内容冲突会阻断，已有文件不会被覆盖。

项目状态回执保留调度快照时间和来源。作业字段缺失时可从另一个成功来源补齐；作业号、状态、ExitCode、WorkDir 或活动队列记录冲突时保持 `unknown`，回执提供一次有界只读复核建议。

回收和远端 VASP 分析可显式传入 `remote_root`。同一根目录用于解析远端路径、读取文件和核对下载哈希；文件必须位于该根目录内。解析后的收敛结论与 Slurm 的终态分别返回。

通过 `chem_compute_project_submit` 提交单个远端 Slurm 任务时，若返回了已确认的 job ID 并保存了任务记录，项目入口会在当前 Codex 会话可绑定时自动启动只读后台监视器。可用 `background_monitor=false` 关闭，或用 `background_monitor=true` 明确开启；SDK 调用从每次请求的宿主元数据读取会话 ID，`codex_thread_id` 参数不能替代缺失的宿主绑定，`monitor_max_seconds` 和 `monitor_poll_seconds` 可调整监视时限与查询间隔。预览、本机任务、非 Slurm 后端、提交状态不确定或没有可靠 job ID 时不会建立 Slurm 监视。返回的 `background_monitor` 状态与 `monitor_id` 用于查看和管理监视器。监视注册失败不会重提作业，应保留 job ID 并单独修复监视；Slurm 终态不等于结果解析、科学收敛或科学资格通过。原生数组按精确子任务 ID 登记，`chem_compute_real_run_submit` 可复用相同登记函数；直接 domain 或 SSH 提交后，调用方必须取得精确 job ID 并显式注册。后台监视按任务类型只读查询 Slurm 与所需引擎输出，通知策略选中的事件才进入注册会话，不提交、取消或重启作业。MCP 启动时扫描外部证据目录中的活动注册，恢复已死亡的 worker；可用 `recover`/`recover_all` 显式触发恢复。到期表示监控结束且任务未确认完成，不表示作业完成。

后台监控默认每 180 秒采样，Agent 自行选择通知模式，无需让用户逐次选择。提交时可传
`monitor_options={"notification_profile":"auto","display_name":"Cu111四层模型结构优化","notification_reason":"常规弛豫，只提醒收敛、终止及持续异常"}`。
精确绑定目录的单个 VASP 作业读取进度、结构身份和收敛证据；其他引擎或数组默认跟踪精确 Slurm 作业号。
采样、后台事件和会话唤醒分别处理，普通检查点或输出增长继续入库。

| 模式 | 用途与默认提醒 |
| --- | --- |
| `auto` | Agent 未显式指定时，VASP 选 `quiet_science`，调度跟踪选 `quiet_end`；状态保存实际选择和理由。 |
| `quiet_end` | 作业终止、监视到期、监视故障或访问被拒绝。 |
| `quiet_science` | 安静结束模式，加科学收敛、持续计算异常、停滞、持续结构身份违例、连续采样或连接失败。 |
| `balanced` | 安静科学模式，加墙时风险、调度信息冲突、结构监视证据不可用。 |
| `milestones` | 标准异常模式，加首次观察到从其他调度状态进入运行；普通状态反复变化保持静默。 |
| `queue_watch` | 排队与调度阶段变化、终止及监视异常，适合只关注队列的任务。 |
| `debug` | 各类诊断、检查点和普通进度事件；用于明确的诊断工作，默认阈值为 1、冷却为 0。 |
| `custom` | 指定 `wake_on` 和阈值；显式 `wake_on` 且未给模式时使用此模式，`[]` 只记录不唤醒。 |

`auto` 可结合 `monitoring_intent`：`short` → 安静结束，`at_risk` → 标准异常，`diagnostic` → 调试，
`milestones` → 里程碑，`queue` → 队列监控。不会根据一次观察悄悄改变模式。
常规默认配置为异常连续 3 次、停滞连续 6 次、身份违例至少 2 次确认、同类异常冷却 1800 秒，恢复消息默认关闭。
已有趋势与身份确认计数直接复用，不再叠加相同等待窗口。持续同一异常只提醒一次；恢复后的同类异常仍受冷却限制。
科学收敛及终止分别去重，已报告收敛后的正常结束合并；失败、超时等终态仍提醒。
`status` 返回 `sampled_count`、`suppressed_event_count`（最近保留的 10,000 条事件中曾被抑制的独立事件数，包含已确认处理的事件）、`wake_count`（确认入队次数）、
`last_sampled_at`、`last_notified_at` 和 `effective_notification_profile`。
`status.latest_snapshot_ref` 可直接作为 `action="snapshot"` 的 `snapshot_ref` 读取，并校验返回内容与该引用绑定的 SHA-256 一致；事件达到连续确认阈值时，事件快照引用指向确认该阈值的采样，同时保留首次观察的哈希。

调用 `chem_compute_background_monitor(action="update",monitor_id=...,notification_profile="quiet_science",poll_seconds=180)`
可原地修改模式、事件、轮询、去抖、冷却、恢复消息及 `scientific_profile`。保留原 ID、deadline、任务/会话绑定、
最近快照、事件及投递/处理去重状态，不触碰远端作业。修改模式时未明确传入的阈值采用新模式默认值。
工作进程在下一次采样或每秒等待检查时读取新配置；并发采样保存不会覆盖更新。
正在运行的旧版进程会明确返回 `worker_upgrade_required`，仍保留原有停止和读取兼容，不伪称热更新成功。

唤醒消息上方用中文说明任务、当前状态、提醒原因、最后有效采样和下一步，下方保留 Agent 所需的 monitor/job/event ID、
任务与快照引用及工具提示，不嵌入完整快照。Agent 按需读取 `events`/`snapshot` 后 `acknowledge`。
事件、快照、通知决策、投递和更新配置继续使用现有数据库；`.json` 组件名不表示另建磁盘事件文件。

科学收敛由 VASP 解析器确认，绝不从 Slurm `COMPLETED` 推断。普通采样只检查有界输出，出现 VASP 原生收敛/结束标记时，
远端用标准库 Python 复用本机电子循环和有效力解析器，流式扫描后只返回摘要及文件身份；不下载完整 OUTCAR。
扫描有时间/单行大小边界，读取过程中变化的文件不作为收敛证据。
固定几何 SCF 需要完整末态 EDIFF 证据；固定晶胞、力标准弛豫还核验所有电子循环、可动自由度最大力、EDIFFG、冻结方向及结构身份。
启用了吸附物身份规则时必须通过该检查。缺少远端 `python3`、当前 allocation/精确目录证据、支持范围外的 MD/NEB、变胞或
能量标准弛豫时，收敛保持未确认，终态仍通知复核。监控收敛不替代完整结果验收。

Gaussian 使用同一提交入口，改 `engine=gaussian`，提供任务内输入名 `input_file`、明确 `resources.mem`（例如 `2G`）以及与资源一致的 `%nprocshared` 和 `%mem`。已有远端输入时直接检查并提交；完整分子来源和科学设置也可在一次调用内生成、暂存、读回并提交。当前支持新目录中的单段笛卡尔坐标输入，方法和基组仍须明确指定。

VASP 的 MPI 配置必须匹配集群。Intel MPI 可能需要显式 `mpi_library` 和 `mpi_type`，也可配置 `CHEM_COMPUTE_VASP_PMI_LIBRARY`、`CHEM_COMPUTE_VASP_MPI_TYPE`。路径由安装环境提供，程序不固定某台机器的库位置。依据见 [Slurm 官方 MPI 指南](https://slurm.schedmd.com/mpi_guide.html)。

VASP 可显式设置 `resources.mem`，例如 `2G`，检查值会实际写入调度脚本；项目范围声明内存上限时必须提供该请求。Gaussian 始终要求显式内存，并与输入中的 `%mem` 一致。

## 从分子直接准备 Gaussian 输入

用户要求生成并计算时，`chem_compute_project_submit(execute=true)` 会复用下述准备流程并直接提交；只需准备输入时单独调用 `chem_compute_project_prepare`。日常远端准备支持两条来源路径：保留已有远端
`input_file` 预检，或提供 `input_bundle_arguments={"smiles":"O"}`；已有结构使用
`input_bundle_arguments={"structure_path":"molecules/water.xyz"}`，也可用顶层
`structure_path`。来源二选一，所有本机输入限于明确项目内。

Codex 必须在 `scientific_spec` 明确选择 `method`+`basis` 或完整 `route`，并给出
整数 `charge`、`multiplicity`。支持 `static`/`single_point`、`opt`/`optimization`、
`freq`、`opt_freq`/`thermochemistry`；频率/热化学还须明确 `temperature`（K）和
`pressure`（atm），或在完整 route 中显式声明。`extra_route` 可承载已选溶剂等
单段选项；自定义基组附加段、Link1、检查点读入等仍使用专用路径。

SMILES 复用上述初始建模方案；普通 XYZ 按 Å 保留完整单帧显式坐标，MOL/SDF
须为单个已有三维分子，保留构象并补齐显式氢，不自动重新优化。周期/扩展 XYZ、
多帧、非有限坐标及不一致的电子数/多重度被拒绝。基本奇偶性检查不代表自旋态正确。

程序先在临时目录构建和审核，再将输入保存在新的 `local_bundle_dir`，未指定时为
任务工作目录下 `input-bundle`；输入名默认 `input.gjf`。资源内存转换为 Gaussian
接受的完整字节单位；生成文件、远端回读和提交前重新读取的哈希须一致。
已有本地输入目录或远端任务目录均不覆盖；失败后保留已写出的实际字节供诊断，
Codex 可为新的尝试选择新任务目录。几何/设置审核未通过时清理临时文件，不占用正式输入目录。
`execute=false` 只计划，不生成输入、不连接远端。

只需一次覆盖当前项目、Gaussian 引擎、资源及 prepare/submit 的项目授权，内部记录
自动生成。输入文件名、实际字节身份和已选科学设置进入既有任务记录；后续步骤和
新进程从该记录恢复，无需用户排列工具步骤或重复审批。初始结构、输入检查和执行
成功均不等于科学合格，仍需分析收敛、虚频及方法适用性。

## Gaussian 续算记录的保存位置

使用规范提交接口 `remote_submit_canonical_gaussian_task` 并指定
`local_or_remote_ledger_path` 时，Codex 应同时选择 `ledger_backend`：
`local` 将记录保存在运行 Codex 的电脑，`remote` 将记录保存在计算服务器。
这与计算在哪里运行相互独立；Mac/Linux 电脑的本机路径应明确选择 `local`。
省略时沿用计算 backend，历史 Windows 路径仍按本机处理；在非 Windows 电脑
传入 Windows 路径会明确拒绝，不会变成远端写入。

本机位置须在当前项目或已声明的外部证据目录内；远端位置须同时位于配置的项目根
和本次操作的授权范围。路径、链接和已有记录内容先检查，再提交。
并发写入使用文件锁和原子替换，同一作业重复补写不增加重复条目；损坏文件保留原样。

如果作业已经提交、记录写入却失败，接口返回需处理状态 `REVIEW`，保留 `job_id`，
并在 `recovery_lineage` 返回待补写条目、目标位置和失败原因。
Codex 应保留这个编号，只修复/补写记录，不能把这个状态当作未提交而重新投递计算。
这些检查由程序和 Codex 处理，用户无需逐条组织记录或审批。

## 从科研问题衔接 VASP 和 Gaussian 计算

Codex 选定计算输入、运行环境和资源后，可通过 `chem_compute_research_orchestrate`
组织现有量化计算阶段；用户不用写工具步骤。Codex 在 `available_resources` 中提供
项目、目标、远端根目录和独立任务目录、模块/可执行程序、资源与已选设置。
VASP 的 `materials` 指向结构。Gaussian 可使用 `smiles:O` 等 SMILES 标识、项目内
XYZ/MOL/SDF 相对路径，或保留已上传任务目录内的 `.gjf/.com` 输入名。
科研问题的路线识别仍只是候选；单次计算链不等于完整吸附能比较、迁移势垒或热化学结论。

当入口不能安全进入执行时，返回顶层 `plan_id`、`planning_status`、
`execution_skipped_reason` 和 `next_action`。`needs_information` 时，
`information_requests` 列出缺少的输入，计划仍会尽量保存供核对，但不会调用项目工具，
也不会生成 `resume_token`；补齐信息后重新调用入口即可。阻塞的继续或回执保存失败还会返回
`failure_reason`、`needs_user_intervention`、当前/等待阶段、失败和跳过步骤、
`qualification_ceiling` 及 `resume_token=null`，表示需要先对账或人工处理，不能据此重投。
`execute=false` 的可执行计划标记为 `preview_only`，只有显式 `execute=true` 才会进入既有项目工具链。

VASP 的输入生成、上传、预检设置分别用现有 `input_bundle_arguments`、
`materialize_arguments`、`preflight_arguments`；它们只进入准备阶段。
运行参数和科学设置保留在已有任务记录，提交不会收到仅准备接口接受的结构字段。
提交、收回和解析专用配置分别进入对应阶段；Codex 需明确声明要收回的
`artifact_names`，并按引擎给出 `gaussian_log_name`、`analysis_kind` 等解析选项。
程序不替 Codex 猜方法、基组、收敛阈值或参考态。

准备成功后，后续阶段按任务编号恢复远端目录和运行设置；派生计划继续脱敏，
新进程调用 `chem_compute_research_continue` 不需用户重新提供路径。
作业等待时保持等待，重复初始请求不会重投；结果收回和解析后进入已有工作台。
该路径仍由活动调用推进。

已注册 recipe 可通过同一个研究入口选择持久队列执行。在
`chem_compute_research_orchestrate` 中声明 `execution_backend="queue"` 和 `recipe_id`，
程序将 recipe 中的每个阶段自动绑定为现有 SQLite 队列 task，沿用现有 dispatcher、
runner 和前驱输出回执。MCP `tools/list` 的 `recipe_id` schema 会列出当前 registry 的完整
有限集合：`vasp.collect-analyze.v1`、`vasp.structure-screening.v1`、
`vasp.adsorbate-structure-screening.v1`、`vasp.candidate-lifecycle.v1`、
`vasp.neb-lifecycle.v1`、`gaussian.lifecycle.v1`、`md.gromacs-lifecycle.v1` 和
`ml.random-forest-compute.v1`，以及 `vasp.phonon-lifecycle.v1`、
`vasp.elastic-lifecycle.v1`、`vasp.defect-lifecycle.v1`。自由 `steps` 和 campaign/DAG 分类计划仍不能直接执行任意节点，
未知 `recipe_id` 或 `execution_backend` 会在任何 adapter、队列或远端工具调用前阻断。

下面是每条 recipe 的最小使用边界。每条都通过同一个 `chem_compute_research_orchestrate`
入口调用；省略 `execute` 或传 `execute=false` 只保存预览计划，只有 `execute=true` 才会进入
其声明的阶段。阶段回执中的 `next_action_handoffs` 是下一步的可调用参数来源；它们不会把
前一阶段的计划、fixture、队列入队或 parser 结果升级为科学结论。

| recipe | 主要输入 | 阶段与副作用 | 下一步与上限 |
| --- | --- | --- | --- |
| `vasp.collect-analyze.v1` | `task_id`、`workdir`、`target`、`remote_workdir`、显式 `artifact_names`、`local_dir`、`analysis_kind` | `collect` 写本地收回物，`analyze` 只读解析；不提交作业 | 解析回执可给出记录入口；文件收回/解析成功仍不是 VASP 科学资格 |
| `vasp.structure-screening.v1` | `manifest`、`mode`、`backend`、`metric`、`unit`、`top_k`、`tie_break`、失败策略和回执 TTL | 先核验 manifest，再以 `mode=execute_local` 执行本机 ASE/EMT 筛选 | 输出候选排序和 candidate prepare preview；排序不能替代 DFT |
| `vasp.adsorbate-structure-screening.v1` | `adsorbate_request` 加筛选模式、指标、`top_k` 等字段 | 本机生成候选并筛选；不提交远端作业 | 输出候选身份/hash，交给 `vasp.candidate-lifecycle.v1` 前仍需显式复核 |
| `vasp.candidate-lifecycle.v1` | candidate preview/选择、任务上下文、VASP 输入和资源、租约、`submit_authorized` | `validate-selection` 无副作用；`prepare`/`submit` 远端写；`monitor` 只读；`collect` 本地写；`parse`/`qualify` 只读 | 用最新 `resume_token` 调 `chem_compute_research_continue`；scheduler、parser 或通用 qualify 不等于科学通过 |
| `vasp.neb-lifecycle.v1` | 完整 `neb_path`、任务上下文、各 image 输入、资源、租约和 `submit_authorized` | `review` 无副作用，随后沿 VASP prepare/submit/monitor/collect/parse/qualify 边界 | handoff 保留 endpoint/image/hash；不会由完成状态或 parser 成功发布 barrier claim |
| `vasp.phonon-lifecycle.v1` | `modeling_request` 为既有 phonon displacement 请求；`analysis_parameters` 含显式 policy 和 mesh/温度等分析选择；`execution` 为共享执行范围 | 生成位移后，每个候选依次 prepare/submit/monitor/collect/parse，最后调用既有 phonopy analyzer | 从相应候选实际收回 XML 的 final forces 自动组装；保留 atom order、位移方向、源结构/hash 与 eV/angstrom 单位 |
| `vasp.elastic-lifecycle.v1` | `modeling_request` 为既有 elastic strains 请求；同样提供 `analysis_parameters` 与 `execution` | 先执行未应变 host，再依次执行各形变；收回 stress 后调用既有 pymatgen analyzer | v1 限轴对齐立方晶胞、对称形变且每分量偏离单位阵不超过 0.02；转换为 infinitesimal strain，减 host stress，输出 clamped-ion 工程拟合 |
| `vasp.defect-lifecycle.v1` | `modeling_request` 为既有 defect 请求；显式化学势、set ref、元素参考结构；共享 `execution` | host、每个 defect、每个 reference 均有独立任务与 typed refs；自动组装形成能输入 | v1 限中性 vacancy/substitution 与静态未弛豫能量；不推定化学势、不处理带电修正、不把形成能当科学资格 |
| `gaussian.lifecycle.v1` | `request`、`submit_authorized`、`qualification_arguments`；request 指定 `.gjf/.com`、模块、资源和 `.log` | `prepare`/`submit` 远端写，`monitor` 只读，`collect` 本地写，`parse`/`qualify` 使用已收回日志 | 继续使用 `plan_id`/`resume_token`；解析和任务资格观察不代表正式科学结论 |
| `md.gromacs-lifecycle.v1` | `request`、`submit_authorized`、`qualification_arguments`；request 指定既有 `.tpr`、输出和 energy 分析 | 与 Gaussian 相同的生命周期；`parse` 可做已收回能量分析，但不生成 TPR/力场 | `qualify` 返回绑定分析输出 SHA-256 的现有采样诊断和 `not_evaluated` 原因，并给出下一步检查；没有科学资格结论 |
| `ml.random-forest-compute.v1` | 单一 `request`，含冻结数据、训练/推理 worker、证据根、排序及 VASP state 配置 | 本地冻结/清单/归档/排序/入队；训练和推理是显式 process_execution；不调用 sbatch/DFT | `enqueue-states` 后 handoff 到既有 VASP state queue；validation、Top-K=1 和候选入队不代表模型或 DFT 科学资格 |

`recipe_inputs` 的顶层字段名必须与所选 recipe 的声明匹配；缺少或多出声明字段会返回
`blocked`。未知 `recipe_id` 或 `execution_backend` 经公开 MCP 调用时返回
`schema_validation_failed`，且 `handler_executed=false`。预览核对计划所需字段，
通常不会执行各阶段的领域输入校验；三个专项 recipe 会调用本机既有生成器核对结构并展开有限的候选阶段，仍不会物化输入或调用远端。
`planned` 不证明远端文件、执行环境、资源或科学资格有效。
实际推进时仍由对应 adapter 和领域工具检查，不会静默切换为其它 recipe 或 backend。要从已保存
计划继续，使用响应中的 `plan_id` 和最新 `resume_token` 调用
`chem_compute_research_continue`；队列模式需要显式 `execute=true` 才推进，重复同一个 token
只返回保存结果。继续前先核对 waiting 作业，未知或不确定的提交不能盲目重投。
`execution_backend` 默认 `direct`，未知 recipe/backend 不会切换执行方式。

三个专项 recipe 的 `recipe_inputs` 顶层固定为 `modeling_request`、`analysis_parameters`、
`execution`。`modeling_request` 使用对应 `vasp_modeling_*` 生成器的原 schema，包含带 hash 的
`source_structure`；phonon 的 `supercell_matrix`/位移距离、elastic 的形变矩阵、defect 的目标位点
物种与中性 `charge_states=[0]` 都由调用者明确选择。`analysis_parameters.policy` 必须是
`static-specialized-series.v1`；phonon 可显式选择 `mesh`、`temperatures_k`、
`cutoff_frequency_cm1` 等原分析器参数。频率和 cutoff 的公共单位为 cm^-1，内部按 phonopy 的
THz 单位显式转换；没有 forces 参数让用户回填。elastic 当前只使用该 policy，不接收外来 stress。
defect 还要求 `chemical_potentials_ev`、`chemical_potential_set_ref` 和按元素名索引的
`reference_structures`（每项为该元素的周期结构 snapshot）。参考任务的 sigma0 能量与 hash 会保留，
化学势数值仍是用户的显式选择，不会自动从某个能量推定热力学条件。

`execution` 复用 VASP 生命周期参数：`task_id`、`backend="remote"`、`target`、
`remote_root`、绝对的 `remote_workdir`/`workdir`/`local_bundle_dir`/`local_dir`、
`resources`、现有 `project_lease_path`、`submit_authorized=true`，以及 potential、kpoints、
INCAR、module/launcher 等显式选择。每个候选会在这些目录下用稳定的候选 key 建立独立子目录；
v1 要求 `incar_overrides` 显式包含 `NSW=0`、`IBRION=-1`、`ISIF=2`，不允许 `NELECT` 覆盖。
每个系列最多 32 次计算且顺序执行；没有新增执行后端或自由 DAG。应使用
`execution_backend="queue"` 和最新 token 继续，进程恢复复用同一阶段身份，不重复 submit。

收回范围固定为 `POSCAR`、`INCAR`、`KPOINTS`、`OUTCAR`、`vasprun.xml`、`CONTCAR`，
POTCAR 只在远端生成并核验 metadata/hash。prepare readback、收回输入 hash、parser 的 collected
origin 与全部输出 hash、XML 初末结构及原子顺序、末步数组完整性逐层核对；缺字段、错身份、失败、
取消或 unknown 状态不会解锁下游。stress 从 VASP compressive kbar 乘 `-0.1` 转成 tensile GPa，
energy 使用同一末步 `e_0_energy`（eV）。观察与最终分析 JSON 保存在项目的
`.chem-compute/specialized/<plan_id>/` 并通过 typed refs 绑定。
末尾 `qualification` 阶段只保存 `not_established` 的资格边界观察，
`scientific_qualification_passed=false`、`claim_release=false`、`publication_ready=false`；
`completed` 表示有限工程链结束，不代表声子稳定性、弹性稳定性或缺陷热力学结论获准发布。

例如，已有 VASP 输出的收回与解析使用以下公开参数；路径应替换为当前项目已存在的范围：
该 legacy recipe 的远端根目录沿用服务端 `CHEM_REMOTE_PROJECT_ROOT` 配置或既有任务上下文，
`remote_workdir` 必须位于该范围内；recipe 不接受额外的 `remote_root` 参数。

```json
{
  "research_question": "收回已有 VASP 输出并解析",
  "project_root": "/local/project",
  "available_resources": {"project_root": "/local/project"},
  "execution_backend": "queue",
  "recipe_id": "vasp.collect-analyze.v1",
  "recipe_inputs": {
    "task_id": "existing-vasp-task",
    "workdir": "/local/project/task",
    "target": "my-cluster",
    "remote_workdir": "/remote/project/task",
    "artifact_names": ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml"],
    "local_dir": "/local/project/collected",
    "analysis_kind": "output"
  },
  "dispatch_limit": 1,
  "execute": false
}
```

预览只保存计划，不创建队列数据库、不 dispatch、不调用 adapter 或远端工具。
确认后以相同参数设置 `execute=true`：所有受支持阶段逐项出现在 `queue_tasks`，
每次最多派发 `dispatch_limit` 个就绪节点（默认 1，上限 20）。收回阶段成功产生
completion receipt 后，解析阶段才就绪，解析参数直接消费已有 typed `OutputRef`。
需要继续时使用返回的标识，显式调用：

```json
{
  "project_root": "/local/project",
  "plan_id": "research-plan.<returned-id>",
  "resume_token": "<returned-resume-token>",
  "dispatch_limit": 1,
  "execute": true
}
```

队列模式的 `continue` 默认仅返回已保存状态，只有 `execute=true` 才推进。
计划、队列和 dispatch/adapter 观察分别复用项目 `.chem-compute/workbench/` 内的
既有计划存储与 SQLite 实现。派生计划继续隐藏远端位置；执行所需路径单独保留在
同一既有 SQLite adapter 状态内，不保存资源提示中的凭据。新进程按相同
plan/task/run/attempt 恢复；重复初始 execute 返回已保存回执。
继续使用每次响应的新 token；相同 token 重试只返回上次结果，不推进第二次。
已提交但结果未知、执行中断或无法确认的 dispatch claim
保持原绑定并阻断下游，不自动重提、修复或取消。只有已保存的 waiting monitor
会在继续时再次查询，保持原阶段 attempt 与 continuation identity。

`stage_bindings` 把计划节点、queue task/run/attempt、阶段 receipt 和输出引用明确关联；
`stage_receipts` 分别报告 `scheduler_accepted`、`execution_completed`、
`output_collected`、`output_parsed`、`scientific_qualification_passed` 和
`evidence_recorded`。queue completed 表示该阶段的输出回执已取得，不代表整个
计算通过科学资格或可发布 claim。失败、取消、blocked 或未知父节点不能释放子任务。
普通 `assist/reproducible` 复用项目工具当前授权，不需要额外科研审批或决策引用；
远端提交仍由已有项目入口检查目标、路径、资源和输入。真实证据继续写入仓库外的
`CHEM_COMPUTE_EVIDENCE_ROOT`。该执行方式由有界活动调用推进，不启动后台服务。

解析或资格阶段完成后，回执还会返回 `next_action_handoffs`。每一项给出可直接
发现并调用的现有 `next_tool`、`tool_arguments`、每个参数的 `parameter_sources`
（前驱 `OutputRef`、receipt 字段或 recipe input）、`preconditions`、副作用等级和
`requires_execution_authorization`。这些参数来自带 SHA-256 的真实前驱引用，不需要
用户重新猜路径或复制回执；缺少输出、失败、取消、unknown、fixture/preview 或不支持
的资格会保留在 `preconditions` 与 `evidence_candidate.blockers` 中，不能生成空的
evidence receipt。`evidence_candidate` 只是现有 evidence 入口的候选边界：它不会把
解析成功提升为科学资格，也不会解锁 claim release。

工作台和静态报告只读展示同一 `next_action_handoffs`，同时保留旧的 `next_actions`
文字。查看、渲染或导出不会调用 handoff、提交作业、修复/取消执行或写入 evidence；
真正记录仍须通过公开的 `chem_compute_real_run_record`，并补齐该工具 schema 要求的
`ticket_path`、`command` 和实际作业/产物信息。

若 MCP 专属限制使普通已授权提交改由 SSH 完成，可将记录明确标记为
`execution_source="ssh_fallback"`，并提供命令 SHA-256、`target`、`remote_workdir`、
资源、`dry_run` 和实际 Slurm 回执。记录入口只写入来源明确的回执，不执行 SSH 或
Slurm 命令。授权检查会重新核对项目 lease、目标、路径、资源、必要排除节点和命令范围。

NEB 路径先调用 `chem_compute_call_tool(server="vasp", tool="vasp_modeling_neb_interpolate")`
（或已有的 `vasp_modeling_neb_optimize`），把返回的完整 `neb_path` 原样交给
`vasp.neb-lifecycle.v1` 的 `recipe_inputs.neb_path`。该交接保留两个 endpoint、显式选择的
中间 image 数、原子顺序及每个候选的结构/hash；不需要再次重建 image 或 endpoint 映射。
recipe 沿用同一 queue/continue，依次执行 `review → prepare → submit → monitor → collect → parse → qualify`。
`execute=false` 只预览，`execute=true` 才推进；`submit_authorized=true` 才能执行 submit，
项目授权、资源和重复提交检查继续生效。prepare 也可直接接收同一个 `neb_path`，
但必须声明 `task_family="neb"`；它只准备输入，不提交。

NEB recipe 的其余输入沿用项目生命周期字段：`task_id`、绝对本地 `workdir`、`backend="remote"`、
`target`、`remote_root`、`remote_workdir`、`local_bundle_dir`、`local_dir`、
`potential_family`、`potential_mapping`、`kpoints_strategy`、`kpoints`、`incar_overrides`、
`resources`、`timeout_seconds`、`project_lease_path`、`lease_id`、`submit_authorized`、
`artifact_names` 和 `qualification_arguments`（未使用的可选值显式传 `null`）。
其中 `artifact_names` 必须显式包含 `INCAR`、`neb-path.json` 和所有 `NN/POSCAR`，
再列出要回收的各 image `OUTCAR`、`OSZICAR`、`CONTCAR` 或其他受支持输出；
`neb.dat` 只有实际生成时才声明。禁止回收 POTCAR 内容。
输入 readback 和提交启动锁校验所有 image/hash，收回后再次核对候选身份；
解析走已有 `vasp_parse_neb`，也可在项目 analyze 中指定 `analysis_kind="neb"`。
现有 NEB parser 最多读取 32 个 image 目录；有约束的 endpoint 仍遵守原建模几何检查边界。
recipe 的 qualify 当前仅记录通用资格门控观察，保持 `scientific_qualification_passed=false`；
正式 NEB barrier/transition-state 科学资格仍需已有专用资格入口的真实证据。
Slurm 完成、文件存在或 parser 成功都不会自动发布 barrier claim。

Gaussian 和已有 GROMACS TPR 可使用同一 queue/continue 入口。分别选择
`recipe_id="gaussian.lifecycle.v1"` 或 `recipe_id="md.gromacs-lifecycle.v1"`，
阶段固定为 `prepare → submit → monitor → collect → parse → qualify`。
`recipe_inputs` 的三个字段为 `request`、`submit_authorized` 和 `qualification_arguments`：

```json
{
  "request": {
    "task_id": "water-sp",
    "task_family": "sp",
    "workdir": "/local/project/task",
    "target": "my-cluster",
    "remote_root": "/remote/project",
    "remote_workdir": "/remote/project/water",
    "local_dir": "/local/project/collected",
    "input_file": "water.gjf",
    "artifact_names": ["water.log"],
    "module": "<Gaussian module>",
    "executable": "g16",
    "resources": {"nodes": 1, "ntasks": 1, "mem": "1G", "walltime": "00:05:00"},
    "project_lease_path": "/local/project/<returned-lease-path>"
  },
  "submit_authorized": true,
  "qualification_arguments": {}
}
```

以上对象放入 `chem_compute_research_orchestrate` 的 `recipe_inputs`；同时设置
`project_root="/local/project"`、`research_question`、`available_resources`、
对应 `recipe_id` 和 `execution_backend="queue"`。先用 `execute=false` 预览，
再显式 `execute=true` 推进；后续使用响应中的 `plan_id` 和最新 `resume_token`
调用 `chem_compute_research_continue`。资源、模块、路径和方法应按实际任务填写。
Gaussian 限于现有日常单段输入路径，收回的文件必须为输入同名 `.log`。
准备后的输入 hash 传给提交；输入变化会停止提交。收回后按 hash 核对日志，
再调用现有本地 Gaussian parser，资格阶段固定使用该收回日志。

GROMACS 的 `request` 使用相同上下文字段，将 Gaussian 的 `input_file` 换成
`tpr_path="md.tpr"`，设置 `task_family="md"`、实际 GROMACS `module` 和
`executable`，并采用该入口支持的资源字段，例如 `nodes=1`、`cpus_per_task=1`、
`walltime="00:05:00"`。另提供 `deffnm="md"`、
`artifact_names=["md.edr", "md.log", "md.gro"]`、
`analysis_dir="/local/project/analysis"`、`analysis_kind="energy"`、
`analysis_source_path="md.edr"`、`analysis_selection="Potential"` 和
`analysis_output_name="potential.xvg"`。TPR 必须已存在于远端工作目录；
recipe 不生成力场或 TPR。prepare 读取其 hash，submit 在创建提交锁之前再次核对。
energy 分析调用现有远端工具，源 `.edr` 的 hash 必须匹配已收回的文件；
`analysis_dir` 必须与 `local_dir` 不同，二者和 `workdir` 都须位于本地项目内。

两条 recipe 均保留 waiting monitor、失败/取消/未知状态阻断和同 token 重试语义。
`qualify` 是独立资格观察：Gaussian 调现有任务资格入口；MD 复核已收回 EDR、解析阶段
生成的 XVG、分析输出 SHA-256 和采样诊断摘要之间的绑定，再以 `result_summary` 返回
诊断状态、`not_evaluated` 原因、限制和下一步。MD 的科学资格仍明确 blocked / not evaluated；
短时 MD 能量输出不能替代平衡段依据、平稳性、自相关、误差和独立重复验证，也不会发布
科学 claim 或 publication-ready 标记。若诊断是 `too_few_samples`，下一步会指出现有诊断
配置中的最小估计样本数，并建议延长轨迹或收集独立重复后重新分析。

ML 到 VASP 队列可选择有限 recipe `ml.random-forest-compute.v1`。它连接已有
CSV 数据冻结、随机森林训练 manifest、同步本机 worker、validation 分区评估、
候选池真实推理、uncertainty sampling 排序和固定 VASP state 入队。
当前仅支持 `top_k=1`；候选包含多个结构角色时，保留所选候选的全部结构角色。
它复用 `execution_backend="queue"`、`execute` 和 `research_continue`，
预览只持久化现有研究计划，不调用训练或域工具，不创建执行队列。

在 `recipe_inputs.request` 中提供以下现有工具的配置，由 Codex 根据数据、方法、
本机会话授权和工具 discovery 填入。无需手动复制阶段间的模型或预测回执：

- `dataset`：`ml_data_freeze_dataset` 的 `request`，明确源 CSV、feature recipe、
  固定 split、group、seed 和标签单位。
- `input_request`、`manifest_request`：`ml_train_prepare_inputs` 和
  `ml_train_prepare_training_manifest` 的 `request`。省略由前驱提供的
  `dataset_snapshot`、`split_spec` 和 `training_preparation.input_preview`。
- `training_worker`、`inference_worker`：既有 `chem-compute worker execute` 请求，
  workload 分别为 `random_forest_training_archive.v1` 和
  `random_forest_candidate_inference.v1`。省略训练 payload 的 `manifest` 和
  推理 restoration 的 `handoff_receipt`；显式设置 task/run/profile、版本、seed、
  CPU、内存、walltime、产物预算、候选 CSV artifact/hash 和结构角色列。
- `publication_request`：`ml_train_publish_training_archive` 的 `request`，
  提供本机 store profile 和 namespace policy；允许既有发布路径
  `ml/training-archives/`、`ml/models/`、`ml/validation/`。省略
  `archive_write_request` 的 `content`、`object_key` 和 `authorization_ticket`。
  store root 必须在仓库外证据范围内，与归档操作目录互不嵌套；推理的
  `artifact_read_root` 使用该 store root。
- `ranking`：排序 request 的选择配置，固定 `top_k=1`，不填
  `benchmark_payload`、`candidate_predictions`、`training_preview`。
  `candidate_queue` 提供本地 `queue_database_path`、campaign/graph、VASP
  runner profile 和资源；`structure_requests` 沿用
  `ml_train_prepare_vasp_candidate` 的逐结构输入。
  `state_assignments` 以 state ref 为 key，每项含 `structure_identity_ref`
  和 `resource_hints`；`state_resource_budget` 为这些 state 的合计上限。
- `compute_authorized=true`、`authorization_ref`、`authorization_expires_at`、
  `resource_limits` 记录当前适用授权和资源上限；`python_env_id` 选择已有本机环境。
  recipe 仅派生既有 worker 精确命令及本机归档写入票据，不扩大该上限。

所有真实执行须设置仓库外的 `CHEM_COMPUTE_EVIDENCE_ROOT`。
自动交接使用带 SHA-256 的阶段文件；数据、manifest、模型、预测和选中结构继续由
既有域工具重读核验。同 token 重试读取已保存结果；失败或不确定的 worker 保留证据，
不自动重训、恢复推理、提交或取消。重新计算需检查旧产物后明确建立新任务。

`skops_defaults_only` 保持原恢复策略。`skops 0.16` 对 sklearn 内置 Tree 另需显式信任；
仅对本 recipe 当次真实训练、原始可信来源且 hash 绑定的模型，可在
`inference_worker.payload.inference_request.restoration_request.trust_policy`
显式选择 `skops_trusted_local_random_forest_v1`。该版本策略只增加
`sklearn.tree._tree.Tree`，仍检查固定 forest/tree 类型、参数和形状，拒绝其他类型。
这不是任意外部模型的安全加载保证；不更改默认策略。

recipe 完成意味着固定 VASP state 已入队；不执行后续 publish/dispatch/sbatch。
后续使用已有 state 发布和提交入口，并保留其独立执行授权。
validation 指标不代表独立 test 评估，tree dispersion 是未校准的采样启发量；
EMT 或 ML 排名不能替代 DFT 结果。训练、预测和入队回执均不提升模型科学资格，
`model_execution_verified=false`、`uncertainty_calibrated=false` 和 claim 边界沿用现有契约。

同一问题包含多个量化输入时，由 Codex 在 `available_resources.material_settings`
中按 `materials` 的完整字符串逐一匹配配置，不需要用户拆写工具链。例如：

```json
{
  "materials": ["case-a/h2.gjf", "case-b/h2.gjf"],
  "available_resources": {
    "project_root": "/local/project",
    "target": "my-cluster",
    "remote_root": "/remote/project",
    "max_concurrent_tasks": 1,
    "material_settings": {
      "case-a/h2.gjf": {"remote_workdir": "/remote/project/case-a"},
      "case-b/h2.gjf": {"remote_workdir": "/remote/project/case-b"}
    }
  }
}
```

示例仅展示分支配置；运行环境、已选方法、资源和结果解析选项仍按前文提供。
公共配置复用到各分支；分支提供的字段整体替换同名公共字段，包括 `parameters`、
`resources` 等字典，不递归补齐科学参数。分支可覆盖已有准备、运行、收回和解析选项；
不能更换项目、远端目标、远端根、引擎或执行控制。配置键必须与材料完整匹配；
拼错字段、缺项、根外路径、重复或嵌套目录均在工具调用前阻止。

Gaussian 的上述相对路径是区分输入的规范标识，实际文件名取 `h2.gjf`，
目录只由对应的 `remote_workdir` 明确指定；程序不会根据标识扫描或上传文件。
VASP 分支可分别提供结构、输入生成和科学设置。不同任务的本地任务目录、
生成输入目录和结果目录也必须独立，包括程序生成的默认目录。

所有分支先保存准备上下文，再按 `max_concurrent_tasks` 推进；默认 1，必须为正整数。
这是当前计划的作业数上限，实际请求仍须符合项目授权中的 CPU、内存、节点和时限。
调度器确认前项终止且作业身份匹配后才释放名额，查询出错或提交结果不确定均不释放。
失败分支保留失败及原因，独立分支继续；混合结果报告部分失败，不冒充全部成功。
新进程通过同一个继续入口推进，已执行的提交不重放。显式 `run_id` 在多分支中加编号后缀。

没有逐输入配置时，旧单输入和显式 `steps` 保持原行为；多输入若共享一个显式目录
或输入生成配置，仍会指出歧义，不能在同一目录覆盖计算。此功能尚不自动选定模型、
方法、吸附参考态或跨引擎科学分析，也不提供离线常驻执行服务。

## 从科研问题推进已准备的 MD 输入

Codex 已根据计算方案准备好集群中的 GROMACS `.tpr` 后，可以调用 `chem_compute_research_orchestrate`，由程序生成准备、提交、监控、收回及可选分析阶段，无需手写内部工具步骤。输入准备属于 Codex 的工作；这条入口本身暂不负责从任意科研问题自动选择力场或构造 MD 体系。

```json
{
  "research_question": "Run classical molecular dynamics with GROMACS",
  "available_resources": {
    "project_root": "/path/to/research-project",
    "target": "my-cluster",
    "backend": "remote",
    "remote_workdir": "/remote/path/to/project/md-001",
    "tpr_path": "short.tpr",
    "deffnm": "short",
    "module": "site-specific-gromacs-module",
    "executable": "gmx_mpi",
    "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00", "partition": "compute"},
    "analysis_kind": "energy",
    "analysis_source_path": "short.edr",
    "analysis_output_name": "potential.xvg",
    "analysis_selection": "Potential"
  },
  "execute": true
}
```

路径、模块和资源由实际环境提供。普通模式每个作业仍限一个 `.tpr`、单节点、最多 16 CPU、最多 30 分钟。准备只做无远端访问的提交计划检查；实际提交继续核对远端输入、防覆盖和防重。若不传分析字段，流程停在原始结果收回，并说明尚未分析；部分分析设置缺失时先暂停，不计算后再猜选择。分析支持明确指定的能量、MSD 或归一化 RDF，不代表完成采样和统计合格检查。

排队、运行以及提交后暂未出现在 accounting 中的作业保持等待。Codex 用返回的 `plan_id` 与当前 `resume_token` 调用 `chem_compute_research_continue`，新进程也能继续，重复初始调用不会重提作业。这些标识由 Codex 管理。后续阶段从外部任务记录补齐远端目录；派生计划继续隐藏路径和秘密。当前入口依赖活动调用推进，不是常驻后台服务。多个已准备输入可由同一计划自动生成独立子任务；各输入必须位于声明根目录下不同的子目录，程序不会自动搬运已有输入或更改体系。

### 多个已准备输入

Codex 将已准备输入作为 `materials` 列表交给同一入口。例如根目录为
`/remote/path/to/project/md-batch`，列表为
`["case-a/short.tpr", "case-b/short.tpr", "case-c/short.tpr"]`。
程序按输入父目录设置工作目录，自动区分任务和运行编号。此时不要再额外提供代表单输入的 `tpr_path`。

默认只提交一个作业，确认它结束并释放资源后再提交下一个。在 `available_resources` 中明确设置
`"max_concurrent_tasks": 2`，即可用两条固定资源通道推进；每作业继续使用上述 `resources`。
这个上限只管理本计划，跨计划仍需 Codex 根据已授权资源统一安排。
所有子任务先完成无远端访问的准备检查并保存任务上下文，再进行提交。
待提交步骤从任务记录恢复目录，新进程续接不会因派生计划路径脱敏而丢失后续任务。

共享分析设置在每个任务目录内独立使用：例如 `analysis_source_path` 为 `short.edr`，
`analysis_output_name` 为 `potential.xvg`，选择项为 `Potential`。
多输入的分析源和索引必须是任务内相对路径；不同分析方案应分别建立计划。
每个结果收回和分析后即更新自己的科研曲线，不等待所有子任务完成。
这是独立作业编排，不是 GROMACS 的副本交换或同一 MPI 作业中的 `-multidir`。
一个子任务失败时，程序保留失败返回，跳过依赖该结果的收回和分析，继续其他独立分支。
调度器明确确认该作业终止且作业编号吻合后，同一资源通道可推进后续独立任务。
提交响应丢失、查询失败或缺少终止证据时不释放名额、不自动重投；其他资源通道仍可收回结果。
部分分支失败但其他分支有结果时，最终返回 `partial_failed`，重复初始请求仅返回保存的回执。
等待期间的 `failed_steps`、`skipped_steps` 与 `waiting_stages` 由 Codex 使用，用户不用维护它们。

内部工具计划中，`depends_on` 要求前置成功，`after_terminal` 仅等待具有一个提交前置的监控节点。
后者只表达资源释放，不授权使用失败数据。两种边一起校验循环和身份；续接重验历史失败、跳过原因与资源证据。
既有计划保持原样续接，不自动改写其依赖；如果新生成计划与保存内容冲突，先核对原计划，禁止用新计划重放旧作业。

## 失败处理与边界

工作台自动区分当前计算与历史结果。同一作业的查询、收回和分析共享计算身份，
每次操作仍保留独立来源。已登记的作业编号、输入哈希、计算目录或显式科学设置
变化后，旧图和旧数值保留在“结果范围 → 历史结果”；当前与来源待核查的数据
分别绘制，缺失状态保持断点。同名图换计算版本时不继承旧点，离线报告及 CSV
保留相同身份信息。无法确认绑定的数据明确提示“来源待核查”，不能作为当前
计算的证明。这里只追踪已登记内容，不持续扫描任意文件或检测软件环境漂移，
也不证明输出确实采用这些设置、已收敛或可用于论文。

并发操作提交记录时，若发现计算上下文已经换轮，本次结果仍返回给 Codex，
但不把它写成新一轮的工作台结果；先重新核对任务。记录和投影失败不允许自动
重复提交计算。

底层查询返回 `ok` 只表示查询成功。项目状态入口对 VASP/Gaussian 返回实际作业观察状态；原始查询封装保留在 `details.scheduler`，紧凑的逐作业观察在 `details.scheduler_observation`。只接受与请求完整编号一致的唯一记录；完成还要求明确的 `0:0` 退出码。数组子任务与父作业、`.batch/.extern` 步骤分开识别，缺失、重复、冲突和查询失败均不能推断作业终止。多作业在全部确认终止前不会整体完成；工作台结果表分别显示各作业状态。Gaussian 已离开队列的作业自动使用已有记账查询回退。

确认失败或取消后，VASP/Gaussian 项目状态在显式 `include_progress=true` 时只读检查固定的任务日志；GROMACS 保留既有的有界失败诊断。GROMACS 使用 `{deffnm}.slurm.err`、`{deffnm}.slurm.out` 和 `{deffnm}.log`；VASP 使用 `OUTCAR`、`stdout`、`stderr`；Gaussian 使用已保存输入名对应的 `.log`，加 `stdout`、`stderr`，没有输入名时只读后两项。每项至多末尾 32768 字节；调度目录与任务目录冲突时不额外读取。返回读取范围/哈希和固定症状代码，不保存任意日志文本、不触发重投。工作台复用结果说明给出已观察事实和下一步；段错误、迭代错误、输入解析错误等标记不直接确定根因。日志只能绑定当前任务目录，尚未独立证明属于所查询作业；读取缺失、变化、符号链接等问题和截断范围保持可见，不能据此排除更早错误，也不影响已确认的调度终态。

- 返回阻塞原因时，修正真实缺失项，不编造审批或检查通过的记录。
- 提交结果不确定时，先检查返回的作业编号、队列和任务目录里的提交锁；不要自动重试。已尝试提交的目录会保留锁。
- 作业启动时再次检查输入哈希和实际目录；排队后修改输入会使任务停止，需要新目录重新提交。
- 已有输出、旧检查点、续算、复杂 Gaussian Link1/外部程序和专门 VASP 工作流仍需对应路径。普通入口不覆盖既有结果。
- 本机 VASP/Gaussian 执行尚未接通时会明确拒绝，不能返回模拟作业编号。
- MD 和 ML 延用各自现有执行器和预算边界；统一取消科研证明前置不代表所有后端已通过真实计算验收。
- 已算完、已收敛、科学结论可靠是三件事。普通模式保留科学警告，不能自动声称结果可发表或完成能力晋升。

本轮实现以当前仓库源码为准。已安装的旧 MCP 副本必须有意识地更新并重启后才能使用新增行为；修改开发仓库不会自动更新独立安装。

2026-10-16 已在独立验证目录通过当前源码完成 VASP 和 Gaussian 各一次真实短任务的提交、状态查询、结果回收和解析。它们证明日常调用链路可用，不代表复杂续算、全部任务类型、数值精度或正式科研结论已通过验收。MD、ML 后端仍按各自实际验证范围使用。

## 找回、中止和恢复任务

提交时自动把任务身份、输入摘要和作业编号保存在外部证据目录。新会话先调用 `chem_compute_project_tasks`，再用 `project_root` 和 `task_id` 调用状态、回收或分析入口；已有记录可补齐引擎、远端目录和编号。记录仅提供上下文，操作仍重新检查当前许可。

提交结果不明确时使用 `chem_compute_project_reconcile` 只读核查队列和提交锁，不要盲目重投。`chem_compute_project_cancel` 只取消记录中的本人作业，要求有效的 cancel 范围，并在远端核对用户和完整工作目录；返回 cancel_requested 后仍需读状态确认终态。旧的 submit-only 许可不会自动扩大范围。

`chem_compute_project_recover` 用原始哈希核对输入，在新的任务目录创建恢复副本；需要新任务名和新的远端目录。它不自动上传或提交，不改变科学参数或资源。缺少原始文件或文件改变时阻断，应先取回原始输入；不能用输出文件或未经核查的检查点替代。


### 已有轨迹的归一化 RDF

Codex 可将“分析已有轨迹的径向分布”交给科研编排入口，不必创建新的模拟任务。使用 `analysis_kind=rdf` 时，程序只安排一次 `chem_compute_project_analyze`；已有轨迹与 TPR 不会变成新模拟的输入提交。Codex 从科研目标、实际轨迹、原子分组、盒子和可用资源中确定参数，用户无需编写这些调用步骤。缺信息时先返回缺项，不猜测参考原子或采样区间。

该路线复用远端 GROMACS `gmx rdf`，要求显式提供 `analysis_source_path`（`.xtc`、`.trr` 或 `.tng`）、`tpr_path`、参考原子组 `analysis_reference`、邻居原子组 `analysis_selection`、分箱宽度 `rdf_bin_width_nm`、最大半径 `rdf_max_radius_nm`、起止时间 `analysis_start_ps` / `analysis_end_ps` 和是否采用拓扑排除 `rdf_use_exclusions`。同时沿用项目、远端目录、目标机器、资源范围和唯一的 `.xvg` 输出名。组名或数字 ID 表示静态原子组；需要自定义分组时使用已有 `.ndx` 文件，并提供 `analysis_index_path`。不接受任意选择表达式。所有输入都须位于声明的远端任务目录内；输出禁止覆盖，包括悬空符号链接。

版本化方法 `gromacs.rdf.atom-pair.v1` 固定三维周期边界、原子位置和 `-norm rdf`：按参考原子数、球壳体积及邻居密度归一化。距离单位为 nm，时间为 ps；不改变力场或采样方法。Codex 选取半径时还须核对真实盒子与几何条件，程序当前不自动证明其物理适用性。界面、薄层、表面距离、质心、动态选择和二维归一化不属于这一方法。排除关系不会把归一化分母改为排除后的配对数，使用时应核对 [GROMACS 官方 RDF 说明](https://manual.gromacs.org/2022/onlinehelp/gmx-rdf.html)。

结果收回后先校验远端与本地文件哈希，再填入工作台已有的科研曲线组件，显示 `r (nm)` 对 `g(r)`；不同输入、分组、时间窗口或分箱条件保留独立曲线。结果说明与报告记录实际参数和归一化假设。距离列表辅助工具仍仅输出原始计数直方图，不冒充归一化 RDF。当前不自动产生配位数曲线，也不将短轨迹、非负曲线或软件正常退出当成采样收敛或论文可用证据。

远端能量、MSD 和 RDF 分析会在执行前后流式核对实际源文件、所需 TPR 和可选索引的 SHA-256、大小及文件信息；该过程需要两次读取输入，计入现有分析超时。方法参数、分析输入身份及已校验输出共同决定分析版本，独立存入现有任务记录，不冒充模拟输入或调度作业。工作台曲线的来源详情和固定网页报告可查看这些身份。缺失、重复、不一致的记录或失败执行不能生成已绑定分析；已有图和远端文件保留，不自动重试或覆盖。此核对不提供不可变快照，不证明轨迹属于某个作业，也不能排除两次检查之间的所有短暂变化；正在持续写入的轨迹应待稳定后分析。

### 已有能量输出直接分析

明确描述“分析已有 GROMACS 能量输出”或“绘制 EDR 势能曲线”时，科研入口复用现有项目分析工具，只安排分析，不要求重新准备模拟输入或内部步骤。Codex 提供实际 EDR、需要的能量分量、新输出名及已授权资源/工作目录；源文件和结果身份核验后，曲线、采样诊断与报告沿用现有组件。普通能量提取不需要 TPR，依据 [GROMACS 2022.2 官方说明](https://manual.gromacs.org/documentation/2022.2/onlinehelp/gmx-energy.html)。

明确要求新模拟后分析仍保留准备、提交、观察、收回、分析链；仅有能量分析字段不会改变科研意图。缺少选择、源或资源时先返回缺项，不猜分量。RDF 和 MSD 仍要求 TPR 和各自完整的方法参数；MSD 的已有结果入口见下文。复合科研需求未接通时不只执行其中一部分。采样估计只基于输出的 XVG 帧值，与 EDR 内部完整精度的步平均统计不同；程序成功不等于科学合格。

### 能量时间序列的采样诊断

已收回并核验字节的 GROMACS `energy` 分析自动附加采样诊断，复用工作台曲线、误差棒和阶段报告。可选依赖为 `chem-compute-md[sampling]` 所列的 NumPy、SciPy、PyMBAR 和 statsmodels；便携分发的对应依赖清单为 `requirements-extras/chem_compute_md-sampling.txt`。这是科学库依赖，不安装 GROMACS，也不要求注册额外 MCP。缺库时保留原曲线并说明缺项。

版本化方法 `gromacs.energy.sampling-diagnostics.v1` 由 MD 包维护，面向等间距、严格递增时间轴上的平稳标量观察。使用本次导出的全部原始点，不使用绘图抽稀点，不自动删除平衡段、平滑、插值或重采样；RDF 的距离轴和累积 MSD 不应用此方法。要求至少 32 点仅用于允许尝试数值估计，并非采样充分或科学合格阈值。容量为 250000 行及 1000000 个标量（含时间列），超限不对前缀或抽稀点作统计。

统计采用 PyMBAR 4.x `statistical_inefficiency(fft=True, mintime=3)`，其 FFT 依赖 statsmodels；实际库版本、参数及完整诊断摘要哈希进入分析身份。报告均值、样本标准差（自由度修正为 1）、相关性因子 g、估计有效样本 N/g，以及相关性修正均值标准误 `sqrt(sample_variance*g/N)`。时间网格容差为相对 `1e-4`、绝对 `1e-9`（原时间单位）。原序列恒定、数值估计失败、数据不足或时间网格不适用时明确不可估，不伪造有效样本或零误差。

分块大小从 1 开始按 2 的幂递增，至少保留 4 个完整块；各级舍弃的不足整块尾点数在点提示中显示。工作台以明确标注的 log₂(每块原始样本数) 横轴绘制分块均值标准误，以及保留区间均值的 Student-t 条件 95% 区间；点提示保留原始块大小。后者**以平稳且各块近似独立为条件**，小块通常不满足独立性；程序不自动挑选平台、不证明平稳性或独立性、不据此授予论文资格。慢时间尺度、独立重复、热化学/系综及物理适用性仍需另行评估。输入输出字节身份证明本次读了哪些数据，不证明其轨迹生成过程或科学正确性。

方法依据：[PyMBAR 时间序列文档](https://pymbar.readthedocs.io/en/stable/timeseries.html)、[PyMBAR 4.0.3 实现](https://github.com/choderalab/pymbar/blob/4.0.3/pymbar/timeseries.py)、[SciPy 均值标准误](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.sem.html)。方法或估计规则改变须更新版本并重新验证；能量条件估计不授予正式采样资格；正式资格边界见下一段。


### 数据有效、实际运行和采样合格分别记录

轨迹证据策略 `md.trajectory.sampling-qualification.v2` 不再用通用帧数或重复次数判断采样合格。帧数与重复次数必须是正整数，时间必须有限且结束晚于开始，并有数据来源；这些仅证明摘要字段有效。夹具和解析回放的统计资格记为不适用，真实或重复真实数据的正式资格记为尚未评估，阻止其直接变成接受或对外发布的科学结论。程序不因为缺少正式资格而阻止日常计算、能量提取、画图或查看条件误差。

这是有意修正的行为变化：原来足够大的计数可能返回通过；现在摘要本身永远不能证明统计充分。真实采样合格仍需要绑定实际观测数据、明确目标物理量及版本方法的平稳性、相关性、误差与重复间一致性评价。当前没有通用评价器，引用字符串、手填通过、已有条件估计或更高的结论等级都不能替代它。程序不会因此自动加跑固定数量或重写物理参数。

### 已有轨迹的均方位移

Codex 可将“分析已有轨迹的均方位移”直接交给科研编排入口，自动安排一次已有项目分析，无需用户编写步骤，也不会新提交模拟。Codex 根据科研目标、轨迹和资源确定 `analysis_kind=msd`、静态原子组 `analysis_selection`、XTC/TRR 源、TPR 和唯一新输出名；缺少条件时明确返回缺项。明确要求新模拟后分析仍保留完整模拟链；多种物理量或意图与声明分析种类冲突时不静默只做其中一项。

版本化方法 `gromacs.msd.atom-3d.v1` 复用 [GROMACS gmx msd](https://manual.gromacs.org/documentation/2025.0/onlinehelp/gmx-msd.html)，固定三维原子位置、周期边界和分子完整性处理，支持静态原子组和可选索引。`analysis_start_ps/end_ps` 是模拟绝对时间窗口；`msd_restart_ps` 是参考起点间隔，`msd_max_lag_ps` 是最大时间间隔，`msd_fit_start_ps/end_ps` 是相对参考起点的拟合时间间隔。所有参数显式提供，满足有限数、正分析时长、正参考间隔/最大时间间隔且不超过时长，以及 `0 <= fit_start < fit_end <= max_lag`。Codex 选择参数，用户无需填写内部表单。旧直接 MSD 调用也需要这些方法参数，不再使用软件隐含的拟合默认值；此窄方法不接收 DCD、不提供二维/张量/动态选择或分子质心 MSD。

核验输入与收回文件后，结果填入既有科研曲线组件，显示“时间间隔 (ps)”与“MSD (nm²)”，保留原始点、原始文件与哈希。不同输入或方法参数保留独立曲线；报告说明原子组、绝对窗口、参考起点间隔、最大时间间隔与拟合窗口。软件输出中的两半拟合差不是置信区间，直线拟合不证明线性扩散区或有效采样充分；当前不自动授予扩散系数的科学资格，不将累积 MSD 套用平稳能量序列的统计估计。

MSD 路线要求实际执行器为稳定的 GROMACS 2025 或更新版，版本在产生分析输出前核对。旧版（包括当前验证集群的 2022.2）有已知的时间取整、参考起点与帧间隔分组问题，可能崩溃或输出错误数值，程序会明确拒绝并保留原始返回码/错误，不改写时间轴或抽稀轨迹来规避。依据 [官方开发者说明](https://gromacs.bioexcel.eu/t/gmx-msd-standard-library-logic-error/11066/2)和[缺陷记录](https://gitlab.com/gromacs/gromacs/-/issues/5051)。当前源码接口与科研图回归不代表已在支持版本上完成真实数值验收，不能把这一路线宣称为现有集群的已验证功能。

开发验收已在仓库外隔离的 GROMACS 2025.4 环境，用未修改的旧隔离轨迹核对三维原子 MSD；7 个点与独立坐标计算一致。最大时间间隔边界按轨迹存储的实际浮点时间筛选，恰在边界附近的帧对可能被排除，不应把每个点都理解成相同的独立样本数。此数值验收与当前集群的旧版拒绝分别记录；远端支持版本的完整科研入口、回收和重启防重尚未验收，未确认扩散或采样科学资格。

MSD等已有轨迹分析可在远端项目范围内选择独立安装的GROMACS：给出 `runtime_prefix`（配置远端项目根内的绝对目录），可执行文件取该目录的 `bin/executable`，默认 `gmx`。该字段只用于分析，不能与显式 `module` 同用；目录、bin及最终文件会在远端规范化核对，符号链接不得逃逸到范围外。未给前缀的原有集群module方式保持。程序不自动安装外部计算软件；Codex可在用户已允许的资源和开发验证范围内准备依赖。MSD仍需实际稳定2025+版本；前缀和可执行文件选择进入分析参数记录，不等于科学资格。

### MSD区间拟合、残差和变化规律

已核验的单组原子三维MSD自动使用独立版本方法 `md.msd.linear-fit-diagnostics.v1`。SciPy/NumPy复用现有MD分析依赖；直接工具 `md_analysis_diffusion_from_msd` 要求 `dimensions`、`time_unit`（fs/ps/ns/s）、`msd_unit`（nm^2/angstrom^2/m^2）、相对滞后时间的 `fit_start/fit_end`，加原始 `time/msd` 数组。旧无单位/维数/区间请求明确拒绝，由Codex补齐；不要求用户填写内部方法表单。

拟合使用闭区间内全部原始点（至少3点仅为数值诊断前提，不是科学采样门槛），保留实际首末点、斜率、截距、R²、残差RMSE、正值log-log幂指数及软件版本。候选D按斜率/(2*维数)换算到cm²/s，三维nm²/ps因子为0.01。完整原始数据超出250000行/1000000标量时，诊断明确不可用，不对前缀或绘图抽稀点拟合。数据超出拟合窗口、选点不足、时间重复或负斜率不会产生候选D；已有原曲线继续可查。

工作台和固定报告复用现有期刊式折线组件：原曲线叠加所选区间拟合、残差与零基线、log-log正值曲线及首点锚定单位斜率参考。残差/log-log最多展示512个原始点，回归仍使用全部区间点；零时间/零MSD不取对数。诊断绑定本次XVG哈希、显式区间、维数/单位、实际库版本和分析身份。高R²不证明扩散，幂指数接近2可提示短时平方增长，接近1也只是核查线索，不输出普通OLS的虚假相关数据置信区间。

GROMACS2025.4仍存在原生拟合端点经整数参数转换的问题（[官方源码](https://raw.githubusercontent.com/gromacs/gromacs/v2025.4/src/gromacs/trajectoryanalysis/modules/msd.cpp)），真实0.01–0.05ps示例原生D为NaN。程序保留原文件，标明原生非有限D未使用；独立SciPy拟合不冒充GROMACS原生D，也不自动确认扩散或采样资格。实际MSD数值和扩散拟合分别判断。
