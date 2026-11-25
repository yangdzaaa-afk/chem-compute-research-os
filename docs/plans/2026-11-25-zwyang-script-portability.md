# 从 zwyang 站点脚本提炼可迁移的 MCP 能力

## 目的和范围

这份盘点回答两个问题。

1. `/public/software/bin` 中已经积累了哪些可复用的 VASP 日常能力。
2. 这些能力如何进入 Chem Compute，使同一套 MCP 在没有站点脚本、不同调度器和不同软件布局的集群上仍能工作。

## 当前迁移进度

首批实现以 MCP 调用路径为交付。仓库中的站点脚本副本已清理，原始脚本的哈希保留在本文。授权的 `DFT+U-5-7.csv` 是磁矩建议实际读取的包资源，字节内容与站点一致。

| 功能 | 对照现有实现后的取舍 | MCP 使用入口 |
| --- | --- | --- |
| 收敛与耗时 | 保留现有流式解析、完整力表校验、活动自由度和收敛分类。接入力趋势、尖峰、离子能量趋势、LOOP/LOOP+ 耗时、最后迭代步与 NELM 触顶次数 | `vasp_diagnose_convergence` 及项目 `analyze` 的 `output_trends`、`iteration_limits` |
| 磁矩 | 按 POSCAR 顺序读取授权元素表或生成 Wyckoff FM/AFM 候选。通过显式逐原子映射继承体相磁矩。输出报告读取最终共线逐原子磁矩和 INCAR 初猜，NEB 沿用已有逐图像观测 | `vasp_recommend_task_settings(include_element_magmom=true)`、`vasp_recommend_task_settings(magnetic_order=...)`、`vasp_soc_magnetism_check(include_site_moments=true)` |
| 吸附物振动 | Phonopy 继续负责超胞位移。借用站点同元素贪心匹配识别吸附物，周期距离交给 ASE，约束交给现有输入编译 | `vasp_recommend_task_settings(task_family="phonon", bare_slab_workdir=...)`，返回可传给输入编译的 `selective_dynamics_policy`。匹配距离上限默认 0.5 Å，可显式指定 |
| 差分电荷 | 固定母体系的晶胞、坐标与 FFT 网格，用配套 VASP 输入生成两份静态自洽片段。用 pymatgen 读写 CHGCAR，校验三份密度后返回平面平均和可选 CHGDIFF 体数据 | `vasp_charge_post_check(prepare_fragments={system, adsorbate_indices, output_directory, reference_inputs})`、`vasp_charge_post_check(charge_difference={system, slab, adsorbate, volume_output})` |
| Bader | 沿用 ACF.dat 解析，按 POSCAR/POTCAR 的顺序返回逐原子 Bader 电子数减 PAW 价电子数 | `bader_run_and_parse(include_valence_deltas=true)` |
| 振动与 NEB 热修正 | 用已核验的 `Gibbs.py` 确认站点流程是固定几何谐振修正。复用 ASE 计算 ZPE 和有限温度 Helmholtz 修正，NEB 可附加正反向势垒的修正值 | `vasp_parse_phonon(temperature_k=..., expected_mode_count=...)`、`vasp_neb_qualify_barrier(harmonic_correction=...)` |
| DOS / PDOS | 保留 vasprun.xml 曲线、EIGENVAL 带隙和 VASPKIT 生成路径。读取 BAND_CENTER 的 s/p/d 平均值，支持指定 VASPKIT DAT 表和轨道求和 | `vasp_parse_dos_band(projected_dos={file, orbitals, spin_down_file})` |
| 排队调整 | 借用 `scontrol update`，作业身份来自 MCP 项目记录。更新前核验登录用户、作业号、工作目录及 `PENDING` 状态。优先级、Nice 或分区由调用者指定 | `chem_compute_project_adjust_queue`，默认预览。执行使用项目现有授权机制中的 `adjust_queue` 操作 |
| 输入和结构 | POSCAR/POTCAR 顺序、表面建模、NEB 路径及提交脚本继续用 MCP 已有实现。CIF 格式转换已有 ASE 路径，目标集群的 VASPKIT 可经现有远端工具调用 | `vasp_validate_input_set`、`structure_build_slab`、`structure_convert_with_ase`、`vaspkit_run_task` 及现有 NEB 工具 |

片段输入准备要求调用者提供对应母体系 CHGCAR 的参考输入。完整输入模式支持中性参考，使用明确的 ENCUT、KPOINTS 或 KSPACING，启用偶极校正时沿用参考的显式 DIPOL。若只填写输出目录，生成两个 POSCAR。磁矩继承采用目标 POSCAR 顺序下的零基源索引，调用者可以为未映射元素指定初猜。NEB 热修正依赖调用者提供与三个状态对应的频率文件，输出状态为 `review`。

下文保留原始候选脚本的代码级盘点，实际接入结果以上表及代码级复核结论为准。

盘点基于 2026-11-25 对 `zwyang` 集群的只读检查。`/public/software/bin` 顶层有 309 个带执行权限的普通文件，混合了 Bash/Perl/Python 脚本、VASP/VASPKIT/Bader 等二进制、旧版本归档和站点提交模板。经授权的教师源码可以复制进入 MCP 生产包；生产运行不依赖该集群的 `/public/software/bin` 路径。第三方工具可作为目标集群已有的外部 capability 调用，不复制其程序本体。

## 迁移原则

MCP 需要把站点经验拆成四层。

| 层 | 负责内容 | 可否跨集群复用 |
| --- | --- | --- |
| 科学核心 | POSCAR/INCAR/KPOINTS/POTCAR 元数据检查，VASP 输出解析，收敛和力/能量趋势，振动/NEB/DOS/Bader 等分析 | 可以。使用 Python 包和受限解析器，输入输出有版本化契约 |
| 工作流 | relax、static、frequency、NEB、CDD、电子结构后处理的准备、推进、收集和资格检查 | 可以。流程只依赖抽象的文件角色和任务阶段 |
| 集群适配 | Slurm/PBS、`module`、MPI launcher、VASP 可执行文件、VASPKIT/Bader 能力、POTCAR 来源 | 不能写进科学核心。用可探测、可审阅、带摘要和哈希的 profile 表达 |
| 用户界面 | `chem_compute_project_*`、领域工具、预览、报告、CLI | 可以。站点差异通过 profile 和 capability discovery 暴露 |

用户已确认获得老师对其编写/维护脚本的复制授权。实现可以直接复制老师源码进入相应生产包，再按 MCP 接口做必要适配；不要求先算法重写或另建行为等价测试。调用 VASPKIT、INCARModifier、NumPy、pymatgen 等外部程序或库，不构成排除老师源码的理由。代码中的站点路径、账户、模板和调度器参数需改为可配置输入；目标集群已有的外部依赖可由 MCP 调用。第三方程序、第三方源码和二进制本体不随老师源码复制或打包。

## 功能地图

### A. 作业和运行环境

