from __future__ import annotations

from pathlib import Path

import pytest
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
    invoke = server.invoke_mcp_tool

    def observed(*positional, **kwargs):
        name = positional[1] if len(positional) > 1 else kwargs["requested_tool"]
        if name.startswith("chem_compute_project_"):
            calls.append(name)
        return invoke(*positional, **kwargs)

    monkeypatch.setattr(server, "invoke_mcp_tool", observed)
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
