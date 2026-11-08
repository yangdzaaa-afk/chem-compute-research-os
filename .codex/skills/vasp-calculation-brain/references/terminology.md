---
title: VASP 计算中英术语表
source_id: vasp-calculation-terminology
source_type: local_synthesis_of_official_documentation
status: curated
workflow: knowledge
tags: glossary terminology tag definition meaning EDIFF ENCUT phonon free energy VASP
---

# VASP 计算中英术语表

本表用中文解释本 skill 覆盖的计算概念。用户问“X 是什么/是啥/什么意思”、英文问 “what is X”，或表示看不懂某个输出时，应检索对应条目。每条是简明释义，不替代具体计算卡、版本文档或科学证据。

## 文件与计算阶段

- **VASP**：基于平面波和周期性边界的电子结构计算程序，可用于 DFT 及相关方法。本 skill 负责计算方案和证据解释，不负责安装或实际运行 VASP。
- **DFT (density-functional theory，密度泛函理论)**：用电子密度描述多电子体系的量子力学方法。结果取决于交换关联泛函、PAW 数据集、数值设置和物理模型。
- **INCAR**：写 VASP 参数标签的文本文件，用于指定泛函、截断能、自旋、弛豫和收敛等设置。程序实际采用的设置可能因默认值或外部生成器而与文件内容不同。
- **POSCAR**：描述晶格、元素顺序与数目、原子坐标的结构文件。文件有效不等于结构身份、异构体或原子映射符合研究问题。
- **POTCAR**：每种元素的 PAW 数据集文件，含赝势/投影数据及相关元数据。检查标题、元素顺序、泛函家族和 `ENMAX`；本 skill 不分发 POTCAR 内容。
- **KPOINTS**：描述布里渊区取样网格或能带高对称路径的文件。均匀积分网格和画图用的线模式路径用途不同。
- **CONTCAR**：VASP 离子计算结束时写出的结构。它可能对应未收敛、被中断或化学上错误的状态；复用前要检查停止原因和受力。
- **OUTCAR**：详细输出，包含生效参数、能量、力、应力、警告和收敛信息。文件很大时只读取相关区段或用有界观察脚本。
- **OSZICAR**：电子或离子迭代的简要记录，适合看趋势；它不能单独作为结果验收的完整证据。
- **vasprun.xml**：结构化 XML 输出，记录较详细的数据。文件可能很大，应按需提取字段，不要把整份文件载入上下文。
- **WAVECAR**：保存波函数，可供某些续算或能带流程使用。其兼容性和含义取决于生成计算及当前设置。
- **CHGCAR**：保存电荷密度和网格数据的文件。使用前需确认生成计算、网格、自旋通道及用途。
- **SCF (self-consistent field，自洽场)**：固定原子结构时迭代更新电子密度并求解电子态的过程。电子自洽收敛不代表原子或晶胞已经弛豫。
- **Static / single-point (静态单点)**：固定几何计算电子能量或性质的阶段。它回答“这个几何是什么性质”，不回答“这个几何是不是稳定最低点”。
- **Single-point calculation (单点计算)**：`POSCAR` 和晶胞固定、只做电子自洽的计算。它通常用于在已接受几何上重新评估能量或性质；“单点”不等于结构已经合理。
- **Relaxation / geometry optimization (结构优化/几何弛豫)**：通过多次电子计算和离子步移动原子、必要时移动晶胞，以满足受力/应力准则。允许移动的自由度由参数和约束共同决定。
- **NSW**：最大离子步数。达到它只说明用完了步数上限，不说明达到目标结构阈值。
- **NELM**：每个离子步最多进行的电子迭代次数。若迭代到上限，可能表示该步电子计算没有收敛。
- **IBRION**：选择离子优化算法，或在某些模式中控制振动/响应计算。它随计算阶段改变含义，不能把优化、MD、声子的值随意互换。
- **ISIF**：控制结构计算中允许改变哪些自由度，例如原子、晶胞形状和体积。它既是优化设置，也是对物理体系的约束。

