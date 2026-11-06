"""Conditional scalar time-series estimates; never a scientific qualification gate."""

from __future__ import annotations

import importlib.metadata
from typing import Any

PROFILE_ID = "gromacs.energy.sampling-diagnostics.v1"
MAX_ROWS = 250_000
MAX_SCALARS = 1_000_000
MIN_ROWS = 32
LIMITATIONS = [
    "stationarity_not_tested",
    "equilibration_not_removed",
    "slow_modes_may_be_undersampled",
    "independent_replicates_not_evaluated",
    "block_ci_conditional_on_stationarity_and_independent_blocks",
    "no_block_plateau_automatically_selected",
]


def sampling_diagnostics(
    rows: list[list[float]],
    *,
    sample_count: int,
    source_sha256: str,
    metadata: dict[str, str],
    legends: dict[int, str],
    limit_exceeded: bool = False,
) -> dict[str, Any]:
    """Use every raw row, or explicitly decline; do not silently decimate."""
    result: dict[str, Any] = {
        "schema_version": "chem.compute.md.sampling-diagnostics.v1",
        "profile_id": PROFILE_ID,
        "source_sha256": source_sha256,
        "sample_count": sample_count,
        "time_axis_label": metadata.get("xaxis", "Time (单位未标注)"),
        "value_axis_label": metadata.get("yaxis", "Value (单位未标注)"),
        "equilibration_discarded": 0,
        "qualification": "not_evaluated",
        "limitations": list(LIMITATIONS),
        "parameters": {
            "fft": True,
            "mintime": 3,
            "minimum_samples": MIN_ROWS,
            "maximum_rows": MAX_ROWS,
            "maximum_scalars": MAX_SCALARS,
            "time_rtol": 1e-4,
            "time_atol": 1e-9,
            "block_sizes": "powers_of_two",
            "minimum_blocks": 4,
            "confidence_level": 0.95,
            "variance_ddof": 1,
        },
        "series": [],
        "status": "unavailable",
    }
    if limit_exceeded or sample_count > MAX_ROWS or sum(map(len, rows)) > MAX_SCALARS:
        return {**result, "reason": "raw_statistics_limit_exceeded"}
    if sample_count < MIN_ROWS or len(rows) != sample_count:
        return {**result, "reason": "too_few_samples"}
    try:
        import numpy as np
        from pymbar.timeseries import statistical_inefficiency
        from scipy.stats import sem, t
        from statsmodels.tsa.stattools import acf  # noqa: F401 -- required by PyMBAR FFT
    except ImportError:
        return {
            **result,
            "reason": "sampling_dependencies_unavailable",
            "dependency_hint": "chem-compute-md[sampling] (numpy, scipy, pymbar, statsmodels)",
        }
    result["software_versions"] = {
        name: importlib.metadata.version(name)
        for name in ("numpy", "scipy", "pymbar", "statsmodels")
    }
    try:
        with np.errstate(all="raise"):
            data = np.asarray(rows, dtype=float)
            if data.ndim != 2 or data.shape[1] < 2 or not np.isfinite(data).all():
                return {**result, "reason": "invalid_raw_series"}
            times = data[:, 0]
            dt = np.diff(times)
            if not (dt > 0).all() or not np.allclose(dt, dt[0], rtol=1e-4, atol=1e-9):
                return {**result, "reason": "time_grid_not_uniform_increasing"}
            result.update(
                time_start=float(times[0]), time_end=float(times[-1]), time_step=float(dt[0])
            )
    except (ValueError, FloatingPointError, OverflowError):
        return {**result, "reason": "invalid_raw_series"}
    series: list[dict[str, Any]] = []
    for index in range(1, data.shape[1]):
        item: dict[str, Any] = {
            "label": legends.get(index - 1, f"数据列 {index + 1}"),
            "status": "unavailable",
        }
        try:
            with np.errstate(all="raise"):
                values = data[:, index]
                mean = float(values.mean())
                variance = float(values.var(ddof=1))
                item.update(mean=mean, sample_sd=float(np.sqrt(variance)))
                if variance == 0:
                    item["reason"] = "constant_series"
                    series.append(item)
                    continue
                # Scaling/centering leaves g unchanged and avoids a large energy offset.
                normalized = (values - mean) / np.sqrt(variance)
                g = float(statistical_inefficiency(normalized, fft=True, mintime=3))
                if not np.isfinite(g) or not 1 <= g <= sample_count:
                    raise ValueError("invalid_statistical_inefficiency")
                effective = sample_count / g
                corrected_sem = float(np.sqrt(variance / effective))
                blocks: list[dict[str, Any]] = []
                size = 1
                while sample_count // size >= 4:
                    count = sample_count // size
                    means = values[: count * size].reshape(count, size).mean(axis=1)
                    block_mean = float(means.mean())
                    block_sem = float(sem(means, ddof=1))
                    width = float(t.ppf(0.975, count - 1) * block_sem)
                    blocks.append(
                        {
                            "block_size": size,
                            "block_duration": float(size * dt[0]),
                            "block_count": count,
                            "discarded_tail_count": sample_count - count * size,
                            "mean": block_mean,
                            "sem": block_sem,
                            "conditional_ci95": [block_mean - width, block_mean + width],
                        }
                    )
                    size *= 2
                item.update(
                    status="estimated",
                    statistical_inefficiency=g,
                    effective_sample_count=effective,
                    correlated_sem=corrected_sem,
                    blocks=blocks,
                )
                # Boundary must contain finite JSON values, even after extreme inputs.
                import json

                json.dumps(item, allow_nan=False)
        except (ValueError, FloatingPointError, OverflowError, ZeroDivisionError):
            item = {
                "label": item["label"],
                "status": "unavailable",
                "reason": "numerical_estimate_failed",
            }
        series.append(item)
    result["series"] = series
    available = sum(item["status"] == "estimated" for item in series)
    result["status"] = (
        "estimated" if available == len(series) else "partial" if available else "unavailable"
    )
    return result