| 站点入口 | 实际经验 | MCP 方向 | 优先级 |
| --- | --- | --- | --- |
| `jobsub` | 选择软件、版本、variant、partition、job name。`--dry-run` 渲染脚本，普通模式写 `.slurm`、`do.pbs` 和日志 | 用 cluster profile + reviewed Slurm template 生成可审阅脚本。预览和执行必须是同一份字节内容，绑定 SHA-256、资源、launcher、模块和 executable 摘要 | P0 |
| `subjob`、`submit_workflow.sh`、`vasp.sh` | 直接调用 `sbatch`，或写死 PBS/环境变量 | 只保留调度器抽象和显式 `srun`/`mpirun`。PBS 作为适配器，不把 `qsub` 写进 VASP 工作流 | P0 |
| `myq`、`qpeek`、`resqueue`、`sjob.py` | 个人队列、作业详情、同任务作业优先级/分区调整和脚本生成 | 查询复用 `remote_slurm_queue(user=...)`、`remote_job_detail`；复制 `resqueue` 的优先级/分区逻辑并接入同一用户任务下已登记作业；脚本生成复用 `sjob.py`/`jobsub` 主体 | P0 |
| `jobsub_templates` | 站点启动器、MPI 和分区经验 | 抽象成 `ClusterProfile`：scheduler、partition、nodes、launcher、module_init、environment、executable、resource policy。profile 只描述能力和证据，不静默扩大资源 | P0 |

当前 MCP 已有 daily Slurm 脚本渲染、reviewed script 校验、`srun`/`mpirun`、远端队列和 VASP 进度工具。下一步应把 profile 和能力探测做成稳定的可迁移契约，而不是让每个用户手工粘贴站点脚本。

### B. 输入建模和准备

| 站点入口 | 经验和算法 | MCP 方向 | 优先级 |
| --- | --- | --- | --- |
| `Slab_build.py` | 使用 pymatgen 切面，正交化后保持笛卡尔相对 z，令 c 轴等于 slab 厚度加真空，分析层间距并输出 INCAR/KPOINTS | 复用 `vasp_modeling_slab_candidates`。补充层间距、真空上下不对称、晶格变换和输出结构哈希的回执 | P1 |
| `add_vacuum.py` | 只改变指定方向晶格向量长度，保持模型比例，报告修改前后真空 | 作为纯函数结构变换。默认生成新候选，不覆盖 POSCAR。增加真空方向和周期边界检查 | P1 |
| `adsorption.py` | `AdsorbateSiteFinder`、局部环境分析、吸附位点和几何报告 | 对接现有 adsorption site/candidate 工具。局部环境分析应成为可选的结构审查结果，不写死 H 或特定层数 | P1 |
| `cif2pos`、`contcar2poscar`、`xyz2vasp`、`vasp2xyz*`、`xdat2pos` | 格式转换和轨迹抽帧 | `cif2pos` 第三方源码不复制，CIF 转 POSCAR 通过目标集群已有 VASPKIT；其他格式转换可使用 ASE/pymatgen，保留坐标系、元素顺序、选择性动力学和来源哈希 | P1 |
| `kpoints.sh`、`make_kpoints.sh` | 直接覆盖或打印 Gamma/Monkhorst 网格 | 复用 `vasp_kpoints_plan`。输出网格、密度、Gamma/Monkhorst、band path 和理由，不原地覆盖 | P1 |
| `make_potcar.py`、`make_potcar.sh`、`pot54.sh` | 从站点固定路径按元素拼接 POTCAR | 只抽象 potential family/mapping 和远端生成能力。禁止硬编码站点路径、回传 POTCAR 内容或把代理文件当原始 POTCAR 证据 | P0 |
| `INCARModifier`、`MAGMOM.py`、`make_dft+u_incar.py` | 按命令修改 INCAR，部分入口直接覆盖文件 | 使用结构化 INCAR profile、`parameter_reasons` 和新目录 materialization。保留原文件，回执记录每个 tag 的 old/new/reason | P1 |
| `magmom_auto.py`、`show_mag.py` | Wyckoff 分组，AFM 距离传播，slab 继承和吸附物识别，生成候选 MAGMOM | 新增磁矩候选规划和 OUTCAR 局域磁矩解析。候选必须明确是 FM/AFM/继承猜测，不能把猜测写成科学结论 | P1 |
| `fixslab`、`subfixslab`、`strain-pos.sh`、`poscar_mul`、`poscaralign` | 固定层、应变、超胞、对齐和批量几何操作 | 复用 supercell、defect、slab、geometry preflight。所有输出使用候选结构和 hash-bound lineage | P1 |

### C. 输入、收敛和运行诊断

| 站点入口 | 经验和算法 | MCP 方向 | 优先级 |
| --- | --- | --- | --- |
| `check` | 统一检查 INCAR、POSCAR/POTCAR 元素顺序、OSZICAR 电子/离子收敛和 `vib/` 虚频。缺文件时明确报告无法判断 | 新增统一 `vasp_check`/project assessment 视图，复用已有 readiness、parser、phonon 和 acceptance 工具。输出 `pass`、`warning`、`blocked`、`insufficient_evidence` | P1 |
| `VASP_check.py` | 从 OUTCAR/OSZICAR 提取耗时、电子步、力和能量序列。对力使用中值滤波、Theil-Sen 斜率、两端均值和尖峰计数。能量趋势与力趋势交叉诊断，并检查停滞 | 整份源码直接复制到 VASP 包，接入现有 force history、walltime monitor 和 `vasp_diagnose_convergence` handler。保留原函数与参数 | P1 |
| `check-DAV` | 用 `NSW`、`NELM` 和 OSZICAR 的 `F=` 行判断电子步是否频繁触顶 | 作为电子收敛诊断字段 `nelm_limit_contacts`，不能单独判定失败。与 OUTCAR 最后电子循环和 ionic progress 一起报告 | P1 |
| `check_mag_in_outcar.py` | 从 OUTCAR 局域磁矩表按元素上下界检查磁矩。当前实现偏 FM 且默认旧文件名 | 采用解析器输出逐原子磁矩表，再由用户提供的 element/site/total predicates 评估。不得写死元素或 `OUTCAR-` 文件名 | P1 |
| `check-tmp`、`checkall_vaspcal*`、`all_check_vaspcal_list_E*` | 批量目录遍历、能量汇总、缺文件检查 | 用 project batch/status/collect 和结构化汇总取代 shell 遍历。结果按任务 ID、来源路径和 hash 绑定 | P2 |
| `energy`、`force.sh`、`scale_for_energy_plot.sh` | 写出能量、力和作图派生文件 | 解析结果应返回结构化数据和可选派生 artifact，默认不在原任务目录覆盖写文件 | P2 |

### D. 振动、热修正和频率工作流