## 基组、倒空间与收敛

- **Plane-wave basis (平面波基组)**：用多组平面波表示周期体系的电子波函数。基组大小会随截断能和晶胞变化，可能影响能量和应力。
- **ENCUT (截断能)**：平面波动能截断值，单位通常为 eV。提高它会扩大基组、增加成本；是否合适应针对研究量做收敛测试。
- **ENMAX**：POTCAR 中建议的最大能量尺度，可用于挑选 `ENCUT` 测试范围。`ENCUT = 某倍数 × ENMAX` 不是对所有材料和性质的普适收敛证明。
- **K point / k 点**：倒空间中描述周期电子态的波矢点。能带变化快的体系通常需要更密的 k 点取样。
- **KSPACING**：通过近似间距指定 k 点密度的 INCAR 参数。要记录程序实际生成的网格；不同晶胞比较时尤其要检查。
- **Brillouin zone (布里渊区)**：倒空间中的基本区域。均匀 k 网格用于积分其体积，能带路径只沿特定线段取样。
- **Line-mode path / band path (线模式能带路径)**：用于绘制高对称方向能带的 k 点序列。通常不能代替总能量、态密度或自洽电荷所需的均匀网格。
- **Convergence (收敛)**：在明确目标量和容差后，逐步加严某个近似并检查结果是否稳定。能量收敛不保证力、应力、频率、势垒或响应性质也收敛。
- **EDIFF (电子自洽能量阈值；electronic stopping threshold)**：电子迭代中能量变化达到该阈值时停止自洽循环。它不负责停止离子几何优化。
- **EDIFFG (离子优化停止阈值)**：结构优化停止准则。负值表示受力阈值，正值表示能量变化阈值；需检查实际力和生效参数。
- **Fmax / maximum force (最大力)**：指定结构/步骤中所有原子受力模长的最大值。它常用于判断弛豫，但要结合约束、原子角色和电子精度解释。
- **SCF residual / electronic error (电子自洽残差/电子误差)**：电子自洽迭代后仍剩余的数值误差。若相对于目标力或能量差过大，可能淹没真实信号。
- **Pulay stress (Pulay 应力/基组应力误差)**：有限基组随晶胞体积变化而引入的应力误差之一。截断能未收敛时可能偏移变胞弛豫或状态方程的平衡体积。
- **PREC (精度设置)**：一组与 FFT 网格等数值精度有关的参数选择。具体影响取决于方法和版本；标签名称本身不证明目标量已收敛。
- **POTIM (步长参数)**：其含义取决于任务模式，例如离子优化或分子动力学。它不是跨所有计算通用的“精度旋钮”。
- **Smearing choice (展宽选择)**：根据金属性、计算阶段和目标量选择 `ISMEAR`/`SIGMA` 的组合。金属弛豫、绝缘体总能和态密度的合适设置可能不同，不能只按一个教程数字套用。

## 占据、能量、磁性与续算

