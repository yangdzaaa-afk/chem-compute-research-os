"""Verified-output statistics reach identity, persistent authority and fixed figures."""

import hashlib
import json

import numpy as np
import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from test_output_identity import manifest

pytest_plugins = ["test_daily_project_flow"]


def test_existing_energy_default_plan_matches_project_schema_without_tpr(tmp_path):
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        build_autonomous_research_plan,
    )

    server = load_chem_mcp_server()
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Analyze energy from existing GROMACS output",
            available_resources={
                "project_root": str(tmp_path),
                "target": "test-cluster",
                "remote_workdir": "/remote/md",
                "resources": {"cpus_per_task": 1, "walltime": "00:01:00"},
                "analysis_kind": "energy",
                "analysis_source_path": "short.edr",
                "analysis_output_name": "energy.xvg",
                "analysis_selection": "Potential",
            },
        )
    )
    assert plan.planning_status == "ready", plan.needs_information
    (step,) = plan.steps
    schema = server.build_tools("compute")[step.tool_name].input_schema
    assert not server.validate_mcp_arguments(schema, step.arguments)
    assert "tpr_path" not in step.arguments


def energy_result(tmp_path, kind="energy"):
    path = tmp_path / "energy.xvg"
    values = np.random.default_rng(812).normal(-11, 1, 257)
    path.write_text(
        '@ title "Potential energy"\n@ xaxis label "Time (ps)"\n@ yaxis label "Energy (kJ/mol)"\n@ s0 legend "Potential"\n'
        + "\n".join(f"{i / 2} {v:.12g}" for i, v in enumerate(values))
        + "\n"
    )
    result = load_mcp_module('mcp_project_analysis')._project_facade_gromacs_plot_result(
        {
            "analysis_kind": kind,
            "selection": "Potential",
            "parser_parameters": {"method": "gmx energy"},
        },
        collection=manifest(path),
    )
    return result


def test_energy_diagnostics_bound_to_verified_source_and_parameters(tmp_path):
    result = energy_result(tmp_path)
    d = result["sampling_diagnostics"]
    assert d["status"] == "estimated"
    assert d["source_sha256"] == result["output_identity"]["energy.xvg"]["sha256"]
    assert result["parser_parameters"]["method"] == "gmx energy"
    assert result["parser_parameters"]["sampling_diagnostics"]["software_versions"]["pymbar"]
    expected = hashlib.sha256(json.dumps(d, sort_keys=True, allow_nan=False).encode()).hexdigest()
    assert result["parser_parameters"]["sampling_diagnostics_sha256"] == expected


@pytest.mark.parametrize("kind", ["rdf", "msd"])
def test_nonstationary_or_distance_analysis_does_not_get_time_statistics(tmp_path, kind):
    result = energy_result(tmp_path, kind)
    assert "sampling_diagnostics" not in result
    assert "sampling_diagnostics" not in result["parser_parameters"]
    assert result["plot_data"]["series"]


def test_diagnostic_version_changes_analysis_identity_and_authority(project, tmp_path, monkeypatch):
    import chem_compute_md.sampling_diagnostics as sampling
    from project_tasks import latest_task, read_task_authority, save_task_event

    _, args, _ = project
    ids = []
    for profile in ("gromacs.energy.sampling-diagnostics.v1", "test.different.v2"):
        monkeypatch.setattr(sampling, "PROFILE_ID", profile)
        result = energy_result(tmp_path)
        payload = {"status": "ok", **result, "analysis_result": result}
        save_task_event(args, action="analyze", result=payload)
        record = latest_task(args)
        ids.append(record["analysis_id"])
        assert record["calculation_id"] is None
        authority = read_task_authority(args)["payload"]
        assert authority["analysis_id"] == record["analysis_id"]
        assert authority["parser_parameters"]["sampling_diagnostics"]["profile_id"] == profile
    assert len(set(ids)) == 2


def test_workbench_has_conditioned_interval_bars_notes_and_source(tmp_path):
    from chem_compute_ops.workbench_projection import record_project_operation_result

    result = energy_result(tmp_path)
    (tmp_path / "project").mkdir()
    (tmp_path / "other").mkdir()
    path = record_project_operation_result(
        project_root=tmp_path / "project",
        task_id="energy",
        engine="md",
        action="analyze",
        result={"status": "ok", "analysis_result": result},
    )
    projection = json.loads(path.read_text())
    assert len(projection["figures"]) == 3
    figures = [f for f in projection["figures"] if f["figure_type"] == "sampling_diagnostics"]
    assert len(figures) == 2
    mean = next(f for f in figures if "条件95%" in f["title"])
    point = mean["series"][0]["points"][0]
    assert point["error_low"] > 0 and point["error_high"] > 0
    assert "舍弃尾点" in point["label"]
    assert point["x"] == 0
    assert "log₂" in mean["x_axis_label"]
    assert (
        mean["source_ref"]["ref_id"] == "sha256:" + result["sampling_diagnostics"]["source_sha256"]
    )
    findings = [
        finding
        for stage in projection["tasks"][0]["stages"]
        for finding in (stage.get("result_note") or {}).get("findings", [])
    ]
    assert any("估计有效样本" in finding for finding in findings)
    assert any("平稳采样为前提" in finding for finding in findings)
    # A wrong source binding cannot draw statistical confidence for another curve.
    result["sampling_diagnostics"]["source_sha256"] = "b" * 64
    other = record_project_operation_result(
        project_root=tmp_path / "other",
        task_id="energy",
        engine="md",
        action="analyze",
        result={"status": "ok", "analysis_result": result},
    )
    assert len(json.loads(other.read_text())["figures"]) == 1