| 站点入口 | 经验和算法 | MCP 方向 | 优先级 |
| --- | --- | --- | --- |
| `vibrate_auto.py` | 匹配 bare slab 和吸附结构，识别吸附物，写 Selective Dynamics，复制 KPOINTS/POTCAR，生成 `IBRION=5` 输入和匹配报告 | 对接 `vasp_modeling_phonon_displacements`、project advance 和 `vasp_phonon_check`。把匹配、活动自由度、位移设置和 parent lineage 做成显式 receipt | P1 |
| `vibrate_nosubmit.sh`、`vibrate_show.sh`、`vibrate_submit.sh` | 从 CONTCAR 建 `vib/`，修改 INCAR，复制旧 PBS 模板并提交 | 只实现 portable prepare/preview/submit。禁止依赖 `~/docpu.pbs`、PBS `qsub` 或旧 `OUTCAR-` 名称 | P1 |
| `gather_vib.sh`、`nebanalysis.py` | 扫描旧目录和 `OUTCAR-` 中的 `THz` 行，汇总频率 | 使用 `vasp_parse_phonon`、`vasp_phonon_check` 和 NEB parser。支持标准 OUTCAR、收集目录和显式文件角色 | P1 |
| `Gibbs.py`、`GibbsFreeEnergy.py`、`SmallMolCalcZPVE.py` | 读取 OSZICAR 和振动频率，处理负模并计算 ZPE、振动熵和热修正 | 先补齐并核验 `GibbsFreeEnergy.py` 调用的实际 `Gibbs` 源码，再按作者/来源结论决定源码迁移；不预设算法替换方案 | P1 |

### E. NEB、反应路径和连续计算

| 站点入口 | 经验和算法 | MCP 方向 | 优先级 |
| --- | --- | --- | --- |
| `NEB-PRETREATMENT.sh` | 从 IS/FS 复制 CONTCAR/OUTCAR 和运行输入，创建 NEB 目录 | 复用 `vasp_modeling_neb_interpolate`、`vasp_neb_input_consistency_gate` 和 continuation staging。端点结构、元素顺序、IMAGES、POTCAR 身份必须绑定 | P1 |
| `nebmake.pl`、`multiplenebmake`、`neb_image_count.sh` | 插值、批量图像和图像数量处理 | 使用 pymatgen/ASE 或现有 NEB modeling adapter，输出稳定的 image manifest | P1 |
| `nebanalysis.py`、`nebmovie.pl`、`nebpos2xyz.sh` | 提取图像能量、频率、过渡态和轨迹 | 复用 `vasp_parse_neb`、barrier/project qualification。补充 image-level 缺失输出和能量参考的结构化报告 | P1 |
| `nebAutoContinue.sh`、`continue_neb.sh`、`nebagain.sh`、`nebpurge.sh` | 复制下一轮 run、重启或清理图像 | 使用受保护的 continuation/recovery workflow，保留父任务和每次输入 diff。禁止 shell `cp -r` 后无 manifest 提交 | P1 |
| `nebtsvib.sh` | 复制 TS 结构并准备过渡态振动 | 纳入 NEB → TS frequency 的显式阶段转换，复用 phonon preparation 和 qualification | P2 |

### F. 电子结构、电荷和后处理

| 站点入口 | 经验和算法 | MCP 方向 | 优先级 |
| --- | --- | --- | --- |
| `plot_dos.py`、`DOS.sh`、`pdos_spin_combine.py` | TDOS/PDOS 自旋正负半轴、元素/轨道求和、输出 dat/PNG | 复用 `vasp_parse_dos`、`vasp_parse_dos_band` 和 VASPKIT remote analysis。返回数据表和可选渲染 artifact，记录自旋约定 | P2 |
| `bandgap.pl` | 从能带占据判断带隙，支持 occupancy cutoff | 作为 band parser 的明确 cutoff/metallicity 规则，区分带隙、费米面穿越和不完整 k-path | P2 |
| `bandcenter.sh` | 从 `BAND_CENTER` 读取 s/p/d 带中心 | 纳入 band-center 后处理，保留原始积分窗口、费米能和 orbital mapping | P2 |
| `bader_nosubmit.sh`、`bader_delta.sh`、`bader` | Bader 运行、ACF 电荷、ZVAL 和位点电荷变化 | 复用 `bader_run_and_parse` 和 `vasp_charge_post_check`。POTCAR 只提供安全的 ZVAL 元数据，结果绑定 CHGCAR、AECCAR 和 ACF.dat hash | P1 |
| `chgdiff-auto.py`、`chgdiff.pl`、`chgsum.pl` | 自动建立 RF/bader-1/bader-2，计算 Δρ，推断 NBANDS，检测真空和偶极设置，输出平面平均 | 建立显式 CDD preparation/analysis route。三份密度的结构、晶格、FFT 网格、NBANDS、偶极设置和 fragment indices 必须一致 | P1 |
| `elf_nosubmit.sh`、`nouse-cohp_calculation.sh`、`getCOHP.py` | ELF、COHP/LOBSTER 输入准备和后处理 | 能力可选，使用 tool capability discovery。没有工具时返回可操作 blocker，不把站点二进制当作 MCP 依赖 | P2 |

### G. AIMD、机器学习和大型专用工作流

`AIMD-calculation*`、`rfcalculation_nosubmit.sh`、`chgnet-opt.py`、`submit_umlp.sh`、`vaspmethod.py` 和 `const_pot.py` 包含温度控制、机器学习结构预优化、反应场/电荷状态或站点模型的经验。它们应被拆成任务族和输入输出契约，分别接入现有 AIMD 检查、MLIP screening、electrochemistry 和 workflow facade。不能把站点 Conda 环境、GPU 型号、Python 路径或模型文件位置写入通用 MCP。

### H. 格式和几何工具

`xyzadd`、`xyzcat`、`xyzclip`、`xyzmove`、`xyzrotate`、`xyzscale`、`xyztruncate`、`dat2xyz`、`vasp2xyz*`、`xyz_split.py`、`xdat2xyz.sh`、`xsd2pos.pl` 等工具体现了用户对轨迹筛选、拼接、平移、旋转、缩放和转换的需求。优先复用 ASE/pymatgen 的结构表示，统一输出坐标系、周期边界、元素顺序和 lineage。C/C++ 二进制只有在性能测量证明 Python 路径不足时才考虑适配。

## 可直接借鉴的内容

代码级结论分为直接复用、需要适配、必须重写入口和不能复用四类。外部依赖可以保留，不改变源码是否可复制的判断。

### 1. 可以直接复制到生产包的源码

- `VASP_check.py` 可整份复制，调用入口接入现有 VASP audit/diagnose handler。
- `magmom_auto.py`、`MAGMOM.py` 和配套 `DFT+U-5-7.csv` 可复制，适配 CSV 资源读取及 MCP 输入/输出接口。
- `vibrate_auto.py` 和 `chgdiff-auto.py` 可复制其教师源码主体。VASPKIT、INCARModifier 和 NumPy 等依赖可以保留为目标集群/运行环境依赖。
- `jobsub`、`sjob.py` 的教师源码与授权模板可以复制，接入现有脚本预览和提交流程。
- `resqueue` 的源码主体可以复制并接入同一用户任务下已登记作业的优先级/分区调整。
- 其他代码级结论见下方审计表。任何复制均保留来源注释和本轮记录的源文件 SHA-256。

教师已授权复制的源码无需先转换成规格或通过行为等价测试，按下方代码级审计结论直接复制到现有生产模块即可。适配工作限于 MCP 调用参数、路径/模板配置、输入输出契约和必要的运行时兼容；算法重写不作为迁移前置条件。

### 2. 复制后需要适配 MCP 调用边界

