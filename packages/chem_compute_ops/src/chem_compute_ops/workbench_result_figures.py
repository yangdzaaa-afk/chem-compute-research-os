"""Structured engine result tables converted into workbench figures."""
# ruff: noqa: RUF001 -- preserve existing Chinese figure text.
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from chem_compute_ops.workbench_gaussian_geometry import GEOMETRY_LABELS, geometry_tables
from chem_compute_ops.workbench_projection_models import (
    WorkbenchFigure,
    WorkbenchFigurePoint,
    WorkbenchFigureSeries,
    WorkbenchReference,
)
from chem_compute_ops.workbench_projection_text import _identifier, _safe_text, _stable_id
from chem_compute_ops.workbench_result_values import _action_label, _portable_file_identity
from chem_compute_ops.workbench_vasp_figures import (
    _vasp_electronic_figures,
    _vasp_force_figures,
    _vasp_ionic_figures,
    _vasp_temperature_figures,
)


def _numeric_figures(
    *,
    engine: str,
    task_id: str,
    action: str,
    source_id: str,
    result: Mapping[str, Any],
    previous_figures: Sequence[WorkbenchFigure] = (),
) -> list[WorkbenchFigure]:
    analysis = result.get("analysis_result")
    if not isinstance(analysis, Mapping):
        return []
    candidates = {
        "energy_ev": ("计算能量", "计算能量", "eV", "custom_xy"),
        "last_scf_energy_hartree": ("SCF 总能量", "SCF 总能量", "Hartree", "custom_xy"),
        "diffusion_coefficient": ("扩散系数", "扩散系数", None, "custom_xy"),
    }
    if engine.lower() == "vasp":
        outcar_summary = analysis.get("outcar_summary")
        energy_summary = analysis.get("energy_summary")
        sigma0 = outcar_summary.get("energy_sigma0_ev") if isinstance(outcar_summary, Mapping) else None
        if sigma0 is None and isinstance(energy_summary, Mapping):
            sigma0 = energy_summary.get("energy_sigma0_ev")
        if isinstance(sigma0, (int, float)) and not isinstance(sigma0, bool) and math.isfinite(sigma0):
            candidates["energy_sigma0_ev"] = ("E(sigma→0)", "E(sigma→0)", "eV", "custom_xy")
    figures: list[WorkbenchFigure] = []
    for key, (title, y_label, unit, figure_type) in candidates.items():
        value = analysis.get(key)
        if key == "energy_sigma0_ev":
            outcar_summary = analysis.get("outcar_summary")
            energy_summary = analysis.get("energy_summary")
            value = outcar_summary.get(key) if isinstance(outcar_summary, Mapping) else None
            if value is None and isinstance(energy_summary, Mapping):
                value = energy_summary.get(key)
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            continue
        task_key = f"{_identifier(engine)}:{_identifier(task_id)}"
        figure_id = _stable_id(f"figure:{engine}:{task_id}:{key}")
        point = WorkbenchFigurePoint(
            task_ids=[task_key],
            point_id=_stable_id(f"point:{engine}:{task_id}:{action}:{key}"),
            x=f"{task_id} · {'中途观察' if result.get('intermediate_observation') is True else _action_label(action)}",
            y=float(value),
            label=task_id,
            status="preliminary",
            source_ref=WorkbenchReference(ref_id=source_id, ref_type="run") if source_id else None,
        )
        figures.append(
            WorkbenchFigure(
                task_ids=[task_key],
                figure_id=figure_id,
                figure_type=figure_type,
                chart_type="scatter",
                title=f"{engine.upper()} · {task_id} · {title}",
                x_axis_label="任务操作",
                y_axis_label=y_label,
                y_axis_unit=unit,
                data_note=(
                    "VASP OUTCAR TOTEN（电子自由能 F）；E(sigma→0) 在单独图表列出，"
                    "本值是结果观察，不代表科学资格或论文结论。"
                    if engine.lower() == "vasp" and key == "energy_ev"
                    else "VASP OUTCAR E(sigma→0)，与 TOTEN 分开显示；结果观察，不代表科学资格或论文结论。"
                    if engine.lower() == "vasp" and key == "energy_sigma0_ev"
                    else "计算结果观察值 暂不代表科学资格或论文结论"
                ),
                parser_contract=(result.get("parser_contract") if isinstance(result.get("parser_contract"), str) else None),
                point_update="replace",
                series=[
                    WorkbenchFigureSeries(
                        task_ids=[task_key],
                        series_id=_stable_id(f"series:{engine}:{task_id}:{key}"),
                        label=engine.upper(),
                        points=[point],
                    )
                ],
            )
        )
        if result.get("intermediate_observation") is True:
            figures[-1].data_note = "计算运行中的临时能量观察, 不代表最终收敛或自由能结果"
    figures.extend(_xvg_plot_figures(analysis, engine=engine, task_id=task_id))
    figures.extend(_md_sampling_figures(analysis, engine=engine, task_id=task_id))
    figures.extend(_dos_plot_figures(analysis, engine=engine, task_id=task_id))
    if engine == "vasp":
        figures.extend(_vasp_ionic_figures(result, task_id=task_id))
        figures.extend(
            _vasp_force_figures(result, task_id=task_id, previous_figures=previous_figures)
        )
        figures.extend(
            _vasp_temperature_figures(result, task_id=task_id, previous_figures=previous_figures)
        )
        figures.extend(
            _vasp_electronic_figures(result, task_id=task_id, previous_figures=previous_figures)
        )
    if engine == "gaussian":
        figures.extend(_gaussian_geometry_figures(analysis, task_id=task_id, source_id=source_id))
    return figures


