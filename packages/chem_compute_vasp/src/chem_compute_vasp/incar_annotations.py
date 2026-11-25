# ruff: noqa: RUF001
"""Render VASP assignments and relevant Chinese notes."""

from __future__ import annotations

import re
from collections.abc import Mapping

from chem_compute_vasp.incar_behavior import implicit_parameter_notes
from chem_compute_vasp.incar_catalog import (
    DEFAULT_VASP_VERSION,
    INCAR_TAG_GROUPS,
    TAG_CATALOG_DATE,
    TAG_CATALOG_SOURCE,
)
from chem_compute_vasp.incar_default_reasons import known_reason
from chem_compute_vasp.incar_tag_purposes_basic import TAG_PURPOSES as BASIC_PURPOSES
from chem_compute_vasp.incar_tag_purposes_response import TAG_PURPOSES as RESPONSE_PURPOSES
from chem_compute_vasp.incar_tag_purposes_runtime import TAG_PURPOSES as RUNTIME_PURPOSES
from chem_compute_vasp.incar_tag_purposes_workflows import TAG_PURPOSES as WORKFLOW_PURPOSES

_TAG = re.compile(r"[A-Z][A-Z0-9_]*(?:/[A-Z][A-Z0-9_]*)*")
_CHINESE = re.compile(r"[\u3400-\u9fff]")
_RULE = "# " + "─" * 72
_MISSING = "缺少本任务的选值依据"
RELAXATION_INCAR_TEMPLATE_VERSION = "group-relaxation-v1"
_RELAXATION_SECTIONS = (
    ("Initial parameters / I/O", "", "SYSTEM NCORE ISTART ICHARG LWAVE LCHARG LVTOT LVHAR LELF LORBIT"),
    (
        "Electronic Relaxation",
        "",
        "ENCUT ISMEAR SIGMA EDIFF NELMIN NELM GGA LREAL ALGO PREC ADDGRID ISYM "
        "AMIX BMIX AMIX_MAG BMIX_MAG MAXMIX",
    ),
    ("Magnetic parameters", "", "ISPIN NUPDOWN VOSKOWN MAGMOM LSORBIT"),
    ("Geometry opt parameters", "", "EDIFFG IBRION POTIM NSW ISIF NFREE"),
    ("DFT +U", "", "LDAU LDAUTYPE LDAUL LDAUU LDAUJ LDAUPRINT LMAXMIX"),
    ("Dispersion", "", "IVDW"),
)
_RELAXATION_TEMPLATE_NOTES = {
    "NCORE": "按 MPI ranks 与 KPAR 布局设置。",
    "MAGMOM": "需要自旋极化时按 POSCAR 顺序提供初始磁矩。",
    "POTIM": "组内模板的共轭梯度起始示例为 0.2，按优化器与体系选择。",
    "LDAU": "采用 DFT +U 时，按元素顺序配置 U/J 设置。",
    "IVDW": "按项目选用的色散方法设置，同组比较保持一致。",
}
_RELAXATION_ENGLISH_COMMENTS = {
    "SYSTEM": "Label for this calculation",
    "NCORE": "Number of MPI ranks that work on an individual orbital",
    "ISTART": "Whether to read the WAVECAR file",
    "ICHARG": "How VASP constructs the initial charge density",
    "LWAVE": "Whether to write the wavefunctions to WAVECAR",
    "LCHARG": "Whether to write the charge density files",
    "LVTOT": "Whether to write the total local potential to LOCPOT",
    "LVHAR": "Whether to write the electrostatic potential to LOCPOT",
    "LELF": "Whether to write the electron localization function to ELFCAR",
    "LORBIT": "Output of orbital projections",
    "ENCUT": "Cutoff energy for the plane-wave basis set in eV",
    "ISMEAR": "Partial occupation method",
    "SIGMA": "Width of the smearing in eV",
    "EDIFF": "Electronic SCF convergence threshold",
    "NELMIN": "Minimum number of electronic SCF steps",
    "NELM": "Maximum number of electronic SCF steps",
    "GGA": "Type of generalized-gradient approximation",
    "LREAL": "Real-space or reciprocal-space evaluation of projection operators",
    "ALGO": "Electronic minimization algorithm",
    "PREC": "Numerical precision mode",
    "ADDGRID": "Additional support grid for augmentation charges",
    "ISYM": "Treatment of symmetry",
    "ISPIN": "Spin polarization",
    "MAGMOM": "Initial magnetic moments in POSCAR order",
    "EDIFFG": "Ionic relaxation convergence threshold",
    "IBRION": "Ionic update algorithm",
    "POTIM": "Step-width scaling for ionic relaxation or time step for MD",
    "NSW": "Maximum number of ionic steps",
    "ISIF": "Stress calculation and degrees of freedom allowed to relax",
    "LDAU": "Whether to enable DFT +U",
    "IVDW": "Dispersion correction method",
}
_SOURCES = {
    "template": "项目任务模板",
    "explicit": "本次调用传入的参数",
    "inherited": "上一阶段实际使用的参数",
    "vaspkit": "指定的 VASPKIT 模板",
    "derived": "本次任务数据",
}
_TASK_NAMES = {
    "static": "静态单点",
    "relax": "结构优化",
    "slab": "表面模型",
    "adsorption": "吸附体系",
    "neb": "NEB 路径",
    "dos": "态密度",
    "band": "能带",
    "aimd": "从头算分子动力学",
    "frequency": "频率计算",
    "phonon": "声子计算",
    "restart": "电子续算",
    "soc": "自旋轨道耦合",
    "hse": "杂化泛函",
    "hybrid": "杂化泛函",
}

