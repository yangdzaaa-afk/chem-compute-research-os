"""Trend diagnostics derived from the teacher-authorized VASP_check logic.

The MCP already owns bounded OUTCAR and OSZICAR parsing.  This module consumes
those structured parser results instead of reopening files or depending on a
site-specific executable layout.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from statistics import median
from typing import Any


def analyze_md_temperature(
    temperatures: Sequence[float | None], tebeg: float | None = None, window: int = 20,
) -> dict[str, Any] | None:
    """Port the temperature window statistics from VASP_check.py."""
    valid = [temperature for temperature in temperatures
             if temperature is not None and math.isfinite(temperature)]
    if len(valid) < window + 5:
        return None
    recent = valid[-window:]
    mean = sum(recent) / len(recent)
    variance = sum((temperature - mean) ** 2 for temperature in recent) / len(recent)
    std = math.sqrt(variance)
    center = (len(recent) - 1) / 2
    numerator = sum((index - center) * (temperature - mean)
                    for index, temperature in enumerate(recent))
    denominator = sum((index - center) ** 2 for index in range(len(recent)))
    return {
        "mean_k": mean,
        "std_k": std,
        "relative_std_percent": 100.0 * std / mean if mean > 1e-6 else 0.0,
        "slope_k_per_step": numerator / denominator if denominator else 0.0,
        "window_steps": window,
        "recent_k": recent,
        "tebeg_k": tebeg,
        "sample_count": len(valid),
    }


def summarize_output_trends(
    outcar: dict[str, Any] | None,
    oszicar: dict[str, Any] | None,
) -> dict[str, Any]:
    outcar = outcar or {}
    force_history = outcar.get("force_history", [])
    force_field = "max_force_ev_per_ang"
    if outcar.get("active_degrees_of_freedom"):
        force_field = "active_max_force_ev_per_ang"
    force = _force_trend(force_history, force_field)
    energies = [
        step["free_energy"]
        for step in (oszicar or {}).get("ionic_steps", [])
        if isinstance(step.get("free_energy"), (int, float))
        and math.isfinite(float(step["free_energy"]))
    ]
    energy = _energy_trend(energies)
    timing = outcar.get("timing")
    return {
        "status": "ok" if force or energy or timing else "insufficient_evidence",
        "schema_version": "chem.compute.vasp.output-trends.v1",
        "force_trend": force,
        "energy_trend": energy,
        "timing": timing,
    }


def _force_trend(
    history: Sequence[dict[str, Any]], force_field: str
) -> dict[str, Any] | None:
    samples = history[-30:]
    if not samples:
        return None
    recent = [sample[force_field] for sample in samples]
    filtered = list(recent)
    for index in range(1, len(recent) - 1):
        filtered[index] = median(recent[index - 1 : index + 2])
    slopes = [
        (filtered[right] - filtered[left]) / (right - left)
        for left in range(len(filtered))
        for right in range(left + 1, len(filtered))
    ]
    slope = median(slopes) if slopes else 0.0
    midpoint = len(recent) // 2
    mean_change = 0.0
    if len(recent) >= 4:
        first = sum(filtered[:midpoint]) / midpoint
        second = sum(filtered[midpoint:]) / (len(filtered) - midpoint)
        if first > 1e-9:
            mean_change = (second - first) / first
    relative_slope = (
        slope * (len(recent) - 1) / recent[0] if len(recent) > 1 and recent[0] > 1e-12 else 0.0
    )
    spikes = []
    for index in range(1, len(recent) - 1):
        neighbour = (recent[index - 1] + recent[index + 1]) / 2
        if neighbour > 1e-9 and recent[index] > 1.8 * neighbour:
            spikes.append(
                {
                    "force_block_index_1based": samples[index]["step"],
                    "value_ev_per_ang": recent[index],
                    "neighbour_median_ev_per_ang": neighbour,
                }
            )
    if len(recent) < 5:
        label = "unknown"
    elif abs(mean_change) < 0.10:
        label = "flat"
    elif mean_change <= -0.10 and slope < -1e-6:
        label = "down"
    elif mean_change >= 0.10 and slope > 1e-6:
        label = "up"
    else:
        label = "flat"
    return {
        "label": label,
        "source_field": force_field,
        "current_max_ev_per_ang": recent[-1],
        "window_steps": len(recent),
        "theil_sen_slope_ev_per_ang_per_step": slope,
        "relative_theil_sen_slope": relative_slope,
        "relative_half_window_change": mean_change,
        "spike_count": len(spikes),
        "spikes": spikes[:20],
    }


def _energy_trend(energies: Sequence[float]) -> dict[str, Any] | None:
    if len(energies) < 3:
        return None
    recent = energies[-20:]
    midpoint = len(recent) // 2
    recent_change = (
        sum(recent[midpoint:]) / (len(recent) - midpoint) - sum(recent[:midpoint]) / midpoint
        if len(recent) >= 6
        else recent[-1] - recent[0]
    )
    return {
        "initial_free_energy_ev": energies[0],
        "latest_free_energy_ev": energies[-1],
        "total_change_ev": energies[-1] - energies[0],
        "recent_trend_ev": recent_change,
        "finite_ionic_energy_samples": len(energies),
    }