- **ISMEAR (展宽/占据方案)**：选择电子占据的展宽或积分方式。需要结合金属/绝缘体特征和目标量选择。
- **SIGMA (展宽宽度)**：与占据展宽关联的宽度参数，单位 eV。它会影响电子占据和能量项；结果敏感时应做对照。
- **Fermi level (费米能级)**：电子占据的化学势。展宽计算中对应有限温度形式的化学势；其绝对能量零点需结合电势对齐约定。
- **TOTEN**：VASP 输出中的能量标签，常对应所选占据方案下的电子自由能表达式。金属计算还应查看 `T*S` 和不含熵的能量。
- **Entropy term T*S (电子熵项)**：与电子展宽占据相关的熵贡献。它不等同于热化学中的分子振动熵。
- **Energy without entropy (不含熵的能量)**：不包含输出中电子熵项的能量列。状态比较时需一致使用同一能量约定。
- **MAGMOM (初始磁矩)**：自旋极化计算的局域磁矩初始猜测，可影响迭代收敛到哪个磁性状态。还需检查最终磁矩和状态身份。
- **ISPIN (自旋设置)**：控制是否进行共线自旋极化计算。它不会枚举所有磁序，也不保证得到目标磁态。
- **DFT+U**：对选定局域轨道加入相互作用修正的方法，常用于部分 d/f 电子较局域的体系。结果取决于所选子空间、U/J、磁态/占据态和参考约定。
- **Hubbard U / DFT U (Hubbard U / DFT+U 的口语写法)**：对局域轨道加入 U 相互作用的统称。仅写“加 U”还不够；必须记录作用元素/轨道、U/J、双计数约定、磁态和占据初始条件。
- **LDAU / LDAUU / LDAUJ**：启用 DFT+U 并指定元素/轨道相互作用参数的标签。数组顺序需与 POSCAR/POTCAR 元素顺序对应。
- **LMAXMIX**：控制电荷密度混合/保存中包含的角动量分量。在 DFT+U 或磁性 CHGCAR 续算时可能重要，应结合文件生成端检查。
- **SOC (spin-orbit coupling，自旋轨道耦合)**：电子自旋与轨道运动间的耦合，可改变磁各向异性、能带分裂和非共线态。比较中需统一 SOC 处理。
- **Noncollinear magnetism (非共线磁性)**：允许局域自旋指向空间不同方向的描述，不局限于单一轴上的“上/下”。需要匹配的标签和矢量初始磁矩。
- **Magnetic order (磁序)**：局域磁矩的排列方式，如铁磁、反铁磁、亚铁磁。不同磁序可能是亚稳态，单个自洽结果不能证明基态。
- **ISTART / ICHARG (波函数/电荷续算设置)**：控制是否从已有波函数或电荷密度开始。实际作用取决于文件、基组兼容性和任务目的；文件能读入不等于电子态正确。
- **Restart provenance (续算来源记录)**：说明续算文件来自哪个结构、电子态、基组、电荷密度和设置，帮助区分精确延续、重新起算和意外状态转移。

## 结构、表面、缺陷与化学分析

- **Periodic boundary conditions / PBC (周期性边界条件)**：模拟晶胞在空间中周期性重复。表面、缺陷和分子会与周期镜像相互作用，除非模型足够大或采用合适修正。
- **Primitive cell / supercell (原胞/超胞)**：原胞是最小重复单元，超胞包含多个原胞。超胞可容纳更长波长畸变或较孤立缺陷，但会改变倒空间网格需求并增加成本。
- **Slab model (表面薄层模型)**：用有限原子层并在表面法向加入真空来近似表面。层数、真空、冻结层和偶极处理都会影响结果。
- **Vacuum thickness (真空层厚度)**：周期性 slab 镜像间的真空间隔。功函数、电势和吸附能可能需要对真空厚度做收敛检查；加入真空也会改变晶胞和倒空间取样。
- **Dipole correction (偶极修正)**：用于修正非对称周期晶胞中人造静电相互作用。方向和电势参考须匹配几何；它不能修复其它模型错误。
- **Adsorbate / adsorption site (吸附物/吸附位)**：结合在表面的物种及其位置/取向。位点身份、覆盖度、原子映射和参考态共同定义比较。
- **Coverage (覆盖度)**：按明确的表面位点或晶胞约定归一化的吸附物数量。覆盖度会通过吸附物相互作用和周期镜像改变能量。
- **Adsorption energy (吸附能)**：吸附态相对于指定参考态的能量差，需声明计量和符号约定。平均吸附能和增量吸附能回答不同问题。
- **Vacancy / interstitial / substitutional defect (空位/间隙/替位缺陷)**：晶格组成相对完美晶体的不同偏离方式。形成能取决于化学势、电荷、自旋、几何和有限尺寸修正。
- **Chemical potential (化学势)**：从储库加入或移除某物种对应的能量。在形成能或相稳定分析中，必须声明参照和允许的化学势范围。
- **Defect formation energy (缺陷形成能)**：相对于宿主和元素储库形成缺陷的能量代价，必要时还包括电荷及修正项。它不只是两个不同原子数晶胞的总能量相减。
- **Charged supercell (带电超胞)**：周期晶胞带净电荷的模型。它会与周期镜像及背景电荷相互作用，需要与模型匹配的静电/尺寸修正。
- **Finite-size correction (有限尺寸修正)**：校正有限周期晶胞模拟孤立缺陷/界面引起的误差。介电响应、结构和校正方法必须相互匹配。
- **eFNV / FNV**：带电缺陷静电有限尺寸修正方法，基于镜像电荷和电势对齐思想。适用性取决于具体方法、介电张量、电荷分布和对齐区域。
- **Bader charge (Bader 电荷)**：依据电子密度零通量面进行的电荷划分。它是依赖方法的电荷描述符，不是绝对氧化态；网格和参考电荷密度很重要。
- **COHP / ICOHP**：晶体轨道哈密顿布居及其能量积分，用投影态分析键合贡献。做定量成键解释前要先检查投影质量。
- **Charge spilling (投影溢出)**：LOBSTER 等投影流程的质量指标。数值偏大提示所选基组/投影对 VASP 态的表示可能不足；它与 MLFF 的 spilling factor 不是一回事。
- **Minimum-image convention (最小镜像约定)**：计算距离时选择最近周期镜像的方法。分数坐标被 wrap 后，坐标差看起来很大，真实周期距离仍可能很短。

