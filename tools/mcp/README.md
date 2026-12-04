# Chem Compute MCP Servers

## 计算项目的统一目录

MCP 接管的本机项目使用 `00_项目概览.md`、`01_资料`、`02_模型`、`03_计算`、
`04_分析`、`05_成果`、`06_脚本`、`回收站` 和 `.chem-compute`。
资料下固定 `文献调研/方法依据/用户提供`，成果下固定 `图表/结构/报告`，
脚本下固定 `建模/数据处理/绘图`。文献 PDF 交给 Zotero，项目保存引用与链接。
项目根目录不计层级；普通运行和分析直接在第二级保存文件，所有目录（含隐藏目录）
最多三级。第三级用于模型版本、NEB 图像及实际输入依赖。路径生成时检查深度。

`chem_compute_project_prepare/submit` 可提供 `display_name`（如
`Cu111_纯Cu_四层_结构优化`）和 `remote_name`（如 `Cu111_clean_4L_relax`）。
内部 `task_id` 与显示名称分离；名称和序号写入现有任务数据库，通过并发比较更新分配，
相同任务和准备重试复用同一路径。新的续算通过 `recover` 分配 `03_计算` 下的平级目录；
`advance` 为新用途分配平级运行。来源、检查点身份和原因写入任务记录。
路径迁移保留原计算身份和历史事件，不创建第二个科学任务。

远端项目在当前绑定根目录内固定使用 `calculations`、`analyses`、`exports`。
不再添加引擎/projects/campaign/stage/run 包装层，也不自动创建七角色子目录或
`layout_policy.json`。引擎原生输入、提交脚本和输出直接放在 `calculations/<英文名_次数>`。
`remote_task_layout_profile/path_plan/path_audit/materialize_dirs` 沿用现有入口并使用此布局。

收集默认回到对应运行目录。相同文件通过远端 SHA-256 与本机读回复用；
同名不同内容报告冲突并保留原文件。中途观察使用任务临时目录并及时清理，
不能覆盖最终结论的输入。VASPKIT/GROMACS 在远端 `analyses/<分析名_版本>`
保存小型分析结果，本机对应 `04_分析/<对象_用途_版本>`，大原始文件保持远端路径。
表格交付默认 `.xlsx`，程序原生格式继续保留。

项目整理复用 `chem_compute_project_tasks`：

- `view="layout"` 只读盘点文件数量、字节数、超深目录和未归属材料。
- `view="organize"` 默认预览。`layout_moves` 每项提供 `source`、`destination`、`reason`，
  `execute=true` 执行。路径可相对项目根目录；同名目标自动分配简短序号，不覆盖。
- `legacy_record_paths` 指定要通过现有历史导入机制保存的 JSON/JSONL。
  `reference_files` 指定当前使用、需要更新的额外清单；原文保存在数据库迁移记录。
  历史执行 JSON/JSONL 不改写。分析与可复用脚本、相对链接和当前数据库路径同步更新。
- 旧根目录台账的人工内容整合入 `00_项目概览.md`，原文移至 `01_资料/方法依据`。
  概览分列当前运行、最近结束、已验收可复用；不以最大序号判断科学有效性。
- 退出使用的本机材料指定到 `回收站/<日期_整理用途>/<材料>`。
  深层历史可指定 `archive=true` 和 `.tar.gz` 目标，逐文件与归档成员核验后再移除原位置。
  仍被当前任务或项目链接引用的材料不能进入回收站。回收站不自动清空，也不参与输入发现。
- 远端使用 `remote_layout_moves`、当前项目 lease 和绑定 `target/remote_root`。
  它检查当前身份、路径归属与自己的活动队列，在数据库记录文件哈希后再移动。
  不下载全部历史，不删除远端历史。符号链接需要先提供明确迁移关系。

迁移过程在现有 SQLite/PostgreSQL 持久存储中记录，可中断重试。
活动目录和运行中的监视器路径保持稳定，返回待迁移项；观察与诊断仍可继续。
后台监视目录和组件键保留在仓库外证据根，迁移只更新已停止监视器的当前设置，
快照、事件、投递和已处理标记保持原身份。未知材料或超深目录未解决时返回
`migration_pending`，不会宣称接管完成。此功能不会自动整理用户未明确交给 MCP 的资料。

## Manifest 驱动的 VASP 候选筛选与输入预览 / TP-WF-03

`vasp.structure-screening.v1` 接受带稳定 `candidate_id`、来源引用、结构快照及 SHA-256 的有限候选 manifest（1–128 个候选）。每个结构都必须同组成、同周期性和同晶胞，并为每个原子保留 `source_index`、`element`、`role` 与 `constraint_identity`；扩胞副本另保留 `parent_source_index`，并复制源原子的固定约束。manifest 来源标识与候选引用必须一致；当前 `fixture:` 来源仅用于测试，不能证明发布者身份或来源真实性。

`vasp.adsorbate-structure-screening.v1` 接受 `adsorbate_request`（slab、adsorbate 与显式建模参数）和相同的筛选策略，不要求调用方组装 manifest 或候选快照。project 工具经现有 `vasp_modeling_adsorbate_candidates` MCP 工具生成候选，校验候选数量、来源、snapshot/hash 和同质性后，在内存创建 `campaign:` manifest，再沿用原 ASE EMT 与 VASP preview 路径。每次仅接纳一个 coverage fraction、最多 128 个候选；多 coverage、无快照、摘要不符、未知 slab 来源或异质候选都会阻断。`campaign:` 来源只记录本次 workflow 发行引用，不验证发行者真实性。

先用 `mode="preview"` 预览显式声明的 `backend="ase_emt"`、`metric="potential_energy"`、`unit="eV"`、`top_k`、`tie_break="score_ascending_candidate_id"`、`failure_policy="fail_all"` 和回执有效期。预览不运行 ASE。需要实际本地筛选时，显式调用 `mode="execute_local"`；筛选会直接从 manifest 快照计算所有候选，输出带 hash 的 receipt 和 `OutputRef`，按分数升序、候选 ID 稳定排序，并为 Top-K 生成仅在内存中的 VASP POSCAR/Selective Dynamics 预览。recipe 先验证 manifest 并发布结构摘要引用，再由筛选 stage 消费该引用；内容摘要不匹配或结构身份/约束/坐标映射变化时会阻断。

需要使用已安装的机器学习势时，设 `backend="local_mlip"` 并提供 `local_mlip`：`model_id`（`chgnet`、`sevennet`、`mattersim`、`mace` 或 `matgl`）、本机绝对 `weights_path`、`weights_sha256` 和 `device`（`cpu`、`mps` 或 `cuda`）。所选模型库必须已安装在运行 MCP 的 Python 环境中；MCP 不会切换虚拟环境、下载权重或安装依赖。单文件权重的摘要是文件字节 SHA-256；MatGL 目录摘要按相对 POSIX 路径排序，对每个文件依次哈希“相对路径、NUL 字节、文件内容”。权重目录最多 4096 个文件且总大小不超过 2 GiB；符号链接、路径遍历和摘要不符会阻断加载。SevenNet 还要求显式 `model_modal`。

模型筛选返回模型 ID、发行包版本、权重摘要、设备、每个候选的 eV 能量和逐原子 eV/Å 力，并给出最大原子力及力数组摘要。可选 `optimizer_id="FIRE"` 或 `"BFGS"` 做有界局部弛豫；必须同时显式提供 `fmax_ev_per_angstrom`（大于 0 且不超过 0.5）和 `max_steps`（1–50）。回执记录是否收敛、实际步数、输入和优化后结构摘要；VASP 预览绑定优化后结构。若不弛豫，省略这两个参数并保持 `optimizer_id="none"`。这类能量和力只用于候选筛选，不能代替 DFT 或科学资格判断；工具不写本地文件、不上传、不提交 Slurm/VASP。

ASE EMT 能量只代表 `engineering_candidate_ranking`（eV），不等同 DFT 能量、模型校准或科学资格。当前流程不写文件、不物化 POTCAR、不上传、不提交 Slurm/VASP，也不自动选择后续远端执行。执行证据只用于工程联调；此功能没有安装版 MCP fixture 之外的真实 VASP 资格证明。

## 原暂存名残留为双链接时的恢复 / TASK-0212

原发布在最终链接建立后中断，可能留下准备记录中的暂存名；此时 `reconcile` 会因双链接拒绝。对同一 `vasp_submission_materialization` 请求显式选择 `operation="cleanup_staging"`，提供原 `materialization_id`、当前主记录完整摘要 `expected_record_sha256`、原来源/收集/归档计划与文件/记录预算，以及覆盖清理专用配置 `ops.artifact_materialization.staging_cleanup.v1` 的当前项目范围。目录和暂存名从原准备恢复；原发布/记录权限不能替代清理权限。

入口先在原固定库保存清理意图，再准确删除一个原暂存别名并保存实际完整回执。成功返回 `staging_cleaned`、`staging_cleanup_verified=true` 与独立 `cleanup_record_sha256`，主记录保持原版本；随后用其当前主摘要调用独立 `reconcile`，取得新主摘要后进入原四文件解析。清理预算分别限制每份完整逻辑payload规范JSON字节，含保留的原主记录与请求/回执，排除数据库物理页/历史等开销；最终回执超限发生在删除后时仍停止并保留意图与真实删除事实。

`operation="inspect_cleanup"` 不带lease/operator/purpose，只带当前主pin、原计划和预算，可仅读检查清理历史并获取完整cleanup pin。已完成清理重放需要 `expected_cleanup_record_sha256` 精确匹配，主记录合法确认后使用新主pin仍能仅读检查。未完成意图、未知删除回复、竞争或漂移均停止且不再次删除/发行删除票；单链接final可另行确认，但未确认清理历史不会被改写为成功。当前原签名来源仍须有效；不扫描目录、不删除最终文件，可信目录所有者与POSIX非原子比较删除边界继续适用。

## 文件已发布但完成回复丢失后的恢复 / TASK-0212

对原提交物化工具 `vasp_submission_materialization` 显式选择 `operation="reconcile"`，提供原来源/收集/归档请求与摘要、原文件计划、`materialization_id`、完整最新记录摘要 `expected_record_sha256`、文件读取预算 `max_bytes`、记录预算 `max_total_record_bytes`（严格整数0..128000000），以及当前记录权限的项目lease、operator和purpose。目录、准备记录和数据库全部从原固定历史恢复，不能重填。默认预览不读来源；明确执行仍限日常两模式。

恢复只接受已经发布且仍是原staged inode、内容和单链接身份的文件。独立记录授权通过后，补存原完整receipt并关闭原记录的active/pending标志；不会再次发布、采用替换文件或清理暂存名。记录预算计完整候选payload规范JSON字节，当前权限的存储预算也必须覆盖它；数据库物理页/历史、envelope和授权日志开销不在该逻辑计量内。

成功返回 `status="reconciled"`、`reconciliation_confirmed=true`、原完整 `record` 及新 `record_sha256`。把新记录摘要交给已有 `parse_source="materialized"` 四文件解析即可接续；旧pending摘要不能继续用。使用新完整pin重放只读，不再发行当前票据或写数据库，仍执行文件/记录预算检查。文件缺失、双链接、目录/文件替换、来源或权限变化、并发冲突均停止，失败返回可读的实际latest；当前原签名来源仍须有效，不构成长期离线恢复或科学资格。

## 保存的解析检查点只读检查 / TASK-0212

ML 七文件解析检查工具 `ml_train_inspect_vasp_parser_checkpoint` 和原提交解析检查工具 `vasp_submission_inspect_parser_checkpoint` 只接受 `{"checkpoint": <原解析响应中的 parser_checkpoint>}`。统一路由分别选择 `server="ml-train"` 和 `server="vasp"`；三个运行模式均只在内存核对模型、解析回执和绑定摘要，不需要项目、数据库、文件路径、研究决策或执行绑定，不创建执行记录。输入与输出结构由原检查点模型生成，发现接口会给出完整字段和引用定义。

VASP 检查点使用 v2：保存的 `replay_request` 只含 `parse_source`、`expected_parse_sha256` 和 `materialized_source_sha256`，完整可执行请求仍在原解析响应中。旧 v1 可能带来源定位信息，因此拒绝；应通过原合法物化解析取得新版，不能直接更改版本或重算哈希迁移。实际 `parse_sha256` 合同不变，ML 检查点仍用 v1。两模型递归拒绝路径及 `*_locator` 字段，合法产物 URI 作为来源描述保留且不会被读取。

成功响应返回 `status="inspected"`、已检查的 `parser_checkpoint`、`side_effects_executed=false`、`source_issuance_authenticated=false` 和 `qualification_ceiling="engineering_validation_only"`。这只检查提交内容内部一致性；所有事实与所有摘要一起改写仍可构造自洽内容。它不认证来源发行者、不重读产物、不重新解析、不授予读取或执行权限，也不实现长期离线恢复或科学资格认定。

## 原收集与物化记录接真实 VASP 解析 / TASK-0212

日常只读工具 `ml_train_parse_materialized_vasp_state` 消费既有固定 VASP 状态的检查请求、运行配置及其摘要、原收集摘要、七份物化记录引用和 `max_total_bytes`；不需要能量选择或研究决策上下文。请求形状沿用 `ml_train_prepare_materialized_state_collection` 的来源部分，删除 `energy_selection` 和 `expected_recovery_sha256`。调用方不能传替代运行标识、产物清单或文件映射。

工具重新核对已完成队列、原提交/派发/运行、首次收集清单、归档和七文件物化回执，从原记录自动取得任务、运行、结构摘要及原子数。随后将 `OUTCAR`、`vasprun.xml`、`CONTCAR`、`POSCAR` 复制到已有有限私有快照，并调用真实目录解析器；解析回执保留原产物 ID、URI、摘要、大小和角色，返回前再检查原历史及全部七文件。七文件总预算不超过 256 MiB，原单文件物化上限保持；四份解析文件另受每份 128,000,000 字节的快照上限约束。显式收集读取范围及原物化证据范围仍须通过各自检查。

返回 `parser_package`、`parser_receipt`、原收集摘要、七份物化身份、`parse_sha256` 和可保存的 `replay_request`。重复调用和新进程恢复重新检查来源；解析身份包括完整结果与来源绑定，仅排除溯源事件本次实际观察时间，展示中仍保留该时间。`status="ok"` 表示工程解析完成，须另读 `parser_package.parser_quality_gate` 判断输出完整性、结构和收敛问题，不能据此宣称科学成功。

该入口仅供 `assist` / `reproducible`，不访问远端、不发行票据、不改队列、归档或源文件；私有解析快照会在调用结束清理。它核验既有本地运行历史，不认证历史发行者，不补造缺失收集记录，也不替代真实后端验收或独立科学资格。通用受控远端入口的运行状态定位和四引擎原生收集接线仍为独立缺口。

## 四引擎来源绑定解析与工程评估 / TASK-0212

现有解析入口 `chem_compute_real_run_parse` 和评估入口 `chem_compute_real_run_qualify` 可显式传 `parser="canonical"` 与 `canonical_input`。该对象包含 `backend`、`sources`，无持久上下文的日常调用还须给出 `task_id`。来源是完整产物回执：`artifact_id`、本机绝对路径或 `file:///` URI、64 位小写 `sha256`、非负整数 `byte_size`、`media_type`、`role`、`producing_run_id`；拒绝额外执行上下文字段。读取有单文件 128 MB 上限，拒绝符号链接，并在解析前后核对来源字节。

- VASP 后端 `vasp_output_replay` 需要 `OUTCAR`、`vasprun.xml`、`CONTCAR` 三个 `raw_output` 来源。
- Gaussian 后端 `gaussian_log_replay` 需要一个 `raw_output` 或 `log` 来源。
- MD 后端 `md_metrics_replay` 需要一个 `raw_output` 或 `analysis_result` 指标 JSON；仍使用已有工程夹具单位合同。
- ML 后端 `ml_external_evaluation` 需要一个 `input` 数据集和一个 `analysis_result` 评估 JSON。数据集摘要须与评估记录一致；可读取二进制数据集，但不运行模型。

日常模式 `assist` 和 `reproducible` 可不经研究权威调用，返回无持久执行链的工程结果。受控模式 `controlled` 从现有持久记录取得任务、提交、运行和引擎身份，要求来源在已收集产物引用中，不能从调用方输入补造身份。解析仅推进解析阶段；评估重读同一来源并核对已保存解析回执后才追加资格引用。源文件摘要和大小进入解析身份，ML 另绑定完整评估包内容。成功阶段的相同请求重试重新核对内容、保留原历史；内容不一致的重试拒绝且保留原成功记录。`execute=false` 不读文件、不调用解析器、不创建或修改执行记录；受控预览须已有对应执行记录。

现有收集入口 `chem_compute_real_run_collect` 可显式选择 `collector="canonical_local"`，传入同一 `canonical_input`，并以 `execute=true` 验证本地文件后导入。该分支不需要远端目录参数，也不传输远端文件；`dry_run=true` 或省略实际执行选项时只预览，不读取来源或改写历史。受控首次导入要求已有“已观察”阶段及持久提交/运行身份，收集处理器核验真实字节后，将产物、运行、SHA-256、大小和角色一起保存。调用方不能通过执行绑定补写或替换这些事实；后续解析和评估在读取源文件前先核对持久事实。已完成收集的重试会重新核对原文件，成功或拒绝均保留原历史。

