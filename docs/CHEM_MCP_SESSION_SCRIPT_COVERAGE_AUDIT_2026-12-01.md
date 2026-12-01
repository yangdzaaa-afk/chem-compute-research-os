# Chem MCP 会话手写脚本覆盖对照

审计日期：2026-12-01
对照版本：提交 `553b57f5` 及当前已安装的 Chem MCP 源码能力
范围：本机含 `chem-compute` MCP 调用的会话与会话内写入/执行记录

## 结论

**目前不能把这些会话里的手写脚本整体判为已被 Chem MCP 替代。** MCP 已覆盖常规任务准备、提交、状态、回收、解析、接管/恢复，以及部分结构筛选和 MLIP 评分；会话中仍有多类脚本承担 MCP 没有的专用功能：跨表面反应候选生成、可恢复的多模型文件批处理、教师模板及本征物理量专属审计、含 POTCAR 和特殊 checkpoint 的远端组装提交，以及自定义电子结构/几何资格判定和报告生成。

本表使用以下标签：

- **已替代**：MCP 对同一输入、同一范围和同一输出完成了脚本承担的操作。
- **部分替代**：MCP 覆盖通用步骤或子集，脚本仍承担关键专用步骤、批处理、持久输出或科学判定。
- **仍需脚本**：该功能不属于现有 Chem MCP 工具能力，或会话中实际 MCP 路径不能完成它。

审计检索到 90 个含 Chem MCP 调用的会话文件，并抽出 654 个仓库外 `.py/.sh/.mjs/.js/.r/.jl/.pl` 文件变更路径。这个 654 是**代码变更路径数，不是 654 个已执行脚本**：它包含测试、可复用应用/库源码、临时探针、表格/文档生成器和同类脚本的不同实例。下表按相同功能归并重复的逐作业文件；只有会话命令结果、MCP 返回或执行记录能证明实际效果的地方才写为已发生。脚本被创建/修改本身不证明运行成功。

## 先区分能力缺失、调用受阻和未调用

覆盖状态回答“功能能否由 MCP 完成”；原因分类回答“Agent 为什么最后写/运行了脚本”。同一项可以是 **MCP 已有该功能，但本次调用被挡**，不能把它记成 MCP 功能不存在。报告行中的原因按以下方式理解：

- **有能力、调用受阻**：对应 MCP 工具已经实现这个工作；会话中的实际调用因配置、路径、资源合同、schema、adapter 或结果记录接口阻断。应该先修可达性/合同与报错恢复，再判断是否需要新功能。
- **有部分能力、仍缺功能**：MCP 完成通用阶段，但脚本仍做任务专属变换、批处理持久化、科学判定或输出编排。
- **没有发现 MCP 调用**：会话记录中没有针对该操作的 MCP 尝试。只能标记“未尝试/选择脚本”，不能推断工具失败或功能缺失。Agent 选择与工具发现流程需要另审。
- **MCP 以外的应用功能**：GUI、工作簿、团队工具包等并非计算 MCP 的职责。

跨 90 个会话的结构化 blocker 统计能看到调用受阻不是少数现象。以下是**错误码出现次数，不是独立任务数**，同一任务反复预览/重试会重复计数：

| 观察到的 blocker | 次数 | 更像哪类问题 |
|---|---:|---|
| `remote_root_not_configured` | 67 | 目标/全局配置未带入。工具没有机会执行目标操作。 |
| `dedicated_remote_tool_required` | 20 | 通用 `chem_compute_call_tool` 拒绝，需发现并改用专用远端工具；不是远端功能缺失。 |
| `layout_directory_role_invalid` / `layout_directory_depth_exceeded` / `remote_workdir_outside_project` | 13 / 15 / 10 | 目录合同和真实课题目录树不匹配；部分旧深度问题已有当前代码兼容，仍要复测原输入。 |
| `authorization_walltime_scope_missing` / `authorization_memory_scope_missing` | 13 / 4 | 项目租约未表达该资源维度；工具保持 fail-closed，Agent 转去 fallback。应优化资源契约或提示用户补值，不能自动猜。 |
| `reviewed_slurm_script_resource_mismatch:*`、`reviewed_slurm_script_directive_invalid`、`reviewed_slurm_script_explicit_nodelist_required` | 17 合计 | 用户已有脚本/资源的表达与 MCP 解析器合同不一致；这是现有提交能力的可达性问题。 |
| `ssh_fallback_successful_submit_receipt_required` / `record_required_fields_missing` | 39 / 26 | fallback 已提交或有回执，但 `real_run_record` 没有接受记录字段；执行成功与 MCP 记录成功必须分开，需补记录适配。 |
| `monitor_project_root_required` / `monitor_not_found` | 36 / 19 | 监控工具调用上下文/ID 未恢复或未传全；多数属于 Agent 调用与上下文恢复问题，不等于没有监控功能。 |

