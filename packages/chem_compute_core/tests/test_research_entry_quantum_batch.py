from __future__ import annotations

from copy import deepcopy

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_campaign.autonomous_orchestration import (
    build_autonomous_research_plan,
)
from chem_compute_ops.research_plan_store import ResearchPlanStore
from test_research_entry_quantum import quantum_request

pytest_plugins = ["test_research_entry_recovery"]


def batch_request(tmp_path, engine="gaussian", **overrides):
    materials = (
        [f"case-{index}/h2.gjf" for index in range(1, 4)]
        if engine == "gaussian"
        else ["cu.vasp", "ag.vasp", "au.vasp"]
    )
    return quantum_request(engine, tmp_path, **overrides).model_copy(
        update={
            "materials": materials,
            "available_resources": {
                **quantum_request(engine, tmp_path, **overrides).available_resources,
                "material_settings": {
                    material: {
                        "remote_workdir": f"/isolated/case-{index}",
                        "parameters": {"case": [index]},
                        "artifact_names": ["h2.log"] if engine == "gaussian" else ["OUTCAR"],
                        **({"gaussian_log_name": "h2.log"} if engine == "gaussian" else {}),
                    }
                    for index, material in enumerate(materials, 1)
                },
            },
        }
    )


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_material_settings_generate_isolated_schema_valid_tasks(tmp_path, engine):
    request = batch_request(tmp_path, engine)
    before = deepcopy(request.model_dump())
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready", plan.needs_information
    assert len(plan.steps) == 15
    assert [step.step_id for step in plan.steps[:3]] == ["prepare-1", "prepare-2", "prepare-3"]
    server = load_chem_mcp_server()
    tools = server.build_tools("compute")
    for step in plan.steps:
        assert not server.validate_mcp_arguments(
            tools[step.tool_name].input_schema, step.arguments
        ), step.step_id
        assert "material_settings" not in step.arguments
    prepares = plan.steps[:3]
    assert [step.arguments["remote_workdir"] for step in prepares] == [
        f"/isolated/case-{i}" for i in range(1, 4)
    ]
    assert [step.arguments["parameters"] for step in prepares] == [
        {"case": [i]} for i in range(1, 4)
    ]
    if engine == "gaussian":
        assert all(step.arguments["input_file"] == "h2.gjf" for step in prepares)
    for step in plan.steps[3:]:
        assert "remote_workdir" not in step.arguments
        assert "remote_root" not in step.arguments
    prepares[0].arguments["parameters"]["case"][0] = 999
    prepares[0].arguments["resources"]["nodes"] = 99
    assert prepares[1].arguments["resources"]["nodes"] == 1
    assert request.model_dump() == before


@pytest.mark.parametrize("concurrency", [1, 2])
def test_quantum_submit_slots_require_predecessor_terminal_observation(tmp_path, concurrency):
    plan = build_autonomous_research_plan(batch_request(tmp_path, max_concurrent_tasks=concurrency))
    assert plan.planning_status == "ready", plan.needs_information
    submits = [step for step in plan.steps if step.stage_kind == "submit"]
    for index, step in enumerate(submits):
        assert step.depends_on == [f"prepare-{index + 1}"]
        assert step.after_terminal == (
            [] if index < concurrency else [f"monitor-{index + 1 - concurrency}"]
        )


@pytest.mark.parametrize("directory", ["tasks", "collected", "gaussian"])
def test_explicit_directory_cannot_overlap_another_task_default(tmp_path, directory):
    request = batch_request(tmp_path, task_id="batch")
    request.available_resources["material_settings"][request.materials[1]]["workdir"] = (
        f".chem-compute/{directory}/batch-1/child"
    )
    plan = build_autonomous_research_plan(request)
    assert plan.steps == []
    assert "quantum_independent_local_dirs_required" in plan.needs_information


@pytest.mark.parametrize("material", ["../a/h2.gjf", "/a/h2.gjf", "a/./h2.gjf", "a/h2.gjf/"])
def test_gaussian_material_handles_cannot_hide_noncanonical_paths(tmp_path, material):
    request = batch_request(tmp_path)
    old = request.materials[0]
    request.materials[0] = material
    request.available_resources["material_settings"][material] = request.available_resources[
        "material_settings"
    ].pop(old)
    plan = build_autonomous_research_plan(request)
    assert plan.steps == []
    assert "quantum_gaussian_material_handle_invalid" in plan.needs_information


def test_branch_nested_settings_replace_shared_values_and_run_ids_are_independent(tmp_path):
    request = batch_request(tmp_path, run_id="validation", parameters={"shared": 1})
    plan = build_autonomous_research_plan(request)
    assert plan.planning_status == "ready"
    for index in range(1, 4):
        branch = [step for step in plan.steps if step.step_id.endswith(f"-{index}")]
        assert all(step.arguments["run_id"] == f"validation-{index}" for step in branch)
        assert branch[0].arguments["parameters"] == {"case": [index]}


def test_vasp_generated_input_bundles_cannot_share_a_write_directory(tmp_path):
    request = batch_request(tmp_path, "vasp", input_bundle_arguments={"workdir": "shared"})
    plan = build_autonomous_research_plan(request)
    assert plan.steps == []
    assert "quantum_independent_local_dirs_required" in plan.needs_information


