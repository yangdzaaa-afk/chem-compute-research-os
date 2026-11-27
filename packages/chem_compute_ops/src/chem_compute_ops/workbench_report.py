"""Fixed review reports derived from the existing read-only workbench projection.

This export is a presentation snapshot, not an ArtifactStore, an evidence
package, or a scientific release. It never follows source references to files.
"""

# ruff: noqa: RUF001 -- Chinese punctuation in user-facing report text.

from __future__ import annotations

import base64
import csv
import hashlib
import html
import io
import json
import os
import re
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

from .workbench_projection import coerce_workbench_projection
from .workbench_runtime import ProjectionFileStore, ProjectionSnapshot

_VIEWER = "vendor/3dmol/3Dmol-min.js"
_VIEWER_SOURCE = "vendor/3dmol/source.json"
_VIEWER_LICENSES = (
    "vendor/3dmol/LICENSE.txt",
    "vendor/3dmol/3Dmol-min.js.LICENSE.txt",
    "vendor/3dmol/DEPENDENCY_LICENSES.txt",
)
_ASSETS = (
    "index.html",
    "styles.css",
    "task_scope.js",
    "app.js",
    _VIEWER,
    _VIEWER_SOURCE,
    *_VIEWER_LICENSES,
)
_COLUMNS = (
    "kind",
    "calculation_id",
    "analysis_id",
    "input_identity",
    "output_identity",
    "output_origin",
    "task_ids",
    "figure_id",
    "series_id",
    "series_label",
    "point_id",
    "label",
    "x",
    "y",
    "energy",
    "relative_energy",
    "energy_kind",
    "x_axis_label",
    "x_unit",
    "y_axis_label",
    "y_unit",
    "error",
    "error_low",
    "error_high",
    "status",
    "source_ref_type",
    "source_ref_id",
    "structure_ref_type",
    "structure_ref_id",
)
_LIMITATIONS = [
    "这是导出时的固定结果快照；不再接收后续计算更新，请核对数据更新时间。",
    "报告保留现有结果与检查记录，不提升科学可信度，也不授权论文结论或对外发布。",
    "来源引用仅用于追溯标识；原始输入、输出、日志、大文件和完整方法参数未打包，不能替代计算备份或完整复现材料。",
    "结构原文和三维查看器已包含；交互显示需要浏览器支持 WebGL，显示结构不代表几何已收敛或科学检查合格。",
    "CSV 中缺失值留空；可能被电子表格当作公式的文本加单引号，完整原值保留在 JSON 中。",
]


def _json(value: Any) -> str:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
    except ValueError as exc:
        raise ValueError("report_nonfinite_data") from exc