这能支持“很多脚本是在 MCP 已有功能却调用受阻后出现”的判断，但不能把所有脚本自动归因于阻断：**没有 MCP 尝试的操作应单独标成 Agent 未使用/未知原因**。本审计只在有对应工具调用和 blocker 的行上归因于阻断；其它脚本按功能差距或 MCP 外应用归类。

## 逐项功能对照

### Ag / AgSn / Sn 肟到胺流程（2026-12-01）

| 手写脚本 | 输入 → 输出与实际效果 | MCP 对应工具及差距 | 状态 |
|---|---|---|---|
| `tools/prepare_two_substrates_20261130.py`、`tools/finalize_local_slab_screen_20261130.py` | 已有 AgSn 表面/β-Sn CIF、选定 Miller 面和层/真空规则 → AgSn(111)、β-Sn(101) slab、POSCAR/CIF、selective-dynamics 元数据、模型预筛导出、重读校验和图。脚本声明 β-Sn (101) 是由 XRD 选峰得来的建模假设。 | `vasp_modeling_slab_candidates`、`vasp_validate_input_set` 和本地 MLIP screen 覆盖标准几何/筛选；不会从项目特定 XRD 解释复现 Miller 面决定，也不会重现这套双格式导出/图表及假设注记。 | **部分替代** |
| `tools/wyp_oxime_candidates.py` | 催化剂表面 `CONTCAR`、分子 SMILES/反应物种 → 分子几何、吸附 POSCAR、candidate manifest。实际生成的 manifest 含 660 个候选，覆盖 Ag、AgSn、Sn 与多个反应中间体/位点/取向。 | `vasp_modeling_adsorbate_candidates` 可从 slab 和 adsorbate 生成通用吸附候选；`chem_compute_project_structure_screen` 可消费受检 manifest。未覆盖这套以反应网络/SMILES、E/Z、C/N 加氢自由基和产物守恒约束为核心的完整 660 项构建流程。 | **部分替代** |
| `tools/wyp_mlip_screen.py` | manifest、5 个模型家族的精确权重/环境 → 含候选 ID、能量、力、权重与环境 provenance 的 JSONL；relax 模式还写逐轮轨迹、日志和新 POSCAR，并能断点续跑。实际结果：初筛 3 个模型各 660 行；MatterSim 分段优化 94 个候选；5 个模型对 94 个优化后结构复评分。 | `chem_compute_project_structure_screen` 的 `local_mlip`、`all_frames`、`mlip_compare_model_agreement` 可做本地批量评分、有限优化和相对排名；不提供这段脚本的每候选文件落盘、跨模型/环境长任务恢复、逐轮 ASE trajectory/log 以及同一套最终文件回读流程。 | **部分替代** |
| `tools/wyp_screen_review.py` | 初筛分数、relax 输出、五模型复评分 → 逐模型归一化、连接关系/吸附距离/E-Z 复核、shortlist 和最终选择。实际从 94 个 relaxed 结构选出 33 个进入 DFT 输入。 | `mlip_compare_model_agreement`、`vasp_modeling_rank_candidates` 能比较成功评分和排名；没有这套“跨五模型共识排名 + 反应中间体连接/几何条件 + 每组最终一个 DFT 候选”的专用筛选策略。 | **部分替代** |
| `tools/wyp_reference_inputs.py` | 反应网络、选中结构、H₂/H₂O/分子/洁净表面参考、桌面教师 INCAR → 频率与静态/吸附任务输入、MAGMOM、task manifest、资源脚本及哈希。 | `chem_compute_project_prepare`、`vasp_input_bundle_compile`、`vasp_materialize_input_bundle` 可准备支持范围内的常规 VASP 输入；不生成本项目整套反应网络参照与桌面教师模板的逐字兼容变体，也不自动推导项目专属中间体参数。 | **部分替代** |
| `tools/wyp_audit_inputs.py` | 教师 INCAR、生成任务输入及 POSCAR → 模板骨架、原子序、磁矩和任务输入一致性报告。最终记录称 33/33 通过；会话中较早的一次审计曾失败，后续修复输入后通过。 | `vasp_validate_input_set`、`vasp_task_readiness_audit`、`structure_adsorption_preflight` 覆盖结构/文件完整性、部分吸附几何与输入规则；不执行教师模板骨架逐行保真和此项目的完整 33 项逐原子审计。 | **部分替代** |
| `tools/wyp_remaining_references.py` | 参照任务清单与输入模板 → 七个分子/洁净表面参考任务包及 Slurm 脚本。 | `chem_compute_project_prepare` 可逐任务预检；研究编排/项目任务工具可维护任务身份与依赖，但没有此专用参照集合的一次性构建器。 | **部分替代** |
| `tools/wyp_stage.py` | 已哈希的 INCAR/POSCAR/KPOINTS/Slurm 文件和 POTCAR 元素顺序 → 通过 SSH 写入隔离远端目录、校验摘要、`bash -n`、`sbatch --test-only` 回执。会话执行记录确认该 fallback 用于 33 个吸附任务和 7 个参考任务。MCP 失败理由记录为目录深度限制及 native VASP remote POTCAR preparation 未连接。 | `chem_compute_project_prepare` 和已有 `mcp_vasp_staging` 有通用输入/POTCAR 预检与 staging；`chem_compute_vasp` 的 native `ProjectEngine` 仍以 `native_vasp_remote_potcar_preparation_not_connected_supply_complete_local_bundle` 阻断这种本地老师输入加远端 POTCAR 拼装路径。旧目录深度报错在当前路径绑定代码中已有兼容处理，应复测；不能据旧会话报错断言当前仍存在。 | **部分替代** |
| `tools/wyp_submit.py` | staged manifest、租约、节点/分区/依赖 → 远端队列冲突核对、Slurm 提交、作业详情与防重复回执。实际提交 33 个吸附任务（45186–45218）和 7 个参照作业（45234–45240）；后者的 MCP 快照仍显示 PENDING，不能算科学结果。 | `chem_compute_project_submit`、`chem_compute_project_adopt`、`chem_compute_project_reconcile` 覆盖正常项目提交、接管和不确定提交。该会话早期调用曾因 `reviewed_slurm_script_directive_invalid` 被挡；之后一次预览成功，但历史 `execute=true` 因 `explicit_walltime_required`、`explicit_memory_required`、`engine_adapter_changed_check_stale` 被阻断，随后由脚本直接 SSH 提交。前两类是已有提交功能被参数/解析和资源合同挡住，adapter 分流已在本轮修正；尚未对这 7 个真实 task 重放验证。缺 walltime/memory 的执行仍会阻断。`real_run_record` 当时也未接受该脚本 receipt。 | **部分替代：主要是调用受阻，仍有记录合同缺口** |
| `tools/wyp_center_queued.py` | 25 个仍排队作业的精确 job/path/POSCAR → 计划、原文件备份、同一表面内 x/y 周期平移、摘要与原子级不变量验证，再 hold/写入/release。执行记录称 25/25 更新并释放；运行中的 45189 未修改。 | `chem_compute_project_adjust_queue` 能改队列属性，`structure_adsorption_preflight` 可审查吸附几何；没有“精确目标排队作业、先 hold 和备份、原子写 POSCAR、比较每对 MIC 距离、验证后 release”的完整安全动作。 | **仍需脚本** |
| `执行记录.md` 内的 H₂ 频率小脚本/命令 | VASP OUTCAR 频率块 → 识别内部 H–H 伸缩与外模，得到约 4319 cm⁻¹ 和伸缩 ZPE 约 0.2678 eV。会话记录确认其用于排除平动/转动外模。 | `vasp_parse_phonon` 可解析声子/振动输出；但会话使用的 H₂ 单分子模态筛选与自由能账本约定仍需专用审查，不能把解析成功等同于频率/热修正资格通过。 | **部分替代** |