def _gaussian_geometry_figures(
    analysis: Any, *, task_id: str, source_id: str
) -> list[WorkbenchFigure]:
    tables = geometry_tables(analysis)
    if tables is None:
        return []
    task_key = f"gaussian:{_identifier(task_id)}"
    series = []
    for key, label in GEOMETRY_LABELS.items():
        points = [
            WorkbenchFigurePoint(
                task_ids=[task_key],
                point_id=_stable_id(f"geometry:{task_id}:{key}:{table['table_index']}"),
                x=table["table_index"] + 1,
                y=table["rows"].get(key, {}).get("ratio"),
                label=f"检查表 {table['table_index'] + 1} · {label}",
                status="preliminary" if key in table["rows"] else "pending",
                source_ref=WorkbenchReference(ref_id=source_id, ref_type="run")
                if source_id
                else None,
            )
            for table in tables
        ]
        if points:
            series.append(
                WorkbenchFigureSeries(
                    task_ids=[task_key],
                    series_id=_stable_id(f"geometry:{task_id}:{key}"),
                    label=label,
                    points=points,
                )
            )
    if tables:
        series.append(
            WorkbenchFigureSeries(
                task_ids=[task_key],
                series_id=_stable_id(f"geometry:{task_id}:threshold"),
                label="本次阈值",
                color="#555555",
                points=[
                    WorkbenchFigurePoint(
                        task_ids=[task_key],
                        point_id=_stable_id(f"geometry:{task_id}:threshold:{table['table_index']}"),
                        x=table["table_index"] + 1,
                        y=1.0,
                        label="本次阈值",
                        status="preliminary",
                        source_ref=WorkbenchReference(ref_id=source_id, ref_type="run")
                        if source_id
                        else None,
                    )
                    for table in tables
                ],
            )
        )
    return [
        WorkbenchFigure(
            task_ids=[task_key],
            figure_id=_stable_id(f"figure:gaussian:{task_id}:geometry_convergence"),
            figure_type="convergence_curve",
            chart_type="line",
            title=f"Gaussian · {task_id} · 几何判据观察",
            x_axis_label="当前阶段的几何检查表序号",
            y_axis_label="原表值 / 本次阈值",
            y_axis_unit="1",
            point_update="replace",
            series=series,
            data_note="仅当前日志段; 使用打印值与各自阈值的比值, 1 为阈值; 缺项不补值。YES/NO 与优化完成分别查看, 不作为科学合格结论。"
            + (
                " 仅保留最近 128 张检查表。"
                if analysis.get("geometry_convergence", {}).get("history_truncated")
                else ""
            ),
        )
    ]