- `VASP_check.py` 的中值滤波、Theil-Sen 斜率、端点均值和尖峰计数。
- `Slab_build.py` 的 slab 厚度/真空计算和层分析。
- `add_vacuum.py` 的保持结构比例的纯变换。
- `magmom_auto.py` 的 Wyckoff 分组、AFM 传播和吸附物识别。
- `vibrate_auto.py` 的周期最小镜像匹配和 Selective Dynamics 掩码生成。
- 已定位并读取 `GibbsFreeEnergy.py` 导入的 `Gibbs.py`。当前站点调用只累计振动热修正，平动与转动项为零。MCP 复用既有的固定几何 ASE 谐振模型并报告模数和虚频。
- `chgdiff-auto.py` 的 fragment subset、FFT 网格和偶极设置一致性检查。

复制这些代码时保留函数主体和来源注释，必要的改动限于 MCP 输入/输出、依赖声明、集群配置注入和输出路径；交互式入口可由结构化 MCP 参数调用，站点副作用通过目标路径和模板参数接入。

### 3. 第三方程序与非教师作者代码

- `cif2pos` 文件头标明 Copyright 2011 Li Zhu、GPLv3，并包含 cif2cell/Torbjorn Bjorkman 段落。不能按老师原创代码复制。转换功能由集群已有 VASPKIT 完成，VASPKIT 本体不复制。
- `qpeek` 文件头标明 Copyright 2006 Ohio Supercomputer Center。排除直接复制。
- `vasp_std`、`vaspkit`、`bader`、`qvasp`、`atomkit` 等第三方二进制及其打包归档。它们作为集群外部可选能力探测，不进入 Chem Compute 包。
- NumPy、pymatgen、SciPy、Matplotlib 等第三方依赖按项目依赖声明或目标环境提供，不复制它们的实现；外部依赖本身不是拒绝复制教师脚本的理由。

其余经本轮审计、没有第三方来源声明的站点脚本，按用户明确授权可复制。直接复制时保留来源、远端路径、SHA-256 和原作者/注释。VASPKIT 等命令可作为可发现的外部依赖调用，不要求将其移入 MCP。

## 代码级审计记录

本轮通过 SSH 读取了 32 个候选文件并下载源码快照到本机临时目录，没有写回集群。下表 SHA-256 标识 2026-11-25 读取到的远端源码版本。`直接复用` 表示源码主体可直接进入包并由现有入口调用，`需要适配` 表示源码可复制但需改入口、环境/路径或副作用，`必须重写` 表示原入口的语言/交互方式无法被 MCP 直接调用，`不能复用` 表示第三方来源或不适合作为产品功能。