def _script_json(value: Any) -> str:
    return (
        _json(value)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _constant_replacement(text: str) -> Callable[[re.Match[str]], str]:
    """Return a literal replacement callback so backslashes are not re-interpreted."""

    def replace(_: re.Match[str]) -> str:
        return text

    return replace


def _inline_script(text: str) -> str:
    # Even library source must not prematurely terminate an HTML script element.
    return "<script>" + re.sub(r"</script", r"<\\/script", text, flags=re.I) + "</script>"


def _csv_bytes(rows: list[dict[str, Any]], columns: tuple[str, ...]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        values: dict[str, Any] = {}
        for key in columns:
            value = row.get(key)
            if value is None:
                value = ""
            elif isinstance(value, (dict, list)):
                value = _json(value)
            if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
                value = "'" + value
            values[key] = value
        writer.writerow(values)
    return stream.getvalue().encode("utf-8-sig")


def _ref_columns(ref: dict[str, str] | None, prefix: str = "source") -> dict[str, str]:
    return {
        f"{prefix}_ref_id": (ref or {}).get("ref_id", ""),
        f"{prefix}_ref_type": (ref or {}).get("ref_type", ""),
    }


def _figure_rows(projection: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for figure in projection["figures"]:
        for series in figure["series"]:
            for point in series["points"]:
                rows.append(
                    {
                        "kind": "figure",
                        "analysis_id": figure["analysis_id"],
                        "input_identity": figure["input_identity"],
                        "output_identity": figure["output_identity"],
                        "output_origin": figure["output_origin"],
                        "calculation_id": point["calculation_id"]
                        or series["calculation_id"]
                        or figure["calculation_id"],
                        "task_ids": point["task_ids"] or series["task_ids"] or figure["task_ids"],
                        "figure_id": figure["figure_id"],
                        "series_id": series["series_id"],
                        "series_label": series["label"],
                        "point_id": point["point_id"],
                        "label": point["label"],
                        "x": point["x"],
                        "y": point["y"],
                        "x_axis_label": figure["x_axis_label"],
                        "x_unit": figure["x_axis_unit"],
                        "y_axis_label": figure["y_axis_label"],
                        "y_unit": figure["y_axis_unit"],
                        "status": point["status"],
                        "error": point["error"],
                        "error_low": point["error_low"],
                        "error_high": point["error_high"],
                        **_ref_columns(point["source_ref"] or figure["source_ref"]),
                    }
                )
    energy_series = [
        {
            "series_id": "energy_path",
            "label": "energy_path",
            "task_ids": [],
            "points": projection["energy_path"],
        },
        *projection["energy_series"],
    ]
    for series in energy_series:
        for point in series["points"]:
            rows.append(
                {
                    "kind": "energy",
                    "analysis_id": point["analysis_id"],
                    "input_identity": point["input_identity"],
                    "output_identity": point["output_identity"],
                    "output_origin": point["output_origin"],
                    "calculation_id": point["calculation_id"],
                    "task_ids": point["task_ids"] or series["task_ids"],
                    "figure_id": "energy_path",
                    "series_id": series["series_id"],
                    "series_label": series["label"],
                    "point_id": point["point_id"],
                    "label": point["label"],
                    "x": point["order"],
                    "energy": point["energy"],
                    "relative_energy": point["relative_energy"],
                    "energy_kind": point["energy_kind"],
                    "y_unit": point["unit"],
                    "status": point["status"],
                    **_ref_columns(point["calculation_ref"]),
                    **_ref_columns(point["structure_ref"], "structure"),
                }
            )
    return rows


def _download(data: bytes, name: str, media_type: str, label: str) -> str:
    encoded = base64.b64encode(data).decode("ascii")
    return f'<a class="sidebar-action" href="data:{media_type};charset=utf-8;base64,{encoded}" download="{name}">{label}</a>'


def _source_refs(value: Any) -> set[tuple[str, str]]:
    if isinstance(value, list):
        return set().union(*(_source_refs(item) for item in value)) if value else set()
    if not isinstance(value, dict):
        return set()
    if "ref_type" in value and "ref_id" in value:
        return {(str(value["ref_type"]), str(value["ref_id"]))}
    return set().union(*(_source_refs(item) for item in value.values())) if value else set()


def build_workbench_report(snapshot: ProjectionSnapshot, *, static_root: str | Path) -> bytes:
    """Render one self-contained HTML review using the same reusable frontend."""
    from plotly.offline import get_plotlyjs, get_plotlyjs_version

    projection = coerce_workbench_projection(snapshot.projection.model_dump(mode="python"))
    if projection.projection_state in {"demo", "unavailable"}:
        raise ValueError("report_projection_unavailable")
    payload = projection.model_dump(mode="python")
    projection_json = _json(payload).encode("utf-8")
    root = Path(static_root).expanduser().resolve(strict=True)
    assets = {}
    for name in _ASSETS:
        path = root / name
        if (
            path.resolve() != path.absolute()
            or not path.is_file()
            or path.stat().st_size > 8_000_000
        ):
            raise ValueError("report_static_asset_invalid")
        assets[name] = path.read_bytes().decode("utf-8")
    viewer_source = json.loads(assets[_VIEWER_SOURCE])
    viewer_hashes = {
        Path(name).name: hashlib.sha256(assets[name].encode("utf-8")).hexdigest()
        for name in (_VIEWER, *_VIEWER_LICENSES)
    }
    if (
        not isinstance(viewer_source, dict)
        or viewer_source.get("name") != "3Dmol.js"
        or viewer_source.get("version") != "2.5.5"
        or viewer_source.get("license") != "BSD-3-Clause"
        or viewer_source.get("source_url") != "https://registry.npmjs.org/3dmol/-/3dmol-2.5.5.tgz"
        or viewer_source.get("files") != viewer_hashes
    ):
        raise ValueError("report_structure_asset_integrity")
    assets["plotly.js"] = get_plotlyjs()
    manifest = {
        "schema_version": "chem_compute.ops.workbench_report.v1",
        "created_at": datetime.now(UTC).isoformat(),
        "projection_updated_at": projection.updated_at,
        "projection_sha256": hashlib.sha256(projection_json).hexdigest(),
        "source_fingerprint": snapshot.fingerprint,
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "renderer_sha256": {
            name: hashlib.sha256(text.encode("utf-8")).hexdigest() for name, text in assets.items()
        },
        "plotly_python_version": version("plotly"),
        "plotly_js_version": get_plotlyjs_version(),
        "structure_viewer": {
            "name": viewer_source["name"],
            "version": viewer_source["version"],
            "license": viewer_source["license"],
            "source_url": viewer_source["source_url"],
            "offline": True,
        },
        "qualification_ceiling": projection.qualification_ceiling,
        "stage_response": projection.stage_response,
        "source_mode": projection.stage_response.get("source_mode", "unknown"),
        "attempt_id": projection.stage_response.get("attempt_id"),
        "stage": projection.stage_response.get("stage", "unknown"),
        "stage_facts": {
            key: projection.stage_response.get(key, False)
            for key in (
                "scheduler_accepted",
                "process_started",
                "output_collected",
                "output_parsed",
                "scientific_qualification_passed",
                "claim_release_allowed",
            )
        },
        "stage_blockers": projection.stage_response.get("blockers", []),
        "empty_projection": not (
            projection.tasks
            or projection.raw_results
            or projection.figures
            or projection.structures
            or projection.energy_path
            or any(series.points for series in projection.energy_series)
        ),
        "result_state": projection.result_state,
        "result_explanation": projection.result_explanation.model_dump(mode="python")
        if projection.result_explanation
        else None,
        "claim_release_performed": False,
        "raw_artifacts_included": False,
        "limitations": _LIMITATIONS,
    }
    report = {"manifest": manifest, "projection": payload}
    downloads = _download(projection_json, "projection.json", "application/json", "完整投影 JSON")
    downloads += _download(
        _json(manifest).encode("utf-8"),
        "report-manifest.json",
        "application/json",
        "报告记录与哈希",
    )
    downloads += _download(
        _csv_bytes(_figure_rows(payload), _COLUMNS),
        "figure-data.csv",
        "text/csv",
        "图形精确数据 CSV",
    )
    raw_columns = tuple(sorted({key for row in payload["raw_results"] for key in row})) or (
        "result_id",
    )
    downloads += _download(
        _csv_bytes(payload["raw_results"], raw_columns), "results.csv", "text/csv", "结果记录 CSV"
    )
    refs = "".join(
        f"<li><code>{html.escape(kind)}: {html.escape(ref)}</code></li>"
        for kind, ref in sorted(_source_refs(payload))
    )
    licenses = "\n\n".join(assets[name] for name in _VIEWER_LICENSES)
    explanation = projection.result_explanation
    if explanation is None:
        raise ValueError("report_projection_unavailable")
    diagnostic_lines = "；".join(
        f"{item.severity}/{item.scope} [{item.diagnostic_id}"
        f"{(' · ' + '/'.join(filter(None, (item.task_id, item.stage_id, item.source_id)))) if any((item.task_id, item.stage_id, item.source_id)) else ''}]: {item.message}"
        for item in explanation.qualification_basis.diagnostic_details
    )
    section = f"""<section class="panel report-summary" aria-label="阶段报告与数据导出">
      <h2>阶段结果报告</h2><p>固定快照 · 生成于 {html.escape(manifest["created_at"])}<br>
      数据记录时间：{html.escape(projection.updated_at or "未记录")} · 导出时状态：{
        html.escape(projection.projection_state)
    }</p>
      <p>可保存中途结果；尚未完成或待核查的点继续保留原状态。</p>
      <p><strong>来源阶段：</strong>{html.escape(str(manifest["source_mode"]))} · {
        html.escape(str(manifest["stage"]))
    } · <strong>attempt：</strong>{html.escape(str(manifest["attempt_id"] or "未记录"))}<br>
      <strong>阶段事实：</strong>{html.escape("；".join(f"{key}={value}" for key, value in manifest["stage_facts"].items()))}<br>
      <strong>阶段阻塞：</strong>{html.escape("；".join(manifest["stage_blockers"]) or "未记录")}\
      {"<br><strong>展示提示：</strong>空列表不代表健康或完成。" if manifest["empty_projection"] else ""}</p>
      <p><strong>结果边界：</strong>{html.escape(explanation.summary)}<br>
      <strong>科学使用限制：</strong>{html.escape(explanation.scientific_boundary)}<br>
      <strong>资格依据：</strong>{html.escape(explanation.qualification_basis.summary)}<br>
      <strong>资格诊断：</strong>{html.escape(diagnostic_lines or "未记录结构化诊断")}<br>
      <strong>尚待核查：</strong>{
        html.escape("；".join(explanation.qualification_basis.missing_checks))
    }</p>
      <div class="report-downloads">{downloads}</div>
      <details><summary>报告边界与来源核对</summary><ul>{
        "".join(f"<li>{html.escape(text)}</li>" for text in _LIMITATIONS)
    }</ul>
      <p>投影 SHA-256：<code>{manifest["projection_sha256"]}</code></p>
      <p>已有来源引用（不代表原文件已包含）：</p><ul>{
        refs or "<li>未记录来源引用</li>"
    }</ul></details>
      <details><summary>三维查看器与开源许可</summary><p>3Dmol.js {
        html.escape(viewer_source["version"])
    } · BSD-3-Clause · 已内嵌，无需联网加载</p>
      <pre style="white-space:pre-wrap;max-height:16rem;overflow:auto">{
        html.escape(licenses)
    }</pre></details></section>"""
    document = assets["index.html"]
    if any(
        document.count(anchor) != 1
        for anchor in (
            "</head>",
            '<meta charset="utf-8" />',
            '<section class="overview-grid"',
            "<title>Chem Compute Research Workbench</title>",
        )
    ):
        raise ValueError("report_static_template_incompatible")
    document, css_count = re.subn(
        r'<link\s+rel="stylesheet"\s+href="\./styles\.css"\s*/?>',
        lambda _: "<style>" + assets["styles.css"] + "</style>",
        document,
    )
    document = re.sub(r'<script\s+src="https://[^"]+"\s*></script>', "", document)
    document = re.sub(
        r'<script\s+src="\./vendor/plotly/plotly-[0-9.]+\.min\.js"\s*></script>',
        "",
        document,
    )
    for name in (_VIEWER, "task_scope.js", "app.js"):
        document, count = re.subn(
            r'<script\s+src="\./' + re.escape(name) + r'(?:\?[^"]*)?"\s*></script>',
            _constant_replacement(_inline_script(assets[name])),
            document,
        )
        if count != 1:
            raise ValueError("report_static_template_incompatible")
    if css_count != 1 or re.search(r"<(?:script\b[^>]*\bsrc|link\b[^>]*\bhref)=", document):
        raise ValueError("report_static_template_incompatible")
    # Put the fixed JSON before app.js executes. No network sources are permitted.
    document = document.replace(
        '<meta charset="utf-8" />',
        f"""<meta charset="utf-8" />
      <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
      <script id="workbench-report-data" type="application/json">{_script_json(report)}</script>
      {_inline_script(assets["plotly.js"])}
      """,
        1,
    )
    document = document.replace(
        '<section class="overview-grid"', section + '<section class="overview-grid"', 1
    )
    document = document.replace(
        "<title>Chem Compute Research Workbench</title>",
        "<title>" + html.escape(projection.title) + " · 阶段结果报告</title>",
        1,
    )
    return document.encode("utf-8")


def export_workbench_report(
    projection_path: str | Path, *, static_root: str | Path, output_path: str | Path
) -> dict[str, Any]:
    """Write a new report only; an existing file is never replaced."""
    target = Path(output_path).expanduser().absolute()
    if (
        ".." in target.parts
        or any(parent.is_symlink() for parent in (target, *target.parents))
        or not target.parent.is_dir()
    ):
        raise ValueError("report_output_path_unsafe")
    if target.exists():
        raise FileExistsError("report_output_exists")
    snapshot = ProjectionFileStore(projection_path).read()
    data = build_workbench_report(snapshot, static_root=static_root)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return {
        "status": "exported",
        "path": str(target),
        "sha256": hashlib.sha256(data).hexdigest(),
        "byte_size": len(data),
        "source_fingerprint": snapshot.fingerprint,
        "claim_release_performed": False,
        "raw_artifacts_included": False,
    }
