# ruff: noqa: RUF001
"""Tag-specific Chinese explanations for workflow and output controls."""

TAG_PURPOSES = dict(
    line.split(" ", 1)
    for line in """
CUTOFF_MU 设定初始投影截断函数的能量界限，影响参与奇异值分解的状态权重
CUTOFF_SIGMA 设置初始投影截断函数的展宽，决定能量边界附近的权重变化有多平滑
CUTOFF_TYPE 选择投影矩阵做奇异值分解之前使用的能量截断函数
DIPOL 用分数坐标指定计算晶胞总偶极矩的参考中心，参考点需与实际电荷分布核对
EFIELD 设置外加电场的强度，会改变体系受到的静电作用
EFIELD_PEAD 在电焓泛函中加入均匀电场，用于计算体系在有限电场下的自洽响应
EPSILON 指定计算静电修正时采用的介质介电常数
EWALD_CUTOFF 调整 Ewald 求和共同使用的截断半径，影响纳入的实空间晶胞和倒空间矢量
IDIPOL 选择总能量静电修正的方向，带电体系还需考虑单极项
IEPSILON 指定施加电场的笛卡尔方向
KERNEL_TRUNCATION/FACTOR 设置截断范围相对晶胞尺寸的比例，控制库仑作用在截断方向能延伸多远
KERNEL_TRUNCATION/IDIMENSIONALITY 指定离子势和 Hartree 势计算使用的周期边界维数
KERNEL_TRUNCATION/IPAD 选择截断库仑核前如何给电荷密度补空区，影响计算量和截断精度
KERNEL_TRUNCATION/ISURFACE 指定二维材料中垂直于表面的非周期方向
KERNEL_TRUNCATION/LCOARSEN 在补空区前粗化密度网格，以减少计算截断局域势的代价
KERNEL_TRUNCATION/LTRUNCATE 控制是否截断库仑核以去除非周期方向的镜像静电作用
LDIPOL 将偶极修正用于局域势和原子受力
LEFG 请求计算原子核处的电场梯度
LHYPERFINE 请求计算原子位点的超精细耦合张量
LVACPOTAV 在场近似为零的真空区对局域势求平均以确定真空电势
QUAD_EFG 按赝势中的元素顺序指定核四极矩，用于电场梯度相关的物理量
VACPOTFLAT 规定真空区可视为无场时允许的平面平均电场上限
DIMER_DIST 指定改进二聚体法用有限差分估计曲率时的位移距离
IMAGES 指定在独立目录中运行的图像数，控制 NEB 中间构型或其他多图像任务的分工
IMAGE_1 为使用 IMAGES 的计算定义首个图像专用的参数组
IRC_DELTA0 设置内禀反应坐标算法使用的距离容差
IRC_DIRECTION 选择从过渡态开始偏离的方向，从而决定跟踪反应路径的哪一端
IRC_MAXSTEP 设定内禀反应坐标积分时间步长的上限
IRC_MINSTEP 设定内禀反应坐标积分时间步长的下限
IRC_STOP 规定能量连续升高多少步后停止内禀反应坐标跟踪
IRC_VNORM0 指定内禀反应坐标积分使用的恒定速度大小
ISEARCH 选择电子结构直接极小化时用来确定步长的线搜索算法
NCORE_IN_IMAGE1 设定首个图像分配的计算核数
SPRING 设定弹性带图像间的弹簧参数，影响图像沿反应路径的分布
STEP_MAX 设定改进二聚体法单个优化步的信赖半径上限
STEP_SIZE 设定改进二聚体法尝试的原子位移步长
VCAIMAGES 指定多图像热力学积分的耦合参数 λ
ANDERSEN_PROB 指定 Andersen 热浴以随机碰撞重抽原子速度的概率
APACO 设定统计原子对关联函数时覆盖的最大距离
FBIAS_A 决定阶跃型偏置势的高度，单位是 eV
FBIAS_D 决定阶跃型偏置势过渡区域的斜率
FBIAS_R0 决定阶跃型偏置势达到一半高度的集体变量位置
FMP_ACTIVE 选定 Müller–Plathe 反向非平衡动力学中可以交换动量的元素
FMP_DIRECTION 选择 Müller–Plathe 方法施加温度梯度的晶格方向
FMP_PERIOD 设置 Müller–Plathe 方法两次动量交换之间的积分步数
FMP_SNUMBER 指定沿温度梯度划分的空间薄层数
FMP_SWAPNUM 指定一次 Müller–Plathe 动量交换中参与的原子对数量
HILLS_BIN 指定元动力学每隔多少积分步更新偏置势
HILLS_H 设定元动力学每次加入的高斯偏置峰高度，单位是 eV
HILLS_W 设定元动力学高斯偏置在集体变量上的宽度
KBLOCK 和 NBLOCK 一起决定写出平均原子对关联函数和态密度的间隔
LANGEVIN_GAMMA 按元素设置 Langevin 热浴对原子自由度施加的摩擦强度
LANGEVIN_GAMMA_L 设置恒压 Langevin 动力学中对晶胞自由度施加的摩擦强度
LBLUEOUT 请求在 REPORT 内写入用于计算自由能梯度的数据
LFINITE_TEMPERATURE 启用 ACFDT 或 GW 多体微扰的有限温度形式
LTEMPER 启用多图像副本交换，使不同温度的轨迹能够尝试交换
MDALGO 选择分子动力学采用的热浴与晶格运动算法
NBLOCK 设定原子轨迹和离子步相关统计的采样间隔
NHC_NCHAINS 设置 Nosé–Hoover 热浴链所用的热浴变量个数
NHC_NRESPA 设置推进 Nosé–Hoover 链热浴变量时的积分步拆分数
NHC_NS 设置热浴变量推进时每个 RESPA 子步进一步拆分的次数
NPACO 设定 PCDAT 中原子对关联函数的距离分箱数
NSUBSYS 为多个 Andersen 热浴定义原子子系统的划分
NTEMPER 设置并行回火尝试交换温度副本的间隔，取零时各副本独立运行
OFIELD_A 指定界面钉扎采样中序参量 Q₆ 的偏置中心
OFIELD_KAPPA 指定界面钉扎偏置势的强度
OFIELD_Q6_FAR 决定界面钉扎计算连续 Q₆ 时距离权重衰减的外界限
OFIELD_Q6_NEAR 决定界面钉扎计算连续 Q₆ 时距离权重开始衰减的位置
PFLAT 控制编译时启用的性能剖析工具如何输出各例程统计
PMASS 设定 Parrinello–Rahman 动力学中控制晶胞演化的虚拟质量
POMASS 覆盖各元素的原子质量，进而影响动力学和质量加权振动量
PSUBSYS 为多 Andersen 热浴中的各个原子子系统分配随机碰撞概率
RANDOM_GENERATOR 选择用于波函数随机初猜、动力学初速度等操作的随机数算法
RANDOM_SEED 控制定制随机序列的起点，影响依赖随机数的初始化和采样
SCALEE 设置实际相互作用体系与参考体系在能量和力上的耦合程度
SHAKEMAXITER 规定 SHAKE 迭代修正几何约束时允许的最大循环次数
SHAKETOL 设定 SHAKE 判断几何约束满足时的误差限
SHAKETOLSOFT 设定 SHAKE 的软容差，影响约束未达到首选精度时的处理
SMASS 设置从头算分子动力学中速度的温度控制行为
SPRING_K 指定谐和偏置势的弹簧常数，决定偏离中心的惩罚强度
SPRING_R0 定义谐和偏置势的最低点位于哪个集体变量值
SPRING_V0 指定移动谐和偏置中心时集体变量随时间的变化速率
TEBEG 指定动力学初始温度或部分采样方法所需的参考温度，单位是 K
TEEND 指定动力学结束的目标温度，用于定义温度随步数的变化
TILAMBDA 指定用 Hessian 参考体系做热力学积分时的耦合参数 λ
TSUBSYS 给多 Andersen 热浴里的各个原子子系统分别指定温度
VELOCITY 控制动力学过程中的原子速度是否写入 vaspout.h5
IFC_ASR 在电子声子计算中控制原子间力常数的声学求和规则，以约束整体平移响应
IFC_LR 在电子声子计算中选择原子间力常数的长程部分如何处理
LPHON_DISPERSION 沿 QPOINTS 给定的声子波矢路径计算振动频散
LPHON_POLAR 在声子频散中加入长程偶极相互作用，需要介电张量和 Born 有效电荷
LPHON_READ_FORCE_CONSTANTS 从 vaspin.h5 读取此前计算的力常数以供本阶段使用
PHON_BORN_CHARGES 为极性声子的偶极修正提供逐原子的 Born 有效电荷张量
PHON_DIELECTRIC 为极性声子的偶极修正提供静态介电张量
PHON_DOS 选择声子态密度的计算方法
PHON_G_CUTOFF 设定极性声子 Ewald 求和中纳入的倒格矢范围
PHON_LBOSE 指定生成用于产生振动位移的构型时采用的统计分布
PHON_LMC 启动基于蒙特卡洛抽样构型的电子声子相互作用计算
PHON_NEDOS 指定声子态密度频率网格中的点数
PHON_NSTRUCT 指定蒙特卡洛电子声子计算要生成和使用的构型数
PHON_NWRITE 控制声子频散计算在 OUTCAR 中记录的细节量
PHON_SIGMA 指定对声子态密度做高斯展宽时的宽度，单位是 eV
PHON_TLIST 指定对 ZG 位移构型评估电子声子相互作用的一组温度
BANDGAP 控制 OUTCAR 中报告带隙及相关细节的详细程度
EMAX 指定电子态密度评估的最高能量
EMIN 指定电子态密度评估的最低能量
IBAND 选出对部分电荷密度输出有贡献的能带编号
KPUSE 选出计入部分电荷密度的 k 点编号
LAECHG 重建全电子电荷密度并写出相应文件
LCHARG 控制是否保存电荷密度，以便后续分析或固定电荷计算
LCHARGH5 控制电荷密度是否保存到 vaspwave.h5
LELF 控制是否生成电子局域函数文件 ELFCAR
LH5 将指定的电荷密度或波函数写入 HDF5，并抑制相应传统输出文件
LKPOINTS_WAN 控制是否从 KPOINTS_WAN 读取 Wannier 相关的 k 点
LKPROJ 启用 k 点投影，用于分析波函数在参考布里渊区中的权重
LOCPROJ 定义局域轨道投影函数及需要输出的投影矩阵
LORBIT 选择局域角动量投影方式，决定 PROCAR 等产物里分辨的轨道成分
LPARD 请求按能带或 k 点分解的部分电荷密度
LPARDH5 选择把部分电荷密度写入 HDF5 或传统 PARCHG 文件
LSCDM 用密度矩阵选列方法产生局域轨道初猜
LSEPB 选择按能带分别写出部分电荷密度还是将所选能带贡献合并
LSEPK 选择按 k 点分别输出部分电荷密度还是按权重合并
LSYNCH5 控制计算过程中是否持续同步 vaspout.h5 输出
LVHAR 在 LOCPOT 中写出离子势和 Hartree 势的和
LVTOT 在 LOCPOT 中写出总局域势，包括交换关联贡献
LWAVE 控制是否保存波函数，决定后续任务能否读取本次的波函数检查点
LWAVEH5 控制是否以 vaspwave.h5 保存计算结束时的波函数
LWRT_AUGMENTED_DENSITY 调整 WRT_DENSITY 输出密度中对 PAW 增广贡献的处理
NBMOD 规定按何种能带或能量条件选取部分电荷密度对应的状态
NEDOS 设定电子态密度和相关光学输出能量网格的点数
NWRITE 改变 OUTCAR 中常规信息的输出详细程度
RWIGS 按元素指定 Wigner–Seitz 半径，影响依赖该原子球的投影或积分
WRT_DENSITY 选取与局域势关联、需要在后处理阶段写出的密度分量
WRT_POTENTIAL 选取需要在后处理阶段写出的局域势分量
CSHIFT 用复频率位移给介电响应引入指定宽度的洛伦兹展宽
ENCUTLR 设定长程贡献在倒空间中保留的平面波截断
IGPAR 选择贝里相位极化积分中 k 点串的平行方向
IPEAD 选择计算轨道或极化导数所用的有限差分模板阶数
LBERRY 使用贝里相位分析绝缘体的电子极化
LCALCEPS 用有限电场的响应求离子固定时的静态介电、压电与 Born 有效电荷张量
LCALCPOL 以贝里相位形式求宏观电子极化
LEPSILON 用密度泛函微扰理论求静态介电矩阵、压电张量与 Born 有效电荷
LFXC 在线性响应或时域 TDDFT 中加入半局域交换关联核
LOPTICS 在得到电子基态后计算随频率变化的介电矩阵
LPEAD 用离散 k 点间的有限差分求布洛赫轨道周期部分对 k 的导数
LRPA 在线性响应中只在 Hartree 层级纳入局域场效应
LSFBXC 调整交换关联磁场的散度以去除源和汇
NPPSTR 设定沿 IGPAR 方向每串极化积分网格所含的 k 点数
SCISSOR 指定剪刀算符产生的能带能量平移，单位是 eV
""".strip().splitlines()
)