执行记录默认版本现为 `chem_compute_core.execution_attempt.v2`。旧 v1 的完整 JSON、原摘要和 SQLite 历史继续精确读回，不自动重签；没有收集字节事实的旧记录不能以调用方新声明补齐受控规范解析。需从合法收集阶段建立新记录；日常无绑定解析仍可使用。导入结果明确返回 `collection_origin="local_import"` 和 `source_issuance_authenticated=false`：它只证明导入时观察到的本地字节与以后解析一致，不认证文件来自原引擎或远端。真实远端收集清单接入此持久链仍待完成。

返回 `status="ok"` 表示工程解析或评估记录完成，须另读 `parser_status` 和 `qualification_status`；领域质量门可能仍为阻断。完整领域结果在 `parser_package`。这些后端不证明真实引擎执行、原始收集回执发行者身份或独立科学资格，始终禁止科学声明、发布和能力晋升。当前 Gaussian 解析摘要包含来源 URI，同内容迁移路径后不能继续使用旧解析身份，应保持原路径。

## 父任务进展后恢复原状态组入队 / TASK-0423

原ml_train_enqueue_vasp_states保留同一请求和操作格式。已有原规范入队意图时，先核对完整请求/计划/操作/所有任务规格，再重验原排名、来源和全部结构输入；父任务或已存在状态进展不再触发首次规划，恢复只补缺失任务，不重置已有进度。找不到原意图仍必须通过首次规划；意图被改写、换范围或换请求均不能收养旧组。

查找意图使用原授权上下文的内部只读路径选项，不创建目录，也不授予许可。每次实际入队仍自动记录当次仅允许queue.enqueue的授权并由原core队列校验预算；授权后、补缺项前、读回前和结果记录后重验当前证据根、完整意图、原来源和整组规格。漂移保留实际证据与任务前缀，修复后显式恢复。原意图/授权/结果格式、规范目录及null兼容保持；无模型/runner/科学执行，跨来源与队列非原子，仅合成工程验收。

## 父任务进展后仍可发布和恢复固定状态输入 / TASK-0422

原ml_train_publish_vasp_state继续接收同一固定admission_request、选中任务及输入发布参数。它复用原历史输入恢复，核对计划完整内容/摘要、原排名及全部来源/结构输入/准备摘要，并精确比较已入队整组规格；父任务或兄弟状态正常进展不再要求重跑首次规划。初始规划和入队规则保持，选中状态在每个操作边界仍须未派发。

项目内及显式外部来源均在发布输入前、保存任务绑定前和成功报告前重验范围、来源与整组规格。选中状态或来源漂移会停止并保留实际0/部分/完整文件；修复来源后用原固定请求恢复，不覆盖已有相同文件。原绑定字节/身份及replay_request格式保持，原收集和独立审查仍保留同一发布证据。本工具不写队列、不运行模型/runner、不自动审批；各次观察非跨来源/队列/文件原子事务，不证明父任务实际执行或科学生产资格。

## 下一轮评估显式读取外部模型与预测 / TASK-0421

原ml_train_evaluate_collected_next_round可在顶层提供artifact_read_root，声明当前证据根内的模型/预测只读目录；其余preparation_request与prediction_spec保持原合同。规范目录先经原core门验证，模型/预测与反馈全部路径先验后，原下一轮准备完整重验收集输出、完成队列、冻结数据分组、配方和训练预算，再由原完整holdout评估计算误差及可选区间统计。CSV、收集状态、队列和旁文件仍限项目内。

非空规范目录进入evaluation_sha256及replay_request，等价拼写同结果，换有效目录不能采用旧固定评估摘要；缺省/null保持旧完整项目内结果。恢复时每次显式声明并按当前证据根重验，保存回执不授予权限。返回的原evaluation_request与receipt可交既有候选导入、排序和恢复，各入口仍需同样声明当前目录。工具不写入、不加载/训练/执行模型或派发；合成转存误差与覆盖率不证明真实训练、校准或科学/生产资格，生命周期与真实执行仍开放。

## 外部已发布状态的只读收集与标签冻结 / TASK-0420

原收集工具ml_train_prepare_published_state_collection可在顶层显式声明artifact_read_root；每次恢复都要由调用者重声明，并通过当前证据根范围检查。目录规范化后必须等于保存准备的目录；历史清单不授予范围，更换另一个有效目录也不能收养原绑定。无声明/null保留原项目内完整结果，等价目录拼写保持原source摘要及恢复请求。

原项目内清单/收集源路径先验后读取清单，再核对保存请求；全部排名、队列旁文件、发布工作目录和POTCAR来源/输入路径先于领域和队列内容恢复。随后复用完整ML来源/固定输入重建、精确组规格、已完成run/七产物覆盖、发布与收集文件核对。正常父任务进展不重计划/入队/发布，恢复无模型或写入。

输出保留原发布引用、独立审查上下文及source_sha256，原独立审查/状态绑定/反应标签与结构反应分组冻结可直接消费。合成双状态验收确认发布证据保留；工具不创建审查门或科学资格，不证明真实执行、来源认证或原子快照。下一轮评估外部范围由TASK-0421独立接入；运行生命周期仍需推进。

## 外部状态任务的可恢复输入发布 / TASK-0419

原发布工具ml_train_publish_vasp_state可消费0417的固定入队恢复请求，保留嵌套preparation_request.artifact_read_root，并选择一个未派发状态任务的task_id及完整task_spec_sha256。目录先规范化，再绑定原入队操作、candidate-state-inputs.json及保存的replay_request；等价拼写复用同一绑定，无声明/null保持旧内容，换有效目录不能收养旧组。外部目录只读模型/预测，CSV、候选池、队列/旁文件、POTCAR来源及目标目录仍限原项目。

原固定计划内容承诺与完整输入来源先重验，所有路径先于领域读取检查；TASK-0422使已入队组恢复不重跑首次规划，项目内及外部来源均在发布输入前、每日输入发布后保存任务绑定前及成功报告前重验。漂移停止，保留实际文件；修复后显式重放原固定请求。原独占文件发布复用相同文件、拒绝覆盖冲突并恢复部分文件，七文件绑定核对及原队列进展检查保持。失败可能留下部分或全部文件，操作非组/跨来源/掉电事务。

共享默认schema保持，收集入口已在TASK-0420独立接线验收。工具不写队列、不领取/派发任务、不运行模型/VASP或授予最终输入/科学资格；仅假模型、合成POTCAR、临时SQLite及仓库外临时文件工程验收，不证明真实运行或生产资格。

## 外部状态组的只读进展检查 / TASK-0418

原只读工具ml_train_inspect_vasp_states可消费0417返回的入队恢复请求：删除内层唯一project_root作为admission_request，提交该对象的admission_request_sha256，并保留嵌套preparation_request中的artifact_read_root。工具先核对提交摘要，再规范目录、还原原操作身份，重验外部模型/预测与项目内CSV/pool/固定输入；所有路径先验后读取原精确任务/依赖单快照。等价目录同一身份，无声明/null保留旧结果；换另一有效目录不能接受旧准备或任务。

正常父任务/状态任务进展可显式重放观察，不重做计划或入队；来源/环境/结构/角色/任务漂移拒绝。检查不调用模型、不写产物或可变队列、不授权重试/派发；声明的完成状态仍须收集输出和科学审查。共享输入恢复默认不接纳外部声明，发布/收集入口未扩权，需单独接线验收。临时合成工程验证不证明真实运行、来源认证、跨来源原子快照或科学/生产资格。

## 外部状态计划进入原可恢复队列 / TASK-0417

`ml_train_enqueue_vasp_states`可显式接纳原计划恢复请求中的`plan_request.preparation_request.artifact_read_root`。目录先由原准备/计划规范化，再纳入既有操作身份、意图、只允许入队的授权记录及恢复请求；缺省/null保留旧项目内身份。CSV、候选池及队列仍限原项目，模型/预测继续通过原来源、内容、结构反应分组和计划校验。

首次入队仍重建完整计划；TASK-0423使精确原持久意图可恢复历史输入而不要求父任务保持首次快照。授权后、每次补写缺项前及成功报告前重验当前范围、意图、完整来源和整组规格。来源或范围漂移会停止，保留已有证据及精确任务前缀；修复来源后显式重放可继续，不覆盖冲突或重置现有状态。等价目录拼写复用同一操作，更换有效目录不能收养原固定任务组。

原核心队列仍负责逐任务事务及并发恢复，组不是原子事务，路径/来源检查不是操作系统沙箱。授权只允许`queue.enqueue`，不能领取、派发、发布输入或执行计算。共享入队schema默认仍为项目内；检查、发布和收集已分别在TASK-0418/0419/0420独立接线验收。仅合成fixture/假模型及外部临时SQLite工程验收，无科学/生产晋升。

## 外部排名接入VASP内存准备与状态计划 / TASK-0416

`ml_train_prepare_vasp_candidate`可在顶层声明`artifact_read_root`；保存其完整`replay_request`后，`ml_train_plan_vasp_states`通过原`preparation_request`嵌入同一声明。两者都只在内存生成结果，不落盘计算输入或实际入队。之前交接将准备整体称为写边界并不准确；状态入队、输入发布及派发各有独立入口。

原核心门和完整排名恢复验证外部模型/预测，CSV、候选池、队列及旁文件保持原项目限制。原未派发任务摘要/提案重构、全部显式结构及标签角色、原VASP输入校验和状态总预算继续执行。规范目录进入准备内容及其摘要，状态计划通过原准备摘要绑定范围；换成另一个有效目录也会改变准备/计划摘要，固定恢复请求会拒绝。缺省/null省略，原项目内内容/摘要和返回保持；状态计划保存准备入口规范化后的恢复请求。

共享准备/计划schema默认不接纳新声明，只有这两个只读工具主动选择接纳，后续有写入行为的工具不会因此自动扩权。恢复重新验证当前范围、原来源和队列，快照/计划本身不授予权限。无几何推断或科学默认变更，无模型、VASP、runner执行，不生成POTCAR内容；路径检查非OS沙箱，文件/队列观察非原子快照。仅合成fixture、假模型、声明结构及外部临时SQLite工程验收，不证明科学或生产资格。

## 外部排名进入原历史候选检查 / TASK-0415

`ml_train_check_queued_candidates`现在接受顶层可选`artifact_read_root`，例如`{"project_root":"/absolute/project","artifact_read_root":"/absolute/evidence","request":{...},"request_sha256":"..."}`；`request`及摘要仍按原完整合同提供。一个显式目录应用于当前排名和全部声明历史排名的模型/预测；CSV、候选池和队列数据库保持项目内。当前及全部历史路径先验后才恢复排名、读取原SQLite精确任务集合，原来源/分组/排名和任务摘要、提案重构及完整身份列/状态策略仍执行。

通过验证的规范目录进入观察结果、观察摘要和`replay_request`；原请求/排名摘要不改。缺省/null省略此字段，原项目内返回保持。恢复须重新声明目录并满足当前证据根政策，快照、队列记录与环境本身不授予读取范围；排名恢复再次验证原范围和内容。可保存原恢复请求观察后续任务进展，不修改任务或重排/补齐top_k。

检查仅针对明确传入的历史，是只读建议，不提供全队列扫描、预约或并发重复防护。原路径检查非OS沙箱，文件/队列观察非原子快照，WAL读取可能协调sidecar。后续VASP准备和反馈仍需各自衔接显式范围；本项只用合成数据、假模型与仓库外临时存储验收，不证明真实模型/计算、科学等价或生产资格。

## 外部候选排名进入原可恢复队列 / TASK-0414

`ml_train_enqueue_candidate`的原`ranking_request`现在可携带与日常排名相同的可选`artifact_read_root`。范围仍只允许当前证据根内的历史模型/预测文件；原CSV、候选池和队列数据库保持项目内。准入先调用原排名重验，保存的`snapshot_sha256`仍须匹配。声明规范化后进入原操作身份、入队意图及授权引用；null/缺省省略，保留原项目内操作身份，返回的`replay_request`可直接保存用于显式恢复。

持久意图及授权记录写成后，显式外部范围的完整排名在实际队列写入前再验。目录、来源、内容或排名发生漂移时保留已有记录，不进入该次队列写入；修复后显式重放原请求可继续。队列提交后的中断仍复用原任务，不自动重复创建；同一提案改用另一个有效范围会与原任务身份冲突，不收养或覆盖。原授权仅`queue.enqueue`，不授予领取/派发/计算。路径重验不构成操作系统沙箱、并发原子快照或记录/队列跨存储事务。

本项关闭0413记录的外部排名准入缺口；下面0413的“队列仍未扩展”是当时边界。历史候选检查、VASP准备和后续反馈工具仍有各自的项目内读取合同，需要继续衔接，未自动扩权。仅合成fixture/假模型和仓库外临时本地队列工程验收，不证明真实计算、模型性能或科学/生产资格。

## 日常只读评估与排名读取外部工作器产物 / TASK-0413

预测评估、候选导入、评估预览、候选排名及排名恢复这五个只读工具可在外层参数中显式提供 `artifact_read_root`，例如 `{"project_root":"/absolute/project","artifact_read_root":"/absolute/evidence","request":{}}`（`request`需按各工具原合同完整提供；排名恢复使用原`snapshot`与`snapshot_sha256`）。目录须已存在、位于当前显式证据根内；相对路径、父遍历、各级符号链接及源码工作区/当前core安装包与其祖先范围拒绝。环境变量本身不授予额外范围；缺省/null继续原项目内行为，原返回形状保持。

新增范围只用于历史模型和预测产物；原CSV和候选池仍须在项目内。可显式选发布存储和工作器输出的共同证据父目录，但每份实际文件仍绑定原URI、哈希、数据/分组、模型和训练评估来源。只读结果回显目录，排名快照及其摘要保持原合同；保存并恢复调用时须重新声明目录，快照本身不携带读取许可。入口不加载模型、不训练或推理、不写文件，也不提高科学资格。

本项关闭0412所记录的五个日常只读入口范围衔接缺口；0411/0412下述限制是各任务当时边界。队列准入、后续准备/反馈等有副作用流程尚未扩展该参数，外部排名进入可恢复队列仍是下一独立缺口。路径预检不等于操作系统沙箱或并发原子快照；真实模型、调度/生命周期、资源隔离和科学/生产资格继续开放。

## 独立证据目录的发布结果接候选命令 / TASK-0412

当训练发布工具把归档/模型/验证预测保存在项目之外的证据存储时，现有候选工作器请求可增加：

```json
{"artifact_read_root": "/absolute/evidence/store"}
```

这只是原完整请求中的可选字段。该目录必须已存在、位于当前显式 `CHEM_COMPUTE_EVIDENCE_ROOT` 内，并且精确等于原存储配置的本机根；不能用其父目录扩大匹配。使用原 `chem-compute worker inspect --request-file REQUEST` 可查看声明及完整请求的命令摘要；inspect不预检路径或来源。原操作授权必须覆盖声明后的精确摘要，环境变量本身不扩权，旧精确命令票据不覆盖变化。缺省/空值保持原v1摘要与项目内读取行为。

原数据文件和候选池仍位于 `project_root`。额外目录只允许原产物读取；原只读端口继续拒绝所有写入，逐次核对目录/对象/清单和符号链接，并委托原哈希、清单、namespace及来源身份验证。公开请求、端口和模型前复核的完整约束见 `docs/06_ENGINE_PLUGIN_CONTRACT.md` 的TASK-0412条目。保存的候选预测可经原领域导入/排序在新进程只读恢复，不加载模型。

这是独立证据发布到显式候选命令的工程接线。后续日常评估/排序工具当前仍有项目内产物读取限制，应单独推进其范围合同；本项未自动扩大这些工具的权限。原队列调度、独立运行生命周期、硬资源隔离和实际模型/科学/生产资格仍需后续验证。

## 已有训练归档发布、逐对象恢复与只读重验 / TASK-0411

日常模式 `assist` / `reproducible` 新增 `ml_train_publish_training_archive`。外层提供 `project_root`、`archive_path`、`archive_sha256`、新的 `operation_dir` 和 `request`。内层是原 `MlRandomForestPublicationRequest` 的 JSON，必须省略 `archive_write_request.content`；工具从指定文件读取固定摘要的确切归档字节。原准备模式必须与当前模式一致，不加载模型、训练或推理。发布顺序仍为原归档、独立模型、验证预测、原误差评估及模型交接；原 `object_store.write` 票据和命名空间不扩大，日常使用无需研究决策包。

发布必须配置已存在的仓库外 `CHEM_COMPUTE_EVIDENCE_ROOT`。存储根及尝试目录位于该根内，二者不得相互包含；尝试目录的父目录须已存在，叶目录必须不存在。归档可在项目或证据根内，原 CSV 必须在项目内。源码/安装根、相对路径、父路径、各级符号链接及越界对象/元数据路径均拒绝；这是路径检查，不是操作系统沙箱或跨源原子快照。沿用原存储根格式，不迁移或重新解释既有存储布局。

