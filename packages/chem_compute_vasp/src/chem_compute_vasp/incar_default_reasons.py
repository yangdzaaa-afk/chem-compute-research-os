# ruff: noqa: RUF001
"""Chinese explanations for known VASP settings and their recorded sources."""

from __future__ import annotations

import math

# The VASP Wiki entries for these tags describe their effects. The Chem Compute
# profile supplies the template values; the values are not convergence evidence.
_SETTING_REASONS = {
    ("ENCUT", "400"): (
        "以 400 eV 为平面波动能截断，确定本次展开波函数的基组规模。"
        "最终取值要结合各元素 POTCAR 中最大的 ENMAX，并以目标能量差、力或应力的收敛测试核对。"
    ),
    ("EDIFF", "1E-5"): (
        "把电子自洽的能量变化阈值设为 10⁻⁵ eV，以同一数值控制相邻电子步的总能量和能带能量变化。"
        "若目标是细小能量差或精确受力，需用更紧阈值检查目标量的变化。"
    ),
    ("EDIFF", "1E-6"): (
        "把电子自洽的能量变化阈值收紧至 10⁻⁶ eV，减少未完成电子迭代带来的误差。"
        "要分辨的能量差若接近这一数值尺度，还需做阈值敏感性检查。"
    ),
    ("EDIFFG", "-0.03"): (
        "用力作为离子优化停止条件。负号选择受力判据，绝对值 0.03 eV/Å 是力阈值。"
        "结束后要分别核对可移动自由度的最终力和停止原因，尤其是达到 NSW 上限时。"
    ),
    ("NSW", "0"): ("把离子步上限设为零，当前阶段保持输入几何，只在这个结构上计算指定的电子性质。"),
    ("NSW", "80"): (
        "最多允许 80 个离子步来降低力，把优化工作量控制在有限范围内。"
        "要确认是否达到优化目标，请检查实际停止原因和最终力。"
    ),
    ("NSW", "100"): (
        "最多允许 100 个离子步。吸附构型与基底表层可能需要多步调整，因此吸附模板"
        "把这个计算预算设得比普通弛豫模板大。结束时仍须核对最终力和停止原因。"
    ),
    ("NSW", "1000"): (
        "把离子更新预算设为 1000 步。在 1.0 fs 时间步下，这对应 1 ps 的计划轨迹。"
        "平衡与生产采样时间应从实际温度和目标量的时间序列评估。"
    ),
    ("IBRION", "-1"): "关闭离子位置更新，保持当前几何来计算固定结构的电子性质。",
    ("IBRION", "2"): (
        "选择共轭梯度法沿离子受力调整几何，作为常规弛豫的优化算法。"
        "实际可动自由度由 ISIF 和 POSCAR 中的冻结标记共同决定。"
    ),
    ("IBRION", "3"): (
        "选择离子阻尼动力学模式处理路径优化。实际更新方式要与 POTIM 及所用程序"
        "是否启用 VTST 优化器核对，尤其是在使用 IOPT 时。"
    ),
    ("IBRION", "5"): (
        "逐一施加有限位移并用力差建立振动矩阵。这里使用不利用对称性减少位移的模式，"
        "便于把实际计算的位移对应到所选自由度。"
    ),
    ("NFREE", "2"): (
        "对每个有限差分方向采用正、负两个位移，以中心差分求力的变化率。"
        "位移的实际幅度由 POTIM 控制，两侧电子步都需要收敛。"
    ),
    ("ISIF", "2"): (
        "允许所选原子弛豫，同时固定晶胞形状和体积，使基准晶胞保持一致。"
        "对表面模型，这也保持输入的真空层高度。原子分量的冻结仍由 POSCAR 控制。"
    ),
    ("ISMEAR", "0"): (
        "用高斯展宽平滑费米能级附近的电子占据，展宽宽度由 SIGMA 指定。"
        "最终能量和力仍需结合材料的金属性与 k 点密度检查。"
    ),
    ("SIGMA", "0.05"): (
        "将电子占据的展宽设为 0.05 eV，以较小宽度平滑费米能级附近的占据突变。"
        "这个宽度应和 ISMEAR、k 点网格及目标量一起复核。"
    ),
    ("LCHARG", ".TRUE."): (
        "计算结束时保留电荷密度文件，供之后检查电荷分布或为态密度、能带步骤提供电荷起点。"
        "后续读取前仍须核对几何和计算设置的一致性。"
    ),
    (
        "LCHARG",
        ".FALSE.",
    ): "关闭电荷密度文件输出，当前作业以现有电荷密度或本步结果为目标，并节省输出空间。",
    ("LWAVE", ".TRUE."): (
        "计算结束时保留 WAVECAR，以便在兼容的设置下从该组波函数继续计算。"
        "复用前应核对晶胞、基组和电子态设置。"
    ),
    ("LWAVE", ".FALSE."): (
        "关闭 WAVECAR 输出。当前任务主要交付本步电子性质，通过不保存波函数减少磁盘占用。"
        "若后续要把这步当作波函数续算起点，需要事先选择保留。"
    ),
    ("LDIPOL", ".TRUE."): (
        "对表面模型启用偶极修正，减小有净偶极时周期镜像沿真空方向的相互作用。"
        "需要和 IDIPOL 的方向及 POSCAR 中的真空层位置核对。"
    ),
    ("IDIPOL", "3"): (
        "沿第三根晶格矢量施加偶极修正。表面模板以第三晶格方向作为真空法向，"
        "所以选择 3。若构建方式不同，需要先核对 POSCAR 的真空方向。"
    ),
    ("IMAGES", "3"): (
        "路径模板预置 3 个可移动的中间图像，初态和末态另算。实际输入必须有"
        "与此数量一致的中间结构，势垒是否稳定还需要检查路径分辨率。"
    ),
    ("POTIM", "0.1"): (
        "NEB 模板的阻尼动力学步长取 0.1，用较小的离子推进步来控制路径更新。"
        "采用 VTST 的其他优化器时要按实际 IOPT 检查此值。"
    ),
    ("LCLIMB", ".TRUE."): (
        "打开爬坡图像，使路径上的最高能量中间图像沿路径方向向鞍点推进，"
        "并沿垂直方向降低能量。路径和爬坡图像都要检查受力收敛。"
    ),
    ("SPRING", "-5"): (
        "负号启用 nudged elastic band 的弹簧处理，使用量值为 5 的弹簧参数来控制相邻图像间距。"
        "计算后核对图像是否聚集、拉开过大或遗漏路径弯曲。"
    ),
    ("ISTART", "0"): "从新波函数开始电子计算，当前阶段的波函数由本次设置建立。",
    ("ISTART", "1"): (
        "读取上游 WAVECAR 作为电子迭代的波函数起点，并按当前设置定义基组。"
        "继续计算前要核对波函数文件与当前结构、基组和电子态设置的兼容性。"
    ),
    ("ICHARG", "0"): (
        "从初始波函数构造电荷密度，再进行自洽迭代。若同时指定从 WAVECAR 续算，"
        "此设置让电荷起点与所读波函数对应。"
    ),
    ("ICHARG", "1"): (
        "从兼容的 CHGCAR 读入初始电荷密度，随后继续迭代更新。"
        "这个值适用于需要借用上游密度作为初猜的自洽计算。"
    ),
    ("ICHARG", "2"): (
        "用原子电荷密度叠加形成初始电荷，再自洽更新到当前几何的电荷分布。"
        "这与独立启动的新波函数阶段相配合。"
    ),
    ("ICHARG", "11"): (
        "从兼容的 CHGCAR 读入并固定电荷密度，在该密度上求当前 k 点的电子性质。"
        "常用于能带路径或固定密度的态密度步骤，所用密度应来自已经收敛的前置自洽计算。"
    ),
    ("LORBIT", "11"): (
        "利用 PAW 投影得到按原子和轨道分辨的电子态权重，用来辨认元素、位点和轨道的贡献。"
        "选择 11 对应需要分辨轨道分量的输出。"
    ),
    ("NEDOS", "2001"): (
        "把态密度的输出能量网格设为 2001 点，在给定能量区间提供较细的输出采样。"
        "窄峰的可靠性还要结合 EMIN、EMAX、k 点密度和展宽检查。"
    ),
    ("POTIM", "1"): (
        "把动力学积分时间步选为 1 fs，在时间分辨率和计算成本之间取一个模板起点。"
        "含轻元素或存在高频运动时应检查减小步长对轨迹与能量漂移的影响。"
    ),
    ("TEBEG", "300"): (
        "把初始目标温度设为 300 K，对应模板所用的近室温条件。"
        "实际温度要从动力学温度随时间的变化确认。"
    ),
    ("TEEND", "300"): (
        "把结束目标温度设为 300 K。初始目标温度也为 300 K 时，整个温度计划保持同一目标。"
        "实际温度和波动幅度由轨迹和恒温器行为决定。"
    ),
    ("SMASS", "0"): (
        "对适用的 Nosé 动力学让程序选择恒温器质量。"
        "0 对应按约 40 个时间步的周期选质量，应通过实际温度波动检查与体系时间尺度是否匹配。"
    ),
    ("MDALGO", "2"): (
        "选择 Nosé–Hoover 恒温器，在固定温度目标附近采样。"
        "温度目标、时间步和恒温器响应需放在一起检查。"
    ),
    ("LSORBIT", ".TRUE."): (
        "将自旋轨道耦合加入电子结构计算，以描述能级分裂或磁性对方向的依赖。"
        "启动程序和其他磁性设置需与含自旋轨道耦合的模式匹配。"
    ),
    ("LNONCOLLINEAR", ".TRUE."): (
        "采用非共线的自旋表示，让磁矩可以具有三个方向分量。"
        "应检查与 MAGMOM 的向量数量、SAXIS 及实际启动程序的配合。"
    ),
    ("SAXIS", "0 0 1"): (
        "用第三个笛卡尔坐标方向作为自旋子量子化轴，给向量磁矩提供约定的参考方向。"
        "研究方向相关量时应按物理方向再设对照，不由此行推断最终磁矩方向。"
    ),
    ("MAGMOM", "0 0 1"): (
        "给出一个沿自旋表示 z 方向的初始磁矩向量，模长为 1 μB。"
        "多原子非共线模型须按 POSCAR 原子顺序为每个原子提供所需分量，并检查目标磁序。"
    ),
    ("LHFCALC", ".TRUE."): (
        "启用精确交换计算，使 AEXX、HFSCREEN 等标签可以定义此混合泛函中的交换形式。"
        "需和所选泛函、赝势及前序对比方案一并核对。"
    ),
    ("HFSCREEN", "0.2"): (
        "将交换屏蔽参数设为 0.2 Å⁻¹，为 HSE06 方案设置精确交换的短程屏蔽尺度。"
        "所得方法还取决于交换比例和其余泛函设置。"
    ),
    ("AEXX", "0.25"): (
        "将精确交换比例设为 25%，对应 HSE06 方案的短程混合比例。"
        "此比例要与 HFSCREEN 以及基础泛函设置配套。"
    ),
    ("ALGO", "DAMPED"): (
        "用阻尼动力学更新电子波函数，作为混合泛函电子求解的一种直接优化方案。"
        "电子推进由 TIME 共同控制，应检查实际自洽趋势和停止原因。"
    ),
    ("TIME", "0.4"): (
        "把电子阻尼更新的时间步参数设为 0.4，控制每步波函数推进幅度。"
        "此值与 ALGO=Damped 配套，用电子迭代的实际趋势检查是否需要调整。"
    ),
    ("PREC", "NORMAL"): (
        "选 Normal 精度来确定常规 FFT 网格精度，并控制模板的计算开销。"
        "对力、应力或细小能量差敏感的任务，需要与更细网格做收敛比较。"
    ),
    ("ISPIN", "1"): "选择单套自旋通道来求解电子结构，适用于任务已经明确采用的非自旋极化模型。",
    ("ISPIN", "2"): (
        "分别求解上、下两个自旋通道，以允许共线自旋极化。应连同 MAGMOM 的初猜"
        "及最终磁矩判断本次结果对应的磁态。"
    ),
    ("LASPH", ".TRUE."): (
        "在 PAW 球内计入非球形梯度修正，以保留局部电子密度的角向变化。"
        "对比多种构型时应保持此项和泛函设置一致。"
    ),
    ("PREC", "ACCURATE"): (
        "使用更细的 FFT 网格精度设置减小实空间网格误差。对受力、应力和振动等敏感量仍应核对网格收敛。"
    ),
    ("ALGO", "NORMAL"): (
        "选用 Davidson 迭代处理电子最小化，采用常规自洽求解路线。"
        "实际是否稳定需看电子残差与能量变化。"
    ),
    ("LREAL", ".FALSE."): (
        "在倒空间计算投影算符，避免引入实空间投影近似。"
        "这一设定常用于需要严格比较的结果，并可能提高大体系的计算成本。"
    ),
}

