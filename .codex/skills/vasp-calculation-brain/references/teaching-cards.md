---
title: VASP 计算教学卡
source_id: vasp-teaching-cards
source_type: local_synthesis_of_official_and_method_sources
status: curated
workflow: knowledge
tags: teaching why explain rationale ENCUT EDIFF EDIFFG relaxation phonon free energy
---

# VASP 计算教学卡

只读取当前问题相关的卡片。教学模式下先回答结论，再用通俗语言解释原因，并给出一个可检查的证据。解释长短由问题决定。

## 为什么通常先确认结构，再算静态性质？

**直观理解：**结构优化会移动原子，必要时也会改变晶胞；静态计算则是在固定几何上计算电子性质。

**为什么重要：**若原子仍受较大力，当前结构还处在能量面斜坡上，能量、振动模式、吸附参考或能带可能对应一个尚未稳定的几何。过渡态例外：目标是鞍点而非能量最低点，不能把过渡态继续优化成反应物或产物。实验结构或有意固定的结构也不应被自动优化。

**怎么检查：**确认目标状态和约束；检查最终受力及停止原因；核对静态性质计算使用的 `POSCAR` 是否就是认可的结构。若目标是稳定态，不能把达到 `NSW` 当作结构收敛。

**常见误解：**“先优化”不是覆盖所有问题的规则。反应物/产物通常找局部最低点；过渡态要找鞍点并核实不稳定模式和路径连接。