### ZRT 七金属、Zn、Zn/Ni 与 Sn 任务（2026-11-17 至 2026-12-01）

这些会话在 `zrt-seven-metals/work`、`zrt-zn/work`、`zrt-znni/work`、`gaussian_automation_workfiles` 等目录写入了多份逐作业变体。将重复变体按功能逐项列在下表，避免把相同逻辑的每个 job ID/重试编号误算成新产品能力。

| 手写脚本家族及代表文件 | 输入 → 输出与会话中观察到的作用 | MCP 对应工具及差距 | 状态 |
|---|---|---|---|
| 自定义 OUTCAR/OSZICAR/CONTCAR 审核：`audit_seven_metals.py`、`audit_zn_vasp.py`、`audit_zn_geometry.py`、`qualify_45029_local.py`、`qualify_45029_remote.py`、`qualify_45061.py`、`qualify_ni36_*.py`、`qualify_cyc_scf_repair_r2.py`、`qualify_ni_relax_terminal.py` | 精确输入/输出文件及预期 SHA → SCF/离子步、能量标签、完整力块、末力几何与 CONTCAR 差异、原子/自由基连接、局部磁矩、停止原因和资格 JSON。会话中脚本也修正了记录里的自由能标签并拒绝把未匹配参照称为吸附能。 | `vasp_parse_outcar_summary`、`vasp_parse_oszicar`、`vasp_parse_vasprun`、`vasp_diagnose_convergence`、`vasp_compute_task_audit`、`vasp_real_adsorption_qualify` 有大量底层解析/资格功能。一个会话里 MCP 的末尾能量与上一完整离子步力/CONTCAR 不匹配，且未给有效力 mask；脚本按 OUTCAR 完整离子段和固定原子重新配对。自定义自由基身份、跨任务参照与逐项目录 SHA 审计也没有全部由 MCP 给出。 | **部分替代** |
| 专用恢复与续算输入：`prepare_sn_completion.py`、`prepare_cbr_cont1.py`、`prepare_pbr_cont1.py`、`prepare_cn2_retry.py`、`prepare_ni_relax_r1.py`、`prepare_ni_cyc_relax_r3.py`、`prepare_ni_unlimited_cont.py`、`prepare_economic_zn.py`、`prepare_zn*`、`prepare_radical_*` | 已资格父任务、CONTCAR/OUTCAR/WAVECAR、固定 mask、能量/自旋状态 → 新任务目录、按物理意图改过的 INCAR、POSCAR、POTCAR/Slurm 配置、哈希和 parent lineage。重试脚本还改节点/核数、checkpoint、依赖、墙时。 | `chem_compute_project_recover` 能将 hash 验证的原输入或最终几何恢复为新任务；`vasp_restart_plan`、`vasp_recovery_advice` 可建议标准恢复。未表达这些逐任务的部分离子步选取、WAVECAR 专属语义、自旋/自由基资格和各类原始自定义 Slurm 模板。 | **部分替代** |
| 远端收集和来源读取：`collect_reference.py`、`collect_economic_zn_reference.py`、`fetch_remote_zn_sources.py`、`read_remote_zn_sources.py`、`recover_located_logs.py` | 项目核验记录中的精确远端路径 → 按需读取/收集 OUTCAR、OSZICAR、CONTCAR、vasprun.xml、stderr、Slurm 日志、WAVECAR/CHGCAR 摘要与 SHA；输出来源 JSON。 | `chem_compute_project_collect`、`chem_compute_project_analyze`、`vasp_parse_*` 可覆盖普通输出传输和标准解析；跨多个父任务选择、巨型 checkpoint 只读元数据、项目 JSON/核验记录定制绑定仍需脚本。 | **部分替代** |
| 站点特殊 staging/submit：`stage_submit_economic_zn.py`、`stage-and-submit.sh`、逐作业 `stage.sh`/`submit.sh`/`submit_once.sh`、`prepare_r2_no_walltime.py` | 完整输入包、站点 POTCAR 库、授权路径、节点/队列/依赖、WAVECAR 等 → 现场 staging、冲突/锁检查、脚本语法检查、`sbatch`、`scontrol/sacct` receipt。多份脚本明确使用 direct SSH fallback，绕过产品层对 reviewed script/path/resource 的限制。 | `chem_compute_project_prepare/submit/status/adopt/reconcile` 可替代符合日常目录和资源合同的流程；不是任意 shell/脚本执行器。历史 C02 预览 `can_submit=true`，实际 execute 因缺墙时、内存和旧 adapter plan 阻断。本轮 parser 已兼容常见 Slurm 短选项和与任务目录完全一致的 `--chdir/-D`，prepare/submit 也固定使用已保存 adapter；标准 `03_计算` 下缺 POTCAR 的 VASP bundle 已改走既有 daily 远端 VASPKIT 生成流程。仍须调用方提供有效墙时/内存，也不支持任意远端 POTCAR 路径或整套自定义 staging。 | **部分替代：部分历史调用受阻已修；站点特例仍需脚本** |
| 任务注记、队列与历史重建：`record_*`、`register_zn63_relaxation_l2_20261118.py`、`reconcile_migrated_sn.py`、`finalize_apply.py`、`finalize_offline_patch.py` | 原始任务 JSON/日志/历史记录 → migration patch、hash 比对、补充父任务引用、写项目自定义 `核验记录` 与进度。部分只维护用户项目的数据格式，不做计算。 | `chem_compute_project_tasks`、`chem_compute_project_adopt`、`chem_compute_project_rebuild_projection`、`chem_compute_project_organize` 可覆盖 task authority、接管、派生 projection 和已支持的目录重绑；自定义旧记录 schema 的 field patch/其余共享项目 ledger 不自动映射。 | **部分替代** |