_TAG_PURPOSES = BASIC_PURPOSES | WORKFLOW_PURPOSES | RESPONSE_PURPOSES | RUNTIME_PURPOSES
_INDEXED_LIBXC = re.compile(r"(LIBXC[12]_P)[0-9]+")
_INDEXED_XC = re.compile(r"XC[0-9]+_P[0-9]+")


def _tag_purpose(tag: str) -> str:
    return _TAG_PURPOSES.get(_lookup_group_tag(tag), "")


def _lookup_group_tag(tag: str) -> str:
    if match := _INDEXED_LIBXC.fullmatch(tag):
        return match[1] + "n"
    if _INDEXED_XC.fullmatch(tag):
        return "XCm_Pn"
    return tag


def annotation_is_incomplete(text: str) -> bool:
    """Return whether at least one generated active line lacks selection evidence."""
    return any(_MISSING in line and not line.lstrip().startswith("#") for line in text.splitlines())


def missing_task_parameter_reasons(
    settings: Mapping[str, object], parameter_reasons: Mapping[str, str] | None
) -> tuple[str, ...]:
    provided = {
        key.strip().upper()
        for key, value in (parameter_reasons or {}).items()
        if isinstance(value, str) and _CHINESE.search(value) and _MISSING not in value
    }
    return tuple(sorted({key.strip().upper() for key in settings} - provided))


