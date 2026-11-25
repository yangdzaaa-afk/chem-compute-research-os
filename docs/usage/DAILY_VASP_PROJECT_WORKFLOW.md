# VASP 日常项目工作流

适用于 `assist` 和 `reproducible`。连续复用同一个不可变项目 lease，准备、提交、观察、收回和分析在每个实际副作用边界重新核对目标、路径、引擎、操作和资源。常规项目流程不再为每一步生成内部操作票据，执行日志按 `lease_id` 追加到租约旁的独立日志文件。不要求研究决策包或研究审批。`controlled` 及正式科学结论保持原有边界。本文入口可以由 Codex 连续调用，不需要为每一步重复申请许可。

## 最短入口

1. 用 `chem_compute_project_tasks` 恢复已有任务上下文。已有直接 SSH 作业用 `chem_compute_project_adopt` 接管，提供准确的作业号、目标、项目根目录和工作目录；接管核对所属用户，不授予额外执行权限。
2. 用 `chem_compute_project_prepare` 准备输入。集群已有 POTCAR 时提供 `remote_input_sources: {"POTCAR": "/project/root/reference/POTCAR"}`，本地只需 INCAR、POSCAR、KPOINTS。所有远端源和目标均须在许可项目内，目标目录必须全新；复制后逐文件核验 SHA-256。
3. 用 `chem_compute_project_submit` 排队。可显式选择 `launcher: "srun"` 或 `"mpirun"`；后者使用声明的 `ntasks`。MPI 类型参数只适用于 srun。节点繁忙可以排队，故障、维护、排空节点不能作为候选。
4. 用 `chem_compute_project_status`、`chem_compute_project_reconcile` 查看队列、终态记账和不确定提交。用 `chem_compute_project_collect` 收集原始输出到项目内的新目录。
5. 用 `chem_compute_project_vasp_assess` 检查收敛及化学身份。用 `chem_compute_project_advance` 在通过检查后生成下一阶段，`submit_next=true` 可接着执行已有准备与提交入口。

首次保存后可以主要使用 `project_root`、`task_id`。许可、目标、启动器、资源及科学检查设置会保存在仓库外的任务记录中。`chem_compute_real_run_plan` 和 `chem_compute_project_route` 提供以上路由。

使用 `chem_compute_project_analyze` 分析结果时，已核验并随原计算保存的收集清单可以直接复用。首次远端收集仍需明确文件名；成功保存后，再次分析或重启后分析只需项目和任务，不会重复下载。程序重新核对原计算、目标、目录、完整文件集合、大小和 SHA-256，解析期间或保存结果时发现来源变化就停止。状态查询或一次解析失败保留原收集来源；新计算清除旧绑定。未随任务保存的旧文件不会自动认作远端结果，已有文件防覆盖检查仍生效。需要重新收集时显式选择项目内的新目录；本地导入继续使用原本地分析路径。上述复用仅验证来源及解析事实，科学收敛和适用性仍需独立检查。

已保存的收集结果也直接供科学检查和阶段推进使用，无需将输出复制回原输入目录。优化检查使用收集的 OUTCAR、CONTCAR；静态和频率检查使用收集的 OUTCAR 及本阶段 POSCAR。收集目录包含原哈希匹配的必要输入时优先使用这些输入；只收结果时，从可信任务记录恢复原输入目录并核对原始哈希。收集清单缺少本阶段必要输出时停止，不回退原目录中的旧日志。检查结果分别返回实际结果目录 `source_dir` 和输入目录 `input_dir`。

`scientific_spec.require_vasprun_xml` 设为 `true` 时，科学检查要求收回完整的 `vasprun.xml`。日常历史任务可沿用默认值 `false`，回执会明确标记 XML 缺失。只要结果目录提供了 XML，科学检查就核验解析完整性、源文件 SHA-256 和扫描期间内容是否稳定。XML 无效或解析期间变化会阻断科学检查和阶段推进。

## 排队与总并发

项目许可可声明 `max_concurrent_nodes`。未单独声明时，使用现有许可中的节点上限作为保守的项目总上限，避免重复申请许可。调用者不能通过提交参数放大许可上限。