### Gaussian 自动化、频率与检查点

在两种拼写的旧目录 `/Volumes/SSD/.../zrt/gaussian_automation_workfiles` 下，会话记录了 131 个独特代码路径变更；其中也混有 Sn/VASP 预筛与报告文件，不应统称 Gaussian 程序。Gaussian 专属代表脚本如下：

| 手写脚本家族及代表文件 | 输入 → 输出与效果 | MCP 对应工具及差距 | 状态 |
|---|---|---|---|
| Gaussian 输入准备/续算：`prepare_radical_frequencies_20261117.py`、`prepare_radical_statics_20261117.py`、`prepare_step_radical_startups_20261119.py`、`prepare_flat_*_startup_20261117.py`、`prepare_zn*`、`prepare_ni*`、`build_reference_inputs.py` | GJF/CHK、分子电荷和多重度、特定 route/checkpoint/资源 → 多个 Gaussian 输入和 batch 任务包。 | `gaussian_render_gjf`、`gaussian_recovery_plan`、`gaussian_render_recovery_input`、`gaussian_restart_from_chk`、`chem_compute_project_prepare/submit` 可构建和提交支持范围内的任务；专用模板编辑和多个分支的反应机理任务仍需项目配方。 | **部分替代** |
| 批量检查点提交：目录内多份 `submit_once.sh`，及 `submit_step_radical_startups_20261119.py`、`submit_preflighted_mainline_20261117.py` | 一组已经检查过的 `.gjf/.chk`、队列限制、checkpoint 条件 → 防重复提交和每作业 receipt。 | `gaussian_submit_ready_task`、`gaussian_submit_ready_batch`、`gaussian_prepare_and_submit_missing_tasks`、项目提交工具可覆盖标准批量 Gaussian 提交；每文件 shell 条件、Ni/自由基专属启动规则仍需配方/脚本。 | **部分替代** |
| 批量回收/归档：`collect_gaussian_stable_20261117.py`、`collect_ni_convergence_20261117.py`、`collect_radical_frequencies_20261117.py`、`collect_zn_44159_20261117.py`、`collect_zn_paired_20261117.py`、`recover_located_logs_20261117.py` | 多个任务的远端路径与已观测文件 → log/chk/fchk、校验信息、配对/稳定结果 manifest。 | `chem_compute_project_collect` 可回收单任务常规产物及 Gaussian 日志；本轮已将安全显式 `.chk/.fchk` 纳入 allowlist。`gaussian_check_chk`、`gaussian_formchk/unfchk` 可后续检查/转换。标准单任务收集已有对应 MCP 能力；这些会话脚本额外做批量发现、多个任务稳定性判定和成组汇总。 | **部分替代：基础能力存在，批处理/资格逻辑仍缺** |
| 频率/密度/Hessian 审计：`audit_radical_hessian_20261117.py`、`audit_ni_vacuum_density_20261117.py`、`extract_ni_vacuum_20261117.py`、`audit_pilot_outputs.py` | FCHK/CHK/log 或 Hessian/密度结果 → mode/结构/电子性质复核及项目专属标记。 | `gaussian_parse_link1_sections`、`gaussian_parse_fchk_with_cclib`、`gaussian_freq_from_chk`、`gaussian_pop_from_chk`、`gaussian_diagnose_failure` 可抽取数据并作通用诊断；虚频归属、自由基态/耦合、指定轨道/密度质量要求仍属自定义科学资格。 | **部分替代** |
| Gaussian 终态/收敛/监控与记录：`review_terminal_*.py`、`review_monitor_*.py`、`review_stalled_*.py`、`qualify_*`、`record_*`、`monitor_zn63_relaxation_l2_20261118.py` | MCP/Slurm snapshot 加原始输出 → 核对完成/失败/停滞、回收状态和用户项目进度文件。 | `chem_compute_project_status`、`chem_compute_background_monitor`、`chem_compute_project_tasks`、`gaussian_parse_failure`、`gaussian_diagnose_failure` 已具备通用观察与事件记录；标准调度/日志状态可替代，但项目自定义物种资格及核验 JSON 同步仍未完全代替。 | **部分替代** |