## 振动、自由能与反应路径

- **Hessian (海森矩阵)**：能量对坐标的二阶导数矩阵。其本征值和本征矢决定驻点附近的谐振振动模式。
- **Force constants (力常数)**：描述位移与受力关系的二阶导数，声子计算会构造并傅里叶变换这些量。
- **Finite displacement (有限位移法)**：通过移动原子并测量受力来估算力常数的声子方法。位移计划与受力精度必须覆盖目标自由度。
- **Phonon (声子)**：晶格的集体振动模式，以频率和波矢空间本征矢描述。模式可为声学、光学、局域或不稳定，取决于体系和 q 点。
- **Imaginary frequency / soft mode (虚频/软模)**：Hessian 负曲率的习惯称呼，常在 OUTCAR 中以 `f/i=` 标记。虚频可能有物理原因也可能是数值问题，应查 q 点、特征向量、受力、超胞和算法。
- **Acoustic sum rule (声学和规则，ASR)**：体现整体平移不改变能量的条件，使长波长三个声学模式接近零。使用 ASR 不代表其它不稳定模式都可以忽略。
- **Zero-point energy / ZPE (零点能)**：零温下仍存在的量子振动能，谐振近似下常为每个模式振动量子能的一半。需声明频率来源并且只计入一次。
- **Vibrational entropy (振动熵)**：由振动模式和统计模型给出的热贡献。表面低频模式可能需要受阻平移/转动模型，不能总按气相振动子处理。
- **Frequency / vibrational frequency (频率/振动频率)**：Hessian 或力常数矩阵的模式本征频率。频率列表只有在结构、自由度、位移覆盖和电子受力证据明确时才可用于热化学。
- **Harmonic approximation (谐振近似)**：假设驻点附近能量随位移呈二次变化。适合稳定极小值附近的小振动，对强非谐运动或未解决的显著虚频不适用。
- **QHA (quasi-harmonic approximation，准谐近似)**：在多个体积计算谐振振动，用于估算热膨胀和自由能。要求相本身稳定，并对体积范围、声子和拟合收敛。
- **Partial Hessian / adsorbate-only frequencies (部分 Hessian/仅吸附物频率)**：只计算选定原子子空间的振动，其他原子固定或省略。它可作近似，但忽略了基底耦合，不能称为完整 slab Hessian。
- **Gibbs free energy G / Helmholtz free energy F (吉布斯/亥姆霍兹自由能)**：状态函数不同，G 通常对应固定温度/压力条件，F 通常对应固定温度/体积条件。应说明所用系综和修正。
- **Thermochemistry correction (热化学修正)**：按模型在电子能量上加入零点能、热能、熵、标准态、溶剂或压力等项。要逐物种列账，避免漏加或重复加。
- **Standard state (标准态)**：浓度、压力或活度的参考约定。气相、溶液和表面物种可能需要不同修正；报告反应自由能时需声明单位与约定。
- **Computational hydrogen electrode / CHE (计算氢电极)**：把质子-电子对与电极电势关联起来的热力学记账方法。它不是 VASP 恒电势计算，并依赖 pH/电势参照约定。
- **NEB (nudged elastic band，弹性带方法)**：在两个端点之间用一串结构估算最小能量路径。端点、原子映射、路径初猜、像间受力和鞍点验收都很重要。
- **Image (NEB 路径像)**：链式反应路径中的中间几何，不是光子或独立化学物种。最高能路径像不自动等于收敛过渡态。
- **Transition state / saddle point (过渡态/鞍点)**：对一级基元反应，通常是恰有一个与化学反应方向相关的不稳定模式的驻点。还需证明它连接目标反应物和产物。
- **Dimer method (二聚体法)**：沿负曲率方向搜索鞍点、无需完整路径的一类算法。最终结构仍要检查曲率/模式和反应路径连接。
- **IRC (intrinsic reaction coordinate，本征反应坐标)**：从已验证鞍点沿不稳定模式正、负两个方向下降得到的路径。它检查零温势能面连接，不等同于有限温度反应速率。
- **Barrier (势垒)**：相对指定参考态到鞍点/分界面的能量或自由能差。需说明是势能、G、F，还是经过动力学验证的活化量。
- **Committor (承诺概率)**：给定构型出发的无偏动力学先到产物盆地 B 而非反应物盆地 A 的概率。若盆地和动力学定义清楚，分布集中在约 0.5 附近可支持有限温度分界面判断。

