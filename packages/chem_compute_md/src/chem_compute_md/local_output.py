"""Verified GROMACS text output summaries without trajectory qualification."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from chem_compute_core.contracts import ArtifactBundle, ParsedResult
from chem_compute_core.local_engine_files import verify_artifact_file
from chem_compute_core.log_stream import scan_text_log

from chem_compute_md.msd_fit import MsdFitParameters, xvg_msd_fit
from chem_compute_md.sampling_diagnostics import MAX_ROWS, MAX_SCALARS, sampling_diagnostics

_XVG_HEADER = re.compile(r'^@\s*(title|xaxis\s+label|yaxis\s+label|s(\d+)\s+legend)\s+"(.*)"\s*$')

_MAX_PLOT_POINTS = 10_000
_MAX_SAMPLING_ROWS = MAX_ROWS


def _compact_plot_points(points: list[list[float]]) -> list[list[float]]:
    """Keep original first/last and local extrema; never average or smooth."""
    kept = {0, len(points) - 1}
    for start in range(0, len(points), 4):
        indices = range(start, min(start + 4, len(points)))
        kept.add(min(indices, key=lambda i: points[i][1]))
        kept.add(max(indices, key=lambda i: points[i][1]))
    return [points[i] for i in sorted(kept)]


def parse_md_artifacts(
    bundle: ArtifactBundle,
    *,
    include_plot_data: bool = False,
    include_sampling_diagnostics: bool = False,
    msd_fit_parameters: MsdFitParameters | None = None,
) -> ParsedResult:
    files = []
    refs = []
    if len(bundle.artifacts) > 128:
        raise ValueError("artifact_count_exceeds_128")
    for artifact in bundle.artifacts:
        path = verify_artifact_file(artifact)
        if path.suffix.lower() not in {".xvg", ".log"}:
            continue
        summary: dict[str, Any] = {
            "name": path.name,
            "row_count": 0,
            "column_count": None,
            "first_row": None,
            "last_row": None,
            "axis_labels": [],
            "mdrun_finished": False,
        }
        metadata: dict[str, str] = {}
        legends: dict[int, str] = {}
        plot_series: list[list[list[float]]] = []
        raw_rows: list[list[float]] = []
        sampling_state: dict[str, Any] = {"exceeded": False, "scalars": 0}

        def consume(
            text: str,
            summary: dict[str, Any] = summary,
            path: Path = path,
            metadata: dict[str, str] = metadata,
            legends: dict[int, str] = legends,
            plot_series: list[list[list[float]]] = plot_series,
            raw_rows: list[list[float]] = raw_rows,
            sampling_state: dict[str, Any] = sampling_state,
        ) -> None:
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("@"):
                    if "axis" in line and "label" in line:
                        summary["axis_labels"] = (summary["axis_labels"] + [line])[-4:]
                    if (
                        include_plot_data
                        or include_sampling_diagnostics
                        or msd_fit_parameters is not None
                    ) and path.suffix.lower() == ".xvg":
                        match = _XVG_HEADER.fullmatch(line)
                        if match:
                            key, index, label = match.groups()
                            if index is not None:
                                if int(index) >= 32:
                                    raise ValueError("xvg_plot_series_limit_exceeded")
                                legends[int(index)] = label[:160]
                            else:
                                metadata[key.split()[0]] = label[:160]
                        type_match = re.fullmatch(r"@\s*TYPE\s+(\S+)", line, re.IGNORECASE)
                        if type_match and type_match[1].lower() not in {"xy", "nxy"}:
                            raise ValueError("xvg_plot_type_unsupported")
                elif line and not line.startswith("#") and path.suffix.lower() == ".xvg":
                    if line.startswith("&"):
                        raise ValueError("xvg_multiple_datasets_unsupported")
                    values = [float(value) for value in line.partition("#")[0].split()]
                    if len(values) < 2 or not all(math.isfinite(v) for v in values):
                        raise ValueError("invalid_xvg_numeric_row")
                    if (
                        summary["column_count"] is not None
                        and len(values) != summary["column_count"]
                    ):
                        raise ValueError("inconsistent_xvg_columns")
                    summary["column_count"] = len(values)
                    summary["row_count"] += 1
                    if summary["first_row"] is None:
                        summary["first_row"] = values
                    summary["last_row"] = values
                    if (
                        include_sampling_diagnostics or msd_fit_parameters is not None
                    ) and not sampling_state["exceeded"]:
                        sampling_state["scalars"] += len(values)
                        if (
                            len(raw_rows) >= _MAX_SAMPLING_ROWS
                            or sampling_state["scalars"] > MAX_SCALARS
                        ):
                            sampling_state["exceeded"] = True
                            raw_rows.clear()
                        else:
                            raw_rows.append(values)
                    if include_plot_data:
                        if len(values) > 33:
                            raise ValueError("xvg_plot_series_limit_exceeded")
                        if not plot_series:
                            plot_series.extend([] for _ in values[1:])
                        for index, value in enumerate(values[1:]):
                            plot_series[index].append([values[0], value])
                            if len(plot_series[index]) > _MAX_PLOT_POINTS:
                                plot_series[index] = _compact_plot_points(plot_series[index])
                if "Finished mdrun" in line:
                    summary["mdrun_finished"] = True

        receipt = scan_text_log(path, consume)
        if receipt["source_sha256"] != artifact.sha256.lower() or receipt["truncated"]:
            raise ValueError("artifact_changed_during_parsing")
        if path.suffix.lower() == ".xvg" and not summary["row_count"]:
            raise ValueError("xvg_numeric_rows_missing")
        if include_plot_data and path.suffix.lower() == ".xvg":
            summary["plot_data"] = {
                "schema_version": "chem.compute.md.xvg-plot.v1",
                "source_sha256": receipt["source_sha256"],
                "title": metadata.get("title", path.stem),
                "x_axis_label": metadata.get("xaxis", "X (单位未标注)"),
                "y_axis_label": metadata.get("yaxis", "Y (单位未标注)"),
                "warnings": []
                if metadata.get("xaxis") and metadata.get("yaxis")
                else ["units_not_declared"],
                "row_count": summary["row_count"],
                "sampled": any(len(points) < summary["row_count"] for points in plot_series),
                "series": [
                    {"label": legends.get(i, f"数据列 {i + 2}"), "points": points}
                    for i, points in enumerate(plot_series)
                ],
            }
        if include_sampling_diagnostics and path.suffix.lower() == ".xvg":
            summary["sampling_diagnostics"] = sampling_diagnostics(
                raw_rows,
                sample_count=summary["row_count"],
                source_sha256=receipt["source_sha256"],
                metadata=metadata,
                legends=legends,
                limit_exceeded=sampling_state["exceeded"],
            )
        if msd_fit_parameters is not None and path.suffix.lower() == ".xvg":
            summary["msd_fit_diagnostics"] = xvg_msd_fit(
                raw_rows,
                parameters=msd_fit_parameters,
                source_sha256=receipt["source_sha256"],
                sample_count=summary["row_count"],
                legends=legends,
                limit_exceeded=sampling_state["exceeded"],
            )
        files.append({**summary, **receipt})
        refs.append(artifact.artifact_id)
    if not files:
        raise ValueError("supported_md_output_artifacts_missing")
    return ParsedResult(
        task_id=bundle.artifacts[0].producer_ref or bundle.run_id,
        parser_id="md.collected_text.v1",
        data={"files": files},
        artifact_refs=refs,
    )
