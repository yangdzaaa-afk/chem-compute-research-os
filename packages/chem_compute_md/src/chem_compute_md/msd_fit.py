"""Source-bound, descriptive MSD regression; no automatic diffusion acceptance."""

from __future__ import annotations

import importlib.metadata
import math
import re
from itertools import pairwise
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

PROFILE_ID = "md.msd.linear-fit-diagnostics.v1"
MAX_ROWS = 250_000
MAX_DISPLAY_POINTS = 512
_TIME_SECONDS = {"fs": 1e-15, "ps": 1e-12, "ns": 1e-9, "s": 1.0}
_MSD_CM2 = {"nm^2": 1e-14, "angstrom^2": 1e-16, "m^2": 1e4}


class MsdFitParameters(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    dimensions: int = Field(ge=1, le=3)
    time_unit: Literal["fs", "ps", "ns", "s"]
    msd_unit: Literal["nm^2", "angstrom^2", "m^2"]
    fit_start: float = Field(ge=0, allow_inf_nan=False)
    fit_end: float = Field(gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def increasing_window(self) -> MsdFitParameters:
        if self.fit_end <= self.fit_start:
            raise ValueError("msd_fit_window_must_increase")
        return self


def _base(parameters: MsdFitParameters) -> dict[str, Any]:
    return {
        "profile_id": PROFILE_ID,
        "parameters": {
            **parameters.model_dump(),
            "interval": "inclusive",
            "time_origin": "lag_from_reference",
            "regression": "unweighted_ols_with_intercept",
            "minimum_fit_points": 3,
            "maximum_raw_rows": MAX_ROWS,
            "maximum_display_points": MAX_DISPLAY_POINTS,
        },
        "status": "unavailable",
        "qualification": "not_evaluated",
        "limitations": [
            "diffusive_regime_not_selected_or_qualified",
            "correlated_msd_no_ols_confidence_interval",
            "sampling_replicates_pbc_finite_size_not_qualified",
            "log_log_exponent_is_descriptive_not_acceptance",
        ],
    }


def fit_msd(time: list[Any], msd: list[Any], parameters: MsdFitParameters) -> dict[str, Any]:
    """Fit all selected raw points; downsample only diagnostic display arrays."""
    parameters = MsdFitParameters.model_validate(parameters.model_dump())
    result = _base(parameters)
    if len(time) != len(msd) or len(time) > MAX_ROWS:
        return {**result, "reason": "invalid_or_excessive_point_count"}
    if any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0
        for values in (time, msd)
        for v in values
    ):
        return {**result, "reason": "invalid_msd_values"}
    if any(b <= a for a, b in pairwise(time)):
        return {**result, "reason": "time_not_strictly_increasing"}
    if len(time) < 3:
        return {**result, "reason": "too_few_fit_points"}
    if parameters.fit_start < time[0] or parameters.fit_end > time[-1]:
        return {**result, "reason": "fit_window_outside_data"}
    selected = [i for i, t in enumerate(time) if parameters.fit_start <= t <= parameters.fit_end]
    if len(selected) < 3:
        return {**result, "reason": "too_few_fit_points"}
    try:
        import numpy as np
        from scipy.stats import linregress
    except ImportError:
        return {
            **result,
            "reason": "msd_fit_dependencies_unavailable",
            "dependency_hint": "chem-compute-md[sampling] (numpy, scipy)",
        }
    result["software_versions"] = {
        name: importlib.metadata.version(name) for name in ("numpy", "scipy")
    }
    try:
        with np.errstate(all="raise"):
            x = np.asarray([time[i] for i in selected], dtype=float)
            y = np.asarray([msd[i] for i in selected], dtype=float)
            fit = linregress(x, y)
            slope, intercept = float(fit.slope), float(fit.intercept)
            if slope < 0:
                return {**result, "reason": "negative_msd_slope"}
            predicted = slope * x + intercept
            residuals = y - predicted
            rmse = float(np.linalg.norm(residuals) / np.sqrt(len(x)))
            factor = _MSD_CM2[parameters.msd_unit] / _TIME_SECONDS[parameters.time_unit]
            candidate = slope / (2 * parameters.dimensions) * factor
            r2 = float(fit.rvalue**2) if np.ptp(y) > 0 else None
            positive = (x > 0) & (y > 0)
            exponent = None
            log_points = []
            if positive.sum() >= 3:
                lx, ly = np.log10(x[positive]), np.log10(y[positive])
                log_fit = linregress(lx, ly)
                exponent = float(log_fit.slope)
                log_indices = np.linspace(
                    0, len(lx) - 1, min(len(lx), MAX_DISPLAY_POINTS), dtype=int
                )
                log_points = [[float(lx[i]), float(ly[i])] for i in log_indices]
            numeric = [slope, intercept, rmse, candidate, *predicted, *residuals]
            numeric += [v for v in (r2, exponent) if v is not None]
            if not all(math.isfinite(v) for v in numeric):
                raise ValueError("nonfinite_msd_fit")
            indices = np.linspace(0, len(x) - 1, min(len(x), MAX_DISPLAY_POINTS), dtype=int)
            return {
                **result,
                "status": "estimated",
                "sample_count": len(time),
                "fit_count": len(x),
                "actual_fit_window": [float(x[0]), float(x[-1])],
                "slope": slope,
                "slope_unit": f"{parameters.msd_unit}/{parameters.time_unit}",
                "intercept": intercept,
                "r_squared": r2,
                "residual_rmse": rmse,
                "candidate_diffusion_cm2_s": candidate,
                "unit_conversion": {
                    "formula": "slope / (2 * dimensions) * msd_per_time_to_cm2_s",
                    "msd_per_time_to_cm2_s": factor,
                    "output_unit": "cm^2/s",
                },
                "fit_line": [[float(x[i]), float(predicted[i])] for i in (0, len(x) - 1)],
                "residual_points": [[float(x[i]), float(residuals[i])] for i in indices],
                "diagnostic_display_sampled": len(x) > MAX_DISPLAY_POINTS,
                "log_log_exponent": exponent,
                "log_log_count": int(positive.sum()),
                "log_log_points": log_points,
            }
    except (ValueError, FloatingPointError, OverflowError):
        return {**result, "reason": "numerical_fit_failed"}


def xvg_msd_fit(
    rows: list[list[float]],
    *,
    parameters: MsdFitParameters,
    source_sha256: str,
    sample_count: int,
    legends: dict[int, str],
    limit_exceeded: bool = False,
) -> dict[str, Any]:
    """One static atom group only; preserve invalid native D as a diagnostic."""
    native = {"status": "not_used", "reason": "independent_explicit_fit"}
    label = legends.get(0, "")
    match = re.search(r"\bD\[.*?\]\s*=\s*([^\s(]+)", label)
    if match:
        try:
            if not math.isfinite(float(match[1])):
                native = {"status": "nonfinite", "reason": "native_diffusion_not_finite"}
        except ValueError:
            native = {"status": "unparsed", "reason": "native_diffusion_not_parsed"}
    base = {
        **_base(parameters),
        "source_sha256": source_sha256,
        "sample_count": sample_count,
        "native_fit": native,
    }
    if limit_exceeded or len(rows) != sample_count or sample_count > MAX_ROWS:
        return {**base, "reason": "raw_statistics_limit_exceeded"}
    if any(len(row) != 2 for row in rows):
        return {**base, "reason": "expected_single_static_atom_group"}
    return {**base, **fit_msd([r[0] for r in rows], [r[1] for r in rows], parameters)}