来源：[Structure optimization](https://vasp.at/wiki/Structure_optimization)、[EDIFFG](https://vasp.at/wiki/EDIFFG)、[IBRION](https://vasp.at/wiki/IBRION)。

## 为什么比较结构时要统一 ENCUT？

**直观理解：**`ENCUT` 决定平面波基组（plane-wave basis）的大小。改变它不仅改变计算成本，也会改变数值模型。

**为什么重要：**相对能量依赖不同计算误差的抵消。若两个结构用了不同截断能、PAW 数据集或 k 点网格，数值差异可能被误认为化学效应。变胞计算还要关注应力和 Pulay stress。`ENMAX` 是选择测试范围的参考，不代表某个固定倍数能证明所有性质都已收敛。

**怎么检查：**比较的结构使用相同 PAW 家族/顺序和 `ENCUT`；再提高截断能，检查目标量（能量差、力、应力、势垒或频率）的变化是否低于事先声明的容差。体积变化问题还要看应力和平衡体积是否稳定。

**常见误解：**统一 `ENCUT` 让比较更公平，但不等于已经收敛。仍需检查目标量对 `ENCUT` 的敏感性。

来源：[ENCUT](https://vasp.at/wiki/ENCUT)、[ENMAX](https://vasp.at/wiki/ENMAX)、[Energy vs volume and Pulay stress](https://vasp.at/wiki/Energy_vs_volume_Volume_relaxations_and_Pulay_stress)、[收敛设计](convergence.md)。

## EDIFF 和 EDIFFG 分别管什么？

**直观理解：**`EDIFF` 控制电子自洽循环何时停止；`EDIFFG` 控制离子结构优化何时停止。负的 `EDIFFG` 是力阈值，正值是能量变化阈值。

**为什么重要：**电子收敛后，原子仍可能受力很大；而计算力时，电子精度也要足以分辨目标力。达到 `NELM` 或 `NSW` 只是达到最大迭代次数，并不等于科学验收通过。

**怎么检查：**分别查看电子自洽标记和离子受力历史。若 `EDIFFG < 0`，将最大力与 `|EDIFFG|` 比较，并确认几何约束和目标状态正确。

**常见误解：**`EDIFF` 不是结构优化阈值；总能量变化很小也不能单独证明所有原子受力很小。

来源：[EDIFF](https://vasp.at/wiki/EDIFF)、[EDIFFG](https://vasp.at/wiki/EDIFFG)、[Electronic minimization](https://vasp.at/wiki/Electronic_minimization)。

## 为什么要统一 ISMEAR、SIGMA 和能量列？

**直观理解：**`ISMEAR` 和 `SIGMA` 描述费米能级附近电子占据的展宽/积分方式。金属计算可能同时输出包含电子熵项的 `TOTEN`、`T*S` 和不含熵的能量。

**为什么重要：**改变展宽方式或宽度会影响电子占据，进而改变能量和力。比较不同能量列或不同展宽设置，可能把数值约定差异误当成反应能差。

**怎么检查：**先判断体系的金属性；记录实际生效的 `ISMEAR`、`SIGMA` 和能量列；比较中的每个状态使用相同约定。若结果对展宽敏感，再做有针对性的对照。

**常见误解：**SCF 结束不等于展宽设置合理；金属的 `TOTEN` 也不自动等于零温总能量。

来源：[ISMEAR](https://vasp.at/wiki/ISMEAR)、[SIGMA](https://vasp.at/wiki/SIGMA)、[Smearing technique](https://vasp.at/wiki/Smearing_technique)。

## 为什么能带路径不能代替均匀 k 点网格？

**直观理解：**均匀网格用于对整个布里渊区积分，例如计算总能量和电荷密度；线模式路径只沿若干高对称方向取点，主要用于画能带图。

**为什么重要：**一条路径没有覆盖大多数布里渊区体积。它可以画出清晰的能带图，却通常不能替代自洽密度、态密度或总能量所需的积分网格。

**怎么检查：**先用合适的均匀网格收敛自洽电荷密度，再按目标使用高对称路径或方法要求的非自洽计算。

**常见误解：**增加线段上的点数，并不会让它变成三维积分网格。

来源：[KPOINTS](https://vasp.at/wiki/KPOINTS)、[Band structure](https://vasp.at/wiki/Band-structure_calculation)、[Density of states](https://vasp.at/wiki/Density_of_states)。

## 为什么频率计算要有完整的位移和力证据？

**直观理解：**谐振频率描述选定原子自由度附近能量面的曲率。有限差分法通过原子位移后的力来构造力常数矩阵。

**为什么重要：**若位移方向、原子、力计算或原子对应关系缺失，矩阵就缺少部分曲率信息，频率和熵可能描述的是一个不完整模型。只算吸附物频率可以作为近似，但它忽略了基底原子运动及其耦合，必须明确标注。

**怎么检查：**逐项比较计划与实际完成的“原子/方向/位移幅度”；确认每个位移都有对应的电子收敛力；检查原子顺序、冻结约束和模式数量。对目标频率敏感时，测试位移幅度、超胞和数值设置。

**常见误解：**输出一组看起来合理的频率，不足以证明 Hessian 完整。电子重启文件也不一定保存了位移任务的完整进度。

来源：[Phonons from finite differences](https://vasp.at/wiki/Phonons_from_finite_differences)、[Phonons from DFPT](https://vasp.at/wiki/Phonons_from_density-functional_perturbation_theory)、[部分 Hessian 与位移续算](evidence/partial-hessian-and-displacement-restart.md)。

## 为什么“不重算声子”仍然要验证已有频率结果？

**直观理解：**跳过新的 VASP 声子计算只是改变了证据来源，不会自动把已有频率变成可信输入。自由能使用的是某个具体结构、约束、自由度和数值设置下的模式。

**为什么重要：**如果已有频率来自另一个结构、原子顺序、冻结子空间、泛函或温度模型，直接把它接到当前自由能图上会把不同状态混在一起。没有文件、结构哈希和位移/力覆盖证据时，正确结论是“等待外部证据”，不是默认已有结果合格。

**怎么检查：**要求频率文件、对应结构和方法设置；核对原子数/顺序、活动自由度、虚频状态、温度和标准态假设；把复用记录标为 `validated_external` 或保留 blocking unknown。

**常见误解：**“不想重算”是执行范围约束，不是科学验收结论；它不能替代对已有结果身份和适用范围的审查。

来源：[Phonons from finite differences](https://vasp.at/wiki/Phonons_from_finite_differences)、[How to handle imaginary phonon modes](https://vasp.at/wiki/How_to_handle_imaginary_phonon_modes)、[部分 Hessian 与位移续算](evidence/partial-hessian-and-displacement-restart.md)。

## 为什么“固定基底”不等于“禁止所有结构优化”？

**直观理解：**表面模型常把底层原子冻结，同时允许吸附物和表面上层移动。这是对原子自由度的局部约束，不是对整个工作流的全局否定。

**为什么重要：**把“不要弛豫基底”误读成“不要做结构优化”，可能跳过吸附物几何优化、局部 Hessian 或表面上层响应，改变研究问题本身。

**怎么检查：**明确列出 `frozen_layers`、`active_atoms` 和每个计算阶段；检查 `Selective dynamics`、原子角色映射和阶段间结构来源。若用户同时指定了结构优化和静态频率，分别绑定每一阶段的活动自由度。

**常见误解：**冻结层是对象/自由度范围；“不做结构优化”才是整个阶段的排除。两者不能互换。

来源：[Structure optimization](https://vasp.at/wiki/Structure_optimization)、[Selective dynamics](https://vasp.at/wiki/Selective_dynamics)、[部分 Hessian 与位移续算](evidence/partial-hessian-and-displacement-restart.md)。

## 为什么不能忽略虚频？

**直观理解：**虚频代表该模式方向上的谐振曲率为负。对于充分弛豫的结构，它可能是真实结构不稳定；但很小的负值也可能来自数值误差或有限超胞。

**为什么重要：**若真实不稳定被忽略，谐振自由能或 QHA 可能失去适用基础。反过来，把每个很小的负声学频率都说成相变也不对。过渡态预期有一个与反应方向对应的虚频，它和稳定态的虚频不能混为一谈。

**怎么检查：**查看 q 点、模式编号、特征向量、残余力/应力、超胞、位移设置、对称性，以及模式来自直接计算还是插值。若模式有物理意义，沿正负方向位移并弛豫，再重新计算频率。不能只按阈值删数值或无证据地套用声学和规则。

**常见误解：**“虚频”是 Hessian 负本征值的习惯叫法，不表示出现了化学意义上的复数振动。已验证过渡态的一个相关虚频可能合理；声称稳定的最低点若有明显未解释虚频则不能忽略。

来源：[How to handle imaginary phonon modes](https://vasp.at/wiki/How_to_handle_imaginary_phonon_modes)、[虚频诊断卡](evidence/imaginary-phonon-diagnosis.md)。

## 为什么弛豫能量有时不适合直接比较？

**直观理解：**弛豫过程中几何一直在变，且停止力阈值和电子设置可能只是为找结构服务。静态单点是在已接受的固定几何上，用明确的电子设置重新评估能量或电子性质。

**为什么重要：**若比较的结构停在不同精度或不同几何，数值差异会混合结构误差和目标化学效应。能带、DOS 还需要适当的自洽密度与后续计算阶段。

**怎么检查：**保存已接受结构及其哈希；若目标是相对能量或电子结构，在所有状态上做设置可比的静态计算；核对方法、PAW、截断能、网格、自旋和能量约定。

**常见误解：**静态计算并非天生“更正确”，它只是对某个固定几何作受控评估。是否需要静态阶段取决于目标量。

来源：[Structure optimization](https://vasp.at/wiki/Structure_optimization)、[Static calculations](https://vasp.at/wiki/Static_calculations)、[工作流路由](workflow-routing.md)。

## 为什么磁性和 DFT+U 常要多组初始态？

**直观理解：**局域 d/f 轨道和磁矩可能有多个自洽解。初始磁矩或轨道占据会影响电子迭代最终进入哪个状态。

**为什么重要：**一个收敛计算可能只是亚稳的磁性/占据解，不是目标态的最低能量状态。单一初始猜测无法证明解的唯一性。

**怎么检查：**在匹配的结构和数值设置下比较化学上合理的磁序与占据；查看最终局域磁矩、投影占据、状态身份和能量。改变基组或电荷密度续算时保存来源信息。

**常见误解：**SCF 收敛是数值结论，不是磁基态已经找到的证明。

来源：[MAGMOM](https://vasp.at/wiki/MAGMOM)、[DFT+U](https://vasp.at/wiki/DFT%2BU)、[磁序搜索](advanced-workflows.md)。

## 为什么自由能不能只看 TOTEN？

**直观理解：**Gibbs 或 Helmholtz 自由能还包含热贡献，并对应不同的压力/体积控制条件。反应比较也需要明确平衡的结构、储库和标准态。

**为什么重要：**DFT 总能量本身不包含振动、构型、溶剂、压力和标准态项，除非按明确模型加入。重复加入同一校正或混用参考约定会制造虚假趋势。

**怎么检查：**先说明要算 `E`、`F` 还是 `G`，以及温度、压力/体积、物种和参考态。为零点能、振动熵、气相参考、溶剂、覆盖度和电化学势建立逐物种校正清单，确认每项只加入一次；只有共享同一物理来源的项才可以声称抵消。

**常见误解：**“自由能”不是任意一列 VASP 输出的同义词。谐振近似、采样或标准态假设未解决时，结果仍应标为条件性结论。

来源：[Thermodynamic integration](https://vasp.at/wiki/Thermodynamic_integration)、[自由能方法选择](evidence/free-energy-method-selection.md)、[热化学路线审查](evidence/free-energy-thermochemistry-route.md)。

## 为什么 NEB 势垒不自动等于反应速率？

**直观理解：**NEB 估算两个端点之间的最小能量路径并寻找路径上的鞍点。速率还受热布居、熵、标准态、动力学越界和速率模型影响。

**为什么重要：**最高能路径像可能不是合格鞍点，也可能对应错误路径或错误基元步骤。即使势能面势垒正确，也不自动等于 Gibbs 活化自由能或速率常数。

**怎么检查：**验证端点最低点、原子映射、路径连续性、像间受力和鞍点不稳定模式。对于有限温度界面反应，若要证明集体变量确实代表分界面，在需要时用 committor 证据验证。

**常见误解：**NEB 回答的是路径能量问题；单靠 NEB 不能证明机制或预测实验速率。

来源：[NEB](https://vasp.at/wiki/Nudged_elastic_bands)、[分界面 committor 验证](evidence/committor-dividing-surface-validation.md)、[势垒与动力学主张](evidence/kinetic-claims-and-barrier-references.md)。

## 为什么 AIMD 轨迹很长仍可能采样不足？

**直观理解：**相邻轨迹帧彼此相关，平衡阶段也未必代表目标系综。保存的帧数不等于独立观测数。

**为什么重要：**长轨迹可能困在一个能谷、温度漂移，或漏掉溶剂/质子/吸附位等慢变量。若把每帧当独立数据，误差会被低估。

**怎么检查：**区分平衡和生产阶段；看系综变量、能量/温度漂移、SCF 错误、相关状态是否转换、自相关、分块长度依赖和独立重复。先定义观测量与误差，再讨论收敛。

**常见误解：**只有模型稳定且重要状态确实被访问时，增加 MD 步数才会改善采样。

来源：[AIMD 验证](evidence/aimd-validation.md)、[MD 系综和采样](evidence/vasp-md-ensemble-sampling.md)、[PLUMED statistical errors](https://www.plumed.org/doc-v2.9/user-doc/html/masterclass-21-2.html)。

## 为什么 MLFF 轨迹看起来平稳仍可能不可靠？

**直观理解：**MLFF 根据有限的参考结构训练，快速预测能量和力。若新结构落在训练集没有覆盖的环境中，结果即使平滑也可能是错的。

**为什么重要：**训练误差小或轨迹稳定，并不能证明模型能迁移到新相、应变、表面、过渡区或温度。外推还可能破坏所分析的反应路径或偏置历史。

**怎么检查：**先说明模型要适用的结构范围；用独立留出结构比较参考能量、力和应力；监测当前构建支持的不确定度/外推信号；检查警告时刻附近的真实结构。新增训练标签也要用同一参考方法核验。

**常见误解：**警告信号提示需要检查，不等于已经证明发生某个化学事件。轨迹跑得快不是精度测试。

来源：[VASP MLFF best practices](https://vasp.at/wiki/Best_practices_for_machine-learned_force_fields)、[MLFF 生产验收](evidence/vasp-mlff-production-gates.md)。

## 为什么 slab 需要真空层，有时还需偶极修正？

**直观理解：**周期性边界会把 slab 沿三个方向重复。真空层把上下重复表面隔开；但若 slab 或吸附物上下不对称，真空区仍可能出现人造电场。

**为什么重要：**真空层太薄或偶极相互作用未受控，会影响能量、功函数和电势。设置偶极修正标签也不能弥补 slab 厚度、晶胞、参考态或偶极方向错误。

**怎么检查：**针对目标量收敛真空层和 slab 厚度；确认表面法向及偶极方向；检查平面平均电势/电荷密度，并使用匹配的洁净表面与吸附参考。

**常见误解：**真空是周期模型的一部分，可能影响静电和数值结果，不是完全没有后果的“空白”。

来源：[Dipole corrections](https://vasp.at/wiki/Dipole_corrections)、[表面与缺陷](surfaces-defects.md)。