| 集群文件 | 源码函数/入口与依赖、命令 | 固定耦合与副作用 | MCP 对应位置 | 结论 |
| --- | --- | --- | --- | --- |
| `check` | `parse_incar`、`parse_oszicar`、`parse_outcar`、`check_vib`、`parse_poscar_elements`、`parse_potcar_elements`、`check_poscar_potcar`、`print_report`。Python 标准库 | 约定 `INCAR/OSZICAR/OUTCAR/POSCAR/POTCAR` 和 `vib/OUTCAR`；只读，无写文件 | `tools/mcp/servers/vasp.py` 的 `vasp_validate_input_set`、`vasp_compute_task_audit`；VASP parse/readiness 模块 | 需要适配。解析函数可直接复制到 `chem_compute_vasp`，将终端打印结果封装成结构化报告，并修正缺文件/单点任务状态表达 |
| `VASP_check.py` | `parse_incar`、`parse_oszicar`、`scan_outcar`、`analyze_time`、`analyze_forces`、`analyze_energy`、`parse_structure`、`analyze_md_temperature`、`check_activity`。仅 Python 标准库 | 文件名按 VASP 输出约定；只读，支持 OUTCAR 尾部有界读取 | `chem_compute_vasp.force_metrics`、`parse`、`analyze`；`vasp_diagnose_convergence`、`vasp_compute_task_audit` | 直接复用。可把整份文件放入 VASP 包作为兼容诊断模块，由 MCP handler 调用纯解析/诊断函数；目录扫描和 CLI 保持不可达或由 MCP 传入数据 |
| `check-DAV` | `nsw_in`、`nelm_in`、`nsw_out`、`nelm_out`、`converge`。Python 2 `print` 语法 | 固定当前目录文件名；只读；无外部命令 | `chem_compute_vasp` OSZICAR/INCAR parser 和 convergence audit | 必须重写入口兼容层。逻辑短小但 Python 2 源码不可被当前 Python 解析；规则并入现有 parser 时保留 NELM 触顶计数 |
| `check_mag_in_outcar.py` | `ReadCONTCAR`、`ReadOUTCAR`、`SuggestedMAGMOM`、`CheckMagmom`、`CheckNEB`。标准库 | `Co` 磁矩阈值硬编码，弛豫默认 `OUTCAR-/CONTCAR-`，NEB 最多检查 100 图像；只读 | VASP OUTCAR parser、`vasp_validate_input_set` 与 task audit | 需要适配。可复制逐原子磁矩读取与 NEB 遍历函数，元素/阈值/文件角色改为参数，支持 FM 判据声明 |
| `show_mag.py` | 顶层代码展开 POSCAR 元素并读取 INCAR 的 `MAGMOM` | 固定当前目录，只读；输出到 stdout；样例元素集合硬编码且完整解析/映射功能有限 | `vasp_input_bundle_compile` 与输入摘要 | 需要适配。可复制显示/展开逻辑为 helper，移除元素硬编码并纳入结构化输入视图 |
| `MAGMOM.py` | 顶层读取 POSCAR、DFT+U CSV、INCAR，更新磁矩/DFT+U 参数 | `/public/software/bin/DFT+U-5-7.csv` 固定路径，GBK 编码；原地覆盖 INCAR。CSV 可由用户授权随代码复制，SHA-256 为 `16228fddc96a928459c340d4ea3ba2d6739829b73a2bf661a277e5b2e0e4b822` | `vasp_input_bundle_compile`、`parameter_reasons`、input materialization | 需要适配。源码和对应 CSV 都可复制为包资源，保持原表值；将 CSV 路径设为包资源路径，写入改为 MCP 候选 materialization |
| `magmom_auto.py` | `update_incar`、`get_wyckoff_groups`、`analyze_afm_pairs`、`propagate_afm`、`read_bulk_state`、`identify_adsorbate_atoms`、`run_bulk_mode`、`run_slab_like_mode`。NumPy、pymatgen | 依赖 pymatgen 对称性和 Outcar；交互问答；可覆写 INCAR、建编号候选目录、复制 POSCAR、追加 log、写报告 | `vasp_input_bundle_compile`、`vasp_modeling_tools`、结构解析和磁矩输出 parser | 需要适配。核心算法可直接复制到 VASP 领域模块，交互式 main 与路径副作用改由 MCP 参数/receipt 承接，候选生成与原始 INCAR 分离 |
| `Slab_build.py` | `orthogonalize_and_set_vacuum`、`analyze_layers`、`write_poscar`、`write_incar`、`write_kpoints`、`main`。NumPy、pymatgen | 交互式输入；默认写 POSCAR/INCAR/KPOINTS，含科学默认 ENCUT、EDIFFG、ISMEAR、LDIPOL 和 K 点密度 | `chem_compute_vasp.modeling.slab`、`vasp_modeling_slab_candidates`、`vasp_kpoints_plan` | 需要适配。结构处理函数可直接复制，交互和固定科学参数由现有显式参数/版本 profile 提供，输出走候选 materialization |
| `add_vacuum.py` | `read_poscar`、`calculate_current_vacuum`、`modify_vacuum_only`、`write_poscar`。NumPy | 输入支持 VASP5 简单布局；CLI 默认写 `POSCAR_modified`；对斜晶格方向、负缩放因子及 selective dynamics 的处理有限 | `modeling/transforms.py`、结构候选工具 | 需要适配。保留数值变换函数可直接拷入，读写改用 pymatgen/ASE 结构接口并接收输出目标 |
| `cif2pos` | `symmetry`、`atominfo`、`lattice`、`optAtom`、`p1atom`、`ord`、`wPOSCAR`；NumPy | 文件头包含第三方版权和 GPLv3/cif2cell 源码段；写当前目录 POSCAR | VASPKIT remote analysis/capability adapter | 不能复制 `cif2pos` 文件。CIF 转 POSCAR 可通过目标集群已安装的 VASPKIT 路由完成，调用而不打包第三方实现 |
| `kpoints.sh` | shell 网格生成 | 接收参数并输出/写 KPOINTS；不适配输出契约 | `vasp_kpoints_plan`、`vasp_input_bundle_compile` | 需要适配。网格选择行为可复制为 helper，改成结构化计划和候选文件 |
| `pot54.sh` | POSCAR 元素读取、循环拼接势文件 | `/public/software/bin/pbe-54` 固定库；覆盖 POTCAR，暴露受限势库路径 | `vasp_potcar_verify_order`、远端 VASPKIT POTCAR prepare | 需要适配。拼接流程可复制为配置化 provider，但不复制/打包 PAW 数据，不返回 POTCAR 内容，不默认为固定 PBE54 |
| `jobsub` | 32 个 Bash 函数，含 `parse_args`、`load_catalog`、`load_versions`、`validate_partition_choice`、`inspect_parent_do`、`render`、`print_list`、`main` | 依赖 Bash、模板树和集群元数据；读取 jobsub catalog；预览只输出，生成写 `.slurm`、覆盖 `do.pbs`、追加 `jobsub.log`；提示用户自行 `sbatch` | `chem_compute_project_prepare`、`project_submit`、`remote_cluster_profile`、reviewed script validation | 需要适配。可直接复制脚本生成器与模板目录，保持 VASPKIT/VASP 等外部软件作为外部 capability；将模板库随 MCP profile/资源包部署，调整 MCP 侧覆盖策略并确保 preview 与提交绑定同一脚本内容 |
| `subjob` | 复制 `~/do.pbs`、改 job-name、执行 `sbatch` | 固定 home 模板；直接提交；输入参数未安全引用 | `project_submit`、Slurm adapter | 需要适配。源码可复制，模板路径改为配置输入，提交调用接入现有 `project_submit`，不保留独立直接提交入口 |
| `submit_workflow.sh` | 生成 CHGNET 与 VASP 两个脚本，调用 `sbatch` 和 `--dependency=afterok` | 固定 NVIDIA4090、Samsung256、软件路径、Condа 环境、`vasp_std`；写当前目录脚本并立即提交两个作业 | project workflow/DAG、MLIP screening、VASP submit | 需要适配。可复制 afterok 依赖关系表达，具体环境和两阶段输入必须经现有 workflow contract 配置，站点路径不能硬编码 |
| `myq` | 单行个人队列快捷命令 | 账户硬编码为其他用户 | `remote_slurm_queue` | 不能复用。已有 MCP 工具完成该用途，源脚本账户不属于本用户；不纳入产品 |
| `qpeek` | Perl Slurm 输出查看器 | Copyright Ohio Supercomputer Center；外部 Slurm 命令；读作业输出 | `remote_job_detail`、`remote_log_tail`、remote monitor | 不能复用。第三方来源且现有 MCP 有同类工具 |
| `resqueue` | `parse_job_ids` 展开 ID/range；交互选择固定优先级、按 job ID 算优先级、恢复优先级、调整分区或按参考作业优先级计算 | 调用 `scontrol show job` / `scontrol update`；硬编码站点分区和优先级公式；可批量改变作业调度行为；没有实现 `scontrol requeue` | 当前 `remote_scheduler` 只允许只读 `scontrol show`；project task 已有 job ID/owner/workdir 绑定 | 可复用主体，需要适配 MCP。复制 ID/range 解析与优先级计算；仅允许从同一 project task 的已登记 Slurm job ID 选取，核对 owner 为当前用户后，更新该 task 的 priority/partition。屏蔽跨用户、跨 task 和任意 ID 批量操作；优先级/分区调整不等同于重提或重启运行 |
| `sjob.py` | `project_config`、`build_script`、`main`。Python 标准库 | 读取项目配置并生成 Slurm 脚本，调用 `sbatch`；项目配置路径及命令参数有耦合 | reviewed Slurm script、`project_prepare`/`project_submit` | 需要适配。可复制渲染器代码，改为 MCP 的 profile 和脚本审阅入口，不让工具自行读任意项目配置 |
| `vibrate_nosubmit.sh` | shell 创建 vib、复制文件和模板 | 复制 `~/docpu.pbs`，写/改 vib 输入和调度脚本 | `modeling/phonon.py`、project prepare | 需要适配。可复制文件角色和输入生成步骤，模板替换成 cluster profile |
| `vibrate_auto.py` | `read_poscar`、`write_poscar`、`min_image_dist`、`match_adsorbate`、`pick_contcar`、`main`。NumPy；外部 `INCARModifier` | 建/覆写 `vib/` 内容与报告，复制 KPOINTS/POTCAR；调用 `INCARModifier`；依赖 `~/docpu.pbs` 和 24→20 的 SBATCH 文本替换 | `modeling/phonon.py`、`vasp_modeling_phonon_displacements`、phonon project prepare | 需要适配 MCP 参数和路径。吸附匹配算法可直接复制；保留 `INCARModifier` 外部 capability，通过 profile 解析模板路径，MCP 指定隔离 workdir 并收集生成文件 |
| `gather_vib.sh` | `grep THz` 汇总 `vib/OUTCAR-` | 强制旧文件名，stdout 输出，无范围或解析完整性校验 | `parse_phonon`、phonon check | 必须重写接口。逻辑为旧文件约定的一行过滤，直接作为 MCP parser 不可靠；可以复制文件角色兼容规则 |
| `GibbsFreeEnergy.py` | 脚本调用自定义 `Gibbs` 模块 | 依赖未随脚本传入的站点 `Gibbs` 模块；要求 `OSZICAR-`、`OUTCAR-` 和温度 | free energy / phonon thermochemistry | 包装脚本可复制；补齐并核验 `Gibbs` 模块源码及来源后，才能对完整热力学实现作代码级结论 |
| `vfcals.py` | 读取 OUTCAR 频率并累计热力学项 | SciPy constants；写/追加 `tsresult`；Python 2 `rU` 模式；文件署名 Yanyang Qin, XJTU，当前无证据显示由老师编写 | phonon thermochemistry/parser | 当前不能归入老师授权代码。先按外部作者代码隔离；SciPy 依赖不是排除理由，取得对应作者授权后可复制并适配 Python 3/MCP 输出 |
| `bandgap.pl` | Perl 读取能带占据并按 cutoff 判定 | 依赖 Perl；旧输出格式/交互参数；输出文本 | `vasp_parse_dos_band`、band gap analysis | 需要适配。判定规则可移入现有 Python parser，阈值作为参数显式记录 |
| `bandcenter.sh` | 读取 `BAND_CENTER` 结果 | 绑定 VASPKIT 派生文件，无结构化校验 | VASPKIT postprocess route、DOS/band analysis | 需要适配。只迁移输入输出字段和积分窗口约定，MCP route 解析并返回 JSON |
| `plot_dos.py` | `read_dat`、`parse_element_and_spin`、`sum_columns`、`plot_tdos`、`plot_pdos_combined`、`plot_pdos_per_element`。NumPy/Matplotlib | 交互模式；从目录 glob `.dat`；生成数据文件/图片，避免覆盖依赖文件名探测 | `chem_compute_vasp.dos`、VASPKIT remote analysis | 需要适配。解析/求和/绘图函数可直接复制为可选渲染模块，MCP 接收明确文件并返回数据 artifact，不交互扫描目录 |
| `bader_delta.sh` | Bader/ACF 差值 shell wrapper | 依赖 `bader` 命令与运行目录文件；写差分输出 | Bader run/parse、charge post-check | 需要适配。命令参数和文件契约可迁移，Bader binary 仅作 capability，不打包 |
| `chgdiff.pl` | 两个 CHGCAR 文本密度数据相减 | Perl；检查/解析 CHGCAR 有限，输出差分文件 | 暂无与此等价的完整 CDD MCP route | 需要适配。数据操作可直接复制为 VASP parser 子模块，建议优先与 `chgdiff-auto.py` 的完整 CDD 流程合并入口 |
| `chgdiff-auto.py` | `read_poscar`、`write_poscar_subset`、`compute_nbands`、`detect_vacuum_direction`、`enforce_dipole_in_incar`、`verify_dipole_consistency`、`match_adsorbate`、focus parser、CHGCAR 读写、`planar_average` 和 plotting | NumPy；外部命令 `vaspkit`、`INCARModifier`；`JOBSUB_TEMPLATE_DIR` 默认 `/public/software/bin/templates` 且支持环境变量覆盖；创建/覆盖 RF、bader-1、bader-2、输入与后处理文件 | `vasp_charge_post_check`、VASP parsers、`modeling/electrochemistry.py`、project workflow | 需要适配 MCP 接口，不需移除外部依赖。老师源码、模板树、VASPKIT/INCARModifier 调用均可保留；部署模板目录并配置 profile/environment path，MCP 指定隔离 workdir 运行并收集产物 |
| `NEB-PRETREATMENT.sh` | 创建 NEB 图像目录，复制端点和输入 | 固定交互输入/目录命名、复制 OUTCAR 为临时角色名、mv 进图像目录、复制 `~/do-NEB.pbs`，可能覆盖已有文件 | `modeling/neb.py`、`vasp_neb_input_consistency_gate`、continuation staging | 需要适配。输入角色及端点选择代码可复制，目录创建/文件覆盖改为现有 NEB materialization |
| `nebanalysis.py` | `ReadVibModes`、`ReadE0`、`NEB.Read`、`Calculate_DavidSholl`、`Calculate_Finite_T`、`Show3Energies`。Python 2 `commands` | 输入目录由 stdin 提供；`chdir`；读能量和振动目录；输出 barrier/free-energy 文本 | `vasp_parse_neb`、NEB barrier/project qualification、phonon parser | 需要适配。能垒/温度校正逻辑可复制至 parser/qualification 模块，移除 Python 2 `commands`、chdir 和 stdin |
| `GibbsFreeEnergy.py` 的 `Gibbs` 外部模块 | 已读取站点主副本及振动热修正函数 | 从 OUTCAR 读取频率，站点包装从 OSZICAR 取电子能，按调用者设定的温度重复评估 | `outcar_harmonic_thermochemistry` 与现有 ASE 计算 | 复用现有实现。沿用站点的固定几何假设，极小值要求零虚频，过渡态要求一个虚频 |