### 其他 VASP/吸附项目脚本

| 脚本家族及代表文件 | 输入 → 输出与效果 | MCP 对应工具及差距 | 状态 |
|---|---|---|---|
| Sn(100) slab/分子几何和批量预筛：`build_sn100.py`、`build_sn100_ase.py`、`check_molecule_fit.py`、`sn100_prescreen_geometry_20261127.py`、`prepare_sn100_prescreen_20261127.py`、`run_sn100_prescreen_20261127.py`、`expand_sn100_prescreen_20261127.py`、`relax_sn100_prescreen_20261127.py`、`aggregate_sn100_prescreen_20261127.py` | MP/ASE 晶体、slab 面指数/超胞/真空、分子候选 →多份 slab POSCAR、几何 gate、批量作业与结果汇总。 | `vasp_modeling_slab_candidates`、`vasp_modeling_adsorbate_candidates`、`vasp_modeling_structure_screen_preview` 可覆盖标准 slab/吸附候选和本地预筛；特定超胞/真空/晶面模型批次、力场预优化和项目结果 schema 不完全相同。 | **部分替代** |
| Cu111 单分子/多层 slab 与 MLIP：`prepare_single_4MPy_clean6L.py`、`preopt_candidate004_with_mlips.py`、`score_clean6L_mlip_candidates.py`、`expand_prescreen_from_clean6L.py`、`rebuild_clean6L_prescreen_safe.py`、`prepare_candidate004_vacuum15.py`、`compare_furfural_cells.py` | 已有 POSCAR、吸附候选、模型权重、真空/层数参数 → 结构变换、MLIP 分数/弛豫、跨晶胞比较及表格。 | 结构模型与 MLIP prescreen 有相应 MCP 子工具；专有结构变换、路径/约束、历史筛选规则、落盘图表未完整覆盖。 | **部分替代** |
| VASP 输出绘图/表格：`plot_prescreened_models.py`、`render_candidate004_three_molecules.py`、`postprocess.py`、`build_workbook.mjs`、`finalize_workbook.py`、`build_chgdiff_workbook.mjs`、`render_fourlayer_chgdiff.py`、`plot_fourlayer_electronic.py`、`finalize_density_workbook.py` | 收集结果、电子态/电荷密度文件 → PNG/SVG 和 Excel 报告。 | Chem MCP 可收集及解析数据，但没有把以上具体科研绘图、差分电荷/投影态绘图规范和现有工作簿排版完整替代。 | **仍需脚本**（或专门图表/Office 工具） |

