# ruff: noqa: RUF001
"""Consequential VASP 6.6.1 defaults for compact INCAR comments.

The tag pages in the local VASP skill index document these rules. They describe
input interpretation; this module has no evidence about files on the run host.
"""

from __future__ import annotations

from collections.abc import Mapping

_IONIC_WORKFLOWS = {"adsorption", "aimd", "neb", "relax", "relaxation"}
_SMEARING_WITHOUT_SIGMA = {"-2", "-3", "-4", "-5"}


def implicit_parameter_notes(settings: Mapping[str, str], *, task_family: str) -> dict[str, str]:
    """Describe selected defaults using the actual assignments and workflow only."""
    family = task_family.strip().lower().replace("-", "_")
    notes = {
        "ENCUT": "平面波截断能取实际 POTCAR 中最大的 ENMAX。换用赝势时，有效截断能也可能变化。",
        "PREC": "默认 Normal。未单独指定的 FFT 网格会随该精度档位和实际截断能确定。",
        "EDIFF": "电子自洽循环默认采用 1E-4 eV 的能量变化阈值。",
        "NELECT": "按 POSCAR 各元素原子数和 POTCAR 的价电子数计算中性晶胞电子数。",
        "ISMEAR": "默认采用一阶 Methfessel–Paxton 展宽。它会改变轨道占据和能量的读法，对有带隙的体系尤其需要核对。",
    }
    if settings.get("ISMEAR", "1") not in _SMEARING_WITHOUT_SIGMA:
        notes["SIGMA"] = "对使用 SIGMA 的占据方法，展宽默认 0.2 eV，会影响占据和总能。"
    if not {"METAGGA", "XC"} & settings.keys():
        notes["GGA"] = "当 GGA、METAGGA 和 XC 都省略时，交换关联泛函由 POTCAR 的 LEXCH 决定。"

    wave_location = "各图像目录中的" if family == "neb" else "计算目录中的"
    wave_file = "vaspwave.h5 中的波函数" if _enabled(settings, "LH5") else "WAVECAR"
    notes["ISTART"] = (
        f"默认起算方式取决于{wave_location} {wave_file}。若无可用波函数，则从头初始化。"
    )
    if settings.get("ISTART") == "0":
        notes["ICHARG"] = "这里 ISTART=0，初始电荷密度默认由原子电荷密度叠加得到（ICHARG=2）。"
    else:
        notes["ICHARG"] = (
            "以实际采用的 ISTART 为准。从头起算时叠加原子电荷密度（ICHARG=2），"
            "读取波函数续算时默认从初始波函数构造电荷密度（ICHARG=0）。"
        )

    if _enabled(settings, "LSORBIT"):
        notes["LNONCOLLINEAR"] = "LSORBIT 已启用，VASP 会自动进入非共线自旋模式。"
    elif not _enabled(settings, "LNONCOLLINEAR"):
        notes["ISPIN"] = "普通共线计算默认 ISPIN=1，采用非自旋极化计算，不分别求解两个自旋通道。"
    if (
        _enabled(settings, "LSORBIT")
        or _enabled(settings, "LNONCOLLINEAR")
        or (settings.get("ISPIN") == "2")
    ):
        notes["MAGMOM"] = (
            "从头计算时，VASP 按自旋模式初始化磁矩。若读取已有磁化密度，"
            "磁矩从该密度起算，省略 MAGMOM 仍可改变识别出的对称性。"
        )

    if family in _IONIC_WORKFLOWS or settings.get("IBRION") in {"0", "1", "2", "3"}:
        notes["NSW"] = "离子步上限默认 0。继续使用此默认值会跳过离子优化或分子动力学步进。"
    try:
        nsw = int(settings.get("NSW", "0"))
    except ValueError:
        nsw = 0
    if nsw > 0:
        notes["IBRION"] = "在 NSW 大于 0 时，省略此项默认进入分子动力学（IBRION=0）。"
        if settings.get("IBRION") in {"1", "2", "3"} and "IOPT" not in settings:
            notes["EDIFFG"] = "离子优化默认采用 EDIFF 的 10 倍作为相邻离子步的能量差阈值。"

    if family in {"band", "dos", "restart", "static"}:
        notes["LCHARG"] = (
            "电荷密度输出默认开启。常规格式是 CHGCAR，HDF5 密度输出受 LH5 和 LCHARGH5 共同控制。"
        )
        notes["LWAVE"] = "默认写出波函数。通常写入 WAVECAR，启用 LH5 时采用 HDF5 输出。"
    return {tag: note for tag, note in notes.items() if tag not in settings}


def _enabled(settings: Mapping[str, str], tag: str) -> bool:
    return settings.get(tag, "").strip().strip(".").upper() in {"T", "TRUE"}