def _dos_plot_figures(
    analysis: Mapping[str, Any], *, engine: str, task_id: str
) -> list[WorkbenchFigure]:
    plot = analysis.get("plot_data")
    if (
        engine != "vasp"
        or not isinstance(plot, Mapping)
        or plot.get("schema_version") != "chem.compute.vasp.dos-plot.v1"
    ):
        return []
    digest = plot.get("source_sha256")
    fermi = plot.get("fermi_energy_ev")
    projection = plot.get("projection")
    elements = plot.get("elements", [])
    candidates = plot.get("series")
    if (
        not isinstance(digest, str)
        or not re.fullmatch(r"[a-f0-9]{64}", digest)
        or plot.get("energy_reference") != "E-E_F"
        or plot.get("x_axis_unit") != "eV"
        or plot.get("y_axis_unit") != "states/eV/cell"
        or isinstance(fermi, bool)
        or not isinstance(fermi, (float, int))
        or not math.isfinite(fermi)
        or not isinstance(projection, str)
        or projection not in {"total", "spd", "element_spd"}
        or not isinstance(elements, list)
        or len(elements) > 4
        or (projection == "element_spd" and not elements)
        or (projection != "element_spd" and bool(elements))
        or any(not isinstance(el, str) or not re.fullmatch(r"[A-Z][a-z]?", el) for el in elements)
        or len(set(elements)) != len(elements)
        or not isinstance(candidates, list)
        or not 1 <= len(candidates) <= 32
    ):
        return []
    source = WorkbenchReference(ref_id=f"sha256:{digest}", ref_type="artifact")
    task_key = f"{_identifier(engine)}:{_identifier(task_id)}"
    slot = json.dumps([engine, task_id, projection, sorted(elements)], ensure_ascii=False)
    series = []
    total_points = 0
    for index, candidate in enumerate(candidates):
        values = candidate.get("points") if isinstance(candidate, Mapping) else None
        if not isinstance(values, list) or not 2 <= len(values) <= 10000:
            return []
        total_points += len(values)
        if total_points > 50000:
            return []
        points = []
        previous = None
        for order, pair in enumerate(values):
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v)
                    for v in pair
                )
            ):
                return []
            if previous is not None and pair[0] <= previous:
                return []
            previous = pair[0]
            points.append(
                WorkbenchFigurePoint(
                    task_ids=[task_key],
                    point_id=_stable_id(f"dos:{slot}:{index}:{order}"),
                    x=pair[0],
                    y=pair[1],
                    source_ref=source,
                )
            )
        series.append(
            WorkbenchFigureSeries(
                task_ids=[task_key],
                series_id=_stable_id(f"dos-series:{slot}:{index}"),
                label=_safe_text(candidate.get("label"), fallback=f"DOS {index + 1}"),
                points=points,
            )
        )
    label = {
        "total": "总态密度",
        "spd": "轨道投影态密度",
        "element_spd": f"{' / '.join(elements)} 轨道投影态密度",
    }[projection]
    return [
        WorkbenchFigure(
            task_ids=[task_key],
            figure_id=_stable_id(f"dos-figure:{slot}"),
            figure_type="dos",
            chart_type="line",
            title=f"{task_id} · {label}",
            x_axis_label="E - E_F",
            x_axis_unit="eV",
            y_axis_label="DOS",
            y_axis_unit="states/eV/cell",
            series=series,
            source_ref=source,
            point_update="replace",
            data_note=f"E_F = {fermi:.6g} eV; 原始自旋通道, 未镜像、平滑或归一化; 投影为所选原子在计算晶胞内的总和, 不保证补足总 DOS。方法、收敛与科学用途需另行核查。",
        )
    ]


