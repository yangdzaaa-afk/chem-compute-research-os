"""Explicit regression diagnostics must not imply a diffusive regime or confidence."""

import hashlib
import json

import numpy as np
import pytest
from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt
from chem_compute_md.local_output import parse_md_artifacts
from chem_compute_md.msd_fit import MsdFitParameters, fit_msd


def params(**changes):
    return MsdFitParameters(
        **dict(dimensions=3, time_unit="ps", msd_unit="nm^2", fit_start=1, fit_end=4) | changes
    )


def test_linear_window_and_dimensional_conversion():
    d = fit_msd([0, 1, 2, 3, 4, 5], [77, 8, 14, 20, 26, 99], params())
    assert d["status"] == "estimated"
    assert d["sample_count"] == 6 and d["fit_count"] == 4
    assert d["actual_fit_window"] == [1, 4]
    assert d["slope"] == pytest.approx(6)
    assert d["intercept"] == pytest.approx(2)
    assert d["candidate_diffusion_cm2_s"] == pytest.approx(0.01)
    assert d["unit_conversion"]["msd_per_time_to_cm2_s"] == pytest.approx(0.01)
    assert d["r_squared"] == pytest.approx(1)
    assert d["residual_rmse"] == pytest.approx(0)
    assert d["qualification"] == "not_evaluated"
    assert "stderr" not in d and "confidence_interval" not in d
    json.dumps(d, allow_nan=False)


@pytest.mark.parametrize("dimensions", [1, 2, 3])
@pytest.mark.parametrize("unit,factor", [("nm^2", 0.01), ("angstrom^2", 0.0001), ("m^2", 1e16)])
def test_units_and_einstein_dimensions(dimensions, unit, factor):
    d = fit_msd([1, 2, 3, 4], [6, 12, 18, 24], params(dimensions=dimensions, msd_unit=unit))
    assert d["candidate_diffusion_cm2_s"] == pytest.approx(6 / (2 * dimensions) * factor)
    for time_unit, scale in [("fs", 1000), ("ns", 0.001), ("s", 1e-12)]:
        other = fit_msd(
            [1, 2, 3, 4],
            [6, 12, 18, 24],
            params(time_unit=time_unit, dimensions=dimensions, msd_unit=unit),
        )
        assert other["candidate_diffusion_cm2_s"] == pytest.approx(
            d["candidate_diffusion_cm2_s"] * scale
        )


def test_quadratic_can_have_high_r_squared_without_being_diffusion():
    d = fit_msd([1, 2, 3, 4], [1, 4, 9, 16], params())
    assert d["r_squared"] > 0.96
    assert d["log_log_exponent"] == pytest.approx(2)
    assert d["residual_rmse"] > 0
    assert d["qualification"] == "not_evaluated"


@pytest.mark.parametrize(
    "changes",
    [
        {"dimensions": True},
        {"dimensions": 2.0},
        {"time_unit": "unknown"},
        {"msd_unit": "nm"},
        {"fit_start": True},
        {"fit_end": float("nan")},
        {"fit_end": 1},
    ],
)
def test_parameters_are_explicit_strict_and_finite(changes):
    with pytest.raises(ValueError):
        params(**changes)


@pytest.mark.parametrize(
    "time,msd,reason",
    [
        ([1, 2], [6, 12], "too_few_fit_points"),
        ([1, 1, 3, 4], [6, 12, 18, 24], "time_not_strictly_increasing"),
        ([1, 2, 3, 4], [6, -1, 18, 24], "invalid_msd_values"),
        ([True, 2, 3, 4], [6, 12, 18, 24], "invalid_msd_values"),
        (["1", 2, 3, 4], [6, 12, 18, 24], "invalid_msd_values"),
        ([1, 2, 3, 4], [6, float("inf"), 18, 24], "invalid_msd_values"),
        ([2, 3, 4, 5], [12, 18, 24, 30], "fit_window_outside_data"),
        ([1, 2, 3, 4], [4, 3, 2, 1], "negative_msd_slope"),
    ],
)
def test_unavailable_is_explicit_and_json_safe(time, msd, reason):
    d = fit_msd(time, msd, params())
    assert d["status"] == "unavailable" and d["reason"] == reason
    assert "candidate_diffusion_cm2_s" not in d
    json.dumps(d, allow_nan=False)


def test_zero_msd_keeps_valid_zero_slope_but_no_log_fit():
    d = fit_msd([1, 2, 3, 4], [0, 0, 0, 0], params())
    assert d["candidate_diffusion_cm2_s"] == 0
    assert d["r_squared"] is None and d["log_log_exponent"] is None


def parse(tmp_path, n=25001):
    time = np.arange(n) / 1000
    values = 6 * time + np.sin(time * 30) / 3
    path = tmp_path / "msd.xvg"
    path.write_text(
        '@ xaxis label "tau (ps)"\n@ yaxis label "MSD (nm^2)"\n@ s0 legend "D[System] = -nan (+/- 0)"\n'
        + "\n".join(f"{x:.12g} {y:.12g}" for x, y in zip(time, values, strict=True))
    )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    bundle = ArtifactBundle(
        run_id="test.msd",
        artifacts=[
            ArtifactReceipt(
                artifact_id="sha256:" + digest,
                uri=str(path),
                sha256=digest,
                byte_size=path.stat().st_size,
                media_type="text/plain",
                role="analysis",
            )
        ],
    )
    p = params(fit_start=0, fit_end=time[-1])
    file = parse_md_artifacts(bundle, include_plot_data=True, msd_fit_parameters=p).data["files"][0]
    return file, time, values


def test_parser_fits_every_raw_row_not_display_representatives(tmp_path):
    file, time, values = parse(tmp_path)
    assert file["plot_data"]["sampled"]
    d = file["msd_fit_diagnostics"]
    assert d["source_sha256"] == file["source_sha256"]
    assert d["fit_count"] == len(time)
    assert d["slope"] == pytest.approx(np.polyfit(time, values, 1)[0])
    assert len(d["residual_points"]) <= 512
    assert d["native_fit"]["status"] == "nonfinite"
    assert len(d["fit_line"]) == 2


def test_raw_limit_declines_diagnostics_but_keeps_curve(tmp_path, monkeypatch):
    import chem_compute_md.local_output as output

    monkeypatch.setattr(output, "_MAX_SAMPLING_ROWS", 100)
    file, _, _ = parse(tmp_path, 101)
    assert file["msd_fit_diagnostics"]["reason"] == "raw_statistics_limit_exceeded"
    assert file["plot_data"]["series"]