### 完整应用和不属于计算入口的脚本

会话变更中还有两组明显不是“计算提交 fallback”的代码：

- `/Users/yangz/Documents/ChatGPT/吸附构型生成脚本/adsorption_support`、`/Users/yangz/Desktop/adsorption_support`、`/Users/yangz/Desktop/AdsorptionEnumerator` 是带文件拖放、等价构型/位点匹配、候选校验、GUI bridge 和测试的独立吸附枚举应用。Chem MCP 结构候选和筛选工具可被应用调用，但不会提供该桌面 UI、交互、项目目录管理或等价性 catalog。**状态：仍需该应用代码；不应以“Chem MCP 尚未替代”作为所有这些模块都要迁入 MCP 的理由。**
- `/Users/yangz/Documents/ChatGPT/组内集群工具整合/src/groupkit`、`src/hzkit` 及 `tools/` 是组内集群/文档/报表工具。它们的账号/作业格式、工作簿和组内流程不等于 Chem Compute MCP 的目标接口。通用计算工具可被复用，但整个 toolkit 不由 Chem MCP 取代。**状态：仍需独立应用/工具。**

工作簿/报告生成器（如 `build_workbook.mjs`、`build_doc.py`、`finalize_workbook.py`、`verify_workbook.py`）读取计算数据并输出 XLSX/DOCX/图片；它们不是 MCP 不会运行 DFT 的证据。**状态：仍需报告/Office 工具或脚本**。

