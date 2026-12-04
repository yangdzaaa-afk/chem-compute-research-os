from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    AutonomousToolStep,
    build_autonomous_research_plan,
)

pytest_plugins = ["test_daily_project_flow"]


def quantum_request(engine, tmp_path, **overrides):
    scope = {
        "project_root": str(tmp_path),
        "target": "test-cluster",
        "backend": "remote",
        "remote_root": "/isolated",
        "remote_workdir": "/isolated/quantum",
        "module": "VASP/test" if engine == "vasp" else "Gaussian/test",
        "executable": "vasp_std" if engine == "vasp" else "g16",
        "resources": {"nodes": 1, "ntasks": 1, "mem": "1G", "walltime": "00:01:00"},
        "parameters": {"method_ref": "selected-explicitly"},
        "execution_mode": "assist",
        "timeout_seconds": 60,
        **overrides,
    }
    return AutonomousResearchRequest(
        research_question=(
            "Compare adsorption energy on Cu surfaces."
            if engine == "vasp"
            else "Calculate molecular thermochemistry"
        ),
        materials=["cu.vasp" if engine == "vasp" else "h2.gjf"],
        available_resources=scope,
        execute_requested=True,
    )


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_generated_quantum_calls_match_public_schemas_and_keep_declared_scope(engine, tmp_path):
    server = load_chem_mcp_server()
    request = quantum_request(engine, tmp_path)
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready", plan.needs_information
    tools = server.build_tools("compute")
    for step in plan.steps:
        errors = server.validate_mcp_arguments(tools[step.tool_name].input_schema, step.arguments)
        assert not errors, (step.step_id, errors)
    prepare = plan.steps[0].arguments
    for key in ("remote_root", "remote_workdir", "module", "executable", "parameters"):
        assert prepare[key] == request.available_resources[key]
    for step in plan.steps[1:]:
        assert "remote_root" not in step.arguments
        assert "remote_workdir" not in step.arguments


def test_quantum_input_compilation_and_parser_settings_reach_only_their_stage(tmp_path):
    bundle = {"potcar_path": "/private/POTCAR", "incar_overrides": {"ENCUT": 520}}
    request = quantum_request(
        "vasp",
        tmp_path,
        input_bundle_arguments=bundle,
        preflight_arguments={"live_probe": False},
        submit_arguments={"custom": "submission-only"},
        collect_arguments={"custom": "collection-only"},
        analyze_arguments={"custom": "analysis-only"},
        artifact_names=["OUTCAR", "vasprun.xml"],
        parser="vasp",
        analysis_kind="convergence",
    )
    before = deepcopy(request.model_dump())
    plan = build_autonomous_research_plan(request)
    stages = {step.stage_kind: step.arguments for step in plan.steps}
    assert stages["prepare"]["input_bundle_arguments"] == bundle
    assert stages["prepare"]["preflight_arguments"] == {"live_probe": False}
    assert stages["submit"]["submit_arguments"] == {"custom": "submission-only"}
    assert stages["collect"]["artifact_names"] == ["OUTCAR", "vasprun.xml"]
    assert stages["collect"]["collect_arguments"] == {"custom": "collection-only"}
    assert stages["analyze"]["parser"] == "vasp"
    assert stages["analyze"]["analysis_kind"] == "convergence"
    assert stages["analyze"]["analyze_arguments"] == {"custom": "analysis-only"}
    stages["prepare"]["input_bundle_arguments"]["incar_overrides"]["ENCUT"] = 999
    stages["prepare"]["resources"]["nodes"] = 99
    assert request.model_dump() == before
    assert stages["submit"]["resources"]["nodes"] == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("remote_workdir", "/isolated/shared"),
        ("workdir", "/project/shared"),
        ("input_bundle_arguments", {"potcar_path": "/private/POTCAR"}),
        ("remote_input_sources", {"POSCAR": "/isolated/shared/POSCAR"}),
    ],
)
def test_ambiguous_quantum_multi_input_configuration_does_not_generate_calls(
    tmp_path, field, value
):
    request = (
        quantum_request("vasp", tmp_path, remote_workdir="", **{field: value})
        if field != "remote_workdir"
        else quantum_request("vasp", tmp_path, remote_workdir=value)
    )
    request = request.model_copy(update={"materials": ["cu.vasp", "ag.vasp"]})
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "needs_information"
    assert plan.steps == []
    assert any(item.startswith("quantum_") for item in plan.needs_information)