def _xvg_plot_figures(
    analysis: Mapping[str, Any], *, engine: str, task_id: str
) -> list[WorkbenchFigure]:
    plot = analysis.get("plot_data")
    if not isinstance(plot, Mapping) or plot.get("schema_version") != "chem.compute.md.xvg-plot.v1":
        return []
    digest = plot.get("source_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        return []
    source = WorkbenchReference(ref_id=f"sha256:{digest}", ref_type="artifact")
    task_key = f"{_identifier(engine)}:{_identifier(task_id)}"
    candidates = plot.get("series")
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 32:
        return []
    # Keep unlike observables and units separate, including older results without selection.
    identity = {
        "selection": analysis.get("selection"),
        **(
            {"analysis_inputs": _portable_file_identity(analysis.get("analysis_input_identity"))}
            if analysis.get("analysis_input_identity")
            else {}
        ),
        **(
            {"rdf_parameters": analysis.get("rdf_parameters")}
            if analysis.get("analysis_kind") == "rdf"
            else {}
        ),
        **(
            {
                "msd_parameters": analysis.get("msd_parameters"),
                "gromacs_version": analysis.get("gromacs_version"),
                "msd_fit_method": (
                    analysis["parser_parameters"].get("msd_fit_diagnostics")
                    if isinstance(analysis.get("parser_parameters"), Mapping)
                    else None
                ),
            }
            if analysis.get("analysis_kind") == "msd"
            else {}
        ),
        **(
            {"sampling_profile": analysis["sampling_diagnostics"].get("profile_id")}
            if isinstance(analysis.get("sampling_diagnostics"), Mapping)
            else {}
        ),
        "x_axis_label": plot.get("x_axis_label"),
        "y_axis_label": plot.get("y_axis_label"),
        "labels": [item.get("label") for item in candidates if isinstance(item, Mapping)],
    }
    if not identity["selection"]:
        identity["title"] = plot.get("title")
    slot = f"{engine}:{task_id}:{analysis.get('analysis_kind')}:{json.dumps(identity, sort_keys=True, ensure_ascii=False)}"
    series = []
    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, Mapping):
            return []
        values = candidate.get("points")
        if not isinstance(values, list) or not 1 <= len(values) <= 10000:
            return []
        points = []
        for order, pair in enumerate(values):
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in pair
                )
            ):
                return []
            points.append(
                WorkbenchFigurePoint(
                    task_ids=[task_key],
                    point_id=_stable_id(f"xvg:{slot}:{index}:{order}"),
                    x=pair[0],
                    y=pair[1],
                    source_ref=source,
                )
            )
        series.append(
            WorkbenchFigureSeries(
                task_ids=[task_key],
                series_id=_stable_id(f"xvg-series:{slot}:{index}"),
                label=_safe_text(candidate.get("label"), fallback=f"数据列 {index + 2}"),
                points=points,
            )
        )
    note = "原文件数据, 统计收敛与科学资格尚未评估"
    parameters = analysis.get("parser_parameters")
    files = parameters.get("input_files") if isinstance(parameters, Mapping) else None
    if analysis.get("analysis_input_identity") and isinstance(files, Mapping):
        labels = {"source": "分析源", "tpr": "TPR", "index": "索引"}
        names = [
            f"{label}: {_safe_text(files[role], fallback='文件名未提供')}"
            for role, label in labels.items()
            if isinstance(files.get(role), str)
        ]
        if names:
            note += "; " + ", ".join(names)
    if plot.get("sampled"):
        note += f"; 原文件 {plot.get('row_count')} 点, 显示最多 {max(len(s.points) for s in series)} 个原始代表点, 保留极值, 未平滑"
    if plot.get("warnings"):
        note += "; 坐标或单位未完整标注"
    title = _safe_text(plot.get("title"), fallback="分析曲线")
    if len(series) == 1 and series[0].label not in title:
        title += f" · {series[0].label}"
    from chem_compute_ops.workbench_msd import msd_fit_figures

    return msd_fit_figures(
        analysis,
        WorkbenchFigure(
            task_ids=[task_key],
            figure_id=_stable_id(f"xvg-figure:{slot}"),
            figure_type="rdf" if analysis.get("analysis_kind") == "rdf" else "md_timeseries",
            chart_type="line",
            title=f"{engine.upper()} · {task_id} · {title}",
            x_axis_label=_safe_text(plot.get("x_axis_label"), fallback="X (单位未标注)"),
            y_axis_label=_safe_text(plot.get("y_axis_label"), fallback="Y (单位未标注)"),
            series=series,
            source_ref=source,
            data_note=note,
            point_update="replace",
        ),
    )