## 哪些已能直接改用 MCP

以下是能按相同语义转用的标准子操作，不表示涵盖其周围的整套自定义脚本：

| 标准子操作 | 对应 MCP 能力 | 替代边界 |
|---|---|---|
| 查询某个已知项目 task、查看项目状态/队列、绑定已存在的自有 job | `chem_compute_project_tasks`、`chem_compute_project_status`、`chem_compute_project_adopt`、`chem_compute_project_reconcile` | 状态查询/接管被替代；自定义读取所有 task roots、历史 JSON 修补、科学资格仍需单独工作。 |
| 单个常规 Gaussian/VASP task 的准备、提交、观察、回收、标准解析 | `chem_compute_project_prepare/submit/status/collect/analyze` | 输入和资源须满足 schema、任务目录与 adapter 契约；批次特例或 native adapter blocker 会使整体 fallback 未被替代。 |
| Gaussian `.log/.out/.chk/.fchk` 显式安全收集 | `chem_compute_project_collect` 与 Gaussian collect/parse tools | 本轮已补安全 `.chk/.fchk`；脚本若还要链接转换、频率/密度资格、成批配对和用户记录更新则只是部分替代。 |
| 一批已在内存 manifest 中的结构的本地 MLIP 预筛/相对排名 | `chem_compute_project_structure_screen`、`mlip_compare_model_agreement`、`vasp_modeling_rank_candidates` | 与本地脚本同模型/权重/hash/device/力口径时可替代评分计算；不能替代 JSONL/trajectory 持久流水线及自定义反应网络决策。 |
| 通用结构和输入检查、标准 OUTCAR/OSZICAR/vasprun 解析 | `vasp_validate_input_set`、`vasp_compute_task_audit`、`vasp_parse_*` | 返回值不等于科学合格；有会话实例证实自定义能量段、有效原子力 mask 和 adsorbate 身份不能直接从当时 MCP 返回中得到。 |

## 升级顺序建议

1. **先疏通“已有功能被挡住”的路径，不先加重复工具。** 对 `dedicated_remote_tool_required`、MCP 配置/remote root 缺失、路径角色/深度与真实项目布局不一致，返回明确的正确工具/可修输入；按已获授权的范围让专用工具顺利到达现有 handler。已有旧深度错误要用原路径复测当前版本。
2. **统一 prepare/preview/execute 的同一份任务计划与脚本解析合同。** 接受并复用已审阅脚本和已保存 adapter plan；对确实缺失的资源只指出缺项。不要把站点 `UNLIMITED` 猜成 Agent 的值，也不要让预览通过而执行换 adapter 后再失败。
3. **让用户授权过的 fallback 结果能回写现有 task authority。** `real_run_record` 对成功 SSH receipt 的字段要求在 39 次错误中出现，必填字段缺失出现 26 次；应让有效的 command digest、输入身份、job receipt/返回码通过既有入口记录，避免外部执行成功但产品 task history 不完整。不得把此项扩成新的授权治理层。
4. **修正可复用解析输出的科学绑定。** 能量应标明完整离子步/电子迭代来源，并与力块、活动原子 mask、CONTCAR 坐标和文件 hash 绑定。先让已有 parser 结果够用，减少用户重写 parser 的动机，再把少量通用 validator 纳入 MCP。
5. **补明确重复的科学资格子项。** 例如 Gaussian Hessian/自由基 reference 校验、VASP 吸附物连接/关键键、POTCAR 顺序/摘要和教师模板保真审计；输入应保留用户方法/阈值并返回原始证据引用，不做泛化科学结论。
6. **补可恢复的多模型输出流水线，或正式支持 MCP 与项目脚本分工。** WYP 需要逐模型 JSONL、weights/provenance、断点续跑和 relaxation round；当前内存型 screen 能计算但不覆盖这条持久工作流。
7. **改善 Agent 的 MCP 发现和 fallback 选择。** 先从工具 catalog 选择专用工具，遇到 `dedicated_remote_tool_required` 时调用专用 remote 工具；有已有功能但参数不符时先修 MCP 请求，不要仅因看到 blocker 就重写功能。若会话没有 MCP 尝试，标成“未尝试/未知原因”，不要归因于产品能力缺失。MCP 确实不支持的项目配方、GUI、图表与批处理脚本继续留在合适的领域/报告层。

