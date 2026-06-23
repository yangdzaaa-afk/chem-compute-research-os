from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec, object_schema, run_process

MAIN_PYTHON = r"D:\ProgramData\PyCharm\python\python3.12\python.exe"


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="md_analysis_profile",
            description="Return available MD analysis libraries and fallback lightweight analyzers.",
            input_schema=object_schema({}),
            handler=md_analysis_profile,
        ),
        ToolSpec(
            name="md_analysis_python_probe",
            description="Probe numpy/pandas and optional MDAnalysis/MDTraj imports.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=md_analysis_python_probe,
        ),
        ToolSpec(
            name="md_analysis_energy_table",
            description="Summarize a small CSV/whitespace energy table column.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "column": {"type": "string"},
                    "delimiter": {"type": "string"},
                },
                required=["path", "column"],
            ),
            handler=md_analysis_energy_table,
        ),
        ToolSpec(
            name="md_analysis_rdf_from_distances",
            description="Histogram pair distances into RDF-style bins.",
            input_schema=object_schema(
                {
                    "distances": {"type": "array", "items": {"type": "number"}},
                    "bin_width": {"type": "number"},
                    "r_max": {"type": "number"},
                },
                required=["distances", "bin_width", "r_max"],
            ),
            handler=md_analysis_rdf_from_distances,
        ),
        ToolSpec(
            name="md_analysis_diffusion_from_msd",
            description="Estimate diffusion coefficient from a time/MSD line fit.",
            input_schema=object_schema(
                {
                    "time": {"type": "array", "items": {"type": "number"}},
                    "msd": {"type": "array", "items": {"type": "number"}},
                    "dimensions": {"type": "integer", "minimum": 1, "maximum": 3},
                },
                required=["time", "msd"],
            ),
            handler=md_analysis_diffusion_from_msd,
        ),
    ]


def md_analysis_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "libraries": {
            "numpy": "main-python",
            "pandas": "main-python",
            "MDAnalysis": "optional probe",
            "MDTraj": "optional probe",
        },
        "fallback_tools": [
            "energy table summary",
            "distance histogram",
            "MSD slope diffusion estimate",
        ],
    }


def md_analysis_python_probe(arguments: JsonDict) -> JsonDict:
    code = """
import importlib, json
mods = {}
for name in ["numpy", "pandas", "MDAnalysis", "mdtraj"]:
    try:
        mod = importlib.import_module(name)
        mods[name] = {"available": True, "version": getattr(mod, "__version__", "unknown")}
    except Exception as exc:
        mods[name] = {"available": False, "error": type(exc).__name__ + ": " + str(exc)}
print(json.dumps(mods, ensure_ascii=False))
"""
    result = run_process(
        command=[MAIN_PYTHON, "-c", code],
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="md-analysis-python-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="MD analysis import probe only",
    )
    if result["status"] == "completed":
        result["libraries"] = json.loads(result["stdout"])
    return result


def md_analysis_energy_table(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["path"])).resolve()
    column = str(arguments["column"])
    delimiter = arguments.get("delimiter")
    rows = read_rows(path, str(delimiter) if delimiter else None)
    values = [float(row[column]) for row in rows if column in row and str(row[column]).strip()]
    return {
        "status": "ok",
        "path": str(path),
        "column": column,
        "row_count": len(rows),
        "value_count": len(values),
        "min": min(values) if values else None,
        "max": max(values) if values else None,
        "mean": sum(values) / len(values) if values else None,
        "last": values[-1] if values else None,
    }


def md_analysis_rdf_from_distances(arguments: JsonDict) -> JsonDict:
    distances = [float(value) for value in arguments["distances"]]
    bin_width = float(arguments["bin_width"])
    r_max = float(arguments["r_max"])
    bin_count = max(1, math.ceil(r_max / bin_width))
    counts = [0 for _ in range(bin_count)]
    for distance in distances:
        if 0 <= distance < r_max:
            counts[min(int(distance / bin_width), bin_count - 1)] += 1
    bins = [
        {"r_min": i * bin_width, "r_max": (i + 1) * bin_width, "count": counts[i]}
        for i in range(bin_count)
    ]
    return {"status": "ok", "distance_count": len(distances), "bins": bins}


def md_analysis_diffusion_from_msd(arguments: JsonDict) -> JsonDict:
    time = [float(value) for value in arguments["time"]]
    msd = [float(value) for value in arguments["msd"]]
    if len(time) != len(msd) or len(time) < 2:
        raise ValueError("time and msd must have the same length >= 2")
    dimensions = int(arguments.get("dimensions") or 3)
    x_mean = sum(time) / len(time)
    y_mean = sum(msd) / len(msd)
    denom = sum((x - x_mean) ** 2 for x in time)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(time, msd, strict=True)) / denom
    return {
        "status": "ok",
        "points": len(time),
        "slope": slope,
        "dimensions": dimensions,
        "diffusion_coefficient": slope / (2 * dimensions),
    }


def read_rows(path: Path, delimiter: str | None) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if delimiter:
        return list(csv.DictReader(text, delimiter=delimiter))
    header = re.split(r"\s+", text[0].strip())
    rows = []
    for line in text[1:]:
        values = re.split(r"\s+", line.strip())
        if len(values) == len(header):
            rows.append(dict(zip(header, values, strict=True)))
    return rows