工具独占尝试目录后，依次保存 `started.json`、每份对象写前的 `write-intent-N.json`、原回复 `write-response-N.json`、原读回确认后的 `checkpoint-N.json`，最后保存 `publication.json`。返回最终文件路径/文件摘要、领域回执摘要、实际模型和数据身份、原指标及记录清单。所有记录复用原独占文件发布，单份上限 128 MB；记录和元数据开销不属于原三份 payload 预算，不提供总磁盘/内存/时间硬隔离，也不是跨对象事务或断电持久性保证。

恢复必须显式提供 `resume_from: {"path": "原检查点绝对路径", "sha256": "原文件SHA-256"}` 并使用新尝试目录。检查点绑定原项目、归档路径/内容和完整发布请求；原确认前缀逐项重读后才继续剩余对象。未完成恢复仍需原请求中票据有效；本入口不自动替换或续期票据。完整三份检查点可在原票据过期后只读重放对象，但仍创建新尝试记录。写后丢回复、读回失败或检查点发布/清理异常保留已确认进度、最后回复、写意图和未确认记录路径/摘要；不自动接纳未决对象、覆盖或删除。若原检查点落后于实际写成对象，原存储会拒绝无已知清单摘要的重复写，须先对账。

只读工具 `ml_train_validate_training_publication` 提供 `project_root`、`receipt_path`、`receipt_sha256`；项目外的回执/对象另需显式 `evidence_root` 或环境中的证据根。该入口重新读取原来源/产物，重建原评估及交接，不创建目录/记录、不检查当前写许可、不加载模型库；原来源仍须保留。文件摘要与领域 `receipt_sha256` 是不同承诺，分别核对，不混用。

仅为合成来源和假模型上的工程验收。独立证据根已支持发布/重验，但既有候选工作器仍要求存储位于项目范围，二者后续范围接线尚未闭合。队列调度、独立运行生命周期、硬资源隔离、可信执行/发行者认证、真实模型兼容性及科学/生产资格继续开放；不授予运行权或晋升。

## 冻结训练准备连接本地训练清单 / TASK-0397

日常只读入口`ml-train.ml_train_prepare_training_manifest`消费已核验的`training_preparation`、显式`parameters`、`value_encoding: finite_float64`和`data_limits`（`max_dataset_bytes`、`max_rows`、`max_cells`），返回可保存的`manifest`、`manifest_sha256`、分区摘要与`replay_request`。项目路径先检查，重放重读来源并用`expected_manifest_sha256`拒绝漂移。无需科研决策包，但准备模式须与当前日常模式一致。

领域读取器`load_ml_training_manifest`保留冻结特征和行顺序，生成有限数值训练/验证矩阵、原行号/行哈希/结构反应分组；测试和其他分区只返回计数，避免进入训练读取结果。已有ML引擎输入检查可验证此版本清单，再沿原路径独占物化。原无版本轻量清单保持支持，显式未知版本拒绝。

这是输入工程接线。清单原CSV及标签来源必须保留；通用物化只复制清单，不打包CSV或支持远端训练。接口不写文件、不加载模型/训练/推理/派发，不解释或证明模型专用参数、实际资源/停止条件、执行真实性或科学资格。下一轮准备返回的完整训练准备对象可直接用于此入口。


## 下一轮候选先检查指定历史任务的身份重叠 / TASK-0390

新增只读ml_train_check_queued_candidates。外层提供project_root、request和该内层对象的request_sha256。request提供当前snapshot/snapshot_sha256、项目内queue_database_path、campaign_id/graph_id/engine_family、明确的queued_rankings历史集，以及match_policy。每个历史项保存原入队返回task的spec对象完整SHA-256（包含enqueued_at）、task_id和原排名snapshot/snapshot_sha256；最多64个唯一任务。

策略明确method_profile_ref="method.ml.queued-identity-check.v1"、identity_columns、excluded_states及source_refs。例如identity_columns=["structure_ref","reaction_ref"]仅适用于这就是原导入完整身份列的情形；若方法、电位或pH区分科学候选，应从原导入就把它们纳入身份，不由筛查补猜。筛查要求当前及历史的全部声明列一致，以目标单位和完整文本键匹配；不按候选ref或池ref推定同一性。可明确排除pending/ready/blocked/dispatched/running，也可按用户意图选择其他状态，没有隐含失败重试或已完成科学通过判断。

工具先准入全部来源路径，重验原排名和提案规格，单次读取指定历史任务集，返回原始retained_proposals、excluded_proposal_ids和逐项匹配任务/状态/来源证据。保留原名次/top_k，不自动补位；全部排除时仍是成功检查，但保留提案为空。保存replay_request可在新源码进程重验，正常任务进度不要求重排原来源。

这是有明确范围的只读建议检查：queue_scope_complete/enqueue_permitted/execution_permitted恒false，不扫描全队列、不预约、不改变原排名/入队政策或保证并发唯一。后续仍由原独立入队操作处理选择和授权。来源须保留，文件和队列非跨源原子，WAL只读连接可协调sidecar；文本身份一致不认证科学等价、来源发行者或真实模型/计算。无安装同步/训练/推理/派发或科学/生产晋升。


## 中断后只读检查候选的整组状态 / TASK-0389

新增ml_train_inspect_vasp_states。提供唯一project_root，将原ml_train_enqueue_vasp_states返回的完整replay_request去掉其project_root作为admission_request，再提供该内层对象的admission_request_sha256。工具重验原排名/模型/数据和固定输入、核对当前整组规格，并在一次队列读取中检查任务及直接依赖；来源必须保留，不重新入队或重做准入。

返回逐状态原记录、当前计数、运行声明、失败原因、依赖状态及下一动作：运行中提示监测原run，失败提示先检查原失败与独立授权再考虑重试，依赖未完成或失败时明确指出，完成时提示收集并审查输出。retryable_by_queue_policy只反映原队列规则，retry_permitted始终false；检查成功与任务成功分别表达，不会因status=ok而把失败任务当作完成。

保存replay_request可在新源码进程继续观察；正常进度使观察摘要变化，但原入队operation_id保持。缺失任务/依赖、规格/来源漂移或损坏数据库会拒绝，且不修复或覆盖。检查不验证输入已发布、实时runner、真实执行或科学资格，也不重试/领取/派发或授予执行权。SQLite只读连接可能协调WAL sidecar；文件与队列不构成跨源原子快照。完整组入队前的中断继续使用原入队重放路径。


## 候选导入可显式排除已有标签 / TASK-0388

原ml_train_import_candidate_predictions的request可增加known_label_exclusion，明确method_profile_ref="method.ml.known-label-exclusion.v1"、strategy="exact_csv_key"、column_pairs（数据集列→候选池列）、max_match_references和source_refs。例如结构/反应/条件分别映射为 {"structure_group":"structure_ref","reaction_group":"reaction_ref","feature":"feature"}；所有列共同组成精确文本键。请把需要区别的电位/pH等条件纳入键，不由工具推定科学等价；"1"与"1.0"不合并。

工具先验证完整冻结数据、模型/评估和整池预测，再比对所有冻结分区；返回v2回执保留整池candidate_scores和每项exclusions的候选/原数据行摘要及键值，benchmark_payload仅包含剩余候选。直接沿原排名/恢复/入队接口消费该回执及其benchmark；全部已知时原排名阻止提案，不回退到已知样本。匹配引用预算超额拒绝；恢复必须保留原来源文件并重新验证。

未选择时保持原v1 JSON/摘要，预测输入文件仍为原v1。导入及排名本身只读，不训练/加载模型/推理，不认证校准或科学/生产资格；本地队列仍仅由原入队操作创建待办，不授予领取/派发权限。文本等值和键选择不证明几何、数值或单位等价。


## 已固定下一轮准备直接约束转存预测评估 / TASK-0387

ml-train新增 `ml_train_evaluate_collected_next_round`：提供唯一project_root，把原下一轮准备的replay_request去掉其project_root作为preparation_request，保留必需的expected_preparation_sha256。prediction_spec提供原转存预测评估的显式模型/预测artifact、训练/评估run、评估profile、来源和读取预算，省去dataset_snapshot、training_profile_ref和metric_names；这些必须由原准备重验后派生。只允许validation，模型artifact_id必须符合准备约定；不接手工误差、替换输入或跳过标志。

入口先准入全部路径，重验原收集输出/队列/更新CSV及分组/预算，再用原评估器核对模型和完整预测文件并重算误差/可选区间，使用原训练评估预览。返回receipt可供原候选预测导入，evaluation_request可直接交原候选排序；保存replay_request后可在新源码进程重验完整来源恢复。来源refs保留准备身份，完整准备与回执同返。

这段操作只读，不加载模型，不训练或推理，不修改队列或授予执行许可。prediction_metrics_recomputed为误差重算，model_execution_verified/uncertainty_calibrated仍false；准备只声明模型输出身份，文件摘要不证明实际训练或发行者。原来源须保留，跨源观察不是原子事务，无科学/生产晋升。原通用入口保持。


## 已完成收集直接更新数据集并验证下一轮 / TASK-0386

原ml-data服务新增 `ml_data_prepare_collected_label_update` 与 `ml_data_materialize_collected_label_update`。准备请求提供显式项目、原冻结base_snapshot、新dataset_id/destination、queue_database_path与round/campaign/graph、完整collected_reactions，以及两个精确按反应request_id配置的映射：reaction_task_bindings选择参与该反应的完成任务，label_splits明确新标签分区。无需手工复制标签行或计算标签摘要。

准备阶段先准入全部路径，重新解析原收集回执并派生标签，使用原ML实现准备CSV/冻结/分组更新，再由原campaign门验证完成任务、run、产物、候选身份和固定输入；返回标明尚未物化的完整准备和摘要，不创建目标CSV。保存返回的replay_request，直接交发布入口：它重验全部来源与完整准备后复用原独占发布，再走原收集反馈检查实际CSV和下一轮计划。返回的feedback_request、plan/plan_sha256可直接交现有下一轮准备入口。

相同请求可复用完整文件或从发布中断恢复，不覆盖同路径不同内容。发布后队列或来源变化可能留下已验证CSV但反馈失败，dataset_materialized=true与feedback_verified=false明确保留这段事实；未知写入状态为null，错误带副作用可能性和重放请求。此流程非跨源事务，不删除现场或修改队列；显式收敛/结构审查仍必需，不生成自动通过，不执行训练、runner、远端或科学/生产晋升。原通用标签更新和反馈入口保持。


## 已发布状态连接完成结果的收集准备 / TASK-0385

新增只读日常入口 `ml-train.ml_train_prepare_published_state_collection`。提供项目内 `candidate-state-inputs.json` 的路径和实际摘要、显式收集来源 `source`、四输入产物ID映射 `input_file_artifact_ids`；不要手填input_binding，工具仅从原固定队列回执派生。原完整历史入队承诺和整组当前规格、原排名/数据/模型文件、显式准备及已发布输入/有序POTCAR来源和两个清单均重新核对。所选任务必须已完成，run与七产物覆盖一致；父任务后续进度不会改写历史承诺。

返回可直接交原VASP收集流程的source、审查上下文与固定source摘要的replay_request。仍需调用方显式提供收敛和结构审查，随后由原bind_state读取实际输出；本入口不生成通过审查、不解析能量、不修复或补写文件/队列。发布证据加入原输入绑定，必须被审查引用，沿能量回执、标签/冻结数据集和下一轮反馈保留；未选新增证据时旧完整JSON/摘要保持。

所有路径限定本地显式项目，清单最大32MiB；源文件/清单/队列规格或完成事实变化即拒绝。此连接只做工程完整性核对，非来源/队列/审查发行者认证、实际执行/赝势资格或科学/生产资格；跨源观察非原子，保留原来源以恢复。不授予执行权、不领取派发，不执行模型/训练/runner/远端。


## 已入队状态任务的固定输入发布 / TASK-0384

新增日常入口 `ml-train.ml_train_publish_vasp_state`。请求提供 `project_root`、`admission_request`（原 `ml_train_enqueue_vasp_states` 完整重放请求，省略内层project_root）、选定 `task_id`、其完整spec摘要 `task_spec_sha256`、显式项目子目录 `workdir` 和有序 `potcar_component_paths`。不接受另传输入回执或跳过来源核对；会重建原计划、核对整组实际入队规格，并仅发布选定未派发状态任务内固定的输入。原入队许可不扩大为执行权，本入口不改变队列。

复用 `vasp_input_publish_daily` 的原字节、来源/目标路径与赝势组件/组合摘要检查和独占发布，另保存 `candidate-state-inputs.json`，绑定完整队列规格、原入队重放来源和日常发布请求。已知对应清单冲突在输入写入前拒绝，同目录不能混用另一状态；相同文件复用，冲突永不覆盖。返回 `binding_sha256` 与固定摘要的 `replay_request`；保留原来源可在新源码进程恢复部分发布。对应清单保存后再次读回所有实际文件和队列，全部核对通过才报告 `queue_binding_verified=true`。

多文件和跨来源观察不具备事务性；错误可留下部分或全部文件，结果保留write_attempted/side_effects_may_have_occurred和重放请求，不能把文件存在视作完整成功。任务已领取、派发、终止或来源变化会拒绝并保留现场。仅本地日常输入发布，无队列状态修改、执行授权/runner、模型训练、真实计算或科学/生产资格；controlled前置拒绝。下一步仍需独立执行授权与运行器连接。

## 固定逐状态计划保存到本地队列 / TASK-0383

新增日常入口 `ml-train.ml_train_enqueue_vasp_states`。请求提供唯一外层 `project_root`，以及 `plan_request`：直接使用 `ml_train_plan_vasp_states` 返回的完整 `replay_request`，省略其中project_root。必须保留expected_plan、expected_plan_sha256、原准备固定摘要、显式状态分配及整组预算；首次入队会重读原来源/父队列并重建完整计划，原持久意图的进展恢复按TASK-0423核对全部输入和精确规格。目标是原准备中已明确的同一项目队列，不能注入单独task specs、票据或跳过授权。

状态任务保持原core规格、完整输入/候选来源、稳定ID、原前置依赖及预算；本次仅将authorization_ref替换为自动生成的本地queue.enqueue-only许可，追加operation_id追溯，原完整计划保存于intent。授权绑定显式整组budget及totals，原core还会逐项检查；父引用和新许可均不授权领取/派发或执行。必须配置仓库外 `CHEM_COMPUTE_EVIDENCE_ROOT`，原项目证据分区内先保存不可覆盖intent及每次授权记录，再修改队列。

全组已知任务冲突在写入前拒绝；逐项写入使用原SQLite事务及唯一键，同请求竞争可重读复用。失败可能留下部分任务和证据：结果保留persistence_attempted、queue_write_attempted、side_effects_may_have_occurred、observed_task_ids和replay_request，admission_complete仍为false。保留原请求和来源后重试会只补缺项，不重置既存任务进度或覆盖冲突；新源码进程同样可以恢复。只有完整组读回且每份spec相等才返回admission_complete=true、完整tasks/tasks_sha256及outcome记录。

这不是整组或跨来源事务；原来源变化、既存spec冲突或证据路径冲突后停止并保留现场。无文件物化、queue领取、模型/训练/运行器/远端、科学或生产资格。controlled在请求处理前拒绝，原单候选入队入口不变。固定输入发布已独立接线；独立执行授权、派发及真实资格仍需后续验收。

## 逐状态固定输入回接完成结果 / TASK-0382

`ml-train.ml_train_plan_collected_next_round` 现在识别逐状态计划生成的任务：每份收集来源必须带原 `input_binding`，已重验完整回执摘要须精确等于任务payload固定的 `prepared_input.receipt_sha256`，后者完整内容自身摘要也须相等。原七产物task/run/范围覆盖校验仍执行；state_ref、structure_identity_ref和父/state派生task ID须相符，准备来源/证据须完整。

同一反应的全部状态必须属于同一个候选准备计划，保留一致的父任务、准备摘要及候选/提案/分数/不确定性/完整预测来源；不把旧未准备任务混入，不允许同一准备结构再造多个状态。原无收集入口 `ml_train_plan_next_round` 不接受新逐状态任务。移除task_kind但保留专属字段、派生ID或计划证据也会拒绝，避免意外回退旧路径。

新返回计划的result_bindings增加 `prepared_state_task_bindings`，记录逐状态对应输入和已观察任务规格摘要；原 `ml_train_prepare_collected_next_round` 会重新核对全部来源和队列，并精确比较保存计划，修改对应证据后重算计划摘要不能绕过。旧四/七文件任务及原通用反馈结果JSON/摘要保持。

只读工程反馈不会入队、领取、派发、训练或执行VASP；相同内容不认证实际执行使用、计划/队列/审核发行者、方法/参考态或科学资格。真实逐状态入队授权/运行器连接、跨源原子快照和科学/生产闭环仍开放。

## 已准备候选的逐状态任务计划 / TASK-0381

日常只读入口 `ml-train.ml_train_plan_vasp_states` 接收唯一外层 `project_root`；内层 `preparation_request` 使用 `ml_train_prepare_vasp_candidate` 返回的完整 `replay_request`，省略其中project_root，必须保留固定expected_preparation_sha256。入口重新核对排名原文件、当前父任务和全部逐结构输入，再由campaign生成原core队列任务规格。