提交在项目锁内重新读取当前用户的完整队列，包含项目目录下的直接 SSH 旧作业和已排队作业；将超出剩余节点预算的前序作业转换成 `afterany` 依赖。任务可提前排队，实际等待资源或依赖完成。科学父任务可同时声明 `scheduler_dependency: "afterok:12345"`；无效依赖按 Slurm 规则终止等待。

节点白名单表示允许的节点集合，通过排除其他节点表达，不能把整个白名单写成 Slurm 必须同时分配的 `--nodelist`。调度器可在许可集合中选择实际节点。

批量任务使用 `chem_compute_project_batch`，每项必须有不同的任务标识和工作目录。默认生成独立作业；设置 `submission_mode: "array"` 可提交原生 Slurm 数组，同时提供 `array_concurrency` 和全新的 `array_workdir` 控制目录。各项必须共享目标、项目许可、资源和运行环境。数组索引绑定独立计算目录，每项排队启动前重新检查输入哈希和既有输出；不会让多个子项共用 VASP 文件。

数组按 `array_concurrency × resources.nodes` 检查总并发预算。每项保存具体的 `父作业号_索引`，可独立对账及取消；取消单项不能扩大为取消整个数组。提交结果不确定时保留锁和任务记录，先对账，禁止盲目重投。单目录原始 `array` 参数仍拒绝。

总并发约束适用于经过本提交入口的工作。其他客户端绕过项目锁新提交的作业不受本程序控制；每次新提交会重新观察这些旧作业，但程序不能替代集群账户级调度策略。

## 科学检查与方法

新生成的 INCAR 按计算功能分组。每组先列本次生效的赋值和中文取值依据，再注释与本任务相关的默认行为和有意省略的参数。默认行为取决于实际输入时，注释会写出条件。例如未写 `ISTART` 时，VASP 是否尝试沿用波函数取决于运行目录是否有 `WAVECAR`。运行后可以到 `OUTCAR` 核对实际设置。完整目录可按标签搜索。[VASP 6.6.1 INCAR 中文标签目录](VASP_INCAR_TAG_REFERENCE.md)

内置的 `relax`、`slab`、`adsorption` 输入编译默认采用组内弛豫模板 `group-relaxation-v1`。INCAR 沿用 I/O、电子、磁性、几何、DFT+U 和色散的英文分组。模板标签的行尾注释依次给出英文用途、中文参数说明和本次选值依据。电子循环采用 `NELMIN=5`、`NELM=200`，任务设置可通过 `input_bundle_arguments.incar_overrides` 覆盖。`POTIM=0.2` 以注释作为共轭梯度起始示例。模板版本可在准备回执的 `prepare_stages.local_generation.incar_template_version` 核对。指定 `vaspkit_incar_template` 时使用所选原生模板。

Codex 为每个生效的赋值分析本阶段的计算目的、采用当前数值的理由和适用条件，在 `input_bundle_arguments.parameter_reasons` 按标签传入中文说明。即使沿用模板值，也要说明它在这个体系、这个阶段是否作为初始取值，或是否有可比计算或收敛证据。预览会标明哪些行还缺本次的具体理由。阶段推进和电子续算接收顶层的 `parameter_reasons`，同时保留各自原有的取值字段。

选择有意省略的参数时，同样可以在 `parameter_reasons` 写它的中文理由。它会以注释出现在对应组里。例如先做几何优化、下一阶段才计算自旋轨道耦合时，可以在活跃赋值之外记录本阶段省略 `LSORBIT` 的原因。

`scientific_spec` 保存项目明确的方法设置。至少包含方法标识 `method_profile`、版本 `method_version`；优化还需活动自由度受力阈值 `force_threshold_ev_per_ang`。结构检查使用 ASE 的 POSCAR、周期性距离和约束处理，不改变优化器、不锁键、不自动重试。