@pytest.mark.parametrize(
    "mutation,code",
    [
        ("missing", "quantum_material_settings_keys_mismatch"),
        ("extra", "quantum_material_settings_keys_mismatch"),
        ("not_mapping", "quantum_material_settings_invalid"),
        ("bad_branch", "quantum_material_settings_invalid"),
        ("target", "quantum_material_setting_not_allowed:target"),
        ("root", "quantum_material_setting_not_allowed:remote_root"),
        ("engine", "quantum_material_setting_not_allowed:engine"),
        ("execute", "quantum_material_setting_not_allowed:execute"),
        ("unknown", "quantum_material_setting_not_allowed:moduel"),
        ("duplicate", "quantum_independent_workdirs_required"),
        ("nested", "quantum_independent_workdirs_required"),
        ("escape", "quantum_remote_workdir_outside_root"),
        ("traversal", "quantum_remote_workdir_invalid"),
        ("local_duplicate", "quantum_independent_local_dirs_required"),
        ("collect_duplicate", "quantum_independent_local_dirs_required"),
        ("bad_limit", "quantum_max_concurrent_tasks_invalid"),
    ],
)
def test_invalid_branch_scope_stops_before_any_tool(tmp_path, mutation, code):
    request = batch_request(tmp_path)
    scope = deepcopy(request.available_resources)
    settings = scope["material_settings"]
    first, second, _ = request.materials
    if mutation == "missing":
        del settings[first]
    elif mutation == "extra":
        settings["unused.gjf"] = {}
    elif mutation == "not_mapping":
        scope["material_settings"] = []
    elif mutation == "bad_branch":
        settings[first] = "bad"
    elif mutation in {"target", "root", "engine", "execute", "unknown"}:
        key = {"root": "remote_root", "unknown": "moduel"}.get(mutation, mutation)
        settings[first][key] = "bad"
    elif mutation == "duplicate":
        settings[second]["remote_workdir"] = "/isolated/case-1/"
    elif mutation == "nested":
        settings[second]["remote_workdir"] = "/isolated/case-1/child"
    elif mutation == "escape":
        settings[first]["remote_workdir"] = "/another/project"
    elif mutation == "traversal":
        settings[first]["remote_workdir"] = "/isolated/a/../case-1"
    elif mutation in {"local_duplicate", "collect_duplicate"}:
        field = "workdir" if mutation == "local_duplicate" else "local_dir"
        settings[first][field] = settings[second][field] = "shared"
    elif mutation == "bad_limit":
        scope["max_concurrent_tasks"] = True
    request = request.model_copy(update={"available_resources": scope})
    plan = build_autonomous_research_plan(request)
    assert plan.steps == []
    assert plan.planning_status == "needs_information"
    assert code in plan.needs_information


def test_quantum_pending_branch_settings_survive_redacted_plan_and_continue(entry):
    server, _args, calls, states, store = entry
    request = batch_request(store.project_root)
    values = {**request.model_dump(exclude={"execute_requested"}), "execute": True}
    first = server.chem_compute_research_orchestrate(values)
    assert first["status"] == "waiting", first.get("blockers")
    assert [stage for stage, _ in calls] == ["prepare"] * 3 + ["submit", "monitor"]
    saved = ResearchPlanStore(store.project_root).read(first["plan_id"])
    assert set(saved["redacted_step_ids"]) == {"prepare-1", "prepare-2", "prepare-3"}
    calls.clear()
    states["monitor"] = "completed"
    final = server.chem_compute_research_continue(
        {
            "project_root": str(store.project_root),
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
        }
    )
    assert final["status"] == "completed", final.get("blockers")
    assert [stage for stage, _ in calls].count("submit") == 2
    assert [stage for stage, _ in calls].count("collect") == 3
    assert all("[redacted]" not in str(values) for _, values in calls)
    calls.clear()
    assert server.chem_compute_research_orchestrate(values)["status"] == "completed"
    assert calls == []


def test_two_active_slots_resume_without_replaying_their_submissions(entry):
    server, _args, calls, states, store = entry
    request = batch_request(store.project_root, max_concurrent_tasks=2)
    values = {**request.model_dump(exclude={"execute_requested"}), "execute": True}
    first = server.chem_compute_research_orchestrate(values)
    assert first["status"] == "waiting"
    assert [stage for stage, _ in calls].count("submit") == 2
    assert set(first["waiting_stages"]) == {"monitor-1", "monitor-2"}
    calls.clear()
    states["monitor"] = "completed"
    final = server.chem_compute_research_continue(
        {
            "project_root": str(store.project_root),
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
        }
    )
    assert final["status"] == "completed", final.get("blockers")
    assert [stage for stage, _ in calls].count("submit") == 1
    assert [stage for stage, _ in calls].count("collect") == 3


@pytest.mark.parametrize("confirmed", [True, False])
def test_failed_branch_only_releases_slot_after_confirmed_terminal(entry, monkeypatch, confirmed):
    server, _args, calls, _states, store = entry
    request = batch_request(store.project_root, task_id="batch")

    def invoke(_server, name, _tools, arguments, **_kwargs):
        stage = name.rsplit("_", 1)[-1]
        task_id = arguments["task_id"]
        calls.append((stage, task_id))
        failed = stage == "status" and task_id == "batch-1"
        return {
            "call_status": "ok",
            "payload": {
                "status": "failed" if failed else "completed" if stage == "status" else "ok",
                "job_id": "job-" + task_id,
                "scheduler_terminal_confirmed": confirmed if failed else stage == "status",
            },
        }

    monkeypatch.setattr(load_mcp_module("mcp_research_execution"), "invoke_mcp_tool", invoke)
    values = {**request.model_dump(exclude={"execute_requested"}), "execute": True}
    result = server.chem_compute_research_orchestrate(values)
    assert result["status"] == ("partial_failed" if confirmed else "failed")
    assert ("collect", "batch-1") not in calls
    assert ("submit", "batch-2") in calls if confirmed else ("submit", "batch-2") not in calls
    before = list(calls)
    repeated = server.chem_compute_research_orchestrate(values)
    assert repeated["status"] == (result["status"] if confirmed else "blocked")
    assert calls == before