`state_assignments` 以显式state_ref为键，每项包含 `structure_identity_ref` 和 `resource_hints`；必须恰好覆盖准备中的每个结构一次，不从名称推断反应角色或自动合并等价结构。目前每结构仅一个显式状态。每状态资源和独立显式 `resource_budget` 均要求max_cpus/max_nodes/max_gpus/max_walltime_minutes/max_storage_gb。总预算按字段对所有状态合计，上限不是给每状态重复使用；CPU/node/GPU合计采用保守并发资源范围，walltime合计覆盖顺序运行，不表示调度器已强制限制资源或并发。

返回 `plan`、`plan_sha256` 和完整 `replay_request`。计划中task_specs沿用QueueTaskSpec，保留候选/模型/数据来源、每状态完整prepared_input和摘要及父前置依赖，不要求候选提案先完成；task ID由父任务和显式state_ref稳定派生，计划ID另绑定固定准备和完整分配/预算。保存JSON及独立摘要后，直接重放会重新读取原来源、精确比较完整expected_plan及expected_plan_sha256；篡改后只重算哈希也不能替代重派生。编译完成不自动保存计划。

这是任务编译，不会新增/领取队列任务、物化文件、派发、运行模型或训练。原父许可引用仅用于追溯，尤其原候选仅入队许可不等于子状态执行许可；后续入队/派发仍须独立解析操作授权，处理既存身份冲突及时间。生成规格到真实派发、计划输入与收集来源的任务级连接、真实科学及生产资格仍待完成；无跨源原子快照。controlled拒绝此日常入口，原准备/受控工具保持。

## 收集能量核对已准备输入 / TASK-0380

原电化学收集请求可显式添加 `input_binding`（版本 `chem_compute_vasp.collected_input_binding.v1`），包含 `receipt`、独立保留的 `receipt_sha256` 和 `file_artifact_ids`。回执直接来自日常输入准备/发布，输入映射恰好为POSCAR/INCAR/KPOINTS/POTCAR；POSCAR必须沿用原四文件收集映射中的同一artifact ID，其余三项需加入原artifact_bundle，全部声明为同run的rendered_input并带真实收集摘要和大小。来源结构ID、方法profile ID、原子数须匹配保存回执，profile完整版本仍保存在回执中。

source_context在不读取文件字节的前提下校验完整内容上下文，原审核须引用新的context、全部七产物和 `vasp.daily-input-receipt.<receipt_sha256>`；此工具不自动签发通过审核。bind/restore/derive_label会重新推导固定日常回执，比较输入artifact描述与准备内容，并重验收集文件：POSCAR使用原解析同次缓冲区摘要，其余三项有界读取（每项最多128 MiB），不暴露POTCAR字节。所有新增本地路径沿原project边界在领域读取前检查。

原收集反馈/下一轮准备自然重验该绑定，并要求各完成任务覆盖全部七个原产物；旧四文件来源不自动获得输入认证。未选择input_binding时原JSON/审核摘要/回执保持。各文件分次读回，不提供跨文件原子快照。该检查证明收集字节与准备内容一致，不能证明VASP实际使用了这些文件，不认证来源/许可/参考态或科学适用性；无执行、写入、派发或资格晋升。

## 日常回执发布到本地输入 / TASK-0379

原VASP服务新增 `vasp_input_publish_daily`。输入为显式 `project_root`、项目子目录 `workdir`、日常 `receipt` 与独立保留的 `receipt_sha256`、按原policy顺序排列的 `potcar_component_paths`；可直接使用候选准备输出中某一结构的 `render_receipt`/`receipt_sha256`，将前者作为 `receipt`。路径必须为项目内绝对路径，拒绝父级段/链接/源缺失，源和全部输出路径在读取赝势字节前检查。

工具重新推导固定回执、检查当前模式，将原POSCAR/INCAR/KPOINTS/POTCAR.manifest.json字节直接发布，不重新调用任务族默认参数。赝势各组件摘要、有序组合摘要和总字节数必须与回执相符，最大128 MiB，响应/清单不包含赝势字节。清单 `daily-input-publication.json` 保存完整日常回执、源路径、五输入的摘要/大小与范围；先独占发布清单，再发布输入，同内容复用，已知冲突先拒绝。返回 `manifest_sha256` 和 `replay_request`，重放会复核原来源及固定清单摘要，可恢复完整或部分发布；也可从保存清单取同名请求字段，并使用独立保留的清单摘要重放。

本入口仅assist/reproducible，本地显式准备调用不要求研究决策包；controlled拒绝。写尝试后的失败可能留下文件，结果保留 `write_attempted`/`side_effects_may_have_occurred`，不宣称回滚；原来源应保留，未知临时文件不删除。它不领取/修改候选队列、不授予执行权限，不认证赝势许可/来源真实性/方法或几何科学适用性，不提供多文件/断电事务、恶意并发路径隔离或远端/真实计算。逐状态执行子任务及派发连接仍开放。

## 已入队排名候选的逐结构输入准备（TASK-0378）

`ml-train.ml_train_prepare_vasp_candidate` 把已保存候选排名与现有本地队列连接到日常内存渲染。请求提供 `project_root`、`queue_database_path`、`task_id`、当前完整队列记录的 `task_sha256`、已保存排名的 `snapshot` / `snapshot_sha256`，以及 `structure_requests`。后者按候选显式身份角色中的每个结构ID映射一份日常渲染请求，必须恰好覆盖全部结构；每份省略 `execution_mode`，其余字段与 `vasp_input_render_daily` 相同，所有几何/方法/参数/固定标志都显式提供。不能用候选编号代替结构身份，不从引用猜几何或电子态。

入口先检查项目内队列及sidecar路径，复用原排名恢复器检查全部CSV/模型/预测路径并重验原文件，再读取一次当前队列记录。记录须匹配固定摘要、未派发/运行/完成且未被领取；复用campaign提案绑定在内存重建预期spec，与实际队列比较。仅接受已有预测文件导入且声明标签身份角色的排名，不接受仅供给分数的预览绕过结构绑定。

返回 `preparation`、`preparation_sha256` 和可原样重放的 `replay_request`。准备结果包括反应/候选/提案、完整预测来源，以及各结构的原日常渲染回执/摘要；每份自动追加队列任务、候选、排名及队列固定摘要等来源引用。重放请求包含 `expected_preparation_sha256`，每次恢复均重查原文件和当前队列，结构、方法、来源或队列变化后不能复用旧准备摘要。

这是assist/reproducible的只读工程准备：无输入文件物化、队列写入/领取、模型加载/训练、runner或远端执行。WAL读取可能协调sidecar；不改变队列记录。结构和方法仍由调用者声明，身份/摘要不认证来源真实性、几何等价或科学适用性，不晋升不确定性校准/科学或生产资格。当前一个候选队列任务下的多状态输入尚未展开为逐状态执行子任务，文件物化及派发连接仍开放。

## 显式结构的日常内存渲染与恢复（TASK-0377）

`vasp.vasp_input_render_daily` 在 `assist` / `reproducible` 接收 `arguments.request`，由路由注入模式；内层请求省略 `execution_mode`。必须显式提供 `render_id`、`source_refs`、`canonical_structure`、`coordinate_set`、三行 `lattice_vectors_angstrom`、`coordinate_mode`、逐原子 `selective_dynamics_flags`、`method_profile`、非空 `incar_tags`、`kpoints`、`potcar_policy`、完整 `potcar_content_sha256` 和 `potcar_byte_length`。结构/坐标ID、标签/数量、周期性、单位、元素分组/赝势顺序必须一致；拒绝非法数值、缺字段及INCAR换行/分隔符注入。不自动重排原子、变更固定标志或推断科学参数；电荷/自旋/方法摘要仅作追溯，INCAR的实际电子态设置仍由调用者明确提供。

返回 `render_receipt` 和 `receipt_sha256`。回执保存完整显式请求、请求摘要及原生成规则的 POSCAR、INCAR、KPOINTS、POTCAR.manifest.json；不包含POTCAR字节或受控决策manifest。调用者可在其已授权存储中保留回执，并将摘要独立固定。`vasp.vasp_input_restore_daily` 接收 `arguments.receipt` / `arguments.receipt_sha256`，重新验证请求、重渲染文件和比对摘要；恢复必须沿原日常模式，不能以重读复标另一个模式。只改文件及自身哈希、重复/缺文件、来源/参数漂移或一致性替换成另一份回执，均无法通过原固定摘要。

两个入口均只在内存工作，无项目路径、文件读写、执行许可、批准或科学资格；controlled拒绝此入口，继续使用原受控渲染。来源引用和摘要只约束调用者提供内容，不认证来源真实性、方法适用性或实际赝势。当前尚未自动解析队列候选引用到几何，也未连接此回执到输入物化/队列派发；原日常文件工具的安全重试路径独立保留。

## 日常 VASP 输入的安全重试（TASK-0376）

原工具 `vasp.vasp_input_bundle_compile` 在 `write=true` 时保留项目范围检查，并先比较全部计划输入。已有普通文件只有字节完全相同时才复用；内容冲突或链接/目录会拒绝，已有文件不截断。首次生成仍用原任务族/参数，新增文件由core独占发布。预览保持只读。

响应 `publication` 列出本次 `written_files` 和 `reused_files`，`multi_file_atomic=false`；原 `files[*].written` 区分真正新建，`reused` 标记复用。重试须保留原请求和来源，明确源丢失或变化不静默使用旧目标；写后核验发布目录的结构/势文件，POTCAR内容不进入新响应。中断可能留下完整输入，用同请求可继续；工具不删除已有结果或陌生暂存文件。

此处只有单文件完整可见保证，无多文件/断电事务或任意外部修改隔离；发布后执行仍须原输入/授权检查。准备成功不授予计算执行、最终输入批准或科学资格，不自动消费/派发候选队列。

## 将已验证反馈计划用于下一轮输入（TASK-0369）

只读入口 `ml-train.ml_train_prepare_collected_next_round` 接收：

- 唯一外层 `project_root`；`feedback_request` 为 TASK-0368 的完整参数，省略其 `project_root`。
- 保存的 `plan` 和 `plan_sha256`，必须与重新核验收集文件、标签和队列后派生的计划精确一致。
- 原 ML 输入准备规格 `input_request`，省略 `dataset_snapshot` 和 `decision_context`；入口自动绑定计划的更新快照。可省略模式以继承当前日常路由，显式模式必须相同。
- `training_spec` 包含 request_id/model_family/training_profile_ref/metrics、显式 resource_profile/stop_conditions/model_output_contract，以及可选 metric_directions/benchmark_metric_targets/source_refs；不接收 input_preview、metric_results 或 prediction_evaluation。

入口复用冻结数据/分组/特征/目标及原训练预算、停止条件和输出契约检查。
预算按更新后的 train/validation 行数检查，旧预算可能不足。返回
`training_preparation`，包含自动生成的完整 `input_preview`；两者的 `source_refs`
均保留已核验计划编号。准备阶段不生成观测指标或评价证据。

`preparation_sha256` 绑定完整计划、当次队列观察和准备内容。保存返回的
`replay_request`，可在后续源码进程调用同一工具：它会重新读取原文件/队列，并核对
附带的 `expected_preparation_sha256`，拒绝来源、预算或配置漂移。调用方负责保存
JSON；入口不写文件。准备对象可在产生实际指标后进入原评估请求，仍需独立核验
实际预测/评估来源。已有独立输入及旧反馈接口不变。

本项只准备输入，不执行训练、推理、派发或科学资格判定，不提供跨资源原子快照，
也不认证来源发行者。当前源码验收不表示已安装 MCP 副本已更新。

## 从多状态收集文件准备下一轮（TASK-0368）

使用 `ml-train.ml_train_plan_collected_next_round`，提供原反馈参数以及
`collected_reactions` 数组。每项包含完整反应 `request` 和各状态完整
`energy_receipts`。`label_task_bindings` 仍连接候选任务与新增标签输入摘要；
该候选任务必须是该反应的状态来源之一。其他状态可来自同 campaign/graph
中已完成的 VASP 任务，多个新增标签可以复用同一个完成状态。

入口先检查所有项目内 CSV、队列/辅助文件和每个状态的四份原文件路径，
再重解析来源、重算标签并比较新增 CSV 的完整标签摘要。随后在一次既有队列观察中，
逐状态核对任务完成、运行编号和 OUTCAR/vasprun.xml/CONTCAR/POSCAR 的原产物引用。
派生能量编号无需伪装成队列已收集的原产物；缺原产物、错任务/运行或自洽改写目标
都会拒绝。最多 1000 个去重任务，收集与审核上下文仍必须显式提供。

返回计划附逐状态来源记录和稳定摘要，只列出下一轮准备动作。原
`ml_train_plan_next_round` 保留原接口。此入口不写标签、不训练或派发，不认证
收集/审核发行者，也不提供跨资源原子快照、跨 campaign 参考状态或科学资格。
原文件和完整请求/回执需保留，才能在后续源码进程重新验证和恢复。

## 候选结果接回电化学标签（TASK-0367）

独立候选编号要进入 `ml_train_plan_next_round`，需在候选导入请求及预测
JSON 中预先包含相同的 `label_identity_spec`，并将这些列列入 `identity_columns`：

```json
{
  "contract_version": "chem_compute_ml.candidate_label_identity.v1",
  "reaction_column": "reaction_ref",
  "structure_columns": ["reactant_structure_ref", "product_structure_ref"]
}
```

每列是一个标量身份；结构列声明标签所含的完整结构集合。导入不猜列名或别名，
规格随完整回执、排序来源及既有队列恢复。完成反馈会重验数据与标签，再核对任务、
反应和完整结构集合及原分数/标准差；缺映射的导入绑定即使候选编号碰巧同名也拒绝。
通用候选导入可省略映射，但不能进入这个新反馈路径；旧无导入绑定反馈继续原规则。

成功计划附 `candidate_label_identity` 匹配记录，并继续只返回下一轮准备动作。
反馈读取保存的队列绑定，不重新读取历史候选文件；文件恢复核验仍由原导入/排名
恢复负责。这些检查不认证模型、收集发行者、结构等价或科学资格，也不启动训练或派发。

## 原产物的本地文件引用 / TASK-0404

现有逐行评估、候选导入、排序与排名恢复工具，现在接受项目内普通绝对路径，
以及原产物存储返回的本地 `file:` URI。附带这些引用的原入队、轮次评估和队列
检查仍复用同一检查路径；这不增加模型加载或执行权限。工具使用核心解析器取得
与领域读取完全相同的路径，再检查项目范围、父段、文件存在及各级符号链接，
通过后才构造会读文件的领域请求。原引用和产物摘要保持，不作字符串重写。

本地 URI 允许空主机或 `localhost`，支持百分号编码和空格；拒绝远程主机、
凭据、端口、查询、片段、控制字符、跨项目路径及符号链接。CSV 的
`source_path` 仍必须是项目内普通绝对路径。文件名中的 `%`、`#`、`?` 等需
正确编码；TASK-0405已修复原本地存储的新产物/清单引用生成，使用标准库编码。
旧清单保持原对象引用和摘要，原存储按预期哈希可重读/幂等重试；未自动迁移其
可能有歧义的旧引用，也不承诺这些旧引用可直接交给通用URI消费者。
重读仍需保留原来源文件；路径检查不提供并发文件替换防护或跨源原子快照。

验收只使用假模型、合成文件、仓库外临时原存储和本地 SQLite。新源码进程能
恢复排名；入队仅获得原 `queue.enqueue` 权限，不派发 runner，不认证训练、
预测、不确定性校准或科学资格。工程证据见 `TEST-1005` 和任务外部收据。

## Transferred candidate prediction import (TASK-0366)

`ml-train.ml_train_import_candidate_predictions` accepts `project_root` and a
full `MlCandidatePredictionRequest`. It rechecks the original validation
evaluation/model and imports an entire unlabeled candidate CSV pool together with
its transferred prediction/score/standard-deviation JSON. Every prediction must
match the candidate's complete original CSV-row hash. Explicit identity columns,
feature recipe, profiles, units, file hashes and budgets bind the import.

The tool returns `receipt` and a derived `benchmark_payload`. Supply these as
`candidate_predictions` and `benchmark_payload` in the existing ranking request,
alongside the corresponding `evaluation_request`. Ranking refuses substituted
scores. Its saved snapshot rechecks all attached files on recovery; queue proposals
retain each candidate's input identity and source binding through the existing
campaign interface. Every new/embedded source path is checked before domain reads.
The source tool uses `prediction_origin=imported_prediction_file`; inference,
acquisition computation, units and uncertainty calibration remain unverified.
No model is loaded and no installed MCP copy is changed.

## Transferred prediction evaluation (TASK-0365)

`ml-train.ml_train_evaluate_predictions` is a read-only daily tool accepting
`project_root` and a full `MlPredictionEvaluationRequest`. Its frozen CSV
`source_path` must be a plain absolute project-local file path. Both artifact
`uri` values also accept project-local file URIs under the TASK-0404 checks above.
It rechecks the snapshot/groups and opaque model/prediction hashes, joins every
selected validation/test row by its full canonical CSV-row SHA-256, then computes
explicit single-target unweighted `mae`/`rmse`. It never loads a model or runs
training/inference. The JSON contract, budgets and producer limitations are
documented in `docs/execution/INTERFACE_REGISTRY.md` under TASK-0365.

