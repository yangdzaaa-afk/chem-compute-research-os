import hashlib
import json

import numpy as np
import pytest
from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt
from chem_compute_md.local_output import parse_md_artifacts


def parse(tmp_path, values, times=None):
    times = np.arange(len(values)) * 0.5 if times is None else times
    text = '@ xaxis label "Time (ps)"\n@ yaxis label "Energy (kJ/mol)"\n@ s0 legend "Potential"\n'
    text += "\n".join(f"{x:.12g} {y:.12g}" for x, y in zip(times, values, strict=True)) + "\n"
    path = tmp_path / "energy.xvg"
    path.write_text(text)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    source = ArtifactBundle(
        run_id="test.energy",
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
    return parse_md_artifacts(
        source, include_plot_data=True, include_sampling_diagnostics=True
    ).data["files"][0]


def test_independent_samples_and_block_oracle(tmp_path):
    values = np.random.default_rng(718).normal(7, 2, 32771)
    file = parse(tmp_path, values)
    diag = file["sampling_diagnostics"]
    s = diag["series"][0]
    assert diag["profile_id"] == "gromacs.energy.sampling-diagnostics.v1"
    assert diag["source_sha256"] == file["source_sha256"]
    assert diag["sample_count"] == len(values)
    assert diag["time_step"] == 0.5
    assert diag["equilibration_discarded"] == 0
    assert diag["qualification"] == "not_evaluated"
    assert s["status"] == "estimated"
    assert s["mean"] == pytest.approx(np.mean(values))
    assert s["sample_sd"] == pytest.approx(np.std(values, ddof=1))
    assert 1 <= s["statistical_inefficiency"] < 1.4
    assert s["effective_sample_count"] == pytest.approx(len(values) / s["statistical_inefficiency"])
    assert s["correlated_sem"] == pytest.approx(s["sample_sd"] / s["effective_sample_count"] ** 0.5)
    block = next(b for b in s["blocks"] if b["block_size"] == 8)
    means = values[: len(values) // 8 * 8].reshape(-1, 8).mean(axis=1)
    assert block["discarded_tail_count"] == 3
    assert block["mean"] == pytest.approx(means.mean())
    assert block["sem"] == pytest.approx(means.std(ddof=1) / np.sqrt(len(means)))
    assert block["conditional_ci95"][0] < block["mean"] < block["conditional_ci95"][1]
    assert "stationarity_not_tested" in diag["limitations"]
    json.dumps(diag, allow_nan=False)


def test_correlated_ar1_reduces_effective_samples(tmp_path):
    rho = 0.9
    noise = np.random.default_rng(891).normal(size=60000)
    values = np.empty_like(noise)
    values[0] = noise[0] / np.sqrt(1 - rho**2)
    for i in range(1, len(values)):
        values[i] = rho * values[i - 1] + noise[i]
    s = parse(tmp_path, values)["sampling_diagnostics"]["series"][0]
    assert s["statistical_inefficiency"] == pytest.approx((1 + rho) / (1 - rho), rel=0.25)
    assert s["effective_sample_count"] < len(values) / 10
    assert s["correlated_sem"] > s["sample_sd"] / np.sqrt(len(values)) * 3


def test_statistics_use_full_raw_series_not_display_points(tmp_path):
    values = np.random.default_rng(19).exponential(size=25001)
    file = parse(tmp_path, values)
    assert file["plot_data"]["sampled"]
    s = file["sampling_diagnostics"]["series"][0]
    assert s["mean"] == pytest.approx(values.mean())
    displayed = np.mean([p[1] for p in file["plot_data"]["series"][0]["points"]])
    assert abs(displayed - s["mean"]) > 0.01


@pytest.mark.parametrize(
    "values,reason",
    [
        (np.ones(64), "constant_series"),
        (np.arange(11), "too_few_samples"),
        (np.tile([1e300, -1e300], 32), "numerical_estimate_failed"),
    ],
)
def test_nonestimable_does_not_invent_effective_samples(tmp_path, values, reason):
    file = parse(tmp_path, values)
    d = file["sampling_diagnostics"]
    target = d["series"][0] if d["series"] else d
    assert target["status"] == "unavailable"
    assert target["reason"] == reason
    assert "effective_sample_count" not in target
    assert file["plot_data"]["series"][0]["points"]
    json.dumps(d, allow_nan=False)


@pytest.mark.parametrize("last", [30.0, 32.5, 29.0])
def test_irregular_repeated_or_reversed_times_not_resampled(tmp_path, last):
    times = np.arange(32, dtype=float)
    times[-1] = last
    d = parse(tmp_path, np.arange(32), times)["sampling_diagnostics"]
    assert d["reason"] == "time_grid_not_uniform_increasing"
    assert d["series"] == []


def test_resource_bound_keeps_plot_and_never_statistics_on_prefix(tmp_path, monkeypatch):
    import chem_compute_md.local_output as parser

    monkeypatch.setattr(parser, "_MAX_SAMPLING_ROWS", 40)
    file = parse(tmp_path, np.arange(64))
    assert file["sampling_diagnostics"]["reason"] == "raw_statistics_limit_exceeded"
    assert file["sampling_diagnostics"]["sample_count"] == 64
    assert file["plot_data"]["row_count"] == 64
    assert file["sampling_diagnostics"]["series"] == []


def test_missing_dependency_preserves_curve_and_explains_extra(tmp_path, monkeypatch):
    import builtins

    original = builtins.__import__

    def intercept(name, *args, **kwargs):
        if name.startswith("pymbar"):
            raise ImportError("test absent")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", intercept)
    file = parse(tmp_path, np.arange(64))
    assert file["sampling_diagnostics"]["reason"] == "sampling_dependencies_unavailable"
    assert "chem-compute-md[sampling]" in file["sampling_diagnostics"]["dependency_hint"]
    assert file["plot_data"]["series"][0]["points"]


def test_total_scalar_limit_is_independent_of_row_limit(tmp_path, monkeypatch):
    import chem_compute_md.local_output as parser

    monkeypatch.setattr(parser, "MAX_SCALARS", 100)
    file = parse(tmp_path, np.arange(64))
    assert file["sampling_diagnostics"]["reason"] == "raw_statistics_limit_exceeded"
    assert file["plot_data"]["row_count"] == 64


def test_last_block_interval_uses_retained_samples_and_student_t(tmp_path):
    values = np.random.default_rng(94).normal(size=131)
    item = parse(tmp_path, values)["sampling_diagnostics"]["series"][0]
    block = item["blocks"][-1]
    assert block["block_size"] == 32 and block["block_count"] == 4
    assert block["discarded_tail_count"] == 3
    means = values[:128].reshape(4, 32).mean(axis=1)
    width = 3.182446305284263 * means.std(ddof=1) / 2
    assert block["conditional_ci95"] == pytest.approx([means.mean() - width, means.mean() + width])