def test_quantum_branches_own_nested_settings_without_mutating_the_request(tmp_path):
    request = quantum_request("vasp", tmp_path, remote_workdir="", parameters={"ENCUT": [520]})
    request = request.model_copy(update={"materials": ["cu.vasp", "ag.vasp"]})
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready"
    prepares = [step for step in plan.steps if step.stage_kind == "prepare"]
    prepares[0].arguments["parameters"]["ENCUT"][0] = 999
    prepares[0].arguments["resources"]["nodes"] = 99
    assert prepares[1].arguments["parameters"]["ENCUT"] == [520]
    assert prepares[1].arguments["resources"]["nodes"] == 1
    assert request.available_resources["parameters"]["ENCUT"] == [520]
    assert plan.resource_scope["parameters"]["ENCUT"] == [520]


def test_explicit_quantum_steps_keep_their_existing_dispatch_contract(tmp_path):
    step = AutonomousToolStep(
        step_id="inspect",
        tool_name="chem_compute_project_status",
        arguments={"task_id": "existing", "execute": False},
    )
    request = quantum_request("vasp", tmp_path).model_copy(
        update={
            "materials": ["cu.vasp", "ag.vasp"],
            "steps": [step],
        }
    )
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready"
    assert plan.steps == [step]


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_generated_quantum_chain_uses_task_authority_after_saved_plan_restart(
    project, monkeypatch, engine
):
    from chem_compute_ops.research_plan_store import ResearchPlanStore
    from project_tasks import hydrate_task
    from servers import authorization, gaussian_daily, vasp_daily

    server, args, _ = project
    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
            "engines": [engine],
            "allowed_operations": ["submit"],
        }
    )
    assert lease["status"] == "ok", lease
    calls = []

    def daily(values):
        calls.append(deepcopy(values))
        assert values["workdir"] == args["remote_workdir"]
        assert values["module"] == "selected/module"
        assert values["parameters"] == {"selected": [1, 2]}
        if values["dry_run"]:
            return {"status": "planned", "can_submit": True, "blockers": []}
        return {"status": "submitted", "can_submit": True, "job_id": "123"}

    monkeypatch.setattr(gaussian_daily, "daily_gaussian_submit", daily)
    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", daily)
    monkeypatch.setattr(
        load_mcp_module("mcp_project_preparation"),
        "_project_facade_vasp_prepare",
        lambda *_args, **_kw: ({"result": {"status": "planned", "can_submit": True}}, {}, None),
    )
    status = {"terminal": False}
    observed = []

    def invoke(_server, name, tools, values, **kwargs):
        step = name.rsplit("_", 1)[-1]
        assert not server.validate_mcp_arguments(tools[name].input_schema, values)
        if step in {"prepare", "submit"}:
            return original(_server, name, tools, values, **kwargs)
        hydrated, record = hydrate_task(values)
        assert record is not None
        assert hydrated["remote_workdir"] == args["remote_workdir"]
        assert hydrated["module"] == "selected/module"
        assert hydrated["parameters"] == {"selected": [1, 2]}
        observed.append(step)
        return {
            "call_status": "ok",
            "payload": {
                "status": ("completed" if status["terminal"] else "running")
                if step == "status"
                else "ok",
                "scheduler_terminal_confirmed": step == "status" and status["terminal"],
            },
        }

    original = load_mcp_module("mcp_research_execution").invoke_mcp_tool
    monkeypatch.setattr(load_mcp_module("mcp_research_execution"), "invoke_mcp_tool", invoke)
    request = quantum_request(
        engine,
        Path(args["project_root"]),
        remote_root=args["remote_root"],
        remote_workdir=args["remote_workdir"],
        resources=args["resources"],
        module="selected/module",
        parameters={"selected": [1, 2]},
        task_id=args["task_id"],
    )
    values = {**request.model_dump(exclude={"execute_requested"}), "execute": True}
    first = server.chem_compute_research_orchestrate(values)
    assert first["status"] == "waiting", first["completed_steps"]
    saved = ResearchPlanStore(args["project_root"]).read(first["plan_id"])
    assert saved["redacted_step_ids"] == ["prepare"]
    calls_before = len(calls)
    assert server.chem_compute_research_orchestrate(values)["status"] == "waiting"
    assert len(calls) == calls_before
    status["terminal"] = True
    final = server.chem_compute_research_continue(
        {
            "project_root": args["project_root"],
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
        }
    )
    assert final["status"] == "completed", final.get("blockers")
    assert observed == ["status", "status", "collect", "analyze"]
    assert len(calls) == calls_before
    assert final["publication_ready"] is False