The returned `receipt` can be saved by the caller. A validation receipt may be
attached as `prediction_evaluation` to the existing evaluation-preview request;
its `metric_results` must match exactly. Preview/ranking/recovery then recheck all
attached sources after project path admission. The result marks
`metric_origin=recomputed_supplied_predictions`; no model execution or scientific
qualification is implied. Without an attached receipt, existing caller-supplied
preview metrics and historical ranking replay keep their original behavior.
No installed MCP copy is updated by this source change.

### 显式逐行预测区间（TASK-0372）

同一只读入口可显式提供 `interval_spec`，包含 `nominal_coverage`（严格在0与1之间）、
`max_absolute_coverage_error`（0到1）、`method_profile_ref`、
`uncertainty_profile_ref`、`target_unit` 和非空、不重复的 `source_refs`。
预测文件此时必须声明 `chem_compute_ml.row_predictions.v2`，携带完全相同的
`interval_spec`，并为原每行预测增加有限数值 `lower_bound`、`upper_bound`。
上下界必须有序；不要求点预测位于区间内。未选择时原v1文件与回执形状、哈希不变。

入口沿用完整冻结分区、分组、行哈希、文件哈希与资源上限检查；真实标签只读取冻结
CSV，不接受文件自报标签。闭区间包含真实标签的行数除以完整留出行数，得到边际
覆盖率，同时报告平均/最大区间宽度；绝对覆盖误差按显式容差比较，不隐藏容差。
回执版本为 `chem_compute_ml.prediction_evaluation.v2`，新增 `interval_coverage`；
响应另给 `interval_calibration_evidence`，可供已有回归校准证据接口消费。
恢复、预览和排序继续重读原文件、重算全部内容，拒绝漂移；test分区不能替换
validation预览。方法规则见 `docs/method_profiles/ml_holdout_interval_coverage_v1.yaml`。

这些统计只核对供给区间与冻结标签，不执行校准拟合或模型，不认证单位、生产者、
方法执行、条件覆盖率或统计充分性。候选不确定性仍未校准，不触发训练或下一轮派发。

## Design

Project-owned MCP servers live under `tools/mcp/` so they can be versioned with the repository and copied into each user's Codex MCP directory during setup. The stdio protocol layer uses the official Python `mcp` SDK; Chem Compute code owns only the tool business handlers, wrappers, and installer.

Use `chem_compute_list_tools` with `server="chem-compute"` to discover the project tools exposed by the current profile. The response's `call_with` field identifies the invocation path. Call project tools directly and domain tools through `chem_compute_call_tool`.

When the tool name is unknown, pass `stage` as `modeling`, `prepare`, `submit`, `monitor`, `collect`, or `analyze`. The stage index lists common tools by name and short description. Pass a single `tool` with `detail="full"` for its schema, then reuse that schema for subsequent calls. For queries without `stage`, the default detail remains `summary` in the daily profile and `full` in other profiles.

The daily profile includes `chem_compute_project_adopt` and `chem_compute_project_reconcile` in the `monitor` index. When reconciliation or cancellation returns `task_record_missing`, use its `next_action` to verify and adopt the existing job, then call the indicated `resume_tool`.

Save the returned `schema_version` alongside the result to check for changes without downloading the schema again. Repeat the same server, tool or stage, detail, and execution mode with `if_schema_version` set to that value. When `not_modified` is true, reuse the saved result. Pass `refresh=true` to rebuild discovery after a tool or profile update. The schema token describes the discovery response and carries no execution authorization.

Record a completed SSH submission command with `chem_compute_real_run_record` and `execution_source="ssh_fallback"`. Use the existing `project_lease_path`, the actual command digest, target, remote workdir, resources, dry-run flag, and scheduler receipt. To attach the receipt to an existing prepared task, also supply `project_root` and `task_id`. The router checks the job owner, scheduler workdir, and retained input hashes with read-only probes, then records the SSH source in the task and lease evidence. The scheduler observation and command exit code remain distinct in the record.

Include optional `scp_artifacts` entries with the file name, absolute `local_path` inside the project, and expected `sha256` for files already retrieved for that job. Chem Compute verifies the local bytes and records the project-relative path, digest, and byte count with the existing receipt. Use a fresh evidence `run_id` when adding artifacts after an earlier receipt was written.

Implemented servers:

- `chem-design-kb-mcp`: design KB `DOC_INDEX.yaml` refresh, vector-index refresh, verification, query, slice gate, and bounded original document reading.
- `chem-legacy-reuse-mcp`: old-project search, bounded file reading, legacy anchor lookup, and configured root listing.
- `chem-local-runtime-mcp`: direct controlled calls into registered local Windows tools, wrappers, and Python environments.
- `chem-wsl-runtime-mcp`: direct WSL command, shell, Python, and audited WSL-wrapper execution.
- `chem-remote-cluster-mcp`: SSH-backed remote shell, module, Slurm/PBS scheduler, parsed queue/node/job views, bounded project-tree listing, VASP progress snapshots, Gaussian module/probe/status/tail/submit/cancel/cleanup helpers, log, and profile commands. The call dispatcher also tolerates Codex client-prefixed tool names such as `mcp__chem_remote_cluster.remote_cluster_profile` and the observed concatenated form `mcp__chem_remote_clusterremote_cluster_profile`.
- `chem-remote-transfer-mcp`: scp, sftp, rsync, rclone, checksum, packaging, VASP artifact collection, and Gaussian bundle/output/hash helpers.
- `chem-vaspkit-vtst-mcp`: VASPKIT, VTST script, NEB/postprocess, and VASP post-processing tool entrypoints on WSL or remote backends.
- `chem-authorization-mcp`: authorization ticket, side-effect preview, and execution record helper tools.
- `chem-repair-verify-mcp`: ruff, pytest, compileall, repo-contract, and failure classification helpers.
- `chem-vasp-mcp`: VASP input checks, parser smoke, convergence diagnosis, remote version smoke helpers, a 26-section `vasp_rule_catalog` and `vasp_task_readiness_audit`, plus `vasp_compute_task_audit`, `vasp_task_dependency_dag_check`, `vasp_cost_queue_strategy`, and `vasp_canonical_directory_check` for cross-MCP task-risk aggregation. The audit tools support backend-aware local/remote path semantics, naming policies, explicit parent acceptance, method profiles such as `group_lightweight_final`, optional structure preflight merge, and read-only `backend=remote|ssh` snapshots. It also exposes generic VASP campaign operations through `classify_vasp_campaign`, `prepare_vasp_restart`, `generate_potcar_default`, parameter-reason coverage checks, and NEB endpoint consistency checks.
- `chem-structure-mcp`: ASE/pymatgen/RDKit structure probing, governed structure provider catalog/source-record dry-run, fixture replay, and live provider metadata retrieval, ASE conversion/generation, atomsk, packmol entrypoints, SMILES/PubChem/conformer/QST/reaction-complex helpers, adsorption preflight, and `structure_remote_adsorption_batch_preflight` for read-only remote POSCAR/CONTCAR/POTCAR snapshots.
- `chem-defect-mcp`: defects Python environment probing plus pydefect, shakenbreak, vise, and sxdefectalign entrypoints.
- `chem-electronic-post-mcp`: bader, critic2, lobster, Multiwfn, phonopy, sumo, ifermi, and BoltzTraP2 entrypoints.
- `chem-visualization-mcp`: ASE/matplotlib static rendering plus VESTA entrypoint discovery.
- `chem-gaussian-mcp`: Gaussian input rendering, route/input audit, parameter-reason coverage checks, cclib/text-backed log/fchk parsing, scientific gates, failure diagnosis/recovery, checkpoint/formchk/unfchk/newzmat/cubegen wrappers, and explicit boundary fields.
- `chem-mlip-mcp`: yzw-cluster CPU MLIP prescreen tools for CHGNet, SevenNet, and MatterSim model/weight selection, single-structure score, short relax, batch manifest/run/status/collect, and model-agreement summaries. It does not promote MLIP predictions to final scientific evidence.
- `chem-qc-workflow-mcp`: development QC workbench manifest, next-batch, and lineage helpers; it is not product TaskCenter.
- `chem-reaction-profile-mcp`: reaction-profile energy table, missing-node, and plot-data helpers built from Gaussian gate/energy records.
- `chem-spectroscopy-mcp`: Gaussian frequency parsing, IR broadening, XY export, and experimental peak comparison helpers.
- `chem-method-advisor-mcp`: Gaussian method/route/basis/resource evidence advisor; it does not own final MethodDecision.

These MCP servers are developer tools. They do not own product state, evidence promotion, authorization, or scientific conclusions.

## 日常 VASP 收集结果复核与电化学标签

通过 `chem_compute_list_tools` 指定 `server="vasp"`，发现四个
`vasp_electrochemistry_*` 工具及其完整嵌套 schema；通过
`chem_compute_call_tool` 指定同一 server、tool 和 arguments 调用。
四项只支持 `assist` / `reproducible`，均须显式绝对 `project_root`，
不要求科研决策包；`controlled` 和标签请求中的非空 `decision_context` 拒绝。

| 工具 | arguments 中除 project_root 外的字段 | 返回与用途 |
|---|---|---|
| `vasp_electrochemistry_source_context` | `source: VaspCollectedEnergySource` | 完整声明来源和 `review_context_ref`；只查路径、文件存在及声明合同，不读文件字节、不生成通过审核 |
| `vasp_electrochemistry_bind_state` | `request: VaspCollectedEnergyRequest` | 重解析并返回完整 `receipt` 与 `receipt_sha256` |
| `vasp_electrochemistry_restore_state` | `receipt: VaspCollectedEnergyReceipt` | 重读原文件并重派生全部回执，拒绝来源和派生内容漂移 |
| `vasp_electrochemistry_derive_label` | `request: ElectrochemicalReactionRequest`、`energy_receipts` | 逐回执重验，要求精确状态覆盖、同一能量种类，返回 `label`、`dataset_row` 与 `energy_binding_refs` |

来源声明须提供 task/run/state、原产物清单、四个固定文件到产物 ID 的映射、
原子数、明确能量种类、结构/方法/参考态及校正。两个独立的收敛/结构审核须
通过、无 blocker，且引用完整来源内容摘要；取得摘要本身不表示已通过审核。
自由能、零展宽外推能、无熵能分开选择，不在缺值时互补。

全部嵌套来源目录及 `OUTCAR`、`vasprun.xml`、`CONTCAR`、`POSCAR`
在任何领域读取前统一检查。目录和文件须现存、位于显式外部项目内，无 `..`、
符号链接或 reparse 路径；URI 仅作为来源记录，不会据此抓取远端内容。
保存完整回执 JSON 可在新源码进程恢复，但原文件必须仍可访问；工具不保存
回执或搬运文件，也不宣称路径检查可以对抗恶意并发目录替换。

响应版本为 `chem.compute.vasp.electrochemistry-operation.v1`，只读级别
`P0`，固定不训练、不派发。`readback_attempted` 表示进入领域调用；进入后
失败的 `readback_performed=null` 保留可能部分读取的未知状态，成功为 true，
调用前拒绝或来源摘要工具为 false。

标签行可交给下节既有 ML 冻结接口；标签增量使用已有准备/显式计划哈希物化
接口，再由完成队列反馈生成下一轮准备计划。这里不写数据集、不自动入队或
执行下一轮。调用方清单/审核者权威、实际执行方法、参考态和校正的科学资格
仍未认证。TASK-0363 在当前源码的 SSH/Slurm runner 中补齐了实际大小清单，
可保持严格大小校验；以下协议只完成本地合成验收，真实远端兼容仍未验证。
验收仅使用当前源码协议进程和合成文件；已安装 MCP 未同步。

收集使用固定的 Python 标准库脚本，命令首项为 `python3`，文件名和总字节
预算以独立参数传入；传输配置须允许该命令，有效计算授权也须覆盖完整命令。
旧配置仍可构造并用于其他已授权操作，但仅有 `sha256sum` 权限时收集会拒绝，
不会自动扩权或修改票据。远端须具备 Python 3 和脚本使用的 POSIX 文件接口；
缺失或不支持时会明确失败。本改动不更改提交前暂存校验的 `sha256sum` 协议。

新清单版本为 `chem.compute.remote-artifact-manifest.v1`，每项包含
`filename`、`sha256`、`byte_size`，必须精确覆盖声明文件。每个普通文件从
同一文件描述符无缓冲分块读取，同时计算哈希和实际大小；读取前后核对文件
身份、大小和修改元信息。拒绝链接、目录、FIFO、变化及累计超预算；预算使用
已有 `CollectionPackage.max_transfer_bytes`，为发现增长最多额外读取一个字节。
全部成功后才返回清单，清单非法或缺项不返回部分产物。空日志可真实为零，
VASP 标签所需四文件继续按原规则要求非空。保留原产物 ID、角色和 run 来源；
此处只读清单，不传输文件、不新增存储写入、不证明来源或审核者权威，也不
提供多文件原子快照或防御恶意并发目录替换的保证。

## 已转存 MLIP 弛豫结果的日常只读导入

既有 `vasp_modeling_import_remote_mlip_relaxation` 的 `output_path`
表示已经转存到本地的结果输入文件。路由保留这个路径，不要求它尚不存在，
也不把它改为输出暂存路径；这项固定工具规则不依赖调用方字段或只读注解，
其他写入工具继续执行防覆盖和完整暂存发布保护。

请求可显式提供 `project_root`，也可使用本项目进程的
`CHEM_COMPUTE_PROJECT_ROOT`。`allowed_local_root` 须为项目内现存绝对目录，
`input_path` / `output_path` 均须为该目录内现存普通文件，允许相对此目录的
文件名；目录和路径不得含 `..`、符号链接或 reparse。两个路径在任何结构
读取前全部检查，且输入和结果路径须不同。声明结构的内容哈希会用已有规范
构造函数复算核对，随后沿用原结构/模型/原子数与文件回读校验。

该入口只导入合成验收或另行已转存的文件，不连接摘要中的远端路径，不调用
模型、运行器或 VASP，也不写入或保存结果文件。原文件字节及修改时间保留。
普通模式无需科研决策包，controlled 保留既有权限要求；模型摘要、权重来源
和科学收敛仍为外部声明，结果上限为工程验证，不等于真实训练或科学资格。

## 日常 ML 数据集冻结与复核

通过 `chem_compute_list_tools` 指定 `server="ml-data"`，可发现
`ml_data_freeze_dataset` 和 `ml_data_validate_snapshot` 的完整请求契约。
两者读取显式项目中的本地 CSV，普通 `assist` / `reproducible` 模式
不要求科研决策包，不执行训练，也不写文件。

通过 `chem_compute_call_tool` 指定相同 server 和相应 tool。冻结的
`arguments` 包含绝对 `project_root` 及 `request: DatasetFreezeRequest`：
提供 `dataset_id`、绝对 `source_path`、`source_refs`、显式 `split_strategy`
和 `feature_recipe`；结构/反应分组放在 `split_strategy.group_columns`，
每列分别禁止跨训练/验证/测试分区。电化学目标还须提供显式
`electrochemical_policy` 和版本化标签导出列，沿用状态/结构/参考态/来源/
证据与内容哈希校验。

电化学数据若需按各个结构隔离，应显式设置
`group_columns=["reaction_edge_ref", "structure_identity_refs"]`。
结构引用列使用已通过标签来源校验的每个成员分组；两条反应只要共享任意
结构，就必须留在同一分区。列表顺序、JSON 空白或其他成员不同不能绕过。
同一分区内允许多条反应共享结构；不会自动重分区、增加分组列或推断相似
结构。只选反应列表示仅按反应隔离，不能据此宣称结构隔离。

选用上述结构列的新快照还记录版本化检查
`electrochemical_structure_members_not_cross_split.v1`。以前按整段文本检查的
快照须显式重新冻结；复核不静默升级旧记录，训练评估预览和标签增量沿用
同一重验路径。普通非电化学数据的同名列继续按显式标量 ID 解释，不自动
解析任意 JSON 形状。检查只覆盖调用方提供的结构引用，无法识别用不同 ID
表示的同一结构或未声明的结构族。

成功返回 `snapshot`、完整快照的 `snapshot_sha256` 和实际 `split_spec`。
调用方可保存返回 JSON；复核时传入原项目范围和 `snapshot`，工具重读
CSV 并比较完整快照，拒绝内容、分组或来源漂移。原 CSV 必须仍存在；
文件搬迁需要显式重新冻结。源文件必须在项目内，使用绝对路径，不含
`..` 或符号链接。工具返回结构化拒绝，不自动修复数据或保存快照，
不认证原始计算文件真实性或授予科学资格。

源码路由和隔离 stdio 已验收；未同步已安装 MCP。队列反馈入口见下文。

## 日常标签更新准备与恢复写入

同一 `ml-data` server 新增 `ml_data_prepare_label_update` 和
`ml_data_materialize_label_update`，只支持 assist/reproducible。
通过通用发现/调用获取完整嵌套 schema，无需科研审批。

准备参数为绝对 `project_root` 与 `request: MlDatasetUpdateRequest`：
包含完整 `base_snapshot`、经版本化导出得到的 `new_rows`、新 `dataset_id`、
项目内绝对 `destination` 和新增 `source_refs`。工具先检查全部路径，再复核
父 CSV、标签来源/参考态/分组，返回完整 `plan` 与 `plan_sha256`。准备不创建
目录或文件；调用方自行保存完整 JSON 和哈希。一个快照的多个 source ref
可以指向同一份 CSV。