### 函数级映射摘要

1. `VASP_check.py` 的 `parse_oszicar`/`scan_outcar` 对应现有 OUTCAR/OSZICAR parsers，`analyze_forces` 对应 `force_metrics.parse_force_metrics`，`analyze_time` 对应现有运行耗时/Slurm 观察结果，`analyze_energy` 与 `check_activity` 可合入 `vasp_diagnose_convergence`。这些函数基本不依赖站点环境，可直接进入 `chem_compute_vasp` 模块。
2. `check` 中输入一致性解析对应 `vasp_validate_input_set`，整合收敛报告对应 `vasp_compute_task_audit`/project analyze。当前 MCP 有对应入口，因此优先复制 parser 辅助函数与状态组合逻辑，不增加同功能第二工具。
3. `magmom_auto.py` 的 `get_wyckoff_groups`、`analyze_afm_pairs`、`propagate_afm`、`identify_adsorbate_atoms` 可复制至 VASP modeling。MCP 现有 INCAR materializer 承接候选写出，需新增的是函数包装/数据契约，不能让 CLI main 覆盖现有 INCAR。
4. `Slab_build.py` 的 `orthogonalize_and_set_vacuum`/`analyze_layers` 对应现有 `modeling/slab.py`，`add_vacuum.py` 的纯变换对应 `modeling/transforms.py`。代码可直接复制后由现有工具入口调用，避免新注册重复工具。
5. `vibrate_auto.py` 的 `read_poscar`/`match_adsorbate`/`write_poscar` 对应 `modeling/phonon.py` 与 phonon preparation。当前匹配算法可直接复制；POTCAR/KPOINTS 收集和 INCAR/Scheduler 文件写出由 project prepare 与 profile 路由完成。
6. `chgdiff-auto.py` 的 POSCAR 子集、NBANDS、真空、偶极、fragment 匹配、CHGCAR 差分和 planar-average 函数对应 `modeling/electrochemistry.py`、`vasp_charge_post_check` 和通用 VASP parsers。该脚本是本轮确认的最大 CDD 代码资产，除 `vaspkit`/`INCARModifier`/路径/模板调用外，其老师编写函数可复制至独立模块。
7. `NEB-PRETREATMENT.sh` 与 `nebanalysis.py` 的端点、图像和能垒逻辑分别对应 NEB interpolation/input gate/continuation staging 与 NEB parser/qualification。已有路径主体，不需要另建 NEB 工具族。
8. `jobsub`/`sjob.py` 中的配置驱动模板渲染对应 `project_prepare`/reviewed script/profile。MCP 已有提交审阅链，但需要将站点模板信息作为 profile 输入并确保 preview 与真正提交绑定相同脚本摘要。
9. `resqueue` 的 `scontrol update` 已接入项目任务级 Slurm 调整。任务登记提供作业号，调用者指定优先级、Nice 或分区。源脚本中的批量作业范围、参考作业优先级公式和站点分区均属于源站操作方式。
10. `cif2pos` 保持排除，CIF 转 POSCAR 可调用目标集群已安装的 VASPKIT。该调用使用现有 remote analysis/capability 执行边界，不复制 `cif2pos` 源码，也不把 VASPKIT 二进制带入 MCP。

