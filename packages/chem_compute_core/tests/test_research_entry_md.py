from __future__ import annotations

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    build_autonomous_research_plan,
)
from chem_compute_core.runtime_support import REMOTE_DEFAULT_TARGET

from chem_compute_md import daily_runtime


@pytest.fixture
def md_entry(tmp_path, monkeypatch):
    server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    calls = []
    server.load_server_module("md-engine")
    engine = daily_runtime

    def no_remote(**_kwargs):
        pytest.fail("prepare preview must not access the cluster")

    monkeypatch.setattr(engine, "run_remote_process", no_remote)

    def delegate(**kwargs):
        calls.append(kwargs)
        result = getattr(engine, kwargs["tool"])(kwargs["arguments"])
        return {"result": result}

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    args = {
        "project_root": str(tmp_path),
        "task_id": "short-md",
        "engine": "md",
        "backend": "remote",
        "target": REMOTE_DEFAULT_TARGET,
        "remote_workdir": engine.REMOTE_PROJECT_ROOT + "/md/prepared-input",
        "tpr_path": "short.tpr",
        "resources": {"nodes": 1, "cpus_per_task": 1, "walltime": "00:01:00"},
        "execute": True,
    }
    return server, args, calls, engine


def test_daily_prepare_validates_prepared_input_without_research_refs(md_entry):
    server, args, calls, _ = md_entry
    result = server.chem_compute_project_prepare({**args, "execute": False})

    assert result["status"] == "planned", result.get("blockers")
    assert result["execution_performed"] is False
    assert calls[0]["tool"] == "md_engine_gromacs_run"
    assert calls[0]["arguments"]["operation"] == "submit"
    assert calls[0]["arguments"]["execute"] is False


def test_daily_prepare_keeps_existing_resource_limits(md_entry):
    server, args, _, _engine = md_entry
    result = server.chem_compute_project_prepare(
        {**args, "resources": {**args["resources"], "nodes": 2}}
    )

    assert result["status"] == "blocked"
    assert any("node" in item for item in result["blockers"])


def test_controlled_prepare_still_requires_scientific_refs(md_entry):
    server, args, calls, _ = md_entry
    result = server.chem_compute_project_prepare(
        {**args, "execution_mode": "controlled", "execute": False}
    )

    assert result["status"] == "blocked"
    assert "md_system_readiness_refs_missing" in result["blockers"]
    assert calls[0]["tool"] == "md_system_preflight"


def test_generated_md_steps_use_the_published_project_tool_schemas(md_entry):
    server, args, _, _engine = md_entry
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Run classical molecular dynamics with GROMACS",
            available_resources={
                **args,
                "module": "GROMACS/test",
                "executable": "gmx_mpi",
                "run_id": "schema-test-run",
                "timeout_seconds": 60,
                "analysis_kind": "energy",
                "analysis_source_path": "short.edr",
                "analysis_output_name": "potential.xvg",
                "analysis_selection": "Potential",
            },
        )
    )
    assert plan.planning_status == "ready"
    tools = server.build_tools("compute")
    for step in plan.steps:
        assert not server.validate_mcp_arguments(tools[step.tool_name].input_schema, step.arguments)


@pytest.mark.parametrize(
    ("state", "observed", "terminal"),
    [("RUNNING", "running", False), ("COMPLETED", "completed", True), ("TIMEOUT", "failed", True)],
)
def test_project_status_preserves_md_scheduler_evidence(
    md_entry, monkeypatch, state, observed, terminal
):
    server, args, _, engine = md_entry
    monkeypatch.setattr(
        engine,
        "run_remote_process",
        lambda **_: {
            "status": "completed",
            "stdout": f"123|{state}|0:0|00:00:01|cn1\n",
            "stderr": "",
            "exit_code": 0,
        },
    )
    result = server.chem_compute_project_status({
        key: value for key, value in {**args, "job_ids": ["123"]}.items() if key != "execute"
    })
    assert result["status"] == observed
    assert result["job_id"] == "123"
    assert result["observed_at"]
    assert result["details"]["scheduler"]["status"] == observed
    assert result["scheduler_terminal_confirmed"] is terminal
    if observed == "failed":
        assert result["details"]["failure_diagnosis"]["job_id"] == "123"
        assert (
            result["details"]["failure_diagnosis"]["observations"][0]["code"]
            == "scheduler_time_limit"
        )
    import json
    from pathlib import Path

    path = Path(args["project_root"]) / ".chem-compute" / "workbench" / "projection.json"
    task = json.loads(path.read_text())["tasks"][0]
    assert task["status"] == observed
    if observed == "failed":
        assert "时间上限" in str(task["stages"][-1]["result_note"])