物化必须传入相同 `project_root`、保存的完整 `plan` 和明确的
`expected_plan_sha256`。先检查请求和回执中的所有路径、核验计划哈希，再从
父 CSV 重派生全部内容和预期回执。目标及其父路径拒绝符号链接/reparse、
相对路径、`..`、项目外路径或目录目标。不存在目标通过 core 完整暂存/独占
发布产生 CSV（可能创建父目录）；已有普通文件只有逐字节相同且完整回执
复核通过时才可恢复，不改写。不同内容、部分文件或身份漂移拒绝，不覆盖、
删除或扫描未知文件。文件系统须支持同目录硬链接，无复制/覆盖降级。

响应为 `chem.compute.ml.label-update-operation.v1`。准备返回计划；成功物化
返回 `dataset_update`（可直接供下一节反馈工具消费）、原 `plan_sha256` 和
`publication_status="complete_content_verified"`。`materialization_attempted`
表示已进入领域物化调用，不能据此判断本次是否新建了文件。因此调用前的拒绝
或只读准备报告 `side_effects_executed=false`，进入物化后该值为 `null`，
`side_effect_level="P1_local_write"`；不推测新建/复用次数。

物化错误返回结构化拒绝与 `publication_status="not_verified"`，文件可能已完整
发布。用原计划/哈希重试会重新核验，不能先删除目标。单文件完整可见性不等于
跨 CSV/队列事务或断电持久性；路径检查也不宣称对抗恶意并发目录替换。
工具固定不训练、不收集、不派发下一轮、不认证原始计算产物或科学资格。
源码新进程已验收，已安装副本未同步。

## 日常 ML 输入与评估预览

通过 `chem_compute_list_tools` 指定 `server="ml-train"`，可发现
`ml_train_prepare_inputs` 与 `ml_train_evaluation_preview`。经通用
`chem_compute_call_tool` 调用，参数都为绝对 `project_root` 和完整
`request` JSON，公开 schema 提供各层字段定义；固定只读，不保存预览。

输入准备消费上一步的 `snapshot`，并提供任务类型、显式方法配置引用及
SHA-256、目标/特征/分区、benchmark 引用和来源。新请求省略
`execution_mode` 时沿用路由的 assist/reproducible；显式模式须与路由一致。
无需科研决策包或单一结构对象，嵌套 `decision_context` 拒绝。

评估预览消费原样返回的 `preview` 作为 `request.input_preview`，同时
提供模型类型、训练配置、指标、预算、停止条件与输出契约。它重读原 CSV，
复核冻结内容/分组/配方并检查实际分区行数和预算；路径范围检查发生在
模型解析读取文件前。预览必须保留原模式，缺模式的旧对象按 controlled
解释，不自动降级。两项新入口仅支持日常模式，受控域 API 保留原有边界。

响应为 `chem.compute.ml.preview-operation.v1`，返回 `preview` 与其完整
`preview_sha256`；评估响应标记 `metric_origin="caller_supplied_preview"`。
这些指标由调用者提供，工具没有拟合、预测或执行模型评估；训练和评估执行
标志固定为 false，资格上限仍为 fixture_validated_only。它可用于准备和
恢复下一步的 JSON 输入，不证明已产生模型权重、科学结果或生产可用能力。

## 日常候选排序与历史 JSON 恢复

同一 `ml-train` server 提供 `ml_train_rank_candidates`。参数为绝对
`project_root`、完整 `evaluation_request` 和排序 `request`。前者使用上节
评估请求的同一格式，工具先检查路径、重读冻结数据并核对分组与预算，再
派生评估预览；后者复用 `MlActiveLearningBridgeRequest` 的候选池、评分、
选择准则、top_k 和来源字段，但不接受自行传入 `training_preview`。
候选 benchmark 的 metrics 必须与派生评估指标一致，布尔值拒绝。

排序按显式评分字段和既有并列规则生成候选提案，保留数据集内容/完整快照、
特征配方、模型预览、训练配置/评估身份、来源及不确定性。响应使用
`chem.compute.ml.ranking-operation.v1`，返回 `snapshot` 和完整
`snapshot_sha256`；snapshot 复用既有归档的 request/bridge 内容。
`prediction_origin="caller_supplied_preview"` 明确评分和不确定性来自调用者，
工具不执行训练、预测、采集函数计算、文件保存或任务入队。

`ml_train_validate_ranking` 接收相同项目范围、原 `snapshot` 与
`snapshot_sha256`，先校验哈希，再从保存请求重算完整排序并比较提案/来源。
附带逐行预测评估或候选导入回执时，恢复会先检查包括本地文件 URI 在内的
全部项目引用，再重读原 CSV、模型和预测文件；原文件移除后恢复失败。
未附带这些回执的历史调用者预览保留原离线重放行为，返回
`dataset_revalidated=false`。两种路径都不认证模型执行或评分真实性。

## 收集能量的结构文件一致性（TASK-0375）

已有VASP能量绑定/恢复/派生标签入口，以及ML收集反馈和下一轮准备入口，
现在都会沿原重解析路径核对输入POSCAR与输出CONTCAR的显式标签组顺序和
各组原子数。总原子数相同但元素标签、分组顺序或组内数量不同会被阻止；
文件哈希一致或外部审核为PASS也不能绕过文件内部矛盾。

保持原能量接口和v2回执格式。合法原文件的完整回执与摘要保持不变；
过去基于矛盾结构生成的回执会在恢复时拒绝。原先仅按总数检查通过，
不代表现在重新核验也应通过。错误原因会出现在原解析门的blockers中。

比较按官方的两字符标签截断规则进行；保留重复名称的独立组，允许零原子组，
要求所有计数非负且总数为正。坐标、晶格和坐标模式可以在正常弛豫后变化，
不以相等作为条件。仍只支持现有显式名称格式，不从缺失名称猜测元素。
文件标签只是声明，实际元素由POTCAR决定；这项检查不验证赝势、同元素原子
映射、键合、物理合理性或科学收敛，也不执行计算或授予科学资格。

## 日常候选本地入队与中断恢复（TASK-0374）

同一 `ml-train` server 新增 `ml_train_enqueue_candidate`，经通用
`chem_compute_call_tool` 在 assist/reproducible 模式明确调用。它完整重验
原排名请求与当前文件，按保存摘要精确选择一个候选，写入项目本地 SQLite
队列。原只读排序及历史恢复接口保持原语义。

| 字段 | 内容 |
|---|---|
| `project_root` | 既存计算项目的绝对目录，必须在源码仓库外 |
| `ranking_request` | 原排名工具的完整 `request` 和 `evaluation_request`，不再嵌套 `project_root` |
| `snapshot_sha256` | 原排名响应的完整快照摘要，重算结果必须一致 |
| `proposal_id` | 排名提案中明确选择的一个编号 |
| `queue_database_path` | 项目内绝对 `.sqlite`、`.sqlite3` 或 `.db` 路径，可创建新库或复用已验证队列 |
| `campaign_id`、`graph_id` | 明确的 campaign 与 graph 身份 |
| `engine_family` | `vasp`、`gaussian`、`md` 或 `ml`，只绑定待处理任务 |
| `runner_profile_ref` | 预定执行配置引用，本次不执行或认证该配置 |
| `resource_hints` | 显式正整数 `max_cpus`、`max_walltime_minutes`；可选非负整数 `max_nodes`、`max_gpus` 和有限非负数 `max_storage_gb` |

运行进程必须设置 `CHEM_COMPUTE_EVIDENCE_ROOT`，指向源码仓库外既存目录；
工具沿用已有按项目划分的证据路径。请求不接受票据、跳过授权开关或研究决策包。
明确的本地工具调用自动产生仅含 `queue.enqueue` 的短期内部许可，使用严格
队列授权检查；它不包含 `queue.dispatch` 或 `runner.dispatch`。持久写入队列前，
先以不覆盖方式保存完整操作意图、票据、既有授权评估和实现源码摘要；成功后
保存任务读回结果及其摘要。队列通用 `decision_package_ref` 的引用类型使用
`operation_request` 指向操作意图，不把它解释为科研决策。

入口在写入前检查数据库及 journal/WAL/SHM 路径，拒绝越界、链接、无效或
不相关的既存 SQLite；数据库缺失时也拒绝遗留辅助文件。完整文件来源、模型、
预测、候选身份和排名摘要漂移均拒绝。同候选已入队时，任务身份、预算、
执行配置和原请求必须一致；冲突记录或证据不覆盖。首次建库的表和版本标记
在同一事务发布，并发读取仅做短时有限重试。

响应使用 `chem.compute.ml.queue-admission.v1`，返回稳定 `operation_id`、
完整 `replay_request`、任务及摘要、证据路径和 `queue_record_verified`。
保存响应中的 `replay_request`，在相同项目/文件/模式下原样重放可恢复同一任务；
返回前中断时也可重试原请求。每次重放重新检查来源并保存本次评估，不重置任务状态。
文件证据与队列不是跨资源事务；写入尝试后失败可能留下完整证据或已入队任务，
响应会保留尝试标志，并以 `side_effects_executed=null` 表示不能断言没有写入。
检查已有结果并重试，不能据失败响应删除数据库或证据。

入队只是可恢复的本地准备，不代表已有最终引擎输入、持续执行许可或科学资格。
响应固定 `runner_dispatch_permitted=false`，不运行训练、推理、采集函数或真实
runner，不认证候选不确定性校准、模型执行、票据发行权威或生产可用性。
后续执行仍需独立有效操作授权和执行器检查；本项只验收当前源码及合成数据。

## 完成候选反馈与下一轮准备

同一 `ml-train` server 提供只读的 `ml_train_plan_next_round`。通过通用
`chem_compute_call_tool` 在 assist/reproducible 模式调用，`arguments` 必须
包含以下字段：

| 字段 | 内容 |
|---|---|
| `project_root` | 既存计算项目的绝对目录，不是源仓库 |
| `queue_database_path` | 项目内既存本地 SQLite 队列绝对路径 |
| `round_id`、`campaign_id`、`graph_id` | 明确的轮次与原队列 campaign/graph 身份 |
| `dataset_update` | 已物化增量数据集的完整 `MlDatasetUpdateReceipt` JSON |
| `label_task_bindings` | 已有任务编号到新增标签 `input_sha256` 的映射，1..1000 项 |

入口先检查父、子快照绑定的全部 CSV 路径和队列库/辅助文件路径，拒绝项目外、
相对路径、`..`、符号链接与缺失文件，再重新冻结两份 CSV 并比对完整回执。
多个 source ref 可以指向同一 CSV；每个快照只允许一个实际 CSV 路径。
从既有数据库的同一只读事务读取任务，复核实际完成状态、run、候选结构/反应、
收集证据及父数据集/分组/配方来源；请求不能提供队列记录或领域校验器。
日常模式不要求科研审批，受控流程不在此入口降级。

响应为 `chem.compute.ml.feedback-operation.v1`，包含 `plan`、完整
`plan_sha256`、队列记录/观察集合哈希与 `dataset_revalidated=true`。相同文件和
队列事实可在新源码进程重新构建相同结果；当前文件或队列身份漂移会重新检查。
计划保留数据更新/快照哈希、task/run/candidate/label/evidence 来源和下一步准备动作。
它不追加 CSV、保存计划、拟合/评估模型或派发下一轮，也不认证原始产物或授予科学资格。
SQLite 使用 mode=ro/query_only，不初始化数据库；WAL 模式仍可能协调本地辅助文件，
不能把它解释为活动文件系统完全不可变。只验证了源码/合成 fixture 与 stdio，未同步安装副本。
新排序成功时则为 true。两入口要求预览模式与当前日常路由一致，不降级
受控对象。缺不确定性的排序会返回带 blockers 的可重放记录，不生成提案。

JSON 重放与 SQLite 归档使用相同内容校验，不引入第二套存储。所有结果
仍为工程预览，不证明模型权重、校准、科学资格或生产成熟度。

完成候选反馈的领域接口要求可信应用适配器显式传入
`dataset_update_validator=validate_ml_dataset_update_receipt`。该 ML 校验器
重读父、子 CSV 并比较完整快照与标签来源；只比文件/回执哈希不足以生成
下一轮计划。campaign 继续依据实际 queue completion、run、候选和已收集
证据生成准备计划；缺校验器或校验器改写回执会拒绝。该 Python 依赖不能
由 JSON 参数指定，反馈 MCP 入口仍待接入；没有自动训练或派发下一轮。

## Research entry and continuation

`chem_compute_research_orchestrate` accepts the question, characterization, materials,
and allowed resources. Recognized connected routes generate project-tool steps;
other routes return candidate methods, assumptions, expected outputs, and the
explicit `execution_route_unavailable` boundary. A route candidate is not a final
method choice or proof that the backend is ready.

When caller-supplied `steps` are absent, the persisted plan also contains
read-only `planning_steps`. These nodes expose question identification,
characterization review, candidate-route review, input readiness, and the
ResearchDecision/authorization gate. They have `execution_ready=false` and are
never dispatched; only the separate `steps` collection can reach a project tool.

Every non-executed response exposes the same top-level planning metadata:
`plan_id` and `planning_status` identify the persisted plan,
`execution_skipped_reason` distinguishes `preview_only`, `needs_information`,
and `blocked`, and `next_action` explains what the caller can do next. Blocked
continuation and persistence failures also expose `failure_reason`,
`needs_user_intervention`, `current_stage`, `waiting_stages`, `failed_steps`,
`skipped_steps`, `qualification_ceiling`, and an explicit `resume_token=null`;
these fields describe the safe boundary and never authorize replay. When
`needs_information` is returned, `information_requests` remains the source of
the missing-input reason codes; `clarification_requests` adds user-answerable
questions, answer shapes, and the planning stages they unblock. No project tool
is called and no `resume_token` is issued.

Use `chem_compute_research_replan` with the saved `parent_plan_id` and one answer
for every `clarification_requests[].request_id`. The handler validates the parent
plan integrity, rejects unknown, duplicate, missing, or type-mismatched answers,
and writes a new deterministic plan with `parent_plan_id` lineage while leaving
the parent untouched. A material/structure-source answer can populate the new
plan's explicit `materials`; other answers remain user clarification context and
cannot directly create scientific decisions or parameters. This entry is
non-executing, never issues a `resume_token`, and rejects `execute=true`.

Preview (`execute=false`) and execution use the same logical plan ID. Plans and
compact continuation receipts are derived project-local records, not compute
authorization or the authoritative task database. The entry resolves a project
root from the explicit arguments/resource scope, falling back to
`CHEM_COMPUTE_PROJECT_ROOT`; contradictory explicit roots are rejected. Real
execution still requires a nonempty declared resource scope and the existing
operation-level checks and external evidence root.

Before any project tool runs, the plan and an `executing` marker must be saved.
Save errors are returned in `plan_persistence`; a failed preview can still show
the plan but is marked unrecoverable. Repeating an executed plan returns its
saved waiting/completed state without replay. After a crash or a failed final
save, reconcile existing jobs before attempting further execution.

Use `chem_compute_research_continue` with the project root, plan ID and current
`resume_token` from a waiting receipt. Continuation holds a per-plan process lock,
checks the current waiting stage, preserves prerequisites, and rotates the token
on each new wait. A stale/empty token or terminal receipt cannot replay work.
`execute=false` reads the waiting state without invoking tools or consuming the
token. Redacted execution context must be resolved from the external task
authority before execution; `[redacted]` is never a usable remote path.

Independent material branches proceed during the same call while other branches
wait. `waiting_stages` lists all outstanding monitors, while `current_stage`
retains the first for compatibility with earlier single-wait receipts. A later
continuation re-observes each waiting monitor, collects/analyzes only newly
completed branches, and retains completed branches. Join steps wait for every
prerequisite. This uses the existing tool dependency graph and does not add a
second scheduler or expand resource budgets.

For persistent batches, initialize each exact registered recipe with
`execution_backend="queue"`, `execute=true`, `dispatch_limit=0`. This only saves
the execution context and enqueues stages; it runs no stage adapter. Then pass
the returned `plan_ids` to `chem_compute_project_workflow` with `action="create"`,
an explicit `workflow_id`, `max_seconds`, and `max_concurrent_plans` (default 6,
maximum 6), followed by `action="start"`. A workflow accepts up to 2000 exact
plans and calls the existing `chem_compute_research_continue` once per plan per
poll with the latest persisted token. It reuses completed stages and submission
receipts after restart, isolates one failed plan, and returns active plan IDs,
service heartbeat, stage progress time, wait reasons and descendant process
observations separately. The worker host must remain running.

Alternatively, pass `recipe_batch={"recipe_id": "...", "shared_inputs": {...},
"items": [{...}, ...]}` to `action="create"`. Each item supplies the differing
recipe input values and overrides the shared inputs. Creation validates and saves
the exact list; the detached worker initializes each native queued research plan
before advancing its stages. This permits an explicit surface/species list to be
handed over without first issuing a separate orchestration call for every item.

