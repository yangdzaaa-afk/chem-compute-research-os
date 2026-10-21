# VASP 日常项目工作流

适用于 `assist` 和 `reproducible`。继续复用项目许可，内部操作票据与执行记录自动生成；不要求研究决策包或研究审批。`controlled` 及正式科学结论保持原有边界。本文入口可以由 Codex 连续调用，不需要为每一步重复申请许可。

## 最短入口

1. 用 `chem_compute_project_tasks` 恢复已有任务上下文。已有直接 SSH 作业用 `chem_compute_project_adopt` 接管，提供准确的作业号、目标、项目根目录和工作目录；接管核对所属用户，不授予额外执行权限。
2. 用 `chem_compute_project_prepare` 准备输入。集群已有 POTCAR 时提供 `remote_input_sources: {"POTCAR": "/project/root/reference/POTCAR"}`，本地只需 INCAR、POSCAR、KPOINTS。所有远端源和目标均须在许可项目内，目标目录必须全新；复制后逐文件核验 SHA-256。
3. 用 `chem_compute_project_submit` 排队。可显式选择 `launcher: "srun"` 或 `"mpirun"`；后者使用声明的 `ntasks`。MPI 类型参数只适用于 srun。节点繁忙可以排队，故障、维护、排空节点不能作为候选。
4. 用 `chem_compute_project_status`、`chem_compute_project_reconcile` 查看队列、终态记账和不确定提交。用 `chem_compute_project_collect` 收集原始输出到项目内的新目录。
5. 用 `chem_compute_project_vasp_assess` 检查收敛及化学身份。用 `chem_compute_project_advance` 在通过检查后生成下一阶段，`submit_next=true` 可接着执行已有准备与提交入口。

首次保存后可以主要使用 `project_root`、`task_id`。许可、目标、启动器、资源及科学检查设置会保存在仓库外的任务记录中。`chem_compute_real_run_plan` 和 `chem_compute_project_route` 提供以上路由。

## 排队与总并发

项目许可可声明 `max_concurrent_nodes`。未单独声明时，使用现有许可中的节点上限作为保守的项目总上限，避免重复申请许可。调用者不能通过提交参数放大许可上限。

提交在项目锁内重新读取当前用户的完整队列，包含项目目录下的直接 SSH 旧作业和已排队作业；将超出剩余节点预算的前序作业转换成 `afterany` 依赖。任务可提前排队，实际等待资源或依赖完成。科学父任务可同时声明 `scheduler_dependency: "afterok:12345"`；无效依赖按 Slurm 规则终止等待。

节点白名单表示允许的节点集合，通过排除其他节点表达，不能把整个白名单写成 Slurm 必须同时分配的 `--nodelist`。调度器可在许可集合中选择实际节点。

批量任务使用 `chem_compute_project_batch`，每项必须有不同的任务标识和工作目录。它生成独立的作业，复用同一总并发限制，失败或提交不确定时停止后续提交。此批处理不是原生 Slurm 数组；单目录 `array` 参数会明确拒绝，避免多个元素竞争同一套 VASP 输出。

总并发约束适用于经过本提交入口的工作。其他客户端绕过项目锁新提交的作业不受本程序控制；每次新提交会重新观察这些旧作业，但程序不能替代集群账户级调度策略。

## 科学检查与方法

`scientific_spec` 保存项目明确的方法设置。至少包含方法标识 `method_profile`、版本 `method_version`；优化还需活动自由度受力阈值 `force_threshold_ev_per_ang`。结构检查使用 ASE 的 POSCAR、周期性距离和约束处理，不改变优化器、不锁键、不自动重试。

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

静态阶段要求明确的 `IBRION=-1`、`NSW=0`、`ISTART=0`、`ICHARG=2`。局部频率要求 `IBRION=5`、`NFREE=2`、正数 POTIM 和非零 NSW，以及明确的全新电子起点。阶段设置由调用方的方法决定，程序不会静默挑选步长、精度或科学参数。

已通过接管或调度记账确认结束的历史任务，不自动绑定可能已被调度器清除的旧作业号；科学检查和输入哈希仍须通过。尚未确认结束的父作业默认使用 `afterok`；也可明确声明下一阶段的 `scheduler_dependency`。

从中断优化恢复时，`chem_compute_project_recover` 的 `recovery_mode: "final_geometry"` 使用经过物种、约束及身份检查的 CONTCAR 作为新 POSCAR；原始输入恢复仍使用 `"original"`。CONTCAR 读取与后续复制绑定哈希，变化时停止。几何恢复要求原 INCAR 声明全新电子起点，不自动混用旧 WAVECAR/CHGCAR；二进制电子检查点续算不在本恢复入口内。

阶段推进是有界的工具操作：Codex 在观察、收集完成后可以继续调用它。它不会安装后台服务，也不承诺在会话结束后继续推进尚未完成的计算。

## 局部频率与自由能

局部频率检查预期模式数等于活动自由度数，要求相应的位移电子循环完整且全部收敛。温度 `temperature_k`、小虚频策略 `small_imaginary_policy`、阈值 `small_imaginary_threshold_cm1` 必须明确。策略支持拒绝 `reject`，或在指定阈值内取绝对值 `absolute_below_threshold`；大虚频、零模式和不完整证据阻止验收。保留原始模式和处理记录。

振动修正使用 ASE `HarmonicThermo`，输入单位 eV，输出为吸附物局部谐振近似的 Helmholtz 修正；不冒充气相平动、转动、溶剂或电极电势修正。

`chem_compute_project_free_energy` 汇总三项已经定义好的差值：`delta_static_ev + delta_frequency_ev + delta_reference_ev`。每个状态必须声明 eV 单位、相同方法及温度、证据引用和带符号的参考计量。它保留三项分量，不使用通用 Hartree 最低能归零表代替 VASP 自由能。参考态和科学解释仍需来自项目明确的方法。

官方依据：[Slurm sbatch](https://slurm.schedmd.com/sbatch.html)、[ASE thermochemistry](https://ase-lib.org/ase/thermochemistry/thermochemistry.html)。