### 模板与辅助数据

本轮检查了两个相关模板目录。`/public/software/bin/templates` 有 VASP `do.pbs`、LOBSTER `lobster-do.pbs` 和 `lobsterin` 三个文件；`chgdiff-auto.py` 通过 `JOBSUB_TEMPLATE_DIR` 环境变量读取模板。`/public/software/bin/jobsub_templates` 包含软件 catalog、版本 `meta.conf` 和 Slurm 模板，至少 32 个文件。模板和 CSV 是计算运行资源，不是 VASP/VASPKIT 二进制。

模板内容可以随授权源码复制，但 `do.pbs` 和 VASP `meta.conf` 中仍有 `/public/apps/VASP-baolu/...`、Samsung256、Intel module 等站点绑定。模板可作为 cluster profile 的初始资源，executable、partition、launcher、module initialization、MPI、核数和 walltime 需由目标集群 profile 提供。`DFT+U-5-7.csv` 可作为 `MAGMOM.py` 配套资源一并复制，保留原始字段和值，通过包资源路径读取。

### 比较后的复用结论

- **直接复用** `DFT+U-5-7.csv` 按原始字节随 VASP 包分发。收敛诊断沿用 MCP 已有解析和分类，复用 `VASP_check.py` 的趋势规则。
- **适配后复用** `MAGMOM.py` 的元素取值、`vibrate_auto.py` 的匹配顺序、`chgdiff-auto.py` 的三份电荷差分与平面平均、`resqueue` 的 Slurm 更新命令都已接入上方列出的工具。
- **由现有 MCP 实现覆盖** `check` 的输入核验、`Slab_build.py` 和 `add_vacuum.py` 的常规结构变换，以及 NEB 输入准备和基本能垒解析。
- **需要适配** 体相 Wyckoff 分组与 FM/AFM 翻转规则、Bader 价电子差、PDOS 列选择和差分电荷片段准备均已接入生产入口。磁态向 slab 继承使用显式位点映射替代按 Wyckoff 组比例推断。CDD 从对应母体系的本地 POTCAR 选取已有 PAW 数据集，并用 pymatgen 写出片段输入。
- **必须重写接口** Python 2 的 `check-DAV`、`nebanalysis.py` 和按固定文件名运行的 `gather_vib.sh` 通过现有结构化解析入口承接。NELM 触顶作为观测值，收敛结论沿用原分类器。
- **保留现有实现** `jobsub`/`sjob.py` 的 VASP Slurm 脚本与现有 profile、渲染和项目提交重叠。站点的通用 Python/sbatch 入口及固定 GPU 分区未纳入。CIF 可通过目标集群上的 VASPKIT 走现有 `vaspkit_run_task` 远端入口。
- **排除站点文件** `cif2pos`、`qpeek` 由第三方编写，`myq` 写死其他账号。CIF 转换使用现有 ASE 路径或目标集群提供的 VASPKIT。VASP、VASPKIT、Bader 及 Python 库由环境提供。

### 审计源码 SHA-256

下列哈希对应本轮从 `/public/software/bin` 读取到的 32 个文件。原始哈希用于追踪接入逻辑的站点来源。

| 文件 | SHA-256 |
| --- | --- |
| `Gibbs.py` | `180012a16128c1f9bf721c165078ce69533e12adee7bd364daef8d57357a0606` |
| `GibbsFreeEnergy.py` | `df76ebb9b8470290d34a45c7fb0ac5214f292e8f4638be29b38e9e56a40c419c` |
| `MAGMOM.py` | `03802340605c1b6b9ec09773c53030aa360adf7c7ee60dc312cdce8a70864ea8` |
| `NEB-PRETREATMENT.sh` | `c8fc3e98e05131350cdd3e49b3ab4aa9de4c132c3abdebcd876d011bf612c831` |
| `Slab_build.py` | `15818bce61561d056eaca842cfe97b7e9ba508004a6a479a67ccb58e50e3c381` |
| `VASP_check.py` | `25337509c13bcebb52163f6316215688008182c72008939708edc0beb9ac10fe` |
| `add_vacuum.py` | `9dab9617b517185934bd65ea2f578ce868cd2986eb27fd6dc939ba07acfad604` |
| `bader_delta.sh` | `e9a3d8fff99f61a1eacdbcefbf9b94d06fbdc4e9d5f4cdef2338630b1b2e4b16` |
| `bandcenter.sh` | `bf13fca8ab7b2381ed5070909fa566d9ccfc38e8d3d718712868bb5b0f6c7e4f` |
| `bandgap.pl` | `269f1b0110084d9aa4042c1cb1dd88d8d6905f7147708a488279fbc2773fc9fc` |
| `check` | `43f92a90e3531386b1c8590282a8c82faf2d7e8d9d94e07d6a48415fe3338365` |
| `check-DAV` | `ab2e5d7a763c2189811332db5a79d2a76156471dec5dcbc7f9e23986dc95aca2` |
| `check_mag_in_outcar.py` | `510ac37c5f4a87147bcb6c32ef9781b6e002f9eb1dfc20a719eb51cc9219289f` |
| `chgdiff-auto.py` | `10d466fd8c4c8a26ed7b9de1ee13a2d55dd959b4b115ab1ca3687b911bb6b725` |
| `chgdiff.pl` | `509167202c781bf454f725bae03bf0037b16c299538d9444f9920d042e30359e` |
| `cif2pos` | `0eff76aac1060604399ddb8de3fc793f3befbff5ead65c17be56816df3f28f27` |
| `gather_vib.sh` | `cde5fdc6af8d42fb5a03dd40ad3cd4997a60459b8f0c979692d2644a06ba8d58` |
| `jobsub` | `3af1d9d2315289a8a8150d95c47ee4088c66230ba09cd2ad2c4f750b7d3d7182` |
| `kpoints.sh` | `4ada83f65d8c8fde0eb6313435c6abc9eb1d3a8b9a07aa5c29b9ae96178b102b` |
| `magmom_auto.py` | `d3c73a2e0637b947e8aaab39db5c73bfcefabecd7fb9081a19ae846b7cd15d42` |
| `myq` | `b7f7a46b6c17a14f3a0f5e013c3835f524915052e59410ca4b3f5deca85835a7` |
| `nebanalysis.py` | `13935464f3e8500a89a5dcf2098924f3a85a1efb2cfb8308e250dec60307d25f` |
| `plot_dos.py` | `1385d6836b112ef4b96c96b4df807c227fa7ba898eed3a5c010f536785666249` |
| `pot54.sh` | `69a261a2975c1ddfcb1e146704e1b6848a352474d5a983bfe2df39f6762ba282` |
| `qpeek` | `3721c38b14c584ade76cf46b92f61613abfd27a540600460d7f9da656112d71c` |
| `resqueue` | `3ddc7a36df04e6ef817621dfe7241c7747977f2fa26a38f02d56ddd4749f656c` |
| `show_mag.py` | `d02680556634662d0ed19cd3a6f11f9c1fed5797a9a8bd95f09b8903d33727e1` |
| `sjob.py` | `ce1ad5d7c7f4cec75ce10c0bd8c8badcc85011f8ff0216978986c6e1efae7b9d` |
| `subjob` | `98c7125839ff6f536074e47d23c390a0f6b2b8861e140bad95f411f26d6e36a6` |
| `submit_workflow.sh` | `b81d6f7365821e0dbb914a37d13f07fec7ad5728d4e527c4cfbe3794b1972856` |
| `vfcals.py` | `48668ff11cb97c0f936ca719c94f7276ea886e604e75614d8268db7c2470202d` |
| `vibrate_auto.py` | `e70e9108a5d97c0b4a739c3c2374b4556273699ce0a116ff064fbdb9f2ef1ce9` |
| `vibrate_nosubmit.sh` | `11b8e427c341ac87cedbe0f489add1921b61a19349b965ebda721e4c3dabb8ed` |