## 分子动力学与高级采样

- **AIMD (ab initio molecular dynamics，从头算分子动力学)**：每步由电子结构计算提供原子受力的动力学方法。它采样的是所选模型与系综，不会自动访问所有状态。
- **Ensemble (系综)**：统计约束，如 NVE 固定粒子数/体积/能量，NVT 固定粒子数/体积/温度，NPT 固定粒子数/压力/温度。恒温器、压强耦合和晶胞自由度应符合问题。
- **NVT / NVE / NpT / NpH**：常见分子动力学系综。NVT 控制温度和体积，NVE 主要检验能量守恒，NpT/NpH 还涉及压力或焓控制；选择系综要与晶胞自由度和观测量一致。
- **Thermostat (恒温器)**：将体系与目标温度分布耦合的算法。它会影响轨迹动力学，不能假定所有恒温器给出相同速率。
- **Time step / POTIM (时间步长)**：传播分子动力学的时间增量，常用单位为 fs。步长要能解析最快相关运动，并检查能量/温度稳定性。
- **Equilibration (平衡阶段)**：在生产分析前接近目标系综/状态的初始阶段。应从观测量判断，而不是固定删掉任意比例。
- **Autocorrelation (自相关)**：相邻轨迹数据之间的相关性。相关性越强，独立信息量越低。
- **MSD / mean squared displacement (均方位移)**：粒子位移平方的平均值，常用于扩散分析。需要正确处理周期边界、漂移、线性区间和相关性；一条曲线变直不自动证明扩散系数已收敛。
- **Block averaging (分块平均)**：按时间块估计相关轨迹的统计误差。检查块长超过主要相关时间后误差是否稳定，并确认剩余块数足够。
- **Effective sample size / ESS (有效样本数)**：考虑权重或相关性后的独立信息量估计。原始帧数很多时 ESS 仍可能很小，尤其重加权被少数帧支配时。
- **Collective variable / CV (集体变量/反应坐标)**：描述过程的简化坐标，例如距离或配位数。CV 选得不好会漏掉正交慢变量，让自由能曲线看似平滑却采样不充分。
- **Reaction coordinate (反应坐标)**：描述反应进程的坐标或低维变量。它可以是 NEB/IRC 的路径坐标，也可以是增强采样中的 CV；两者的统计含义不同，不能把一条静态路径自动当成有限温度自由能坐标。
- **PMF (potential of mean force，平均力势)**：沿指定坐标、在明确测度下对其他自由度积分得到的自由能剖面。它依赖坐标定义和采样质量。
- **Umbrella sampling (伞形采样)**：在不同坐标中心施加约束，拼接采样以跨越能垒的方法。相邻窗口要有重叠并达到平衡；窗口多不等于采样正确。
- **WHAM (weighted histogram analysis method，加权直方图分析)**：结合不同偏置直方图及其归一化的估计方法。它不能推断未采样状态，也不能补救互不连通的窗口。
- **MBAR (multistate Bennett acceptance ratio，多态 Bennett 比率)**：合并多个热力学态样本的估计方法。需提供一致的约化势，并检查重叠和权重集中。
- **Metadynamics (元动力学)**：在选定集体变量空间累积历史偏置以促进转变的方法。具体偏置、重启和分析方式取决于实现。
- **Hill / Gaussian hill (偏置高斯山)**：添加到 CV 空间的局域偏置。高度、宽度、沉积间隔、单位及续算历史都依赖具体算法；教程数值不是通用设置。
- **Bias potential (偏置势)**：为改变采样而额外加入的势能。若要重建无偏性质，需保留随时间变化的偏置并采用适合该算法的估计器。
- **HILLSPOT / PENALTYPOT**：VASP 原生元动力学中记录累积/初始偏置势的文件。它们不能与 PLUMED 外部偏置文件互换。
- **Reweighting (重加权)**：用权重从偏置样本估算无偏分布的统计方法。若关键状态没采到或极少数大权重帧支配结果，重加权不可靠。
- **Blue Moon ensemble (蓝月系综)**：沿约束坐标做分子动力学并估算自由能梯度的方法，涉及坐标度量/Jacobian 修正。原始约束乘子不自动等于所需自由能梯度。
- **Lagrange multiplier / constraint force (拉格朗日乘子/约束力)**：用来维持约束的力学量。它与自由能梯度的关系取决于坐标度量、符号约定和统计估计方式。
- **Mass metric / Fixman correction (质量度量/Fixman 修正)**：约束坐标与无约束坐标测度转换时出现的坐标依赖因子。应先确认已有估计器包含了什么，不能机械地额外叠加修正。
- **Thermodynamic integration / TI (热力学积分)**：对耦合参数上的哈密顿量导数系综平均积分，求自由能差。每个参数点都要平衡，并检查端点、积分网格和统计误差。
- **Well-tempered metadynamics (温和元动力学)**：偏置会根据已有偏置自适应沉积的一种元动力学。没有实现/版本证据时，不能把其偏置因子公式套到 VASP 原生元动力学。
- **PLUMED**：用于增强采样和轨迹分析的外部开源程序库。本 skill 可引用其方法教程，但 PLUMED 命令不是 VASP 原生标签。

