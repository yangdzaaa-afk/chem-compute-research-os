"""Classify existing research goals without generating or executing routes."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class _GoalClassification:
    research_task_kind: str
    normalized_question: str
    target_system: Mapping[str, object]
    target_properties: list[str]


def _classify_goal(user_goal_text: str) -> _GoalClassification:
    """Recognize planning topics, without inferring final models or parameters.

    Specific topics precede their generic parents. Latin terms are matched at word
    boundaries so e.g. "dosage" and "circuit" cannot select DOS and IRC routes.
    Multiple independent topics remain visible to the planning entry point.
    """
    goal = user_goal_text.casefold()
    rules = (
        (
            "md_trajectory_analysis",
            "molecular_dynamics_trajectory",
            (
                "trajectory analysis",
                "rdf",
                "msd",
                "radial distribution",
                "mean square displacement",
                "mean squared displacement",
                "轨迹分析",
                "径向分布",
                "均方位移",
            ),
            ("trajectory_statistics", "radial_distribution", "coordination_number"),
        ),
        (
            "charged_defect",
            "charged_defect",
            (
                "charged defect",
                "charged defects",
                "charged vacancy",
                "带电缺陷",
                "带电空位",
                "缺陷电荷态",
            ),
            ("charged_defect_formation_energy", "charge_state_stability"),
        ),
        (
            "transition_state_irc",
            "molecular_or_reaction",
            ("transition state", "transition-state", "irc", "过渡态", "内禀反应坐标"),
            ("transition_state", "reaction_path", "imaginary_frequency"),
        ),
        (
            "electronic_structure",
            "periodic_solid",
            (
                "dos",
                "pdos",
                "density of states",
                "band structure",
                "electronic structure",
                "能带",
                "态密度",
                "电子结构",
            ),
            ("density_of_states", "projected_density_of_states", "band_structure"),
        ),
        (
            "phonon",
            "periodic_solid",
            ("phonon", "phonons", "声子"),
            ("phonon_frequencies", "phonon_dispersion", "imaginary_modes"),
        ),
        (
            "elastic",
            "periodic_solid",
            (
                "elastic",
                "elasticity",
                "bulk modulus",
                "shear modulus",
                "弹性",
                "杨氏模量",
                "体积模量",
                "剪切模量",
            ),
            ("elastic_tensor", "bulk_modulus", "shear_modulus"),
        ),
        (
            "aimd",
            "finite_temperature_system",
            (
                "aimd",
                "ab initio molecular dynamics",
                "first-principles molecular dynamics",
                "从头算分子动力学",
                "第一性原理分子动力学",
            ),
            ("finite_temperature_stability", "trajectory_observables"),
        ),
        (
            "spectroscopy",
            "molecular_or_periodic_system",
            ("raman", "infrared", "ir spectrum", "红外", "拉曼"),
            ("infrared_spectrum", "raman_activity", "mode_assignment"),
        ),
        (
            "surface_coverage",
            "surface",
            ("surface coverage", "adsorbate coverage", "coverage-dependent", "覆盖度", "表面覆盖"),
            ("coverage_dependent_energy", "site_occupancy"),
        ),
        (
            "solvent_interface",
            "solvated_or_interface",
            (
                "solvent",
                "solvation",
                "electrolyte interface",
                "solid-liquid interface",
                "溶剂",
                "固液界面",
                "电解液界面",
            ),
            ("solvation_effect", "interface_structure", "environment_dependent_energy"),
        ),
        (
            "surface_adsorption",
            "surface",
            ("adsorption", "adsorb", "adsorbate", "吸附"),
            ("adsorption_energy", "adsorption_sites"),
        ),
        (
            "diffusion",
            "solid_state",
            ("diffusion", "migration barrier", "neb", "扩散", "迁移势垒"),
            ("diffusion_barrier",),
        ),
        (
            "defect_stability",
            "defect",
            ("defect", "defects", "vacancy", "vacancies", "缺陷", "空位"),
            ("defect_formation_energy",),
        ),
        (
            "single_point_energy",
            "molecular_system",
            (
                "single-point energy",
                "single point energy",
                "single-point",
                "single point",
                "sp energy",
                "单点能",
                "单点计算",
                "单点能量",
            ),
            ("electronic_energy",),
        ),
        (
            "thermochemistry",
            "molecular_or_reaction",
            (
                "thermochemistry",
                "reaction energy",
                "formation energy",
                "free energy",
                "热化学",
                "反应能",
                "自由能",
            ),
            ("reaction_energy",),
        ),
        (
            "ml_screening",
            "dataset_or_candidate_set",
            (
                "ml",
                "machine learning",
                "screen",
                "screening",
                "surrogate",
                "机器学习",
                "筛选",
                "代理模型",
            ),
            ("candidate_ranking",),
        ),
        (
            "molecular_dynamics",
            "finite_temperature_system",
            ("molecular dynamics", "gromacs", "openmm", "lammps", "分子动力学"),
            ("finite_temperature_stability", "trajectory_observables"),
        ),
    )
    matches: list[tuple[str, str, tuple[str, ...]]] = [
        (kind, system_class, properties)
        for kind, system_class, terms, properties in rules
        if any(_goal_has_term(goal, term) for term in terms)
    ]
    if (
        _md_energy_analysis_requested(goal)
        and not _new_md_run_requested(goal)
        and not any(kind == "md_trajectory_analysis" for kind, _, _ in matches)
    ):
        matches.insert(
            0,
            (
                "md_trajectory_analysis",
                "molecular_dynamics_output",
                ("energy_time_series", "sampling_diagnostics"),
            ),
        )
    requested_md_analyses = [
        name
        for name, terms in (
            ("rdf", ("rdf", "radial distribution", "径向分布")),
            ("msd", ("msd", "mean square displacement", "mean squared displacement", "均方位移")),
        )
        if any(_goal_has_term(goal, term) for term in terms)
    ] + (["energy"] if _md_energy_analysis_requested(goal) else [])
    md_properties = {
        "rdf": ("radial_distribution",),
        "msd": ("mean_squared_displacement",),
        "energy": ("energy_time_series", "sampling_diagnostics"),
    }
    if requested_md_analyses:
        matches = [
            (
                kind,
                system_class,
                tuple(
                    prop
                    for observable in requested_md_analyses
                    for prop in md_properties[observable]
                ),
            )
            if kind == "md_trajectory_analysis"
            else (kind, system_class, properties)
            for kind, system_class, properties in matches
        ]
    output_engines, output_analyses = _quantum_output_request(goal)
    existing_quantum_output = bool(
        output_engines is not None and not _new_quantum_run_requested(goal)
    )
    if existing_quantum_output:
        matches.insert(
            0,
            ("quantum_output_analysis", "existing_quantum_output", ("calculation_output",)),
        )
    kinds = {item[0] for item in matches}
    # Keep the more specific route; do not infer an unrelated extra calculation.
    suppressed: set[str] = set()
    if (
        existing_quantum_output
        and "dos" in output_analyses
        and not any(
            _goal_has_term(goal, term)
            for term in ("band", "bands", "electronic structure", "能带", "电子结构")
        )
    ):
        suppressed.add("electronic_structure")
    if "charged_defect" in kinds:
        suppressed.update({"defect_stability", "thermochemistry"})
    if "defect_stability" in kinds:
        suppressed.add("thermochemistry")
    if "thermochemistry" in kinds or "quantum_output_analysis" in kinds:
        suppressed.add("single_point_energy")
    if "surface_coverage" in kinds:
        suppressed.add("surface_adsorption")
    if "aimd" in kinds:
        suppressed.add("molecular_dynamics")
    elif "md_trajectory_analysis" in kinds:
        if "molecular_dynamics" in kinds and _new_md_run_requested(goal):
            suppressed.add("md_trajectory_analysis")
        else:
            suppressed.add("molecular_dynamics")
    matches = [item for item in matches if item[0] not in suppressed]
    if not matches:
        return _GoalClassification(
            research_task_kind="ambiguous",
            normalized_question="ambiguous question: clarification required before route planning",
            target_system={"system_class": "unknown"},
            target_properties=[],
        )
    primary_kind, system_class, _ = matches[0]
    properties = list(dict.fromkeys(prop for _, _, props in matches for prop in props))
    return _GoalClassification(
        research_task_kind=primary_kind,
        normalized_question=f"{primary_kind} question: " + ", ".join(properties),
        target_system={
            "system_class": system_class,
            "requested_task_kinds": [kind for kind, _, _ in matches],
            "requested_md_analysis_kinds": requested_md_analyses,
            **(
                {
                    "requested_quantum_output_engines": output_engines,
                    "requested_quantum_output_analyses": output_analyses,
                }
                if existing_quantum_output
                else {}
            ),
        },
        target_properties=properties,
    )


def _quantum_output_request(goal: str) -> tuple[list[str] | None, list[str]]:
    """Recognize output inspection, without interpreting a path or choosing physics."""
    engines = [
        engine
        for engine, terms in (
            ("vasp", ("vasp", "outcar", "oszicar", "vasprun.xml", "doscar")),
            ("gaussian", ("gaussian",)),
        )
        if any(_goal_has_term(goal, term) for term in terms)
    ]
    context = bool(engines) or any(
        _goal_has_term(goal, term)
        for term in ("quantum chemistry", "quantum calculation", "量化计算", "量子化学")
    )
    analysis = any(
        _goal_has_term(goal, term)
        for term in (
            "analyze",
            "analyse",
            "analysis",
            "plot",
            "inspect",
            "check",
            "分析",
            "解析",
            "查看",
            "检查",
            "绘制",
            "展示",
            "看看",
            "看一下",
            "读取",
            "绘图",
        )
    )
    output = any(
        _goal_has_term(goal, term)
        for term in (
            "output",
            "outputs",
            "log",
            "logs",
            "results",
            "result",
            "outcar",
            "oszicar",
            "vasprun.xml",
            "doscar",
            "输出",
            "日志",
            "结果",
        )
    )
    observables = [
        name
        for name, terms in (
            ("dos", ("dos", "pdos", "density of states", "态密度")),
            ("convergence", ("convergence", "收敛")),
        )
        if any(_goal_has_term(goal, term) for term in terms)
    ]
    return (engines if context and analysis and (output or observables) else None), observables


def _new_quantum_run_requested(goal: str) -> bool:
    # A request to inspect output "without running again" remains postprocessing.
    positive = re.sub(
        r"\bwithout\s+(?:recalculating|running|submitting)\b[^,.;]*|"
        r"\b(?:do not|don't|no need to)\s+(?:recalculate|calculate|run|submit)\b[^,.;]*|"
        r"(?:不需要|不必|不要|无需|不再|不)\s*(?:重新|再次)?(?:计算|运行|提交)[^,\uff0c。;\uff1b]*",
        "",
        goal,
    )
    return bool(
        re.search(
            r"\b(?:calculate|recalculate|optimize|optimise|submit)\b|"
            r"\b(?:run|start|launch)\s+(?:(?:a|new)\s+)*(?:vasp|gaussian|calculation)\b|"
            r"(?:重新|再次|新建)\s*(?:进行)?\s*(?:计算|优化)|"
            r"(?:运行|提交|启动|执行)\s*(?:新的?|一次)?\s*(?:vasp|gaussian|计算)|"
            r"计算[^\uff0c。;\uff1b]*(?:并|然后)(?:分析|查看|绘制)",
            positive,
        )
    )


def _md_energy_analysis_requested(goal: str) -> bool:
    """Recognize output analysis without consuming an explicit new MD run."""
    edr = re.search(r"\.edr(?![a-z0-9_])", goal) is not None
    md_context = edr or any(
        _goal_has_term(goal, term) for term in ("gromacs", "molecular dynamics", "分子动力学")
    )
    energy = edr or any(
        _goal_has_term(goal, term) for term in ("energy", "potential", "能量", "势能")
    )
    analysis = any(
        _goal_has_term(goal, term)
        for term in ("analyze", "analyse", "analysis", "plot", "分析", "解析", "绘制")
    )
    return bool(md_context and energy and analysis)


def _new_md_run_requested(goal: str) -> bool:
    return (
        re.search(
            r"\bsimulate\b|\b(?:run|start|launch)\s+(?:(?:a|new|classical)\s+)*"
            r"(?:simulation|molecular dynamics|gromacs(?!\s+(?:energy|analysis)\b))\b|"
            r"(?:运行|启动|开展|进行|执行)\s*(?:新的?|一次|经典)?\s*"
            r"(?:分子动力学|模拟|gromacs(?!\s*(?:能量分析|势能分析|energy|analysis)))",
            goal,
        )
        is not None
    )


def _goal_has_term(goal: str, term: str) -> bool:
    if term.isascii():
        return re.search(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", goal) is not None
    return term in goal


def _ambiguity_flags(classification: _GoalClassification) -> list[str]:
    if classification.research_task_kind != "ambiguous":
        return []
    return [
        "target_system_missing",
        "target_property_missing",
        "research_task_kind_unclear",
    ]
