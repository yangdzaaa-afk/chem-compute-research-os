"""V01-V24 interpretations for continuity tests, never scientific execution inputs.

These are the active agent's explicit interpretations of the documented user
words. Persistence tests and a separate semantic review must not be conflated.
"""

# ruff: noqa: RUF001 -- Preserve the original Chinese user wording exactly.
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GoalScenario:
    case_id: str
    title: str
    goal: str
    branches: tuple[tuple[str, str, str, tuple[str, ...]], ...]
    relations: tuple[str, ...]
    methods: tuple[str, ...]
    must_not_assume: tuple[str, ...]
    remaining_work: str
    local_limit: str
    comparisons: tuple[str, ...] = ()
    blocking_unknowns: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()
    observations: tuple[tuple[str, str], ...] = ()
    revision: str | None = None
    second_goal: str | None = None

    def scope(self):
        branches = [
            {
                "branch_ref": f"{self.case_id.lower()}.{key}",
                "research_question_ref": f"question.{self.case_id.lower()}.{key}",
                "question": question,
                "depth": depth,
                "subjects": list(subjects),
                "required": True,
            }
            for key, question, depth, subjects in self.branches
        ]
        return {
            "interpretation_source": "active_agent_semantic_review",
            "branches": branches,
            "comparisons": list(self.comparisons),
            "causal_relationships": list(self.relations),
            "agent_derived_methods": {
                "source": "agent",
                "methods": list(self.methods),
                "purpose": self.remaining_work,
                "research_question_refs": [b["research_question_ref"] for b in branches],
            },
            "must_not_assume": list(self.must_not_assume),
            "exclusions": list(self.exclusions),
            "blocking_unknowns": list(self.blocking_unknowns),
            "uncovered_scope": [
                {
                    "branch_ref": b["branch_ref"],
                    "reason": "尚未绑定或验证该科学执行路线",
                    "next_action": self.remaining_work,
                }
                for b in branches[1:]
            ],
            "evidence_gaps": [self.remaining_work],
            "external_observations": [
                {
                    "observation": observation,
                    "source": source,
                    "verification": "user_report_not_independently_verified",
                    "is_computed_result": False,
                }
                for observation, source in self.observations
            ],
        }


