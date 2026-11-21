# ruff: noqa: RUF001
import re

from chem_compute_vasp.daily_science import incar_values
from chem_compute_vasp.incar_annotations import (
    annotation_is_incomplete,
    missing_task_parameter_reasons,
    render_annotated_incar,
)
from chem_compute_vasp.incar_catalog import INCAR_TAG_GROUPS


def test_complete_chinese_catalog_preserves_only_active_assignments():
    original = "ENCUT = 520\nISIF = 2\nLCHARG = .FALSE.\nXC1_P1 = 0.18\n"
    text = render_annotated_incar(
        incar_values(original),
        task_family="slab",
        parameter_reasons={
            "encut": "采用本组已收敛的表面基准值，保证与同一赝势设置的洁净表面能量可比。",
            "ISIF": "本阶段只优化表面离子，保留与对照组相同的固定晶胞和真空厚度。",
            "LCHARG": "这一步只检查吸附结构的受力，下一步会重新自洽，因此显式关闭电荷密度输出。",
            "XC1_P1": "复现参考方法对第一种泛函分量的定义，保留参考值 0.18。",
        },
        source="template",
        display_full_catalog=True,
    )
    assert incar_values(text) == incar_values(original)
    assert text.splitlines()[0].startswith("# VASP 6.6.1")
    assert "# 几何优化、晶胞与对称性" in text
    assert text.index("ISIF = 2") < text.index("# NSW  #")
    assert "# LSORBIT  # 此项会将电子自旋与轨道运动的耦合作用纳入电子结构" in text
    assert "ENCUT = 520  # 采用本组已收敛的表面基准值" in text
    assert "LCHARG = .FALSE.  # " in text
    assert not annotation_is_incomplete(text)
    catalog = [tag for heading, _, tags in INCAR_TAG_GROUPS for tag in tags.split()]
    assert len(catalog) == len(set(catalog)) == 609
    disabled = re.findall(r"^# (\S+)  # 此项会[^\n]+", text, re.MULTILINE)
    assert set(disabled) == set(catalog) - {"ENCUT", "ISIF", "LCHARG"}
    assert len(disabled) == len(set(disabled))


def test_compact_incar_shows_relevant_omissions_without_adding_settings():
    original = "ENCUT = 520\nISIF = 2\nLCHARG = .FALSE.\n"
    text = render_annotated_incar(
        incar_values(original),
        task_family="relax",
        parameter_reasons={
            "ENCUT": "沿用表面和吸附态可比的平面波截断能。",
            "LSORBIT": "先优化几何，自旋轨道耦合留到下一阶段计算磁各向异性时加入。",
        },
    )

    assert incar_values(text) == incar_values(original)
    assert "ENCUT = 520  # 沿用表面和吸附态可比的平面波截断能。" in text
    assert "# LSORBIT  # 本次省略：先优化几何" in text
    assert re.search(r"^# ISTART +# 默认行为：.*WAVECAR", text, re.MULTILINE)
    assert "# HFSCREEN " not in text
    assert "# ── 机器学习力场与训练采样 ──" not in text
    assert "docs/usage/VASP_INCAR_TAG_REFERENCE.md" in text
    assert len(text.splitlines()) < 65


def test_missing_override_reason_is_visible_without_inventing_evidence():
    text = render_annotated_incar({"ENCUT": 537}, task_family="static")
    assert annotation_is_incomplete(text)
    assert "ENCUT = 537  # 缺少本任务的选值依据" in text
    assert incar_values(text) == {"ENCUT": "537"}
    assert missing_task_parameter_reasons({"ENCUT": 400, "ISIF": 2}, {"isif": "固定参考晶胞"}) == (
        "ENCUT",
    )