_TEMPLATE_SOURCES = {"template", "builtin", "builtin_template", "profile_default"}
_INHERITED_SOURCES = {"inherited", "previous_input"}
_DERIVED_SOURCES = {"derived", "path", "stage", "restart", "recovery"}
_FREQUENCY_FAMILIES = {"phonon", "freq", "frequency", "local_frequency"}


def _numeric_reason(tag: str, value: str, family: str) -> str | None:
    try:
        number = float(value.replace("D", "E"))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    if tag == "ENCUT" and number > 0:
        return f"用 {value} eV 划定平面波基组的动能上限。这个阶段的目标量仍需与更高截断能计算比较。"
    if tag == "EDIFF" and number > 0:
        return f"以 {value} eV 检查相邻电子步总能量和能带能量的变化，控制电子自洽的停止精度。"
    if tag == "EDIFFG":
        if number < 0:
            return f"负值 {value} 选择离子受力停止判据，绝对值是 eV/Å 单位的力阈值。"
        if number > 0:
            return f"正值 {value} 选择相邻离子步能量变化的停止判据，阈值单位为 eV。"
    if tag == "NSW" and number.is_integer() and number > 0:
        if family in _FREQUENCY_FAMILIES:
            return f"将 NSW 设为正值 {value}，使当前有限位移求力步骤进入离子更新流程。位移清单由振动设置决定。"
        return f"将离子步数预算设为 {value}。如何验收计算取决于当前任务的停止判据及实际输出。"
    if tag == "POTIM" and number > 0:
        if family in _FREQUENCY_FAMILIES:
            return f"指定 {value} Å 的有限位移步长，通过位移后的力估计曲率。应核对实际施加的位移和步长敏感性。"
        if family in {"aimd", "md"}:
            return f"设置每个分子动力学积分步的时长为 {value} fs。应按温度、能量漂移或目标信号检查积分稳定性。"
        if family in {"neb", "relax", "slab", "adsorption"}:
            return f"指定离子更新的步长参数为 {value}，其作用取决于当前优化算法。应结合实际受力和离子步核对。"
    if tag == "NBANDS" and number.is_integer() and number > 0:
        return (
            f"保留 {value} 个电子能带，维持本次计算使用的能带维度。读取旧波函数时应核对文件兼容性。"
        )
    if tag == "SIGMA" and number >= 0:
        return f"设置电子占据展宽的宽度参数为 {value} eV。它与 ISMEAR 和 k 点网格一起影响电子占据和能量。"
    if tag in {"NELM", "NELMIN"} and number.is_integer() and number > 0:
        limit = "最多" if tag == "NELM" else "至少"
        return f"每个电子自洽循环{limit}执行 {value} 个电子步。应结合 EDIFF 和实际电子步数判断收敛状态。"
    return None