## MCP 优化方向

以下为最初盘点提出的方向。实际覆盖和剩余事项见下方的逐项复核。

### P0：跨集群运行基础

1. 从 `jobsub`、`sjob.py` 和模板库复制配置解析与脚本渲染实现，接入现有 `ClusterProfile` 与 capability discovery。至少覆盖 scheduler、partition、launcher、module initialization、VASP executable、MPI library、VASPKIT/Bader/phonopy 能力、POTCAR source、模板根、路径根和用户队列。
2. 将 profile 与 reviewed script、资源、输入 bundle、executable 摘要和 output manifest 绑定。预览、提交和执行使用同一份脚本字节。
3. 给 Slurm/PBS/本地受限执行定义统一的 submit/status/collect contract。没有某个站点工具时由能力报告返回 `unavailable`，不影响其他能力。
4. 保持所有输出位于用户指定目录，禁止依赖 `~/docpu.pbs`、固定账户、固定 POTCAR 路径和旧文件名。

### P1：日常 VASP 可靠性

1. 完成统一 VASP assessment，合并输入、输出、收敛、力/能量趋势、DAV、耗时、磁矩、频率和文件完整性结果。
2. 将完整 `VASP_check.py` 源码复制进 `chem_compute_vasp`，保留函数、参数与注释，并从现有 VASP audit/diagnose handler 调用。
3. 建立磁矩计划/解析/判据，支持 FM、AFM、SOC/非共线的明确限制和输出。
4. 完善 phonon prepare/analyze/thermochemistry，使 `vib/` 只是目录布局，不是隐含协议。
5. 完善 NEB 的端点、image manifest、继续计算、TS vibration 和 barrier qualification 链。
6. 实现 CDD 的显式 preparation 和 analysis，禁止三份密度使用不一致的晶格、FFT 网格或偶极参数。
7. 增加 task-scoped scheduler update，支持对当前用户同一 project task 已登记 Slurm 作业调整优先级/分区。源脚本没有的 requeue 行为按独立 scheduler API 能力实现，不从 `resqueue` 推断。

### P2：可选后处理和交互体验

1. DOS/PDOS、band gap、band center、Bader、ELF、COHP 统一为 parser + analysis + optional render。
2. 结构/轨迹转换、筛选和几何变换统一为无副作用的候选输出。
3. 对 `vaspkit`、Bader、LOBSTER、phonopy 等提供 capability adapter 和版本/输入/输出验证。
4. 对批量目录检查和 workflow 自动推进提供 manifest、依赖和失败分支状态，不靠 shell 复制目录。

## 集成核验

首批生产实现的核验范围包括变更文件的 Ruff 和语法检查、仓库契约、独立安装清单、CSV 哈希和 MCP `initialize`、`tools/list`。队列入口在 compute 的 daily 和 full 配置中注册。收敛、磁矩、振动和差分电荷参数在 VASP 工具中注册。按本次范围，远端队列操作、跨集群运行及科学行为留待实际使用验证。

## 后续逐项复核

| 范围 | 生产入口和剩余事项 |
| --- | --- |
| `VASP_check.py` | `vasp_diagnose_convergence` 使用已有耗时、受力和收敛解析。站点的 MD 温度窗口统计接入 `vasp_parse_aimd`。站点终端输出和文件活性启发式未移植。 |
| `check` | `vasp_compute_task_audit` 在本地和远端审计中查看 `vib/OUTCAR` 或 `vib/OUTCAR-`。远端大文件可读有界尾部，报告标记为部分观测。 |
| 磁矩 | `magnetic_order.mode=distance_afm` 接入最短反号对距离和逐邻居传播，显式给定目标锚点及需排除的原子，传播冲突和未覆盖位点进入回执。`MAGMOM.py` 只改 MAGMOM。其他 DFT+U 参数继续使用显式 INCAR 设置。 |
| 振动 | 项目日常推进已有 `static → frequency`、`IBRION=5` 和 KPOINTS/POTCAR 继承。频率入口支持单个 OUTCAR 的谐振修正，并可用 `frequency_outcars` 汇总显式指定的多个频率文件。 |
| NEB | 已有续算暂存、图像来源清单和续算提交链。`vasp_neb_qualify_barrier(prepare_ts_frequency=...)` 按通过复核的过渡图像、匹配的 CONTCAR 和 INCAR 生成独立频率输入。热修正通过调用者绑定的三份频率文件评估。 |
| 差分电荷 | 可从母体系 POSCAR/CONTCAR 和显式 FFT 网格一次准备 system、slab、adsorbate 三套输入。审阅结果包含真空间隙和可选的 NBANDS 估算。密度相减前可核对三个 INCAR 的 ENCUT 和偶极设置。提交与回收通过现有项目工具逐任务执行。 |
| DOS / PDOS | 指定文件与轨道后可导出求和 DAT 和 PNG。DAT 保留原数据符号，PNG 将自旋向下绘在负半轴。一次调用输出一张图。 |
| 带隙 | `vasp_parse_dos_band(occupancy_cutoff=...)` 提供可选的站点占据判据，报告 EIGENVAL 表的完整性和各自旋带边的分数 k 点。旧 OUTCAR 文本入口未移植。 |
| ELF / COHP | `vasp_charge_post_check` 可生成 ELF 和 LOBSTER 所需的 VASP 参考输入，并读取 ELFCAR 网格。LOBSTER 输入和 NBANDS 由调用者指定。`lobster_run_and_parse(cohp_label=...)` 使用 pymatgen 返回分自旋的键合和反键合曲线。第三方署名的 `getCOHP.py` 不随包分发。 |
| 批量 / 轨迹 | `vasp_compute_task_audit(task_directories=...)` 审计显式列出的本地任务。`structure_convert_with_ase` 支持按索引抽帧和按输入顺序拼接轨迹。 |
| AIMD / MLIP / 电化学 | `aimd_temperature_schedule` 返回纯 DFT 退火和恒温输入候选。`vasp_parse_aimd(slow_growth=...)` 选择并积分 REPORT 的 Blue Moon 坐标。CHGNet 预优化由已有 MLIP 路径覆盖。`fixed_charge_series` 从 OUTCAR 或显式 LOCPOT 真空窗口和费米能拟合固定电荷功函数。站点的 MLFF 训练和重拟合、Slow Growth 的 ICONST 准备及自动电荷调度仍未迁移。 |
