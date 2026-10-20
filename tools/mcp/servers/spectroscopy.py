from __future__ import annotations

import math
import re
from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec, object_schema


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            "spectroscopy_profile",
            "Return spectroscopy parser/broadening boundaries.",
            object_schema({}),
            spectroscopy_profile,
        ),
        ToolSpec(
            "spectroscopy_parse_gaussian_freq",
            "Parse Gaussian frequency lines and optional IR intensities.",
            io_schema(),
            spectroscopy_parse_gaussian_freq,
        ),
        ToolSpec(
            "spectroscopy_broaden_ir",
            "Generate Gaussian-broadened IR XY data.",
            object_schema(
                {
                    "peaks": {"type": "array", "items": {"type": "object"}},
                    "fwhm": {"type": "number"},
                    "x_min": {"type": "number"},
                    "x_max": {"type": "number"},
                    "step": {"type": "number"},
                }
            ),
            spectroscopy_broaden_ir,
        ),
        ToolSpec(
            "spectroscopy_export_xy",
            "Write spectroscopy XY data to CSV-like text.",
            object_schema(
                {
                    "xy": {"type": "array", "items": {"type": "array"}},
                    "output_path": {"type": "string"},
                },
                required=["xy", "output_path"],
            ),
            spectroscopy_export_xy,
        ),
        ToolSpec(
            "spectroscopy_compare_experiment",
            "Compare computed and experimental peak positions.",
            object_schema(
                {
                    "computed_peaks": {"type": "array", "items": {"type": "object"}},
                    "experimental_peaks": {"type": "array", "items": {"type": "number"}},
                    "tolerance": {"type": "number"},
                }
            ),
            spectroscopy_compare_experiment,
        ),
    ]


def io_schema() -> JsonDict:
    return object_schema({"path": {"type": "string"}, "text": {"type": "string"}})


def spectroscopy_profile(_arguments: JsonDict) -> JsonDict:
    return boundary(
        {"tools": [tool.name for tool in tools()]}, status="ok", side_effect_level="P0_readonly"
    )


def spectroscopy_parse_gaussian_freq(arguments: JsonDict) -> JsonDict:
    text = str(arguments.get("text") or "")
    if arguments.get("path"):
        path = Path(str(arguments["path"])).resolve()
        text = path.read_text(encoding="utf-8", errors="replace")
    peaks = []
    current_freqs: list[float] = []
    for line in text.splitlines():
        if "Frequencies --" in line:
            current_freqs = [float(item) for item in re.findall(r"[+-]?\d+(?:\.\d+)?", line)]
            peaks.extend({"frequency": value, "intensity": 1.0} for value in current_freqs)
        if "IR Inten" in line and current_freqs:
            intensities = [float(item) for item in re.findall(r"[+-]?\d+(?:\.\d+)?", line)]
            for peak, intensity in zip(peaks[-len(current_freqs) :], intensities, strict=False):
                peak["intensity"] = intensity
    return boundary(
        {"peaks": peaks, "peak_count": len(peaks)}, status="ok", side_effect_level="P0_readonly"
    )


def spectroscopy_broaden_ir(arguments: JsonDict) -> JsonDict:
    peaks = [dict(peak) for peak in arguments.get("peaks") or []]
    fwhm = float(arguments.get("fwhm", 20.0))
    sigma = fwhm / 2.35482
    x_min = float(arguments.get("x_min", 0.0))
    x_max = float(arguments.get("x_max", 4000.0))
    step = float(arguments.get("step", 2.0))
    if (
        not all(math.isfinite(v) for v in (fwhm, x_min, x_max, step))
        or fwhm <= 0
        or step <= 0
        or x_max < x_min
    ):
        return boundary(
            {"blockers": ["invalid_spectrum_grid"]}, status="BLOCK", side_effect_level="P0_readonly"
        )
    count_ratio = (x_max - x_min) / step
    if (
        not math.isfinite(count_ratio)
        or count_ratio >= 100_000
        or (int(count_ratio) + 1) * max(1, len(peaks)) > 10_000_000
    ):
        return boundary(
            {"blockers": ["spectrum_work_budget_exceeded"]},
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    xy = []
    for index in range(int(count_ratio) + 1):
        x = x_min + index * step
        y = 0.0
        for peak in peaks:
            freq = float(peak.get("frequency") or 0.0)
            intensity = float(peak.get("intensity", 1.0))
            y += intensity * math.exp(-0.5 * ((x - freq) / sigma) ** 2)
        xy.append([round(x, 6), y])
    return boundary(
        {"xy": xy, "point_count": len(xy)}, status="ok", side_effect_level="P0_readonly"
    )


def spectroscopy_export_xy(arguments: JsonDict) -> JsonDict:
    path = Path(str(arguments["output_path"])).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["x,y"]
    lines.extend(f"{row[0]},{row[1]}" for row in arguments.get("xy") or [])
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except FileExistsError:
        return boundary(
            {"blockers": ["local_output_exists"]}, status="BLOCK", side_effect_level="P0_readonly"
        )
    return boundary(
        {"output_path": str(path), "output_refs": [str(path)]},
        status="ok",
        side_effect_level="P1_local_file_write",
    )


def spectroscopy_compare_experiment(arguments: JsonDict) -> JsonDict:
    computed = [
        float(row.get("frequency"))
        for row in arguments.get("computed_peaks") or []
        if row.get("frequency") is not None
    ]
    experimental = [float(value) for value in arguments.get("experimental_peaks") or []]
    tolerance = float(arguments.get("tolerance") or 25.0)
    matches = []
    for exp in experimental:
        nearest = min(computed, key=lambda value: abs(value - exp)) if computed else None
        matches.append(
            {
                "experimental": exp,
                "computed": nearest,
                "delta": None if nearest is None else nearest - exp,
                "matched": nearest is not None and abs(nearest - exp) <= tolerance,
            }
        )
    return boundary({"matches": matches}, status="ok", side_effect_level="P0_readonly")


def boundary(payload: JsonDict, *, status: str, side_effect_level: str) -> JsonDict:
    return {
        "status": status,
        "scheduler_completed": None,
        "gaussian_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "side_effect_level": side_effect_level,
        "warnings": payload.pop("warnings", []),
        "blockers": payload.pop("blockers", []),
        "input_refs": payload.pop("input_refs", []),
        "output_refs": payload.pop("output_refs", []),
        "provenance": {
            "engine": "chem-spectroscopy",
            "boundary": "spectrum processing helper only",
        },
        **payload,
    }