需要核对表面对照身份时，可在准备阶段申报 `scientific_spec.model_identity`。填入 `adsorbate_name`、`coverage_monolayers`、`slab_layers`、`fixed_bottom_layers`、`lattice_angstrom` 和 `vacuum_angstrom`。洁净表面使用 `adsorbate_name: null` 和 `coverage_monolayers: 0`。准备回执将这些申报值、方法名称及版本、已核验输入哈希绑定到 `model_sha256`。评估通过任务记录恢复此绑定，并复核所分析计算的 POSCAR、INCAR 和 KPOINTS。评估前仍需采用几何和收敛检查核对声明所对应的科学条件。

吸附几何交接可用 `structure_adsorption_preflight` 读取实际 POSCAR。周期边界回执保留原始 POSCAR 字节的 SHA-256、平移前后的几何 SHA-256 及整体系的分数坐标和笛卡尔平移量。复核另存的候选时，比较原回执的 `preview_geometry_sha256` 与候选回执的 `source_geometry_sha256`。两者均按 12 位小数计算，包含晶胞、元素序列和选择性约束。预检回执保留候选文件路径，可核对最小镜像距离、固定层掩码和顶端真空。

可声明：

- 完整参考结构 `parent_path`，原子顺序、晶胞与冻结约束必须一致；默认比较本阶段的 POSCAR。
- 单独母体结构 `frozen_parent_path`，配合 `frozen_parent_map` 中明确的 `parent_1based` / `current_1based` 原子映射，检查不同吸附态共享的母体坐标。
- 键长约束 `bonds`，每项包含 `i_1based`、`j_1based`、`min_ang`、`max_ang`。
- 氢归属 `hydrogen_owners`，每项包含 `h_1based`、`owner_1based`、`max_ang`，同时检查最近邻与距离。

原子序号均从 1 开始。晶胞及冻结坐标默认容差为 `1e-8` Angstrom，可在方法设置中显式声明 `cell_tolerance_ang`、`frozen_tolerance_ang`。方法版本和实际使用的原始输入哈希随检查结果返回。

受力解析分别报告最后完整力块的全原子最大力、活动自由度最大力及历史峰值。没有可信冻结掩码时，不把全原子力冒充活动力；部分方向冻结且晶胞不沿 Cartesian 轴时，当前活动力解析明确不可用，科学验收停止。普通只读日志仍可返回全原子力和掩码警告。

优化必须同时通过正常结束、最后电子循环收敛、离子收敛、活动力阈值与身份检查。静态计算必须有最终电子收敛和有限的最终能量。检查通过不代表已发表或已推广的科学能力。

## 阶段推进和恢复

`chem_compute_project_advance` 接受 `stage: "relax"` 或 `"static"`，生成下一阶段 static 或局部 frequency。提供新任务标识、新远端目录及明确的 `stage_incar_overrides`。下一阶段使用已检查的几何；保留原目录和结果。

优化转静态使用已检查的 CONTCAR，静态转频率使用该静态阶段的 POSCAR。生成前再次核对收集来源、检查使用的文件和原 KPOINTS、POTCAR 身份，变化时不创建下一阶段目录。若本地没有可信 POTCAR，则沿用原远端文件和原 SHA-256，后续准备通过现有复制核验流程检查；原哈希缺失或文件改变时停止。保存的来源与哈希随新任务恢复，不能通过参数清空或替换。预览只返回计划；生成本地输入仍需 `execute=true`，真实提交仍需 `submit_next=true` 和已有执行条件。

静态阶段要求明确的 `IBRION=-1`、`NSW=0`、`ISTART=0`、`ICHARG=2`。局部频率要求 `IBRION=5`、`NFREE=2`、正数 POTIM 和非零 NSW，以及明确的全新电子起点。阶段设置由调用方的方法决定，程序不会静默挑选步长、精度或科学参数。

已通过接管或调度记账确认结束的历史任务，不自动绑定可能已被调度器清除的旧作业号；科学检查和输入哈希仍须通过。尚未确认结束的父作业默认使用 `afterok`；也可明确声明下一阶段的 `scheduler_dependency`。

