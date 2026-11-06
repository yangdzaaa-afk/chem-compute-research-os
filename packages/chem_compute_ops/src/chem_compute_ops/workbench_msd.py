"""Render source-bound MSD diagnostics with existing journal-style XY components."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from chem_compute_ops.workbench_projection import WorkbenchFigure, WorkbenchFigureSeries


def verified_msd_fit(analysis: Any) -> Mapping[str, Any] | None:
    if not isinstance(analysis, Mapping) or analysis.get("analysis_kind") != "msd":
        return None
    d, plot, method, parser = [
        analysis.get(k)
        for k in ("msd_fit_diagnostics", "plot_data", "msd_parameters", "parser_parameters")
    ]
    if not all(isinstance(v, Mapping) for v in (d, plot, method, parser)):
        return None
    if not (
        isinstance(d, Mapping)
        and isinstance(plot, Mapping)
        and isinstance(method, Mapping)
        and isinstance(parser, Mapping)
    ):
        return None
    if d.get("profile_id") != "md.msd.linear-fit-diagnostics.v1" or d.get(
        "source_sha256"
    ) != plot.get("source_sha256"):
        return None
    try:
        digest = hashlib.sha256(json.dumps(d, sort_keys=True, allow_nan=False).encode()).hexdigest()
    except (ValueError, TypeError):
        return None
    if parser.get("msd_fit_diagnostics_sha256") != digest:
        return None
    p = d.get("parameters")
    if not isinstance(p, Mapping) or method.get("profile_id") != "gromacs.msd.atom-3d.v1":
        return None
    if (p.get("dimensions"), p.get("time_unit"), p.get("msd_unit")) != (3, "ps", "nm^2"):
        return None
    if any(
        p.get(k) != method.get(other)
        for k, other in (
            ("dimensions", "dimensions"),
            ("time_unit", "time_unit"),
            ("msd_unit", "msd_unit"),
            ("fit_start", "msd_fit_start_ps"),
            ("fit_end", "msd_fit_end_ps"),
        )
    ):
        return None
    if d.get("status") == "estimated":

        def finite(value: Any) -> bool:
            return (
                not isinstance(value, bool)
                and isinstance(value, (int, float))
                and math.isfinite(value)
            )

        required = (
            "sample_count",
            "fit_count",
            "slope",
            "intercept",
            "residual_rmse",
            "candidate_diffusion_cm2_s",
        )
        if not all(finite(d.get(key)) for key in required):
            return None
        if not 3 <= d["fit_count"] <= d["sample_count"] <= 250_000:
            return None
        if any(d[key] < 0 for key in ("slope", "residual_rmse", "candidate_diffusion_cm2_s")):
            return None
        window = d.get("actual_fit_window")
        if not isinstance(window, list) or len(window) != 2 or not all(finite(v) for v in window):
            return None
        if not p["fit_start"] <= window[0] < window[1] <= p["fit_end"]:
            return None
        if any(
            d.get(k) is not None and not finite(d[k]) for k in ("r_squared", "log_log_exponent")
        ):
            return None
    return d


def msd_fit_figures(analysis: Any, original: WorkbenchFigure) -> list[WorkbenchFigure]:
    from chem_compute_ops.workbench_projection import (
        WorkbenchFigure,
        WorkbenchFigurePoint,
        WorkbenchFigureSeries,
    )

    d = verified_msd_fit(analysis)
    if d is None or d.get("status") != "estimated":
        return [original]

    def series(key: str, label: str, values: Any) -> WorkbenchFigureSeries:
        if not isinstance(values, list) or not 1 <= len(values) <= 512:
            raise ValueError("invalid_msd_diagnostic_points")
        points = []
        for i, pair in enumerate(values):
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in pair
                )
            ):
                raise ValueError("invalid_msd_diagnostic_points")
            points.append(
                WorkbenchFigurePoint(
                    task_ids=original.task_ids,
                    point_id=f"{original.figure_id}:{key}:{i}",
                    x=pair[0],
                    y=pair[1],
                    source_ref=original.source_ref,
                )
            )
        return WorkbenchFigureSeries(
            task_ids=original.task_ids,
            series_id=f"{original.figure_id}:{key}",
            label=label,
            points=points,
        )

    p = d["parameters"]
    note = (
        f"完整原始 {d['sample_count']} 点中, 请求区间 {p['fit_start']:.6g}-{p['fit_end']:.6g} {p['time_unit']}, "
        f"实际 {d['actual_fit_window'][0]:.6g}-{d['actual_fit_window'][1]:.6g}, 选中 {d['fit_count']} 点; "
        f"候选 D = {d['candidate_diffusion_cm2_s']:.6g} cm²/s; "
        f"残差 RMSE = {d['residual_rmse']:.6g} nm²; "
        "未自动选择扩散线性区, 不提供相关MSD的OLS置信区间, 科学资格未评估。"
    )
    if d.get("native_fit", {}).get("status") == "nonfinite":
        note += " 原软件D为非有限值, 未使用; 此为独立显式区间拟合。"
    if d.get("diagnostic_display_sampled"):
        note += " 残差/log-log最多显示512个原始点, 回归使用全部选中点。"
    try:
        fit = series("fit", "区间线性拟合(候选)", d["fit_line"])
        overlay = original.model_copy(
            update={"series": [*original.series, fit], "data_note": f"{original.data_note}; {note}"}
        )
        residuals = series("residual", "原始值 - 区间线性拟合", d["residual_points"])
        zero = series("zero", "零残差参考", [[v[0], 0] for v in d["fit_line"]])
        common: dict[str, Any] = {
            "task_ids": original.task_ids,
            "figure_type": "md_timeseries",
            "chart_type": "line",
            "source_ref": original.source_ref,
            "data_note": note,
            "point_update": "replace",
        }
        figures = [
            overlay,
            WorkbenchFigure(
                **common,
                figure_id=f"{original.figure_id}:residual",
                title="MSD · 区间拟合残差",
                x_axis_label=original.x_axis_label,
                y_axis_label="残差 (nm²)",
                series=[residuals, zero],
            ),
        ]
        values = d.get("log_log_points")
        if values:
            logs = series("log-log", "所选区间的原始正值点", values)
            a, b = values[0], values[-1]
            ref = series("alpha1", "alpha = 1 参考斜率(首点锚定)", [a, [b[0], a[1] + b[0] - a[0]]])
            figures.append(
                WorkbenchFigure(
                    **{
                        **common,
                        "data_note": note
                        + f" 同区间正值 {d['log_log_count']} 点的幂指数 alpha = {d['log_log_exponent']:.6g}; 零值不取对数, alpha不作为自动合格阈值。",
                    },
                    figure_id=f"{original.figure_id}:log-log",
                    title="MSD · log-log 变化规律",
                    x_axis_label=f"log₁₀[时间间隔 / {p['time_unit']}]",
                    y_axis_label="log₁₀[MSD / nm²]",
                    series=[logs, ref],
                )
            )
        return figures
    except (ValueError, KeyError, TypeError):
        return [original]
