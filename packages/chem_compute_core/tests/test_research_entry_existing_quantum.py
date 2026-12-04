from __future__ import annotations

from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import write_completed_vasp_task
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    build_autonomous_research_plan,
)
from chem_compute_ops.research_plan_store import ResearchPlanStore

pytest_plugins = ["test_daily_project_flow"]


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
@pytest.mark.parametrize("remote", [False, True])
def test_existing_output_call_matches_public_schema(project, engine, remote):
    server, args, _ = project
    source = (
        {
            "remote_workdir": "/isolated/results",
            "target": "test-cluster",
            "artifact_names": ["OUTCAR"],
            "gaussian_log_name": "input.log",
        }
        if remote
        else {"vasp_output_dir": "results"}
        if engine == "vasp"
        else {"log_path": "input.log"}
    )
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question=f"Analyze existing {engine} output",
            available_resources={
                "project_root": args["project_root"],
                "backend": "remote" if remote else "local",
                **source,
            },
        )
    )
    assert plan.planning_status == "ready", plan.needs_information
    spec = server.build_tools("compute")["chem_compute_project_analyze"]
    assert not server.validate_mcp_arguments(spec.input_schema, plan.steps[0].arguments)


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_existing_local_output_runs_actual_parser_then_reopens_completed_plan(
    project, engine, monkeypatch
):
    server, args, _ = project
    root = Path(args["project_root"])
    if engine == "vasp":
        source = root / "outputs"
        write_completed_vasp_task(source, task_family="static", logical_task_id="existing")
        inputs = {"vasp_output_dir": str(source)}
    else:
        source = root / "input.log"
        source.write_text(
            "#p HF/STO-3G SP\n-----\nCharge = 0 Multiplicity = 1\nSCF Done: E(RHF) = -1.117 A.U.\nNormal termination of Gaussian 16\n"
        )
        inputs = {"log_path": str(source)}
    values = {
        "research_question": f"Analyze existing {engine} output",
        "available_resources": {
            "project_root": str(root),
            "task_id": "existing",
            "backend": "local",
            **inputs,
        },
        "execute": True,
    }
    calls = []
    invoke = load_mcp_module("mcp_research_execution").invoke_mcp_tool

    def observed(*positional, **kwargs):
        name = positional[1] if len(positional) > 1 else kwargs["requested_tool"]
        if name.startswith("chem_compute_project_"):
            calls.append(name)
        return invoke(*positional, **kwargs)

    monkeypatch.setattr(load_mcp_module("mcp_research_execution"), "invoke_mcp_tool", observed)
    first = server.chem_compute_research_orchestrate(values)
    assert first["status"] == "completed", first
    assert calls == ["chem_compute_project_analyze"]
    result = first["completed_steps"][0]["result"]
    assert result["analysis_id"]
    assert result["analysis_result"]
    assert result["output_identity"]
    assert first["publication_ready"] is False
    saved = ResearchPlanStore(root).read(first["plan_id"])
    assert saved["latest_receipt"]["status"] == "completed"
    again = server.chem_compute_research_orchestrate(values)
    assert again["status"] == "completed"
    assert again["side_effects_executed"] is False
    assert again["completed_steps"][0]["result"]["analysis_id"] == result["analysis_id"]
    assert calls == ["chem_compute_project_analyze"]


def test_joint_view_retains_ionic_and_dos_results_in_one_bound_analysis(project, monkeypatch):
    """DOS is a fixture oracle here; OSZICAR, facade, authority and projection are real code."""
    import hashlib
    import json

    server, args, _ = project
    root = Path(args["project_root"])
    source = root / "outputs"
    write_completed_vasp_task(source, task_family="static", logical_task_id="joint")
    (source / "OSZICAR").write_text(
        " 1 F= -10.1 E0= -10.0 d E = -0.1\n 2 F= -10.05 E0= -9.95 d E = 0.05\n"
    )
    (source / "vasprun.xml").write_text("<fixture-oracle/>")
    original_delegate = load_mcp_module("mcp_project_results").lifecycle_delegate_tool
    delegated = []

    def oracle(*, server: str, tool: str, arguments):
        delegated.append(tool)
        if tool != "vasp_parse_dos":
            return original_delegate(server=server, tool=tool, arguments=arguments)
        return {
            "status": "ok",
            "result": {
                "plot_data": {
                    "schema_version": "chem.compute.vasp.dos-plot.v1",
                    "source_sha256": arguments["source_sha256"],
                    "projection": "total",
                    "elements": [],
                    "energy_reference": "E-E_F",
                    "fermi_energy_ev": 0.0,
                    "x_axis_unit": "eV",
                    "y_axis_unit": "states/eV/cell",
                    "series": [{"label": "fixture DOS", "points": [[-1.0, 1.0], [1.0, 2.0]]}],
                }
            },
        }

    monkeypatch.setattr(load_mcp_module("mcp_project_results"), "lifecycle_delegate_tool", oracle)
    values = {
        "research_question": "Check convergence and plot DOS from existing VASP output",
        "available_resources": {
            "project_root": str(root),
            "task_id": "joint",
            "backend": "local",
            "vasp_output_dir": str(source),
        },
        "execute": True,
    }
    req = AutonomousResearchRequest(
        research_question=values["research_question"],
        available_resources=values["available_resources"],
        execute_requested=True,
    )
    plan = build_autonomous_research_plan(req)
    spec = server.build_tools("compute")["chem_compute_project_analyze"]
    assert not server.validate_mcp_arguments(spec.input_schema, plan.steps[0].arguments)
    first = server.chem_compute_research_orchestrate(values)
    assert first["status"] == "completed", first
    assert len(first["completed_steps"]) == 1
    response = first["completed_steps"][0]["result"]
    assert response["analysis_result"]["convergence"]
    assert response["analysis_result"]["plot_data"]
    digest = hashlib.sha256((source / "OSZICAR").read_bytes()).hexdigest()
    assert response["output_identity"]["OSZICAR"]["sha256"] == digest
    projection = json.loads((root / ".chem-compute/workbench/projection.json").read_text())
    assert {f["figure_type"] for f in projection["figures"]} >= {"dos", "convergence_curve"}
    assert all(f["analysis_id"] == response["analysis_id"] for f in projection["figures"])
    before = list(delegated)
    again = server.chem_compute_research_orchestrate(values)
    assert again["status"] == "completed" and again["side_effects_executed"] is False
    assert again["completed_steps"][0]["result"]["analysis_id"] == response["analysis_id"]
    assert delegated == before and before.count("vasp_parse_dos") == 1
    assert first["publication_ready"] is False
