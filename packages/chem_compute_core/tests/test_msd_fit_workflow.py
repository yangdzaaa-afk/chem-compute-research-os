"""Verified MSD diagnostics flow to identity, fixed figures and reports."""

import hashlib
import json

import pytest
from _mcp_router_helpers import load_mcp_module
from chem_compute_md.msd_profile import GromacsMsdParameters
from chem_compute_ops.workbench_projection import record_project_operation_result
from test_output_identity import manifest

pytest_plugins = ["test_daily_project_flow"]


def fitted_result(tmp_path, end=0.05):
    path = tmp_path / "msd.xvg"
    path.write_text(
        '@ title "Mean Squared Displacement"\n@ xaxis label "tau (ps)"\n@ yaxis label "MSD (nm^2)"\n@ s0 legend "D[System] = -nan (+/- 0.00)"\n'
        + "\n".join(f"{i / 100} {i * i * 2.7e-6}" for i in range(7))
    )
    method = GromacsMsdParameters(
        analysis_selection="System",
        analysis_start_ps=0,
        analysis_end_ps=0.1,
        msd_restart_ps=0.01,
        msd_max_lag_ps=0.06,
        msd_fit_start_ps=0.01,
        msd_fit_end_ps=end,
    ).observation()
    return load_mcp_module("mcp_project_analysis")._project_facade_gromacs_plot_result(
        {
            "analysis_kind": "msd",
            "selection": "System",
            "msd_parameters": method,
            "gromacs_version": "2025.4-conda_forge",
            "msd_fit_diagnostics": {"status": "invented"},
        },
        collection=manifest(path),
    )


def test_fit_source_parameters_and_versions_bound(tmp_path):
    result = fitted_result(tmp_path)
    d = result["msd_fit_diagnostics"]
    assert d["source_sha256"] == result["output_identity"]["msd.xvg"]["sha256"]
    assert d["fit_count"] == 5 and d["log_log_exponent"] == pytest.approx(2)
    assert d["native_fit"]["status"] == "nonfinite"
    assert d["software_versions"]["scipy"]
    expected = hashlib.sha256(json.dumps(d, sort_keys=True, allow_nan=False).encode()).hexdigest()
    assert result["parser_parameters"]["msd_fit_diagnostics_sha256"] == expected


def test_fixed_figures_show_fit_residual_and_log_log_without_claim(tmp_path):
    result = fitted_result(tmp_path)
    (tmp_path / "project").mkdir()
    path = record_project_operation_result(
        project_root=tmp_path / "project",
        task_id="msd",
        engine="md",
        action="analyze",
        result={"status": "ok", "analysis_result": result},
    )
    view = json.loads(path.read_text())
    assert len(view["figures"]) == 3
    curve = next(f for f in view["figures"] if "Mean Squared" in f["title"])
    assert len(curve["series"]) == 2
    assert any("残差" in f["title"] for f in view["figures"])
    assert any("log-log" in f["title"] for f in view["figures"])
    assert all(
        f["source_ref"]["ref_id"] == "sha256:" + result["msd_fit_diagnostics"]["source_sha256"]
        for f in view["figures"]
    )
    findings = " ".join(view["tasks"][0]["stages"][0]["result_note"]["findings"])
    for text in ("候选", "cm²/s", "残差", "幂指数", "原生", "非有限", "置信区间"):
        assert text in findings
    assert view["qualification_ceiling"] == "not_qualified"


def test_wrong_fit_source_never_draws_overlay(tmp_path):
    result = fitted_result(tmp_path)
    result["msd_fit_diagnostics"]["source_sha256"] = "b" * 64
    (tmp_path / "project").mkdir()
    path = record_project_operation_result(
        project_root=tmp_path / "project",
        task_id="msd",
        engine="md",
        action="analyze",
        result={"status": "ok", "analysis_result": result},
    )
    view = json.loads(path.read_text())
    assert len(view["figures"]) == 1 and len(view["figures"][0]["series"]) == 1


def test_fit_window_changes_persistent_analysis_identity(project, tmp_path):
    from project_tasks import latest_task, read_task_authority, save_task_event

    _, args, _ = project
    ids = []
    for end in (0.05, 0.04):
        result = fitted_result(tmp_path, end)
        save_task_event(
            args, action="analyze", result={"status": "ok", **result, "analysis_result": result}
        )
        record = latest_task(args)
        ids.append(record["analysis_id"])
        assert (
            read_task_authority(args)["payload"]["parser_parameters"]["msd_fit_diagnostics_sha256"]
            == result["parser_parameters"]["msd_fit_diagnostics_sha256"]
        )
    assert len(set(ids)) == 2