`pause_submissions` prevents future submit stages. `pause_local` prevents future
local process stages and lets active stages drain; it reports that no active
process was interrupted. `resume` clears those pauses and restarts a stopped
worker within the saved deadline. `stop` stops further progression while cluster
jobs continue. On POSIX, `stop_local` pauses further local stages and sends
SIGTERM only to verified local worker script descendants. It verifies UID,
the batch worker command and directory, exact registered child script paths,
ancestry and process start identity before each signal, returning per-process
results. Windows reports unsupported. Use `chem_compute_project_cancel` with an exact `tasks` list
of `task_id` and `job_id` for cluster cancellation; `only_pending=true` skips
running jobs and returns a per-item result. Each item retains its project lease,
owner, path and task identity checks.

Screening recipes accept optional `local_mlip` with the same weights, interpreter
and optimizer configuration as the individual screening tool. Candidate lifecycle
recipes retain `jobsub`, `expected_input_identity`, `remote_input_sources`,
`adsorption_scientific_policy` and `adsorption_scientific_review` through prepare
and submit. Scientific parameter choices remain explicit project inputs.

For a complete adsorption batch, use
`recipe_id="vasp.adsorption-screening-lifecycle.v1"`. Its inputs are `group`,
`models`, `relaxation`, `selection`, and `execution`. In `recipe_batch`, share
the explicit model configurations, optimizer limits and selection settings;
provide each surface/species comparison group and task execution settings in
`items`. The recipe scores the same candidates with 2–8 models, selects by
within-group consensus rank, relaxes the retained candidates with each model,
then rescores every optimized final structure with every model. It selects one
final candidate and enters the existing VASP prepare/submit/monitor/collect/
parse/qualify stages. The merged optimized set is limited to 128 structures.
Each completed stage retains a hash-bound checkpoint under the configured
`CHEM_COMPUTE_EVIDENCE_ROOT`; queue receipts link those checkpoints across restarts.
`execution.frozen_input_template` may specify a version plus `INCAR` and
`KPOINTS` entries containing absolute `path` and `sha256` fields. Those template
bytes are retained while the selected optimized geometry supplies `POSCAR`.

## Canonical Discovery and Invocation Contracts

Current repository source exposes one developer-MCP contract across direct SDK calls and the `chem-compute` router:

- `chem_mcp_shared.ToolSpec` is the single tool specification owner. Direct `tools/list` publishes each tool's real strict `inputSchema`, optional `outputSchema`, SDK annotations, examples, defaults, canonical name, and every accepted compatibility alias. Compatibility aliases remain accepted but are explicitly marked `deprecated`; discovery publishes each canonical tool only once.
- Router discovery uses `contract_version=chem.mcp.discovery.v1`. Router call results use `contract_version=chem.mcp.invocation.v1` and separate transport/invocation success (`call_status`) from the handler's business result (`result_status`). Direct SDK success and domain `BLOCK` payloads remain official SDK `structuredContent` with `isError=false`; a handler-returned policy or scientific `BLOCK` is not rewritten as a protocol failure.
- Unknown tools, schema failures, and sanitized handler exceptions use `chem.mcp.error.v1`. Direct SDK invocation errors set `isError=true` and include `structuredContent`; handler exception text and tracebacks are not returned. Invalid arguments are rejected against the published Draft 2020-12 JSON Schema before the handler executes.

These contracts describe current-source developer-tool discovery and invocation only. They are not transport receipts, durable campaign state, compute authorization, scientific qualification, claim release, or capability-promotion authority. Installed copies and live Codex processes may remain stale until a later explicitly verified sync and restart.

## Coherent Slurm/VASP Monitor Observation

Current repository source exposes `remote_vasp_monitor_snapshot` on `remote-cluster` with the output contract `chem_compute_core.monitor_snapshot.v1`.

- One client `observed_at` and one transport receipt bind queue, physical nodes/partitions, `scontrol`, `sacct`, bounded VASP progress/log observations, optional-file outcomes, and monitor-only numeric NEB image discovery.
- Jobs use `lookup_by_job` and `errors_by_job`; nodes expose named allocated/idle/other/total CPU fields and exact full-node-idle evidence. Repeated OMP/KMP warnings and the existing VASP runtime-fatal vocabulary are counted with at most three samples plus source references.
- `job_ids` and `workdirs` must be unique non-empty strings and are capped at 64 and 32 entries respectively. Remote stdout remains bytes until frame offsets are consumed; tails have line and byte caps, progress objects have a deterministic byte ceiling, and optional missing files report `exists=false` without turning the whole snapshot into a failed call.
- `chem_compute_real_run_status(engine="vasp")` delegates exactly once and projects its compatibility `scheduler` and `progress` fields from that same snapshot. Old `scheduler_arguments.fixture_stdout` or `progress_arguments.fixture_stdout` values are not convertible to the framed snapshot; such calls fail closed unless `snapshot_arguments.fixture_stdout` is supplied.

This is a coherent observation, not a transactional Slurm database snapshot. It cannot authorize execution, submit work, establish durable campaign state, parse per-image energy/force/convergence or magnetism, qualify science, release claims, or promote capability. Installed-copy and live-cluster parity remain a separate authorized validation step.

## Detached VASP Monitor and Codex Follow-up

`chem_compute_background_monitor` starts a bounded local worker. The default `monitor_kind="vasp"` retains the existing read-only VASP/Slurm behavior and requires remote paths under `remote_root`. `monitor_kind="slurm"` observes exact Slurm allocation IDs for any calculation engine, uses `scontrol`/`sacct`, and does not read remote calculation files. It requires a project root, configured target, explicit ordinary job IDs or array-child IDs, and a bound Codex thread; array parent IDs and heterogeneous job IDs are not supported. State and immutable evidence are written under the configured external `CHEM_COMPUTE_EVIDENCE_ROOT`.

`poll_seconds` controls silent sampling and defaults to 60 (bounded to 15..3600); `max_seconds` defaults to 86400 and is bounded to seven days. For the `slurm` mode, the default `wake_on` includes job terminal states, monitoring failures, and budget expiry. VASP mode keeps its existing event defaults. Use `wake_on: []` only when event recording without automatic wakeup is intended. After a successful `chem_compute_project_submit`, the daily workflow registers an eligible confirmed Slurm job against the task record and returns its `monitor_id`; registration failures do not undo or repeat submission. Native arrays register exact child IDs through the same function, and direct `chem_compute_real_run_submit` calls can use that registration function. For direct domain or shell submission paths, the caller must explicitly start the monitor after capturing the exact job ID.

The Agent chooses a notification profile once from the task and monitoring intent; it does not present a user mode menu or change policy because of an individual sample. Wake messages lead with readable Chinese status and next steps, then retain IDs and tool references. `status.latest_snapshot_ref` can be passed directly as `snapshot_ref` to `action="snapshot"`; references returned by `events` select hash-verified event snapshots. Routine checks remain silent according to the effective profile and debounce policy.

```json
{
  "action": "start",
  "monitor_kind": "slurm",
  "project_root": "/path/to/local/project",
  "target": "yzw-cluster",
  "job_ids": ["41544"],
  "poll_seconds": 60,
  "max_seconds": 86400,
  "task_ref": "/path/to/project/task-record.json",
  "codex_thread_id": "<current thread; SDK calls derive this from request metadata>"
}
```

The caller should retain the returned `monitor_id`; repeat start for the same project, target, job ID set, and thread reuses that registration. A `queued` receipt means the queue command succeeded, while a `resume_warning` means automatic resume was not confirmed by that command. Definite delivery failures receive up to three counted attempts during a short terminal-delivery window; an uncertain timeout is not retried automatically to avoid duplicate messages. Budget expiry means monitoring ended while some jobs may still be active, not that those jobs finished.

SDK calls resolve the thread from the current MCP `RequestContext`/`_meta` host metadata on every request. A missing host identifier prevents automatic wakeup; a conflicting explicit `codex_thread_id` is rejected. Process environment IDs are not used as the identity of a shared SDK request. Durable `state.json`, `registry.jsonl`, and `heartbeat.json` files support restart recovery: MCP startup scans active registrations under the configured evidence root and restarts dead workers, while `action="recover"` or `action="recover_all"` can request the same scan explicitly. Recovery retains the original deadline and source fingerprint; a code change may therefore report a blocked monitor instead of silently continuing under new code.

In `slurm` mode, one event is emitted per confirmed exact allocation terminal state. Multiple jobs can be watched together; Codex is woken as terminal events are observed, and the remaining IDs continue to be monitored. Current active controller state takes precedence over stale accounting terminal rows. Accounting delay or a missing job is not treated as completion. `COMPLETED` is scheduler evidence only; terminal events never claim scientific success. The wake message includes the target, job IDs, task-record reference, and evidence path so the same conversation can verify state and continue the original task. The monitor never submits, cancels, restarts, collects, or writes to remote calculation directories.

VASP mode retains fatal-marker, stalled-progress, ambiguous nested-candidate, walltime-risk, and optional scientific profile events. It observes VASP snapshots only; Gaussian, MD, ML, and other parser-specific progress checks are not part of the generic Slurm mode.

### Intact adsorbate identity profile

For a selected adsorption relaxation, `start` may include `scientific_profile` with the versioned `vasp.intact-adsorbate-identity` profile. The calling Agent must bind the declared adsorbate atom indices/elements to the exact input POSCAR, list every molecular connection required to retain the declared species, give each connection's evidence-backed maximum distance, and include scoped evidence references. These are task-specific criteria, not universal VASP or chemistry defaults. If the atom map, allowed chemistry, or criterion cannot be sourced from the project intent and reviewed evidence, do not invent one; start without the science profile or ask for the missing decision.

```json
{
  "profile_id": "vasp.intact-adsorbate-identity",
  "profile_version": "1.0.0",
  "task_intent": "This free-energy node must remain the intact adsorbed molecule.",
  "workdir": "/home/gengzi/yzw/zzh/project/adsorbate/relax",
  "adsorbate_atoms": [
    {"index": 18, "element": "N"},
    {"index": 19, "element": "O"},
    {"index": 20, "element": "O"},
    {"index": 21, "element": "H"}
  ],
  "required_bonds": [
    {"atom_i": 18, "atom_j": 19, "max_distance_angstrom": 1.55, "evidence_ref": "target-species"},
    {"atom_i": 18, "atom_j": 20, "max_distance_angstrom": 1.55, "evidence_ref": "target-species"},
    {"atom_i": 20, "atom_j": 21, "max_distance_angstrom": 1.25, "evidence_ref": "target-species"}
  ],
  "confirm_observations": 2,
  "evidence_refs": [
    {
      "evidence_id": "target-species",
      "evidence_kind": "user_intent",
      "citation": "Selected species and atom mapping from the reviewed reaction-state record.",
      "scope": "This adsorption free-energy node and this atom ordering.",
      "version_or_date": "reviewed-2026-11-08"
    }
  ]
}
```

The monitor reads the input `POSCAR` and latest `CONTCAR` as a bounded stable pair (64 KiB per file), binds the input structure hash, checks atom order/composition, and evaluates the declared required-bond distances with periodic minimum-image distances. A changed independent geometry that first crosses a criterion emits `scientific_identity_suspect`; if the violation persists for the configured number of distinct geometries, it emits `scientific_identity_violation_persistent`. Missing, truncated, changed-input, unmapped, malformed, or unparsable evidence is `unknown` and emits `scientific_monitor_unavailable` when actionable, never an intact pass. The full bounded POSCAR/CONTCAR text, hashes, criteria, evidence citations, distances, and classification are retained in the immutable event snapshot.

This profile only classifies and wakes the Agent. It does not decide that a species is chemically dissociated from one distance alone, cancel or modify the job, repair inputs, or resume a calculation. The Agent must review the observed event and use the caller's previously declared stop/recovery disposition. Scheduler state and this geometric criterion remain separate from full scientific acceptance.

## Bounded VASP/NEB Parser Observation

Current repository source exposes `chem_compute_vasp.neb_observation.v1` through `vasp_parse_neb` and `vasp_neb_check`, while `vasp_validate_incar_profile` reuses the same bounded root parser-file snapshot for remote validation.

- Callers use either local `workdir` or remote `target + remote_workdir`; ambiguous path modes and non-absolute/traversing remote POSIX paths fail before local `Path` construction or transport. Remote calls delegate exactly once to `remote_vasp_monitor_snapshot(include_parser_files=true)`.
- The parser binds every root and image file to the snapshot transport receipt's single observed absolute `vasp_workdir`. A coherent but out-of-scope alias such as `/tmp/INCAR` plus `/tmp/01/OUTCAR`, a target mismatch, a duplicate/missing trusted workdir, or a symlink/read failure fails closed while retaining sanitized transport evidence.
- Each image reports bounded observations for the latest ionic step and energy, the last complete force block, required-accuracy marker state, runtime fatal markers, selected structure text, representation fingerprints, and a complete finite `magnetization (x)` table where available. Missing or truncated evidence remains partial, incomplete, or unknown.
- The direct `vasp_parse_outcar_summary`, `vasp_parse_oszicar`, and `vasp_parse_vasprun` tools accept an explicit `backend=remote`, `target`, and remote POSIX file path. They materialize a bounded snapshot before parsing and emit a remote-path transport observation; remote-style paths without that explicit backend remain blocked instead of being opened as local files.

Representation fingerprints describe the observed text representation only; they are not physical-equivalence hashes. Parser completeness, scheduler completion, required-accuracy text, and local moments do not establish NEB convergence, magnetic-state validity, endpoint consistency, barrier/MEP/TS validity, scientific qualification, claim release, or capability promotion. Installed-copy and live-cluster parity remain WP-11 work.

## Structure-source credentials in Codex

The structure adapters read credentials only from the MCP process environment:

- `CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY` is required for live Materials Project retrieval.
- `CHEM_COMPUTE_NOMAD_ACCESS_TOKEN` is optional for public NOMAD records and is used as a
  bearer token when a selected record requires authorization.
- COD public CIF retrieval needs no credential.

`.env.example` documents the variable names but is not loaded automatically by the MCP.
For a local stdio server, set the values in the shell that launches Codex and forward only
the names through `env_vars` in `~/.codex/config.toml`:

```bash
export CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY="<your-materials-project-key>"
export CHEM_COMPUTE_NOMAD_ACCESS_TOKEN="<optional-nomad-token>"
```

```toml
[mcp_servers.chem-compute]
env_vars = [
  "CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY",
  "CHEM_COMPUTE_NOMAD_ACCESS_TOKEN",
]
```

The same names may be placed under `[mcp_servers.chem-compute.env]` with local values,
but those values then reside in the local Codex configuration. Never commit that file or
replace the placeholders in repository documentation with real credentials. Restart Codex
after changing its MCP configuration.

## Install Into Local Codex

For a Codex-facing, non-registering installation flow, use the repository
bootstrap interface from the source root:

```text
python tools/codex_install.py check --json
python tools/codex_install.py install --install-root "/absolute/path/to/chem-mcp" --json
python tools/codex_install.py verify --install-root "/absolute/path/to/chem-mcp" --json
```

This interface copies only the current Chem Compute project, reports missing
Python distributions without installing them, and never changes Codex global
configuration or installs cluster software. The `install_local_codex_mcp.ps1`
path below is a separate Windows registration helper and is not the portable
cross-platform interface.

`verify --json` checks the installed manifest, file hashes, and runtime imports.
Its `status=verified` does not mean that an MCP client completed `initialize` or
`list_tools`; `runtime_handshake_status` remains `not_checked`. The portable
install smoke performs and records that protocol handshake separately. Manager
`diagnose`, `activate`, and `rollback` print a JSON result for operational errors
with `status`, stable `error_code`, and `repair_hint`, exit 2, and keep stderr
free of tracebacks. Manifest schema and missing provenance fields have separate
error codes.

The project CLI resolves its manager root in this order: `--manager-root`,
`CHEM_COMPUTE_MANAGER_ROOT`, then the platform data directory. Defaults are
`~/Library/Application Support/ChemCompute/manager` on macOS,
`${XDG_DATA_HOME:-~/.local/share}/chem-compute/manager` on Linux, and
`%LOCALAPPDATA%\ChemCompute\manager` on Windows (falling back to `%APPDATA%`
or `%USERPROFILE%\AppData\Local`). An existing legacy
`~/.local/share/chem-compute` manager is selected only when the platform default
does not exist; no release data is migrated automatically. Windows behavior
requires a Windows runner for verification.

Install a runtime copy into the Codex MCP directory:

```powershell
$repo = "D:\SYSTEM\Desktop\chem_compute_codex_workspace"
& "$repo\tools\mcp\install_local_codex_mcp.ps1" -RepoRoot $repo -UpdateConfig
```

The installer copies the MCP runtime to `C:\Users\<you>\.codex\mcp\chem-compute-project-mcp` and generates fast-start wrapper entrypoints in `C:\Users\<you>\.codex\mcp`. The project remains the source of truth for development; the local Codex directory is an install copy.

By design, the recommended Codex Desktop registration is `-ConfigProfile router`: Codex registers only the lightweight `chem-compute` router MCP. The router is the stable operator entrypoint for Chem Compute MCP work; it keeps the active Codex tool surface small while routing to domain MCP tools through governed calls.