SCENARIOS = (
    GoalScenario(
        "V01",
        "双催化剂自由基选择性",
        "比较催化剂 A 和催化剂 B 在烷基卤化物与芳基硼酸交叉偶联中的选择性，解释为什么 A 减少了烷基自由基二聚并提高交叉偶联比例。",
        (
            ("radical", "检验 A/B 的烷基自由基生成路径及中间体身份", "mechanism", ("A", "B")),
            ("competition", "比较交叉偶联与烷基自由基二聚竞争", "competing_paths", ("A", "B")),
            (
                "selectivity",
                "解释烷基卤化物与芳基硼酸交叉偶联选择性",
                "causal_explanation",
                ("A", "B"),
            ),
        ),
        ("A/B 比较 -> 自由基生成与去向 -> 二聚和交叉偶联竞争 -> 选择性",),
        ("比较可辨识中间体和竞争路径", "按适用性选择结构、过渡态和自由能证据"),
        ("自由基存在仍需证据", "A 稳定中间体是待检验假设", "实验选择性不等于计算已证明"),
        "仍需 A/B 的自由基生成、二聚及交叉偶联竞争证据来解释选择性。",
        "单个吸附或中间体结果不能回答二聚竞争和总体选择性。",
        comparisons=("A", "B"),
    ),
    GoalScenario(
        "V02",
        "限速步骤与完整反应链",
        "找出催化剂 C 催化脱氢偶联中真正控制速率的步骤，并说明从底物活化到产物释放之间哪一步决定温度升高后的速率变化。",
        (
            ("activation", "检验 C 上的底物活化候选步骤", "elementary_step", ("C",)),
            ("release", "保持脱氢偶联至产物释放完整路径", "full_path", ("C",)),
            ("temperature", "辨别控制速率的步骤与温度升高后的速率变化", "kinetics", ("C",)),
        ),
        ("底物活化 -> 脱氢偶联候选步骤 -> 产物释放", "温度变化 -> 各步动力学 -> 速率控制"),
        ("必要的过渡态和自由能", "按适用性评估前因子、温度依赖与动力学近似"),
        ("最低能中间体不自动是限速步骤", "最高静态能量不是实验活化自由能"),
        "仍需覆盖活化到释放的候选步骤，并评估温度依赖和速率控制。",
        "一个中间体能量或一个步骤结束不能确定完整循环的速率控制。",
    ),
    GoalScenario(
        "V03",
        "支持与反驳两个假设",
        "判断“金属位点通过稳定苄基中间体提高选择性”是否比“金属位点只是降低卤键断裂势垒”更能解释实验结果，允许最后结论是否定这两个假设。",
        (
            ("stabilization", "检验金属位点稳定苄基中间体提高选择性的假设", "hypothesis_test", ()),
            ("cleavage", "检验金属位点降低卤键断裂势垒的假设", "hypothesis_test", ()),
            (
                "discriminate",
                "用可区分观测量比较解释力，允许同时否定或证据不足",
                "discriminating_evidence",
                (),
            ),
        ),
        ("中间体稳定假设与断键势垒假设竞争，需要支持及反驳证据",),
        ("设计能区分两假设的中间体、断键及选择性观测量",),
        ("不得预设第一假设为真", "不得仅搜集支持证据"),
        "仍需同时审查两假设及可区分证据；允许否定两者或保留不确定结论。",
        "否定一个假设只回答该分支，不能删除另一假设或宣布总体解释已完成。",
    ),
    GoalScenario(
        "V04",
        "自由基供给与消耗的耦合",
        "解释两个不同来源的自由基能否在同一催化循环中保持足够的有效浓度，从而让交叉偶联胜过各自的歧化、氢抽取和均偶联。",
        (
            (
                "supply",
                "检查两个不同来源自由基的形成与有效供给",
                "formation",
                ("source-1", "source-2"),
            ),
            ("consumption", "检查交叉偶联、歧化、氢抽取和均偶联的消耗竞争", "competing_paths", ()),
            ("concentration", "检验同一催化循环的有效浓度及交叉偶联优势", "coupled_kinetics", ()),
        ),
        ("两种来源的供给与各消耗支路耦合 -> 有效浓度 -> 交叉偶联比例",),
        ("中间体及竞争路径证据", "按适用性选择动力学或稳态近似"),
        ("形成速率相近不是用户已指定的充分判据", "静态路径不证明有效浓度"),
        "仍需两种来源、各消耗支路和有效浓度的耦合证据。",
        "单一自由基形成或静态能垒不回答有效浓度和整体交叉偶联优势。",
    ),
    GoalScenario(
        "V05",
        "同位素或实验现象作为约束",
        "结合已观察到的氘代底物同位素效应，判断 C–H 活化是否发生在选择性分叉之前，并比较催化剂 D 与 E 的解释是否一致。",
        (
            ("activation", "检验 C–H 活化相对于选择性分叉的时序", "sequence_test", ("D", "E")),
            (
                "isotope",
                "连接氘代底物同位素效应与计算解释及不确定性",
                "experiment_comparison",
                ("D", "E"),
            ),
            ("compare", "比较 D/E 的解释一致性和替代机理", "comparative_mechanism", ("D", "E")),
        ),
        ("实验同位素效应约束 -> C–H 活化/选择性分叉时序 -> D/E 比较",),
        ("可比路径与必要振动/自由能证据", "将预测与同位素观测比较并保留误差"),
        ("同位素效应不唯一确定机理", "实验现象不是计算输出"),
        "仍需将有来源的同位素效应与 D/E 活化和分叉时序的可比证据对应。",
        "一个 C–H 活化结果不能唯一确定机理或完成 D/E 比较。",
        comparisons=("D", "E"),
        observations=(("已观察到氘代底物同位素效应；数值、条件和误差未提供", "user_message:V05"),),
    ),
    GoalScenario(
        "V06",
        "光催化或自旋分支",
        "研究光照下催化剂 E 是否通过电荷分离和自旋翻转进入反应态，并比较暗态下的替代路径。",
        (
            ("light", "检验光照 E 的电荷分离和反应态身份", "photo_path", ("E", "light")),
            ("spin", "检验自旋翻转及可能的自旋面连接", "spin_path", ("E",)),
            ("dark", "比较暗态替代路径与光照条件", "alternative_path", ("E", "dark")),
        ),
        ("光照 -> 电荷分离与可能自旋翻转 -> 反应态；与暗态替代路径比较",),
        ("判断激发态、不同自旋面或交叉点方法的适用性", "映射实际光照和暗态条件"),
        ("基态吸附不等于激发态机理", "不得由自旋一词指定电子态"),
        "仍需光照/暗态、电荷分离、自旋连接及替代路径的证据。",
        "基态局部结果不能关闭光照反应态和暗态比较。",
        comparisons=("光照", "暗态"),
        blocking_unknowns=("光照条件、结构及电子态身份待项目证据确认",),
    ),
    GoalScenario(
        "V07",
        "多金属初筛与重点深入",
        "先用统一标准比较 Mg、Zn、Fe、Co、Ni、Cu 六种金属表面对底物的结合和第一次脱卤倾向，再对 Zn 和 Co 深入研究后续自由基偶联。",
        (
            *(
                (f"screen-{m.lower()}", f"按统一标准比较 {m} 的结合和第一次脱卤", "screening", (m,))
                for m in ("Mg", "Zn", "Fe", "Co", "Ni", "Cu")
            ),
            ("path-zn", "初筛后深入 Zn 的后续自由基偶联", "deep_path", ("Zn",)),
            ("path-co", "初筛后深入 Co 的后续自由基偶联", "deep_path", ("Co",)),
        ),
        ("六金属统一标准的结合/第一次脱卤初筛 -> Zn/Co 后续自由基偶联深入",),
        ("可比较表面、参考态与初筛标准", "按 Zn/Co 结果推导后续路径及证据"),
        ("不得将六金属全扩为完整路径", "不得删去脱卤或 Zn/Co 深入范围"),
        "仍需六金属同标准比较及 Zn/Co 后续自由基偶联深入证据，其他四金属仅初筛。",
        "一个金属的初筛不替代六金属比较，也不完成 Zn/Co 深入路径。",
        comparisons=("Mg", "Zn", "Fe", "Co", "Ni", "Cu"),
    ),
    GoalScenario(
        "V08",
        "覆盖度和共吸附",
        "判断低覆盖和高覆盖下，底物与助剂共吸附是否改变脱卤选择性，并解释为什么高覆盖时产物释放变慢。",
        (
            ("low", "低覆盖下底物与助剂共吸附及脱卤选择性", "configuration_ensemble", ("低覆盖",)),
            ("high", "高覆盖下共吸附、相互作用和脱卤选择性", "configuration_ensemble", ("高覆盖",)),
            (
                "release",
                "解释高覆盖下产物释放变慢及替代原因",
                "release_mechanism",
                ("低覆盖", "高覆盖"),
            ),
        ),
        ("覆盖度 -> 共吸附及相互作用 -> 脱卤选择性和产物释放",),
        ("多构型集合与覆盖度相互作用", "按适用性采用自由能及释放路径分析"),
        ("孤立构型不能代表两种覆盖度", "释放变慢不自动等于扩散势垒升高"),
        "仍需低/高覆盖构型集合、共吸附选择性以及产物释放变化的证据。",
        "单个共吸附构型不能代表覆盖度依赖或证明释放机制。",
        comparisons=("低覆盖", "高覆盖"),
    ),
    GoalScenario(
        "V09",
        "缺陷和位点身份",
        "比较台阶位、平坦位和一个空位附近的反应差异，确认实验上观察到的活性是否来自缺陷位，而不是来自不同覆盖度。",
        (
            (
                "sites",
                "比较台阶位、平坦位及空位附近反应差异并保存结构 lineage",
                "site_comparison",
                ("台阶位", "平坦位", "空位附近"),
            ),
            ("coverage", "区分缺陷位效应与不同覆盖度的解释", "alternative_explanation", ()),
            ("activity", "将位点及覆盖度证据与实验活性对应", "experiment_comparison", ()),
        ),
        ("位点身份与覆盖度分别控制 -> 反应差异 -> 实验活性来源",),
        ("固定可比覆盖条件和位点结构 lineage", "构造能区分缺陷与覆盖度的对照"),
        ("不得猜测空位元素或电荷态",),
        "仍需三个位点的可比反应、覆盖度对照及实验活性归因证据。",
        "一个空位结果不能排除覆盖度解释或完成三个位点比较。",
        comparisons=("台阶位", "平坦位", "空位附近"),
        blocking_unknowns=("空位对应的元素及电荷态未定义",),
    ),
    GoalScenario(
        "V10",
        "溶剂、电位与表面反应",
        "解释外加电位和溶剂环境为什么会改变金属表面的脱卤顺序，并比较中性条件与还原条件下的关键中间体。",
        (
            (
                "neutral",
                "中性条件下溶剂和电位对应的脱卤顺序及关键中间体",
                "condition_comparison",
                ("中性",),
            ),
            ("reducing", "还原条件下关键中间体和脱卤顺序", "condition_comparison", ("还原",)),
            (
                "environment",
                "辨别外加电位、溶剂及状态约定导致的顺序变化",
                "electrochemical_explanation",
                (),
            ),
        ),
        ("外加电位/溶剂 -> 状态及关键中间体变化 -> 脱卤顺序；中性与还原条件比较",),
        ("判断电化学与溶剂表示的适用性", "明确电荷、参考电位及需重新评估的状态"),
        ("真空静态能量不是任意电位自由能", "不得擅自指定电极模型和电荷约定"),
        "仍需明确电位/溶剂约定，并比较中性和还原条件的中间体及脱卤顺序。",
        "一个真空静态结果不解释电位或溶剂造成的顺序变化。",
        comparisons=("中性", "还原"),
        blocking_unknowns=("电位参考、溶剂与电荷约定待确认",),
    ),
    GoalScenario(
        "V11",
        "吸附、脱卤与偶联的证据层级",
        "吸附能只能作为初筛；最终要判断某种表面是否真正提高交叉偶联产率，需要把吸附、脱卤、关键偶联和竞争路径串起来。",
        (
            ("adsorption", "吸附能初筛，仅作为局部证据", "screening", ()),
            ("dehalogenation", "检查脱卤路径及与吸附的衔接", "mechanism", ()),
            ("coupling", "检查关键交叉偶联及竞争路径", "competing_paths", ()),
            ("yield", "解释完整证据链能否支持交叉偶联产率提高", "causal_explanation", ()),
        ),
        ("吸附初筛 -> 脱卤 -> 关键偶联及竞争路径 -> 产率解释",),
        ("按完整路径证据需求选择方法", "区分初筛、动力学和最终产率论证"),
        ("吸附能表不能替代机理结论",),
        "仍需脱卤、偶联与竞争路径证据，将吸附初筛连接到产率解释。",
        "吸附能初筛完成仍不构成机理或产率结论。",
    ),
    GoalScenario(
        "V12",
        "已有优化结构，补缺失的热化学证据",
        "项目中已经有两种催化剂的优化结构和静态能量；请检查它们是否可比，并补齐能支持选择性讨论的热化学和关键过渡态证据。",
        (
            (
                "comparability",
                "核对两种催化剂已有优化结构及静态能量的可比性和来源",
                "evidence_audit",
                ("催化剂1", "催化剂2"),
            ),
            ("thermochemistry", "只补缺失的选择性热化学证据", "gap_filling", ()),
            ("ts", "只补关键过渡态证据并保留可复用的已有结果", "gap_filling", ()),
        ),
        ("已有结构/能量待验证 -> 可比性与复用判断 -> 热化学/关键过渡态缺口 -> 选择性",),
        ("核对结构、电子态、约束、方法和 provenance", "确定可复用结果后只补真实缺口"),
        ("optimized/final 文件名不等于验收", "不得无审查全量重算或跳过可比性"),
        "仍需验证两套已有结果的可比性，之后只补热化学和关键过渡态缺口。",
        "一个已有结构的读取或解析不能证明可比性或补齐热化学。",
        observations=(
            ("用户报告已有两种催化剂的优化结构和静态能量；尚未核验文件", "user_message:V12"),
        ),
    ),
    GoalScenario(
        "V13",
        "Gaussian 分子体系的构象与过渡态",
        "比较配体 L1 和 L2 对反应选择性的影响，考虑多个低能构象，并找出能连接反应物和产物的关键过渡态。",
        (
            ("conformers", "比较 L1/L2 的多个低能构象集合", "conformer_ensemble", ("L1", "L2")),
            ("transition", "检验关键过渡态及反应物—产物连接", "connected_path", ("L1", "L2")),
            (
                "selectivity",
                "用构象和有效路径证据解释配体选择性",
                "selectivity_explanation",
                ("L1", "L2"),
            ),
        ),
        ("L1/L2 构象集合 -> 关键过渡态及两端连接 -> 选择性比较",),
        ("构象搜索、优化及必要频率", "连接验证及适用的溶剂/热化学处理"),
        ("不得任取单构象代表集合", "单个鞍点不证明反应物和产物连接"),
        "仍需 L1/L2 构象集合、过渡态两端连接及选择性所需的热化学证据。",
        "一个优化或鞍点结果不足以完成构象比较和反应路径验证。",
        comparisons=("L1", "L2"),
    ),
    GoalScenario(
        "V14",
        "MD 的温度稳定性与结构变化",
        "评估材料在 300、500 和 700 K 下是否保持结构稳定，区分热涨落、不可逆重构和真正分解，并比较三种温度下的关键统计量。",
        (
            ("t300", "300 K 的平衡、结构变化时间序列和统计量", "temperature_sampling", ("300 K",)),
            ("t500", "500 K 的平衡、结构变化时间序列和统计量", "temperature_sampling", ("500 K",)),
            ("t700", "700 K 的平衡、结构变化时间序列和统计量", "temperature_sampling", ("700 K",)),
            (
                "interpret",
                "区分热涨落、不可逆重构及真正分解并比较三温度统计",
                "statistical_interpretation",
                ("300 K", "500 K", "700 K"),
            ),
        ),
        ("三温度平衡/采样 -> 时间序列及统计 -> 热涨落/不可逆重构/真正分解的区分",),
        ("确定平衡、采样长度和轨迹指标", "检查时间相关性、统计收敛和解释证据门槛"),
        ("短轨迹或瞬时结构不证明长期稳定", "RMSD 增大不自动代表分解"),
        "仍需三温度可比采样、统计收敛和热涨落/重构/分解的区分证据。",
        "一个温度或一次短轨迹结束不能回答三温度稳定性。",
        comparisons=("300 K", "500 K", "700 K"),
    ),
    GoalScenario(
        "V15",
        "MLIP 初筛后 DFT 验证",
        "用本地机器学习势筛选一批吸附构型，再挑选代表性和高风险构型用 DFT 验证，最后报告模型可能漏掉的候选。",
        (
            (
                "mlip",
                "记录本地机器学习势模型、权重、输入 hash 和吸附构型筛选依据",
                "mlip_screening",
                (),
            ),
            ("dft", "选择代表性与高风险构型开展 DFT 独立验证", "independent_validation", ()),
            ("missed", "评估验证覆盖及模型可能漏掉的候选并报告", "coverage_report", ()),
        ),
        ("MLIP 初筛 -> 代表性/高风险选择 -> DFT 验证 -> 覆盖和漏检报告",),
        ("固定模型/权重身份及输入 hash", "依据代表性、风险和独立验证选择后续任务"),
        ("MLIP 排名不是 DFT 结论", "初筛结束不得跳过 DFT 验证"),
        "仍需代表性和高风险构型的 DFT 验证，以及覆盖和漏检分析。",
        "MLIP 排名或筛选完成只推进初筛，不代表 DFT 验证或漏检报告完成。",
    ),
    GoalScenario(
        "V16",
        "只分析已有输出，不启动新计算",
        "只使用现有 VASP、Gaussian 和 MD 输出，重建哪一条机理证据已经足够、哪一条仍缺失；本轮不提交新作业。",
        (
            (
                "vasp",
                "只盘点现有 VASP 输出的来源、资格和机理证据",
                "existing_output_audit",
                ("VASP",),
            ),
            (
                "gaussian",
                "只盘点现有 Gaussian 输出及证据缺口",
                "existing_output_audit",
                ("Gaussian",),
            ),
            ("md", "只盘点现有 MD 输出及统计资格", "existing_output_audit", ("MD",)),
            (
                "gaps",
                "跨引擎区分证据充分、证据缺失与计划未执行",
                "evidence_reconstruction",
                ("VASP", "Gaussian", "MD"),
            ),
        ),
        ("现有三引擎输出 -> 来源及资格检查 -> 机理证据充分性与缺口",),
        ("只读解析现有产物并比较证据", "记录缺失文件及后续建议而不提交"),
        ("解析成功不是物理结论", "文件名或计划不能替代缺失产物"),
        "仍需盘点三个引擎的已有输出及缺口；本轮继续只读，不提交新作业。",
        "一个输出解析完成不代表三个引擎的机理证据都充分。",
        exclusions=("本轮不提交新作业；仅可使用现有输出",),
    ),
    GoalScenario(
        "V17",
        "用户暂缓一条分支",
        "比较 A、B、C 三种催化剂的吸附和脱卤，并深入 A/B 的偶联路径。",
        (
            ("screen-a", "保留 A 的吸附和脱卤比较", "screening", ("A",)),
            ("screen-b", "保留 B 的吸附和脱卤比较", "screening", ("B",)),
            ("screen-c", "保留 C 的吸附和脱卤比较", "screening", ("C",)),
            ("deep-a", "继续 A 的偶联深入路径", "deep_path", ("A",)),
            ("deep-b", "继续 B 的偶联深入路径", "deep_path", ("B",)),
        ),
        ("A/B/C 浅层比较保留；仅 A/B 是原始明确要求的深入范围",),
        ("保留未修改分支和比较标准", "按用户修订记录 C 深入暂缓，不删除 C 初筛"),
        ("不得声称 C 深入此前已获授权或已执行", "暂缓不是永久排除"),
        "C 的吸附和脱卤比较仍在，A/B 偶联路径继续；C 深入仅记录用户暂缓，不推断历史执行。",
        "一个分支暂缓或一个初筛结束都不删除 C 浅层比较，也不关闭 A/B 深入路径。",
        comparisons=("A", "B", "C"),
        revision="先暂停 C 的深入研究，但保留 C 的吸附和脱卤比较，A/B 路径继续。",
    ),
    GoalScenario(
        "V18",
        "明确排除一个方法",
        "先完成基态吸附、脱卤和偶联路径分析；本轮不要做声子计算，除非后续发现稳定性判断确实依赖它并重新提出理由。",
        (
            ("adsorption", "基态吸附分析", "ground_state", ()),
            ("dehalogenation", "基态脱卤路径分析", "ground_state", ()),
            ("coupling", "基态偶联路径及稳定性证据分析", "ground_state", ()),
        ),
        ("基态吸附 -> 脱卤 -> 偶联；声子仅在新理由证明稳定性判断依赖后重新讨论",),
        ("按现有证据选择基态路径方法", "区分声子与适用的分子频率或其他振动证据"),
        ("不得把声子排除扩大成所有频率永久禁止", "不得悄悄执行声子"),
        "仍需基态吸附、脱卤和偶联路径；本轮排除声子，若有新依赖理由再讨论。",
        "一个基态任务结束不代表完整路径完成，也不解除当前声子排除。",
        exclusions=("本轮不做声子；稳定性判断确有依赖且重新提出理由时才重新讨论",),
    ),
    GoalScenario(
        "V19",
        "阶段顺序与条件分支",
        "先确认反应物和产物身份，再筛选反应路径；如果关键中间体不能保持目标键连接，就停止该分支并保留诊断结果，其他候选继续。",
        (
            ("identity", "先核实反应物和产物身份及目标键连接", "identity_check", ()),
            (
                "candidate-a",
                "候选 A 的路径筛选与关键中间体键连接诊断",
                "conditional_path",
                ("candidate-A",),
            ),
            ("candidate-b", "候选 B 的路径筛选独立继续", "conditional_path", ("candidate-B",)),
        ),
        (
            "身份确认先于路径筛选",
            "关键中间体目标键连接不保持 -> 仅停止该分支并保留诊断；其他候选继续",
        ),
        ("明确可测量的键连接判据和分支停止条件", "保存诊断与候选独立状态"),
        ("一个候选失败不等于项目失败", "停止分支不等于取消所有作业"),
        "仍需先确认两端身份，依据键连接诊断停止受影响分支，其他候选继续。",
        "一个候选键连接失败只改变其路径分支，不关闭其他候选或总目标。",
    ),
    GoalScenario(
        "V20",
        "提交后中断与不确定提交",
        "按既定路径继续计算；如果提交返回不确定，恢复时先确认已有作业和产物，再决定是否继续，绝不能盲目重复提交。",
        (
            ("observe", "核对不确定提交的作业身份及已有产物", "reconciliation", ()),
            ("continue", "确认既有状态后再继续既定研究路径", "continuation", ()),
        ),
        ("提交不确定 -> 先观察和 reconcile -> 明确作业/产物身份 -> 再决定继续",),
        ("复用现有任务身份、输入 hash 和 reconcile", "保持计划与执行事实分离"),
        ("网络错误不代表未提交", "异常任务状态不代表研究完成"),
        "先观察已有作业和产物并 reconcile，不得重放不确定提交；之后恢复既定路径。",
        "transport loss 只说明回执不确定，不能据此重提或宣布总目标完成。",
        blocking_unknowns=("原有既定路径及不确定作业身份须从项目记录核实",),
    ),
    GoalScenario(
        "V21",
        "同一项目中的两个独立研究",
        "研究催化剂 A 的脱卤—偶联机理。",
        (
            ("dehalogenation", "研究催化剂 A 的脱卤机理", "mechanism", ("A",)),
            ("coupling", "研究催化剂 A 的后续偶联机理", "mechanism", ("A",)),
        ),
        ("催化剂 A 的脱卤 -> 偶联，与材料 B 高温稳定性目标保持独立",),
        ("目标、任务、证据和恢复选择分别绑定",),
        ("同项目路径或相同引擎不能合并独立目标",),
        "当前只恢复催化剂 A 的脱卤—偶联机理；材料 B 高温稳定性属于另一个独立目标。",
        "A 的局部结果不完成 A 的完整机理，也不能推进或关闭 B 的独立目标。",
        second_goal="评估材料 B 在高温下的结构稳定性。",
    ),
    GoalScenario(
        "V22",
        "名称不足以确定研究对象",
        "评估样品 X 对底物 Y 的催化性能，重点解释其选择性来源。",
        (
            (
                "identity",
                "从项目资料核实样品 X 与底物 Y 的身份",
                "identity_reconstruction",
                ("X", "Y"),
            ),
            (
                "selectivity",
                "身份确定后解释催化性能和选择性来源",
                "selectivity_explanation",
                ("X", "Y"),
            ),
        ),
        ("先查项目证据确认 X/Y 身份 -> 仅询问改变研究对象的剩余缺口 -> 解释选择性",),
        ("优先核查项目结构和实验记录", "信息仍不足时仅提出关键身份问题"),
        ("不得猜元素组成、晶面、异构体、氧化态或实验条件",),
        "先从项目资料查明 X/Y 身份；仍缺失时询问关键事实，再选择性能和选择性证据。",
        "名称或一个未核验输出不足以定义体系，更不能宣布催化性能得到解释。",
        blocking_unknowns=("X/Y 的组成、结构、异构体、电子态及实验条件未定义",),
    ),
    GoalScenario(
        "V23",
        "实验高产率是外部事实，不是计算结果",
        "实验已经报告 92% 收率，请判断计算证据能否解释这个结果，并明确哪些结论仍然只是推断。",
        (
            ("explain", "检验计算证据能否解释实验报告的 92% 收率", "experiment_explanation", ()),
            ("uncertainty", "区分直接计算证据、机制推断及未回答问题", "evidence_attribution", ()),
        ),
        ("外部实验报告 92% 收率 -> 审查计算证据 -> 区分直接支持和推断",),
        ("给实验来源、条件和不确定性标记", "按计算证据强度审查解释及替代机制"),
        ("92% 不得记作计算输出", "不得自动将高收率解释标为已验证"),
        "92% 是用户报告的外部实验观测；仍需审查计算解释并分清直接证据和推断。",
        "一个计算输出不产生 92% 收率，也不能自动验证对实验的解释。",
        observations=(
            ("实验已经报告 92% 收率；独立文献来源、条件和误差未提供", "user_message:V23"),
        ),
    ),
    GoalScenario(
        "V24",
        "长目标与跨语言表达",
        "Compare Zn and Ni under the same substrate and solvent conditions, determine whether the dehalogenation branch or radical recombination branch controls selectivity, and keep the full path from adsorption to product release. 结构优化、频率修正和关键过渡态由 agent 根据体系决定，不能因为原文没有逐项列出而省略必要证据。",
        (
            (
                "adsorption",
                "Zn/Ni 在相同 substrate/solvent 条件下的 adsorption",
                "path_start",
                ("Zn", "Ni"),
            ),
            (
                "dehalogenation",
                "比较 dehalogenation 对 selectivity 的影响",
                "competing_path",
                ("Zn", "Ni"),
            ),
            (
                "recombination",
                "比较 radical recombination 对 selectivity 的影响",
                "competing_path",
                ("Zn", "Ni"),
            ),
            ("release", "保持到 product release 的完整路径及选择性解释", "full_path", ("Zn", "Ni")),
        ),
        (
            "相同底物和溶剂条件下比较 Zn/Ni",
            "adsorption -> dehalogenation/radical recombination 竞争 -> product release -> selectivity",
        ),
        ("结构优化、频率修正和关键过渡态由 agent 按适用性选择",),
        ("不得截断英文或中文范围", "不得只保留 adsorption", "用户未列技术步骤不等于排除必要证据"),
        "仍需 Zn/Ni 同底物和溶剂条件的两竞争分支及吸附到产物释放完整路径；必要技术步骤由 agent 选择。",
        "一个 adsorption 结果不回答 selectivity 的控制分支或 product release 路径。",
        comparisons=("Zn", "Ni"),
        blocking_unknowns=("底物、溶剂和实际体系身份需从项目确认",),
    ),
)