def _setting_reason(tag: str, value: str, family: str, source: str) -> str | None:
    if tag == "IMAGES" and value.isascii() and value.isdecimal() and value.lstrip("0"):
        if source in _DERIVED_SOURCES:
            return f"根据本次 NEB 路径选定 {value} 个可移动的中间图像，初态和末态另算。应与实际图像目录核对。"
        if source not in _TEMPLATE_SOURCES:
            return f"指定 {value} 个可移动的 NEB 中间图像，初态和末态另算。应核对结构目录和路径分辨率。"
    if source not in _TEMPLATE_SOURCES | _INHERITED_SOURCES | _DERIVED_SOURCES:
        return None
    if tag == "POTIM" and family in {"aimd", "md"} and value == "1.0":
        value = "1"
    if source in _TEMPLATE_SOURCES:
        return _SETTING_REASONS.get((tag, value))
    if tag == "MAGMOM" and value:
        return "保留指定的原子初始磁矩，给电子自洽提供磁态初猜。应按当前原子顺序、自旋方式和最终磁矩核对。"
    if tag == "POTIM" or (
        tag == "NSW"
        and (family in _FREQUENCY_FAMILIES or (value == "100" and family != "adsorption"))
    ):
        return _numeric_reason(tag, value, family)
    return _SETTING_REASONS.get((tag, value)) or _numeric_reason(tag, value, family)


def known_reason(tag: str, value: str, task_family: str, source: str) -> str | None:
    """Explain a known setting without turning a template or an override into evidence."""
    source = source.strip().casefold()
    family = task_family.strip().casefold().replace("-", "_")
    reason = _setting_reason(tag.strip().upper(), " ".join(value.upper().split()), family, source)
    if reason is None:
        return None
    if source in _TEMPLATE_SOURCES:
        return "取自本仓库的任务模板。" + reason
    if source in _INHERITED_SOURCES:
        return "数值沿用上一阶段实际输入，需核对当前阶段是否仍适用。" + reason
    if source in _DERIVED_SOURCES:
        return reason
    return "数值由本次任务明确指定。" + reason