Codex starts each registered MCP server with the Python selected by `-ProtocolPython`, `CHEM_COMPUTE_PROTOCOL_PYTHON`, or the first `python` found in the current computer's `PATH`. The generated `chem-*.ps1` wrappers embed that local choice so a new process does not depend on the project installation directory. This only stabilizes the MCP protocol process. Scientific backends use the local environment variables and tools configured on that computer; no machine-specific drive or username is a project default. Do not duplicate heavy scientific dependencies into the protocol Python just because an MCP tool calls them.

Use the router profile for normal local installation:

```powershell
$repo = "D:\SYSTEM\Desktop\chem_compute_codex_workspace"
& "$repo\tools\mcp\install_local_codex_mcp.ps1" -RepoRoot $repo -UpdateConfig -ConfigProfile router
```

Use `-ConfigProfile full` or `-ConfigProfile hybrid` only for diagnostics or development sessions that intentionally need every individual domain MCP server exposed directly. Do not treat those profiles as the default production/operator registration.

The `chem-compute` router is the normal contract. Every individual domain MCP
server exposed by `full` or `hybrid` is a diagnostic direct entrypoint only;
its presence, tool listing, or successful handler call does not authorize
execution, establish scientific success, or promote a capability.

Run `uv sync --all-packages --all-extras --dev` before installation in a fresh clone so the official `mcp` SDK and test dependencies are available.

Run the installer again after changing files under `tools/mcp/`, otherwise Codex will keep using the older installed copy. For an already managed Chem Compute install, pass `--overwrite`; unrelated directories are refused and a failed replacement restores the previous copy.

After installation, verify source/install/new-process parity without remote or
scientific side effects:

```powershell
$repo = "D:\SYSTEM\Desktop\chem_compute_codex_workspace"
$installed = "C:\Users\<you>\.codex\mcp\chem-compute-project-mcp\tools\mcp"
python `
  "$repo\tools\mcp\runtime_parity.py" `
  "$repo\tools\mcp" $installed
```

The report compares every MCP source byte and imports the installed router in
a fresh process. A match is runtime freshness evidence only, not scientific
validation or production readiness.

The installer rewrites only the Chem Compute MCP entries it manages in `C:\Users\<you>\.codex\config.toml`; unrelated MCP entries such as Firecrawl, Serena, paper search, and patent search are preserved. It currently installs wrappers for these MCP server names, but the recommended router profile configures only the `chem-compute` router:

Authorization and evidence roots are project-scoped. The installer deliberately does not write `CHEM_COMPUTE_EVIDENCE_ROOT` or `CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT` into the global Codex configuration. Set `CHEM_COMPUTE_EVIDENCE_ROOT` to an absolute directory outside the source repository; a missing directory is created on first write. Set `CHEM_COMPUTE_PROJECT_ROOT` explicitly when the process working directory is not the calculation project. An unset or explicitly empty evidence root remains fail-closed. A ticket root supplied to the installer must be an existing child directory of the supplied evidence root; an unrelated project path is rejected before any install files are written. Project operations discover and reuse the project's existing lease and keep internal operation tickets out of the user request.

- `chem-compute` router wrapper, configured by the recommended `-ConfigProfile router` profile and by `-ConfigProfile hybrid`
- `chem-design-kb`
- `chem-legacy-reuse`
- `chem-local-runtime`
- `chem-wsl-runtime`
- `chem-remote-cluster`
- `chem-remote-transfer`
- `chem-vaspkit-vtst`
- `chem-authorization`
- `chem-repair-verify`
- `chem-vasp`
- `chem-structure`
- `chem-defect`
- `chem-electronic-post`
- `chem-visualization`
- `chem-gaussian`
- `chem-md-engine`
- `chem-md-analysis`
- `chem-ml-data`
- `chem-mlip`
- `chem-literature-source`
- `chem-codex-ops`
- `chem-ml-train`
- `chem-knowledge-claim`
- `chem-report-render`
- `chem-notebook-experiment`
- `chem-qc-workflow`
- `chem-reaction-profile`
- `chem-spectroscopy`
- `chem-method-advisor`

Restart Codex after changing MCP configuration.

## Boundaries

- `chem-literature-source` returns Crossref, OpenAlex, arXiv, and PubMed bibliographic metadata. For these tools, `status="ok"` reports a successful metadata request/parse only: it does not retrieve full text, authenticate the source, create an evidence record, or make a claim eligible. The current responses do not include a raw response hash, retrieval timestamp, or full-text artifact. Source-route candidates and source-quality results are routing/classification inputs; `SourceQualityGate.no_claim_boundary` and the knowledge evidence/release gates still apply.
- `chem-design-kb-mcp` can refresh `DOC_INDEX.yaml` and the local `.kb` vector index after desktop design-tree changes; run refresh before query/slice-gate when documents were edited.
- `chem-compute` router exposes `chem_compute_real_run_plan` for operator-facing VASP/Gaussian run sequencing. It lists the required decision, structure/molecule, input, parameter-reason, authorization, submit, monitor, collect, parse, qualify, and record steps without executing side effects or approving scientific success.
- `chem-compute` router exposes `chem_compute_real_run_preflight` and `chem_compute_real_run_submit` so operators can use one entrypoint for submit-readiness checks and submit delegation. These tools plan by default; when explicitly executed, they delegate to existing VASP/Gaussian domain submit tools, preserve those tools' authorization behavior, and do not approve final inputs or scientific success.
  - `chem-compute` router also exposes real-run lifecycle facade tools for status, bounded preview, collect, parse, qualify, record, and cancel routing. These tools delegate to existing domain MCP tools, keep each target tool's authorization behavior, and keep scheduler/parser/qualification/record/cancel success separate from scientific success. Status routing now marks evidence complete only when scheduler evidence and engine progress evidence are both observed; scheduler-only status returns `REVIEW` rather than a complete `ok`. VASP and Gaussian collect routing goes through the existing remote-transfer collectors; local fixture collection may write a local manifest, while remote artifact transfer through the router requires an authorization ticket when explicitly executed. Parse routing returns a parser-backend receipt; Gaussian parse can explicitly route to the text-summary parser or the existing cclib-backed fchk parser, unsupported parser requests block instead of pretending to parse, and missing parser inputs return `BLOCK` instead of raising handler exceptions. Delegated invocation failures preserve the canonical `target_error` and cause the lifecycle facade to block without fabricating a successful domain result. Qualify routing propagates rejected or blocked target qualification results as outer `BLOCK`, so a successful tool call cannot hide a failed scientific/result gate.
- `chem-design-kb-mcp` returns must-read pointers; it does not replace opening original files.
- `chem-legacy-reuse-mcp` exposes legacy behavior references; it does not authorize legacy imports as production dependencies.
- `chem-local-runtime-mcp` runs registered local tools; results are local execution evidence only and cannot be promoted to final scientific success.
- `chem-wsl-runtime-mcp` runs WSL tools and wrappers directly; results are WSL runtime evidence only.
- `chem-remote-cluster-mcp` runs SSH/module/scheduler/log commands and exposes stable parsed helpers: `remote_targets`, `remote_slurm_queue`, `remote_node_status`, `remote_job_detail`, `remote_project_tree`, and `remote_vasp_progress`. `remote_targets` lists the configured default and concrete aliases from `~/.ssh/config`, so an alias can be passed as `target` without duplicating it into MCP environment configuration. `remote_run_command` is limited to bounded read-only probes and does not need a run ticket or `CHEM_REMOTE_PROJECT_ROOT` when no `workdir` is requested; a supplied `workdir` remains root-checked. The product MCP tool continues to constrain arbitrary shell, file writes/transfers, submission, cancellation, and cleanup to its scoped authorization paths. MCP is the preferred integrated route, not the only route for an authorized calculation: when a user-requested ordinary calculation is blocked by missing MCP support or MCP-specific ticket/path configuration, the agent may continue through direct SSH/shell/scp and the scheduler if the user's existing authorization covers the exact target, paths, actions, and resources. An MCP blocker does not itself authorize an out-of-scope action. Keep direct-execution evidence separate from MCP acceptance; product changes should still be verified through MCP or `chem-compute` where applicable. `remote_job_detail` queries multiple Slurm jobs with separate `scontrol show job <id> -o` calls. These wrap short bounded commands such as `squeue`, `sinfo`, `scontrol show job`, `find`, and `tail`; they do not replace compute authorization or product runner contracts. Queue responses include raw, parsed, and filtered counts and distinguish `no_jobs`, `parse_empty`, `scheduler_mismatch`, `remote_unreachable`, and `permission_denied`; a successful call with an empty `jobs` list is therefore not sufficient evidence that no scheduler job exists. `remote_vasp_progress` also probes one nested recovery directory when the requested root has no direct VASP output files.
- Current-source local subprocess, SSH subprocess, guarded tail, VASP progress, remote snapshot, and local VASP parser adapters emit `chem_compute_core.transport_observation.v1`. The receipt keeps `client_workdir`, remote requested/resolved POSIX paths, and `local_materialization_path` separate; records `required`, `report`, or `not_applicable` missing policy; and never upgrades scheduler, parser, scientific, claim, or promotion status. Installed/live parity is not implied until WP-11 validation.
- Gaussian submit/cancel/scratch cleanup tools require an authorization ticket. With a ticket they execute real scheduler/file operations; without one they return `BLOCK` rather than a pretend dry-run success.
- `chem-remote-transfer-mcp` moves and verifies bytes; it does not promote artifacts into the product artifact/evidence system.
- `chem-gaussian-mcp` emits `scheduler_completed`, `gaussian_normal_termination`, `scientific_gate_status`, `publication_ready=false`, and `can_promote_to_success=false` fields so parser/tool success cannot be mistaken for scheduler completion, scientific gate acceptance, or publication readiness.
- `gaussian_parameter_reason_coverage` checks that critical route, Link0 resource, charge, and multiplicity choices have decision-backed or manual-reproduction reasons. It is an audit gate only; it does not render final input, submit Gaussian, or qualify scientific success.
- `chem-vaspkit-vtst-mcp` exposes VASPKIT/VTST tooling; VASPKIT/VTST outputs are postprocess/setup evidence and must not be treated as VASP completion, NEB proof, or final scientific conclusions.
- `chem-vasp-mcp` owns the unified VASP readiness/audit entrypoint. It performs lightweight standard-library parsing of INCAR/KPOINTS/POSCAR/POTCAR/OUTCAR/OSZICAR and emits structured risk findings plus `recommended_followup_tools` for specialized MCP owners. `vasp_compute_task_audit` merges readiness, family acceptance, postprocess readiness, provenance refs, dependency-DAG checks, cost/queue estimates, canonical-directory duplicate checks, optional structure preflight, method profile, naming policy, and explicit parent acceptance into one JSON developer report. With `backend=remote|ssh`, it reads a bounded read-only white-list snapshot from a remote workdir and argument/metadata parent/dependency dirs, then reuses the same local audit chain without resolving remote paths through Windows. It does not submit jobs, transfer artifacts into product storage, mutate remote files, duplicate mature structure/defect/electronic-post/remote/VASPKIT/VTST/MD-analysis/knowledge-claim tool responsibilities, or replace product validators.
- `vasp_parameter_reason_coverage` checks that critical INCAR and task-family parameters have explicit decision-backed or manual-reproduction reasons. `vasp_neb_input_consistency_gate` checks NEB endpoint atom count, species order, species counts, image count consistency, and common NEB warnings. These are pre-submit audit gates only; they do not approve final VASP inputs, run VASP, collect artifacts, or release claims.
- `vasp_task_dependency_dag_check` checks declared parent/child dependencies such as relax -> static and static -> postprocess. It reads explicit MCP arguments and local metadata only; it does not discover authoritative product state.
- `vasp_cost_queue_strategy` estimates cost and queue priority from atom count, KPOINTS mesh, task family, and optional resource hints. It does not submit jobs or approve budgets.
- `vasp_canonical_directory_check` scans only the caller-provided campaign root for `metadata.json` duplicates of a logical task. It does not move, delete, or rewrite directories.
- `classify_vasp_campaign` is backend-aware: local paths are read locally, while `backend=remote|ssh` or remote-style `/home/...` paths read JSON/TSV/list manifests and task directories through bounded read-only remote snapshots before classifying finished, running/pending, continuable, not started, and blocked states with energy, ionic-step, max-force, and EDIFFG hints.
- `prepare_vasp_restart` is backend-aware: local paths are read locally, while `backend=remote|ssh` snapshots the remote workdir before producing restart/continuation plans. Explicit `write=true` can apply the bounded remote plan for safe file operations such as `CONTCAR -> POSCAR`, failed-start cleanup, and declared INCAR overrides.
- `generate_potcar_default` builds an ordered local POTCAR from POSCAR element order and a caller-provided POTCAR root, or returns/executes a remote VASPKIT-backed command path when explicitly requested. POTCAR generation is auditable and order-verified when output exists.
- Deep structure checks should use `chem-structure-mcp` with ASE/pymatgen-backed tools such as `structure_scientific_preflight_by_task_family`, `structure_adsorption_preflight`, `structure_remote_adsorption_batch_preflight`, and `structure_build_slab`. VASP audit findings for structure sections are routing/gating signals, not a replacement for those tools.
- `structure_provider_catalog` and `structure_resolve_source_record` expose provider/source metadata and live structure retrieval for Materials Project, COD, JARVIS, and NOMAD, plus the existing metadata-only provider registrations. Materials Project uses `CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY`; COD's public CIF endpoint needs no key; JARVIS-DFT public `JVASP-*` records use the stable NIST CIF route and need no key; NOMAD uses the record-specific `/systems/{entry_id}` endpoint and optionally `CHEM_COMPUTE_NOMAD_ACCESS_TOKEN`. A live MP, JARVIS, or NOMAD response is materialized as CIF when the provider returns a structure payload. `write_source_artifact=true` writes the source file under `<project_root>/structures/sources/` (or an explicit `source_artifact_dir`) and writes a matching `.source.json` provenance sidecar containing provider, record, URL, format, hash, and path, never credentials. OPTIMADE, OQMD, AFLOW, C2DB, and RCSB remain explicitly `metadata_only` and block live structure retrieval until a record-specific structure adapter is implemented. Source records have `source_metadata_only` evidence ceilings and cannot replace `ResearchDecisionPackage`, canonical structures, conversion receipts, structure gates, engine preflight, final input approval, or claim evidence.
- The compute router exposes `chem_compute_mp_status`, `chem_compute_mp_search`, `chem_compute_mp_fetch`, `chem_compute_mp_fetch_many`, `chem_compute_mp_fetch_all`, and `chem_compute_mp_get_phase_diagram_from_elements`. Each routes internally to its matching `mp_*` tool on `chem-structure-mcp`, so other Chem Compute workflows can call them through `chem_compute_call_tool`. `mp_status` separately probes whether `mp-api` is installed, whether `CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY` is configured, whether the API host is reachable, and whether a small authenticated summary request succeeds. The SDK is imported only when an MP operation runs. `mp_fetch_all` returns all summary records and may produce a very large response.
- `structure_prepare_canonical_package` can consume either an explicit local structure path or a source record that carries a local source artifact snapshot path. Its package includes source artifact, canonical object, conversion receipt, lineage, task-family gate, and a compact handoff manifest for submit-gate verification. Pass the returned `canonical_object.canonical_structure_path` to `vasp_input_bundle_compile` as `poscar_path`, together with the user's existing licensed `potcar_path`, to generate `INCAR`, `KPOINTS`, and `runbook.md` in a new work directory. On filesystems without hard-link support (for example macOS exFAT volumes), the compiler reports `publication_mode=exclusive_create` and uses exclusive creation for this local generated bundle; conflicts still fail closed. `submit_canonical_vasp_task` requires structure package refs for structure-sensitive families and verifies any supplied structure package refs against that compact summary before scheduler submission. These checks still do not resolve refs through persistent stores, approve final inputs, expose POTCAR content, run VASP, or promote scientific success.
- A source-to-input sequence is: call `structure_resolve_source_record` in live mode with a record ID, `project_root`, and `write_source_artifact=true`; pass its returned `source_record` to `structure_prepare_canonical_package`; then use the returned canonical POSCAR with `structure_build_slab`, `structure_build_adsorption_sites`, or `vasp_input_bundle_compile`. For example, a COD fetch of record `9008467` or a JARVIS fetch of `JVASP-1002` needs no key and stores the CIF plus a `.source.json` provenance sidecar under `<project_root>/structures/sources/`. CIF input is converted to a sibling `*.canonical.vasp`; an existing local CIF/POSCAR/CONTCAR can be passed directly with `structure_path`. PubChem 3D records are stored as XYZ and feed the `adsorbate_path` argument of `structure_build_adsorption_sites`. `structure_resolve_source_record.next_steps` reflects the returned structure format. For VASP inputs, compile into a new `workdir` with the chosen task family and the user's existing POTCAR, and set `write=true` to materialize the generated bundle. If no project root is configured or supplied, source files are written into a temporary local directory, so pass `project_root` when the user needs a predictable location.
- `chem-structure-mcp`, `chem-defect-mcp`, `chem-electronic-post-mcp`, and `chem-visualization-mcp` expose installed local/WSL scientific utilities for controlled developer calls; product workflows must still route accepted state, artifacts, gates, and claims through Chem Compute contracts.