## 本轮优化落地情况

- 对已有远端能力的错误入口，tool catalog 现在区分通用 router 与专用 remote server；`dedicated_remote_tool_required` 会指向重新发现并直接调用专用工具，`remote_root_not_configured` 会明确要求传入已授权的精确绝对路径。原 blocker code 保持不变，仍不自动推断目标或目录。
- reviewed Slurm script 校验支持会话中实际用到的常见短选项及 long options；`--chdir/-D` 只有与 task 的 `remote_workdir` 完全一致才接受。`signal` 等不影响资源绑定的安全指令可通过；未知选项、重复/错位指令和资源不匹配仍阻断。walltime、memory 等没有默认猜值。
- 项目内 `03_计算` 的远端 VASP 输入若具备 POSCAR/INCAR/KPOINTS 而没有 POTCAR，会选用已有 daily VASPKIT remote-generation adapter；完整 POTCAR bundle、symlink 输入、布局外目录及已有 native saved plan 不会被重路由。这是修复现有能力可达性，不是增加新的远端执行入口。
- 保存过 task plan 后，后续调用会继续使用准备任务时的 adapter，避免重复传入 source path 时切换执行路径。SSH fallback 记录遇到回执或基础证据缺项时会返回具体 `missing_fields`，不把 SSH 成功冒记成 MCP submit 成功。
- 源码、边界和回归测试通过 279 项会话主路径聚焦测试、66 项续接/记录路由测试及 58 项 catalog/monitor/额外路由测试（其中 1 项边界测试重复计入）；Ruff 和 repository contracts 检查通过。没有重放历史 task，也没有用真实远端作业验证，因此这些测试证明代码合同，不证明相应历史计算已由当前安装版本重新完成。

## 会话实际效果与限制

- WYP 批次是本次覆盖对照最清楚的实际样本：本地脚本完成 660 项三模型首筛、94 项 MatterSim 分段优化、94 项五模型复评分和 33 项入选；自定义 staging/SSH submit 提交了 33 个吸附计算及 7 个参照任务。中心平移用于仍排队的 25 项；随后这些 POSCAR 通过 MCP 吸附预检和远端输入校验。此处脚本的作用并不是全都重复 MCP：其中结构/MLIP 计算和 DFT job 生命周期已有 MCP 子能力，但多阶段持久筛选、特定输入包 staging 和排队中安全表示修订仍需要本地程序。
- 同一会话的 7 个参照任务 MCP 预览曾显示 `can_submit=true`，历史 `execute=true` 未提交且被资源/计划 blocker 拒绝。当前代码已让带 reviewed 脚本的 preview 恢复任务计划并与 execute 共用 adapter 检查，修正常见 Slurm 选项拒绝和旧 adapter 路由漂移，并补上 fallback 回执缺项提示；没有对原 task 做重放，`explicit_walltime_required` 和 `explicit_memory_required` 仍须由调用方提供有效值。之后 SSH 作业回执由 MCP `adopt` 做精确身份登记；历史 `real_run_record` 因记录合同未成功。这里既有“已有功能受调用合同阻断”，也有“fallback 回执未能经产品记录”的问题；不能归为缺少提交功能，也不能把 direct SSH 成功归为 MCP 提交/记录成功。
- 2026-11-30 的停滞报警审查表明 MCP monitor 曾将等待资源/依赖的 PENDING job 报为 stalled；该产品问题已由另外的源码修复并部署，当前应按已修复处理，而非要求永久用轮询脚本。历史运行中等待期间形成的旧事件不代表实际计算卡住。
- `.codex/sessions` 的 FileChange 事件能证明脚本被创建/修改；只有出现对应 CommandExecution 或项目执行记录才证明执行。其余仅被修改的代码在本审计中列为功能类别，不宣称已产生计算结果。