def _md_sampling_figures(analysis: Any, *, engine: str, task_id: str) -> list[WorkbenchFigure]:
    if not isinstance(analysis, Mapping) or analysis.get("analysis_kind") != "energy":
        return []
    diagnostic = analysis.get("sampling_diagnostics")
    plot = analysis.get("plot_data")
    if not isinstance(diagnostic, Mapping) or not isinstance(plot, Mapping):
        return []
    digest = diagnostic.get("source_sha256")
    if (
        diagnostic.get("schema_version") != "chem.compute.md.sampling-diagnostics.v1"
        or not isinstance(digest, str)
        or not re.fullmatch(r"[a-f0-9]{64}", digest)
        or plot.get("source_sha256") != digest
    ):
        return []
    # Share the curve's version slot, source and input-file explanation.
    originals = _xvg_plot_figures(analysis, engine=engine, task_id=task_id)
    if not originals:
        return []
    original = originals[0]
    figures: list[WorkbenchFigure] = []
    for index, item in enumerate(diagnostic.get("series", [])[:32]):
        if not isinstance(item, Mapping) or item.get("status") != "estimated":
            continue
        blocks = item.get("blocks")
        if not isinstance(blocks, list) or not 1 <= len(blocks) <= 32:
            continue
        error_points, mean_points = [], []
        slot = f"sampling:{original.figure_id}:{index}"
        for block in blocks:
            if not isinstance(block, Mapping):
                break
            block_values: list[Any] = [block.get(k) for k in ("block_size", "mean", "sem")]
            size, mean, sem = block_values
            ci = block.get("conditional_ci95")
            if (
                any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in (size, mean, sem)
                )
                or size < 1
                or sem < 0
                or not isinstance(ci, list)
                or len(ci) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in ci
                )
                or not ci[0] <= mean <= ci[1]
            ):
                break
            common: dict[str, Any] = {
                "task_ids": original.task_ids,
                "x": math.log2(size),
                "source_ref": original.source_ref,
                "label": f"每块 {size:g} 点; {block.get('block_count')} 块; 舍弃尾点 {block.get('discarded_tail_count')}",
            }
            error_points.append(
                WorkbenchFigurePoint(**common, point_id=_stable_id(f"{slot}:sem:{size}"), y=sem)
            )
            mean_points.append(
                WorkbenchFigurePoint(
                    **common,
                    point_id=_stable_id(f"{slot}:mean:{size}"),
                    y=mean,
                    error_low=mean - ci[0],
                    error_high=ci[1] - mean,
                )
            )
        else:
            label = _safe_text(item.get("label"), fallback="数据列")
            for suffix, title, points in (
                ("sem", "分块均值标准误", error_points),
                ("mean", "分块均值与条件95%区间", mean_points),
            ):
                figures.append(
                    WorkbenchFigure(
                        task_ids=original.task_ids,
                        figure_id=_stable_id(f"{slot}:{suffix}"),
                        figure_type="sampling_diagnostics",
                        chart_type="line",
                        title=f"{engine.upper()} · {task_id} · {label} · {title}",
                        x_axis_label="log₂(每块原始样本数)",
                        y_axis_label=_safe_text(
                            diagnostic.get("value_axis_label"), fallback="原始单位未标注"
                        ),
                        source_ref=original.source_ref,
                        point_update="replace",
                        data_note=f"全部原始 {diagnostic.get('sample_count')} 点; 未删除平衡段; 各分块不足整块的尾点不参与该级分块, 数量见各点提示。区间以平稳且块近似独立为条件, 未自动选择平台, 不证明收敛。方法 {diagnostic.get('profile_id')}; "
                        + (original.data_note or ""),
                        series=[
                            WorkbenchFigureSeries(
                                task_ids=original.task_ids,
                                series_id=_stable_id(f"{slot}:{suffix}:series"),
                                label=label,
                                points=points,
                            )
                        ],
                    )
                )
    return figures