从中断优化恢复时，`chem_compute_project_recover` 的 `recovery_mode: "final_geometry"` 使用经过物种、约束及身份检查的 CONTCAR 作为新 POSCAR；原始输入恢复仍使用 `"original"`。CONTCAR 读取与后续复制绑定哈希，变化时停止。几何恢复要求原 INCAR 声明全新电子起点。

需要电子续算时，先对账确认源作业已经结束，再设置 `recovery_mode: "electronic"` 和 `electronic_restart_mode`：`"wavefunction"` 复用 WAVECAR（ISTART=1、ICHARG=0）；`"charge"` 复用 CHGCAR（ISTART=0、ICHARG=1）；`"wavefunction_and_charge"` 同时复用（ISTART=1、ICHARG=1）。必须使用新的任务标识和远端目录。检查点仅在集群内复制，不下载其内容。

续算检查固定晶胞、物种、WAVECAR 头/完整长度/有效 NKPTS 与 NBANDS、自旋和截断能，以及 CHGCAR 密度/磁化网格、增广数据及文件完整性。有效 NBANDS 显式沿用。检查点哈希及恢复生成的四个输入文件绑定，提交和排队启动前再次核对；修改输入后需重新恢复。SOC、非共线、DFT+U、meta-GGA 和可变晶胞的专用续算暂不接受，明确报出原因。

## 会话外自动推进

`chem_compute_project_workflow` 提供 `create`、`start`、`status`、`stop`。创建时提供 `workflow_id`、`max_seconds`、`poll_seconds` 和 `branches`；每个分支的 `stages` 明确列出任务标识、远端目录、阶段和后续阶段的 `stage_incar_overrides`。首项须有已确认的作业号，最多 100 个独立分支，每分支最多 relax → static → frequency 三阶段，总期限最长七天。变更操作需 `execute: true`。

启动后使用独立源代码进程，不依赖聊天会话继续调用，也不安装或注册 MCP/系统服务。工作进程定期对账、收集原始结果、核验输入、执行科学检查，合格后通过已有入口准备并提交下一阶段；每次远端变更重新校验项目许可和预算。失败分支单独停止，其他分支继续。

运行工作进程的主机必须保持开机、联网且能够 SSH；睡眠、关机或进程崩溃期间无法推进。状态保存在仓库外，进程重新启动后可在原期限内恢复；若上次在提交附近中断且无法确认下一作业，则阻断等待对账。`stop` 停止后续推进，不取消已运行作业；到期也不再提交新阶段。源代码变化时拒绝从旧计划重新启动，避免静默更换执行逻辑。工作进程的最终状态及心跳通过 `status` 查看。

## 局部频率与自由能

局部频率检查预期模式数等于活动自由度数，要求相应的位移电子循环完整且全部收敛。温度 `temperature_k`、小虚频策略 `small_imaginary_policy`、阈值 `small_imaginary_threshold_cm1` 必须明确。策略支持拒绝 `reject`，或在指定阈值内取绝对值 `absolute_below_threshold`；大虚频、零模式和不完整证据阻止验收。保留原始模式和处理记录。

振动修正使用 ASE `HarmonicThermo`，输入单位 eV，输出为吸附物局部谐振近似的 Helmholtz 修正；不冒充气相平动、转动、溶剂或电极电势修正。

`chem_compute_project_free_energy` 汇总三项已经定义好的差值：`delta_static_ev + delta_frequency_ev + delta_reference_ev`。每个状态必须声明 eV 单位、相同方法及温度、证据引用和带符号的参考计量。它保留三项分量，不使用通用 Hartree 最低能归零表代替 VASP 自由能。参考态和科学解释仍需来自项目明确的方法。

官方依据：[Slurm sbatch](https://slurm.schedmd.com/sbatch.html)、[Slurm 数组](https://slurm.schedmd.com/job_array.html)、[VASP ISTART](https://www.vasp.at/wiki/index.php/ISTART)、[VASP ICHARG](https://www.vasp.at/wiki/index.php/ICHARG)、[ASE thermochemistry](https://ase-lib.org/ase/thermochemistry/thermochemistry.html)。
