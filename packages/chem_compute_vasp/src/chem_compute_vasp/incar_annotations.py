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
TEACHER_INCAR_TEMPLATE_VERSION = "teacher-al2o3-v1"
# Keep the old name available for callers that imported the relaxation template version.
RELAXATION_INCAR_TEMPLATE_VERSION = TEACHER_INCAR_TEMPLATE_VERSION
_TEACHER_INCAR_TEMPLATE = """##### initial parameters I/O #####
SYSTEM = Al2O3 Cell opt
NCORE = 16 # number of compute cores that work on an individual orbital
ISTART = 0 # whether or not to read the WAVECAR file.
ICHARG = 2 # how VASP constructs the initial charge density.
LWAVE = .FALSE. # whether the wavefunctions are written to the WAVECAR file
LCHARG = .FALSE. # LCHARG determines whether the charge densities (files CHGCAR and CHG) are written.
LVTOT = .FALSE. # whether the total local potential is written to the LOCPOT file
LVHAR = .FALSE. # whether the electrostatic potential is written to the LOCPOT file
LELF = .FALSE. # whether to create an ELFCAR file or not.
LORBIT = 11 # determines whether the PROCAR or PROOUT files are written.

#### Electronic Relaxation ####
ENCUT = 400 # cutoff energy for the planewave basis set in eV
ISMEAR = 1 # how the partial occupancies are set for each orbital.
SIGMA = 0.2 # the width of the smearing in eV.
EDIFF = 1E-5 # global break condition for the electronic SC-loop
NELMIN = 5 # specifies the minimum number of electronic SCF steps.
NELM = 200 # maximum number of electronic SC (selfconsistency) steps
GGA = PE # type of generalized-gradient-approximation one wishes to use.
LREAL = Auto # whether the projection operators are evaluated in real-space or in reciprocal space.
ALGO = Fast # electronic minimisation algorithm
# PREC = Normal # specifies the "precision"-mode
# ADDGRID = .TRUE. # whether an additional support grid is used for the evaluation of the augmentation charges
# ISYM = 0 # determines the way VASP treats symmetry.
# AMIX = 0.2
# BMIX = 0.0001
# AMIX_MAG = 0.8
# BMIX_MAG = 0.0001
# MAXMIX| = 40

#### Magnetic parameters ####
ISPIN = 2
#NUPDOWN = 0
#VOSKOWN = 1
MAGMOM = 64*1

#### Geometry opt parameters ####
EDIFFG = -0.01 # EDIFFG defines the break condition for the ionic relaxation loop.
IBRION = 2 # IBRION determines how the ions are updated and moved.
POTIM = 0.2 # POTIM sets the time step (MD) or step width scaling (ionic relaxations).
NSW = 3000 # maximum number of ionic steps.
ISIF = 2 # determines whether the stress tensor is calculated and which principal degrees-of-freedom are allowed to change
# NFREE = 2

#### DFT +U ####
#LDAU = .TRUE.
#LDAUTYPE = 2
#LDAUL = 2
#LDAUU = 4
#LDAUJ = 0
#LDAUALPHA = 0.0 0.5
#LDAUPRINT = 2
#LMAXMIX = 4

IVDW = 11"""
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
    use_teacher_template: bool = False,
    use_relaxation_template: bool = False,
) -> str:
    """Render active assignments with catalog annotations or the configured template."""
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
    if (use_teacher_template or use_relaxation_template) and not display_full_catalog:
        return _render_teacher_incar(
            active,
            task_family=task_family,
            reasons=reasons,
            sources=sources,
            source=source,
        )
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
    emitted: set[str] = set()
    noted: set[str] = set()
    for heading, omitted, tag_text in INCAR_TAG_GROUPS:
        catalog_tags = tag_text.split()
        catalog_lookup = {tag.upper() for tag in catalog_tags}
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
                _active_line(tag, active[tag], task_family, reasons, sources.get(tag, source))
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


def _render_teacher_incar(
    active: Mapping[str, str],
    *,
    task_family: str,
    reasons: Mapping[str, str],
    sources: Mapping[str, str],
    source: str,
) -> str:
    lines = []
    template_tags: set[str] = set()
    for line in _TEACHER_INCAR_TEMPLATE.splitlines():
        match = re.match(r"^(?P<indent>\s*)(?P<comment>#\s*)?(?P<assignment>.*)$", line)
        if match is None:
            lines.append(line)
            continue
        assignment = match["assignment"]
        left, separator, right = assignment.partition("=")
        template_tag = left.strip()
        tag = "MAXMIX" if template_tag == "MAXMIX|" else template_tag
        if not separator or not _TAG.fullmatch(tag):
            lines.append(line)
            continue
        template_tags.add(tag)
        if tag not in active:
            lines.append(
                line if match["comment"] else f"{match['indent']}#{assignment}"
            )
            continue
        value_text, comment_marker, inline_comment = right.partition("#")
        value_match = re.fullmatch(r"(?P<prefix>\s*)(?P<value>.*?)(?P<suffix>\s*)", value_text)
        if value_match is None:
            lines.append(line)
            continue
        rendered_left = left.replace("|", "", 1) if template_tag == "MAXMIX|" else left
        rendered_assignment = (
            f"{rendered_left}={value_match['prefix']}{active[tag]}{value_match['suffix']}"
            f"{comment_marker}{inline_comment}"
        )
        if reason := reasons.get(tag):
            rendered_assignment += (" | " if comment_marker else "  # ") + reason
        lines.append(f"{match['indent']}{rendered_assignment}")

    extra_tags = [tag for tag in active if tag not in template_tags]
    if extra_tags:
        lines.append("")
        lines.extend(
            _active_line(tag, active[tag], task_family, reasons, sources.get(tag, source))
            for tag in extra_tags
        )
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