## 电子响应、输运与机器学习势

- **GW**：基于格林函数和屏蔽相互作用的多体微扰方法，用于估算准粒子能量。需针对目标带隙收敛空带、响应截断、k 网格和起始电子态。
- **BSE (Bethe-Salpeter equation，Bethe-Salpeter 方程)**：常基于 GW 输入计算光学激发/激子响应的方法。需要单独收敛能带、k 点和介电输入。
- **SHE / RHE (标准氢电极/可逆氢电极)**：电化学电势标尺。SHE/RHE 的转换涉及 pH、温度和参照约定；它们不是 VASP 的一个单独 INCAR 标签，不能把标尺换算当成恒电势计算本身。
- **Empty bands / NBANDS (空带)**：占据态以上包含的电子能级数量。GW/BSE 等响应计算往往需要远多于基态总能计算的空带。
- **Dielectric function / LEPSILON (介电函数/介电响应)**：描述体系对电场的极化响应。它依赖电子模型；带电或受约束体系中特定实现可能有版本边界。
- **Born effective charge (Born 有效电荷)**：描述原子位移引起极化变化的张量。它不是 Bader 电荷，也不是氧化态。
- **NAC / LO-TO splitting (非解析修正/纵横光学声子分裂)**：极性材料中区中心附近纵、横光学模式差异的处理，依赖 Born 电荷和介电张量。
- **NMR shielding (核磁屏蔽)**：用于解释 NMR 化学位移的电子响应张量，需声明参照/校准约定。基态能量收敛并不保证屏蔽张量收敛。
- **XAS (X-ray absorption spectroscopy，X 射线吸收谱)**：描述芯能级吸收激发的谱学方法。芯空穴、自旋轨道、多重态、展宽和能量对齐都会影响模型。
- **Transport / mobility (输运/迁移率)**：描述载流子对外场或浓度梯度的响应。均匀 k 网格、散射输入等要求可能高于总能收敛要求。
- **MLFF (machine-learned force field，机器学习力场)**：根据参考能量/受力/应力数据训练、以较低成本预测结构和力的模型。可信范围由训练覆盖和验证证据决定。
- **Machine-learned potential (机器学习势)**：MLFF 的常见英文变体。无论称作 force field、potential 还是 learned potential，都要核对训练参考方法、留出验证、外推信号和生产轨迹范围。
- **Spilling factor / SFF (MLFF 外推指标)**：VASP MLFF 中提示构型偏离训练表示程度的指标。它与 LOBSTER 电荷投影溢出不同，也不是跨模型通用的物理失效阈值。
- **Held-out validation (留出验证)**：用拟合时未参与训练的数据检验模型预测。训练误差小并不能证明模型可迁移到新结构或条件。
- **Extrapolation (外推)**：对训练覆盖范围之外或边缘构型的预测。应结合不确定度信号，并用新的参考计算验证后再信任。