def render_annotated_incar(
    settings: Mapping[str, str | int | float | bool],
    *,
    task_family: str,
    parameter_reasons: Mapping[str, str] | None = None,
    source: str = "explicit",
    vasp_version: str | None = None,
    parameter_sources: Mapping[str, str] | None = None,
    display_full_catalog: bool = False,
    use_relaxation_template: bool = False,
) -> str:
    """Write active assignments and pertinent omissions, or replay the historical layout."""
    version = vasp_version or DEFAULT_VASP_VERSION
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version):
        raise ValueError("vasp_version_invalid")
    active: dict[str, str] = {}
    for key, raw in settings.items():
        tag = key.strip().upper()
        value = (".TRUE." if raw else ".FALSE.") if isinstance(raw, bool) else str(raw).strip()
        if not _TAG.fullmatch(tag) or tag in active:
            raise ValueError(f"INCAR 标签无效或重复: {tag}")
        if not value or any(char in value for char in "\r\n\x00#!;") or value.endswith("\\"):
            raise ValueError(f"INCAR 参数值无法安全写成带注释的单行: {tag}")
        active[tag] = value

    reasons = {}
    for key, value in (parameter_reasons or {}).items():
        if not isinstance(value, str) or not _CHINESE.search(value):
            raise ValueError(f"INCAR 参数说明须为中文: {key}")
        reasons[key.strip().upper()] = " ".join(value.split())
    sources = {tag.upper(): value for tag, value in (parameter_sources or {}).items()}
    family = _TASK_NAMES.get(task_family.lower(), task_family)
    if display_full_catalog:
        lines = [
            f"# VASP {version} 公开 INCAR 标签目录 · {TAG_CATALOG_DATE} · 任务：{family}",
            f"# 标签参考：{TAG_CATALOG_SOURCE}",
            "# 行首有井号的条目未显式赋值。VASP 可根据其他标签、输入文件或默认值决定行为。",
            "# 当前启用的赋值列在所在分组前面。带编号的标签族保留官方写法。",
        ]
        notes = {}
    else:
        lines = [
            f"# VASP {version} 参考版本 · 任务：{family}",
            "# 行首有井号的参数只作说明。默认行为以 VASP 实际读取的输入为准。",
            "# 完整中文目录见 Chem Compute 安装目录或仓库内的 docs/usage/VASP_INCAR_TAG_REFERENCE.md。",
            f"# 官方标签索引：{TAG_CATALOG_SOURCE}",
        ]
        notes = _compact_omissions(active, reasons, task_family=task_family)
    if version != DEFAULT_VASP_VERSION:
        lines.insert(1, f"# 注释目录参考 VASP {DEFAULT_VASP_VERSION}；未核验目标 {version} 的版本兼容性。")
        # Version-specific implicit defaults are only established for the catalog version.
        notes = {tag: f"本次省略：{reason}" for tag, reason in reasons.items() if tag not in active}
    template_sections = (
        _RELAXATION_SECTIONS if use_relaxation_template and not display_full_catalog else ()
    )
    if template_sections:
        lines.insert(1, f"# 组内弛豫模板 {RELAXATION_INCAR_TEMPLATE_VERSION}")
        for tag, note in _RELAXATION_TEMPLATE_NOTES.items():
            if tag not in active:
                notes[tag] = f"{notes[tag]} {note}" if tag in notes else note
        for tag in notes.keys() & _RELAXATION_ENGLISH_COMMENTS.keys():
            notes[tag] = f"{_RELAXATION_ENGLISH_COMMENTS[tag]} | {notes[tag]}"
    emitted: set[str] = set()
    noted: set[str] = set()
    for index, (heading, omitted, tag_text) in enumerate((*template_sections, *INCAR_TAG_GROUPS)):
        catalog_tags = tag_text.split()
        catalog_lookup = {tag.upper() for tag in catalog_tags}
        if index < len(template_sections):
            group_active = [tag for tag in catalog_tags if tag in active]
        else:
            group_active = [
                tag for tag in active
                if tag not in emitted and _lookup_group_tag(tag).upper() in catalog_lookup
            ]
        group_notes = [
            tag for tag in notes if tag not in noted and _lookup_group_tag(tag).upper() in catalog_lookup
        ]
        if display_full_catalog:
            lines.extend(("", _RULE, "# " + heading, _RULE))
        elif group_active or group_notes:
            lines.extend(("", f"# ── {heading} ──"))
        for tag in group_active:
            lines.append(
                _active_line(
                    tag, active[tag], task_family, reasons, sources.get(tag, source),
                    english_comment=(
                        _RELAXATION_ENGLISH_COMMENTS.get(tag) if template_sections else None
                    ),
                )
            )
        emitted.update(group_active)
        if display_full_catalog:
            for tag in catalog_tags:
                if tag.upper() not in active:
                    review = reasons.get(tag.upper()) or _inactive_reason(tag, family, omitted)
                    lines.append(f"# {tag}  # {review}")
        else:
            lines.extend(f"# {tag}  # {notes[tag]}" for tag in group_notes)
            noted.update(group_notes)
    remaining = active.keys() - emitted
    remaining_notes = notes.keys() - noted
    if remaining or remaining_notes:
        if display_full_catalog:
            lines.extend(("", _RULE, "# 本任务显式使用的扩展标签", _RULE))
        else:
            lines.extend(("", "# ── 扩展标签 ──"))
        for tag in sorted(remaining):
            lines.append(
                _active_line(tag, active[tag], task_family, reasons, sources.get(tag, source))
            )
        lines.extend(f"# {tag}  # {notes[tag]}" for tag in sorted(remaining_notes))
    return "\n".join(lines) + "\n"


def _compact_omissions(
    active: Mapping[str, str],
    reasons: Mapping[str, str],
    *,
    task_family: str,
) -> dict[str, str]:
    notes = {
        tag: f"默认行为：{note}"
        for tag, note in implicit_parameter_notes(active, task_family=task_family).items()
        if tag not in active
    }
    for tag, reason in reasons.items():
        if tag in active or not _TAG.fullmatch(tag):
            continue
        note = f"本次省略：{reason}"
        notes[tag] = f"{notes[tag]} {note}" if tag in notes else note
    return dict(sorted(notes.items()))


def _inactive_reason(tag: str, family: str, condition: str) -> str:
    purpose = _TAG_PURPOSES[tag]
    return f"此项会{purpose}。本次{family}未显式设置，{condition}。"


def _active_line(
    tag: str,
    value: str,
    family: str,
    reasons: Mapping[str, str],
    source: str,
    *,
    english_comment: str | None = None,
) -> str:
    prefix = f"{tag} = {value}  # "
    if english_comment:
        prefix += f"{english_comment} | 参数说明：{_tag_purpose(tag)}。 | 选值依据："
    if reason := reasons.get(tag):
        return prefix + reason
    reason = known_reason(tag, value, family, source)
    if not reason:
        origin = _SOURCES.get(source, "调用方传入的设置")
        if source == "inherited":
            reason = f"继承经核对的上一阶段 {tag} 取值 {value}，使两阶段保持这一设置一致。"
        elif tag == "SYSTEM":
            reason = "按本次输入记录任务标题，便于在输出和计算目录之间核对作业身份。"
        else:
            reason = f"{origin}指定 {tag} 为 {value}。"
        if purpose := _tag_purpose(tag):
            reason += f"这一设置会{purpose}。"
    return f"{prefix}{_MISSING}，以下仅供准备参考。{reason}"
