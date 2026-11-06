"""Safe presentation of versioned printed Gaussian geometry criteria."""

from collections.abc import Mapping
from math import isfinite
from typing import Any, TypeGuard

GEOMETRY_LABELS = {
    "maximum_force": "最大力",
    "rms_force": "均方根力",
    "maximum_displacement": "最大位移",
    "rms_displacement": "均方根位移",
}


def _finite_number(value: Any) -> TypeGuard[float]:
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def geometry_tables(analysis: Any) -> list[dict[str, Any]] | None:
    data = analysis.get("geometry_convergence") if isinstance(analysis, Mapping) else None
    if (
        not isinstance(data, Mapping)
        or data.get("schema_version") != "chem.compute.gaussian.geometry-convergence.v1"
    ):
        return None
    source = data.get("tables")
    if not isinstance(source, list):
        return []
    tables: list[dict[str, Any]] = []
    for item in source[-128:]:
        if (
            not isinstance(item, Mapping)
            or type(item.get("table_index")) is not int
            or not 0 <= item["table_index"] < 10**9
            or (tables and item["table_index"] <= tables[-1]["table_index"])
        ):
            return []
        rows = {}
        for key in GEOMETRY_LABELS:
            row = item.get("rows", {}).get(key) if isinstance(item.get("rows"), Mapping) else None
            if not isinstance(row, Mapping):
                continue
            value, threshold = row.get("value"), row.get("threshold")
            if (
                not _finite_number(value)
                or not _finite_number(threshold)
                or value < 0
                or threshold <= 0
                or type(row.get("reported_converged")) is not bool
            ):
                continue
            ratio = value / threshold
            if isfinite(ratio):
                rows[key] = {
                    "value": value,
                    "threshold": threshold,
                    "ratio": ratio,
                    "reported_converged": row["reported_converged"],
                }
        tables.append(
            {
                "table_index": item["table_index"],
                "rows": rows,
                "invalid": bool(item.get("issues")),
                "start_line": item.get("start_line"),
            }
        )
    return tables


def gaussian_geometry_findings(analysis: Any) -> list[str]:
    tables = geometry_tables(analysis)
    if tables is None:
        return []
    if not tables:
        return ["当前日志段尚无可读取的几何收敛检查表; 优化完成标记不能代替这些数值证据。"]
    latest = tables[-1]
    rows = latest["rows"]
    if latest["invalid"]:
        findings = ["最后一张几何检查表含无效或重复条目; 不能按完整判据解释。"]
    elif len(rows) != 4:
        findings = [f"最后一张几何检查表已读取 {len(rows)}/4 项; 缺项不沿用上一次检查。"]
    else:
        count = sum(not row["reported_converged"] for row in rows.values())
        findings = [
            f"最后一张几何检查表有 {count} 项报告 NO; 这不是单独的优化失败判定。"
            if count
            else "最后一张几何检查表的四项判据均报告 YES; 驻点性质及科学用途仍需核查。"
        ]
    findings.extend(
        f"{GEOMETRY_LABELS[key]}: 原表值 {row['value']:.6g}, 本次阈值 {row['threshold']:.6g}, 原表 {'YES' if row['reported_converged'] else 'NO'}。"
        for key, row in rows.items()
    )
    return findings