## 官方参考

- [INCAR tags](https://vasp.at/wiki/Category:INCAR_tag)
- [POSCAR](https://vasp.at/wiki/POSCAR)、[POTCAR](https://vasp.at/wiki/POTCAR)、[KPOINTS](https://vasp.at/wiki/KPOINTS)
- [ENCUT](https://vasp.at/wiki/ENCUT)、[EDIFF](https://vasp.at/wiki/EDIFF)、[EDIFFG](https://vasp.at/wiki/EDIFFG)、[ISMEAR](https://vasp.at/wiki/ISMEAR)
- [Structure optimization](https://vasp.at/wiki/Structure_optimization)、[Electronic minimization](https://vasp.at/wiki/Electronic_minimization)、[Smearing](https://vasp.at/wiki/Smearing_technique)
- [Phonons from finite differences](https://vasp.at/wiki/Phonons_from_finite_differences)、[Imaginary phonon modes](https://vasp.at/wiki/How_to_handle_imaginary_phonon_modes)
- [NEB](https://vasp.at/wiki/Nudged_elastic_bands)、[IRC](https://vasp.at/wiki/Intrinsic-reaction-coordinate_calculations)
- [Thermodynamic integration](https://vasp.at/wiki/Thermodynamic_integration)、[Blue Moon ensemble](https://vasp.at/wiki/Blue_moon_ensemble)
- [Metadynamics](https://vasp.at/wiki/Metadynamics_calculations)、[MLFF best practices](https://vasp.at/wiki/Best_practices_for_machine-learned_force_fields)
