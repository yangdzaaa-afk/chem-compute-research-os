from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import _router_authority_context, load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, mcp_request, start_mcp_server


def test_mcp_fixture_payload_keeps_legacy_status_and_adds_stage_response() -> None:
    mcp_server = load_chem_mcp_server()
    handler_payload = {
        "status": "PASS",
        "source_mode": "fixture",
        "execution_completed": True,
        "output_collected": True,
        "output_parsed": True,
        "integrity_passed": True,
        "scientific_qualification_passed": True,
        "evidence_recorded": True,
        "claim_release_allowed": True,
    }
    outcome = {
        "requested_tool": "vasp_parse_fixture",
        "canonical_tool": "vasp_parse_fixture",
        "compatibility_alias_used": False,
        "handler_executed": True,
        "call_status": "ok",
        "result_status": "ok",
        "payload": handler_payload,
        "error": None,
    }

    envelope = mcp_server.mcp_invocation_envelope(outcome, server="vasp")
    direct = mcp_server.mcp_success_call_result(handler_payload).structuredContent

    for payload in (envelope, direct):
        stage = payload["stage_response"]
        assert stage["source_mode"] == "fixture"
        assert stage["output_parsed"] is True
        assert stage["scientific_qualification_passed"] is False
        assert stage["claim_release_allowed"] is False
    assert envelope["status"] == "ok"
    assert envelope["result"]["status"] == "PASS"
    assert direct["status"] == "PASS"


def test_mcp_preview_status_projects_only_plan_created_stage() -> None:
    mcp_server = load_chem_mcp_server()
    outcome = {
        "requested_tool": "vasp_preview",
        "canonical_tool": "vasp_preview",
        "compatibility_alias_used": False,
        "handler_executed": True,
        "call_status": "ok",
        "result_status": "ok",
        "payload": {"status": "preview"},
        "error": None,
    }

    payload = mcp_server.mcp_invocation_envelope(outcome, server="vasp")

    assert payload["stage_response"]["stage"] == "plan_created"
    assert payload["stage_response"]["execution_performed"] is False
    assert payload["stage_response"]["claim_release_allowed"] is False


@pytest.mark.parametrize(
    ("raw_status", "expected"),
    [
        ("partial", "partial"),
        ("partial_ok", "partial"),
        ("parse_empty", "failed"),
        ("scheduler_mismatch", "failed"),
        ("remote_unreachable", "failed"),
        ("no_jobs", "ok"),
    ],
)
def test_router_preserves_monitor_business_status(raw_status: str, expected: str) -> None:
    mcp_server = load_chem_mcp_server()

    outcome = {
        "requested_tool": "remote_vasp_monitor_snapshot",
        "canonical_tool": "remote_vasp_monitor_snapshot",
        "compatibility_alias_used": False,
        "handler_executed": True,
        "call_status": "ok",
        "result_status": mcp_server.mcp_business_result_status({"status": raw_status}),
        "payload": {"status": raw_status},
        "error": None,
    }

    envelope = mcp_server.mcp_invocation_envelope(
        outcome,
        server="remote-cluster",
        requested_server="remote-cluster",
        server_alias_used=None,
    )

    assert envelope["call_status"] == "ok"
    assert envelope["result_status"] == expected


def test_compute_router_mcp_lists_and_calls_all_domain_servers() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        listed_tools = {tool["name"]: tool for tool in listed["result"]["tools"]}
        names = set(listed_tools)
        assert {
            "chem_compute_list_servers",
            "chem_compute_list_tools",
            "chem_compute_call_tool",
            "chem_compute_authority_status",
        }.issubset(names)
        list_tools_spec = listed_tools["chem_compute_list_tools"]
        assert list_tools_spec["annotations"]["readOnlyHint"] is True
        assert list_tools_spec["examples"] == [{"server": "remote-cluster"}]
        call_tool_spec = listed_tools["chem_compute_call_tool"]
        assert call_tool_spec["outputSchema"]["properties"]["contract_version"]["const"] == (
            "chem.mcp.invocation.v1"
        )
        assert call_tool_spec["_meta"]["chem.compute/canonicalName"] == "chem_compute_call_tool"

        servers = call_mcp_tool(process, "chem_compute_list_servers", {}, 2)
        authority_status = call_mcp_tool(process, "chem_compute_authority_status", {}, 32)
        assert authority_status["contract_version"] == "chem.mcp.authority-status.v1"
        assert authority_status["can_promote_to_success"] is False
        assert "remote-cluster" in servers["servers"]
        assert "vasp" in servers["servers"]
        assert "gaussian" in servers["servers"]
        assert servers["server_count"] >= 28
        assert servers["router_only"] is True
        assert servers["server_metadata"]["vasp"]["access"] == "diagnostic_direct_server"
        assert servers["server_metadata"]["vasp"]["production_registration"] is False

        remote_tools = call_mcp_tool(
            process,
            "chem_compute_list_tools",
            {"server": "remote-cluster"},
            3,
        )
        assert "remote_slurm_queue" in {tool["name"] for tool in remote_tools["tools"]}
        remote_run_command = next(
            tool for tool in remote_tools["tools"] if tool["name"] == "remote_run_command"
        )
        assert remote_run_command["inputSchema"]["additionalProperties"] is False
        assert "workdir" not in remote_run_command["inputSchema"]["required"]
        assert not {
            "expected_outputs",
            "resources",
            "authorization_ticket",
            "authorization_ticket_path",
        }.intersection(remote_run_command["inputSchema"]["properties"])
        assert "input_schema" not in remote_run_command
        assert remote_run_command["examples"]
        remote_alias_tools = call_mcp_tool(
            process,
            "chem_compute_list_tools",
            {"server": "remote"},
            31,
        )
        assert remote_alias_tools["server"] == "remote-cluster"
        assert remote_alias_tools["server_alias_used"] == "remote"

        remote_targets = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {"server": "remote", "tool": "remote_targets", "arguments": {}},
            4,
        )
        assert remote_targets["status"] == "ok"
        assert remote_targets["contract_version"] == "chem.mcp.invocation.v1"
        assert remote_targets["call_status"] == "ok"
        assert remote_targets["result_status"] == "ok"
        assert remote_targets["server"] == "remote-cluster"
        assert remote_targets["server_alias_used"] == "remote"
        assert remote_targets["requested_tool"] == "remote_targets"
        assert remote_targets["canonical_tool"] == "remote_targets"
        assert remote_targets["compatibility_alias_used"] is False
        assert remote_targets["handler_executed"] is True
        assert remote_targets["error"] is None
        assert remote_targets["result"]["default_target"] == "yzw-cluster"

        vasp_profile = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {"server": "vasp", "tool": "vasp_profile", "arguments": {}},
            5,
        )
        assert vasp_profile["status"] == "ok"
        assert vasp_profile["result"]["status"] == "ok"
        assert vasp_profile["result"]["remote"]["target"] == "yzw-cluster"
    finally:
        process.kill()


def test_compute_router_validates_target_schema_before_handler(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    calls: list[dict[str, object]] = []

    def handler(arguments):
        calls.append(arguments)
        return {"status": "ok"}

    tool = mcp_server.ToolSpec(
        name="demo_tool",
        description="demo",
        input_schema=mcp_server.object_schema(
            properties={"value": {"type": "string"}},
            required=["value"],
        ),
        handler=handler,
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {"server": "vasp", "tool": "demo_tool", "arguments": {"extra": True}}
    )

    assert calls == []
    assert payload["contract_version"] == "chem.mcp.invocation.v1"
    assert payload["status"] == "error"
    assert payload["call_status"] == "error"
    assert payload["result_status"] == "failed"
    assert payload["handler_executed"] is False
    assert payload["result"] is None
    assert payload["error"]["code"] == "schema_validation_failed"
    assert payload["error"]["expected_fields"] == ["value"]
    assert "arguments.extra is not allowed" in payload["error"]["details"]["schema_errors"]


def test_compute_router_blocks_execution_without_persistent_decision_context() -> None:
    mcp_server = load_chem_mcp_server()

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "remote-cluster",
            "tool": "remote_run_command",
            "arguments": {},
            "execution_mode": "controlled",
        }
    )

    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_required"
    assert "research_decision_package_ref" in payload["error"]["details"]["missing_fields"]


def test_compute_router_assist_allows_local_preview_without_full_authority(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="vasp_input_bundle_compile",
        description="local preview fixture",
        input_schema=mcp_server.object_schema({"write": {"type": "boolean"}}),
        handler=lambda arguments: calls.append(arguments) or {"status": "preview"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": tool.name,
            "arguments": {},
            "execution_mode": "assist",
        }
    )

    assert payload["status"] == "ok", payload
    assert payload["handler_executed"] is True
    assert payload["execution_mode"] == "assist"
    assert payload["run_id"].startswith("run.")
    assert calls == [{}]


def test_mcp_tool_schema_uses_assist_by_default_and_supports_controlled_override(
    monkeypatch,
) -> None:
    monkeypatch.delenv("CHEM_COMPUTE_EXECUTION_MODE", raising=False)
    mcp_server = load_chem_mcp_server()
    tool = mcp_server.ToolSpec(
        name="mlip_score_structure",
        description="schema mode fixture",
        input_schema=mcp_server.object_schema({"structure": {"type": "object"}}),
        handler=lambda arguments: arguments,
    )

    default_schema = mcp_server.mcp_tool_input_schema("mlip", tool)
    assist_schema = mcp_server.mcp_tool_input_schema("mlip", tool, mode="assist")
    controlled_schema = mcp_server.mcp_tool_input_schema("mlip", tool, mode="controlled")

    assert default_schema == assist_schema
    assert "decision_context" not in assist_schema.get("required", [])
    assert "decision_context" not in assist_schema.get("properties", {})
    assert "execution_binding" not in assist_schema.get("properties", {})
    assert assist_schema["properties"]["execution_mode"]["default"] == "assist"
    assert "decision_context" in controlled_schema["required"]
    assert "execution_binding" in controlled_schema["properties"]


def test_compute_router_discovery_exposes_selected_execution_mode(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.delenv("CHEM_COMPUTE_EXECUTION_MODE", raising=False)

    assist = mcp_server.chem_compute_list_tools({"server": "vasp"})
    controlled = mcp_server.chem_compute_list_tools(
        {"server": "vasp", "execution_mode": "controlled"}
    )
    assist_tool = next(
        tool for tool in assist["tools"] if tool["name"] == "vasp_input_bundle_compile"
    )
    controlled_tool = next(
        tool for tool in controlled["tools"] if tool["name"] == "vasp_input_bundle_compile"
    )

    assert assist["execution_mode"] == "assist"
    assert controlled["execution_mode"] == "controlled"
    assert "decision_context" not in assist_tool["inputSchema"].get("required", [])
    assert "decision_context" in controlled_tool["inputSchema"]["required"]


def test_compute_router_daily_discovery_defaults_to_compact_summary(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "daily")

    listing = mcp_server.chem_compute_list_tools({"server": "vasp"})

    assert listing["detail"] == "summary"
    assert listing["tool_count"] == listing["available_tool_count"]
    assert len(json.dumps(listing, ensure_ascii=False)) < 60_000
    row = next(item for item in listing["tools"] if item["name"] == "vasp_profile")
    assert row["schema_detail"] == "summary"
    assert "inputSchema" not in row
    assert "field_names" in row["input_schema_summary"]

    full = mcp_server.chem_compute_list_tools(
        {"server": "vasp", "tool": "vasp_profile", "detail": "full"}
    )
    assert full["detail"] == "full"
    assert full["tool_count"] == 1
    assert full["tools"][0]["schema_detail"] == "full"
    assert "inputSchema" in full["tools"][0]


def test_compute_router_discovery_exposes_remote_gromacs_run() -> None:
    mcp_server = load_chem_mcp_server()

    listed = mcp_server.chem_compute_list_tools({"server": "md-engine"})

    tool = next(item for item in listed["tools"] if item["name"] == "md_engine_gromacs_run")
    assert tool["inputSchema"]["properties"]["operation"]["enum"] == [
        "preview",
        "submit",
        "status",
        "collect",
        "analyze",
    ]
    assert "remote_workdir" in tool["inputSchema"]["required"]
    assert "decision_context" not in tool["inputSchema"]["required"]


def test_compute_router_assist_override_works_with_controlled_process_default(monkeypatch) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="vasp_input_bundle_compile",
        description="local preview fixture",
        input_schema=mcp_server.object_schema({"write": {"type": "boolean"}}),
        handler=lambda arguments: calls.append(arguments) or {"status": "preview"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": tool.name,
            "arguments": {},
            "execution_mode": "assist",
        }
    )

    assert payload["status"] == "ok", payload
    assert payload["execution_mode"] == "assist"
    assert calls == [{}]


def test_compute_router_controlled_keeps_preview_on_full_authority_path(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="vasp_input_bundle_compile",
        description="local preview fixture",
        input_schema=mcp_server.object_schema({"write": {"type": "boolean"}}),
        handler=lambda arguments: calls.append(arguments) or {"status": "preview"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": tool.name,
            "arguments": {},
            "execution_mode": "controlled",
        }
    )

    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_required"
    assert calls == []


def test_compute_router_assist_local_bundle_write_requires_workdir() -> None:
    mcp_server = load_chem_mcp_server()

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_input_bundle_compile",
            "arguments": {"write": True},
            "execution_mode": "assist",
        }
    )

    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "schema_validation_failed"
    assert "workdir" in payload["error"]["expected_fields"]


@pytest.mark.parametrize(
    ("boundary", "expected_blocker"),
    [
        ("missing_project", "project_root_not_configured"),
        ("outside_project", "local_output_outside_project"),
        ("existing_output", "local_output_exists"),
    ],
)
def test_compute_router_assist_local_bundle_write_preserves_path_boundaries(
    monkeypatch, tmp_path: Path, boundary: str, expected_blocker: str
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "input-project"
    project_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_root))
    workdir = project_root / "new-task"
    if boundary == "missing_project":
        monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", "")
    elif boundary == "outside_project":
        workdir = tmp_path / "outside-project"
    else:
        workdir.mkdir()
        (workdir / "INCAR").write_text("preserve existing input\n", encoding="utf-8")

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_input_bundle_compile",
            "arguments": {"workdir": str(workdir), "task_family": "static", "write": True},
            "execution_mode": "assist",
        }
    )

    assert payload["result"]["status"] == "BLOCK", payload
    assert payload["result"]["blockers"] == [expected_blocker]
    assert not (workdir / "KPOINTS").exists()
    if boundary == "existing_output":
        assert (workdir / "INCAR").read_text(encoding="utf-8") == "preserve existing input\n"
    else:
        assert not workdir.exists()


@pytest.mark.parametrize(
    "tool",
    ["chem_compute_real_run_parse", "chem_compute_real_run_qualify"],
)
def test_compute_router_blocks_parser_and_qualification_without_persistent_authority(
    tool: str,
) -> None:
    mcp_server = load_chem_mcp_server()

    payload = mcp_server.invoke_mcp_tool(
        "compute",
        tool,
        mcp_server.build_tools("compute"),
        {
            "engine": "vasp",
            "decision_context": _router_authority_context(),
            "execution_mode": "controlled",
        },
    )

    assert payload["call_status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_unresolved"


def test_source_entrypoint_configures_one_persistent_authority_profile(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    import execution_authority

    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    authority_db = evidence_root / "authority.sqlite3"
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORITY_DB", str(authority_db))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    mcp_server.configure_decision_authority_resolver(None)
    mcp_server.configure_task_authority_resolver(None)
    try:
        load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()
        resolver = execution_authority.configured_decision_authority_resolver()
        task_resolver = execution_authority.configured_task_authority_resolver()
        assert resolver is not None
        assert task_resolver is not None
        assert resolver.store is task_resolver.store
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)


def test_source_entrypoint_derives_project_scoped_authority_without_global_roots(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    import execution_authority

    project_a = tmp_path / "project-a"
    project_b = tmp_path / "project-b"
    project_a.mkdir()
    project_b.mkdir()
    for project in (project_a, project_b):
        monkeypatch.chdir(project)
        monkeypatch.delenv("CHEM_COMPUTE_AUTHORITY_DB", raising=False)
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT", raising=False)
        monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
        monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)
        status = load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()
        resolver = execution_authority.configured_decision_authority_resolver()
        task_resolver = execution_authority.configured_task_authority_resolver()
        assert status["status"] == "not_required"
        assert status["execution_mode"] == "assist"
        assert resolver is None
        assert task_resolver is None
        assert not (project / ".chem-compute").exists()
    mcp_server.configure_decision_authority_resolver(None)
    mcp_server.configure_task_authority_resolver(None)


def test_source_entrypoint_keeps_partial_global_authority_configuration_fail_closed(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    import execution_authority

    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORITY_DB", raising=False)
    mcp_server.configure_decision_authority_resolver(None)
    mcp_server.configure_task_authority_resolver(None)
    try:
        status = load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()
        assert execution_authority.configured_decision_authority_resolver() is None
        assert execution_authority.configured_task_authority_resolver() is None
        assert status["status"] == "error"
        assert status["configured"] is False
        assert status["error"]["code"] == "authority_configuration_incomplete"
        assert status["evidence_root"] == str(evidence_root.resolve())
        assert status["source_path"].endswith("mcp_authority_runtime.py")
        assert status["python_executable"]
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)


def test_compute_router_exposes_read_only_authority_diagnostics(
    tmp_path: Path, monkeypatch
) -> None:
    mcp_server = load_chem_mcp_server()
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.chdir(project)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORITY_DB", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    mcp_server.configure_decision_authority_resolver(None)
    mcp_server.configure_task_authority_resolver(None)
    try:
        status = load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()
        assert status["status"] == "not_required"
        assert status["execution_mode"] == "assist"
        payload = mcp_server.chem_compute_authority_status({})
        assert payload["contract_version"] == "chem.mcp.authority-status.v1"
        assert payload["configured"] is False
        assert payload["project_root"] == str(project.resolve())
        assert payload["authority_database"] is None
        assert payload["execution_mode"] == "assist"
        assert payload["authority_required"] is False
        assert payload["module_path"].endswith("mcp_authority_runtime.py")
        assert len(payload["source_sha256"]) == 64
        assert payload["runtime_version"]
        assert payload["working_directory"] == str(project.resolve())
        assert payload["process_id"] > 0
        assert payload["process_started_at"].endswith("Z")
        assert payload["can_promote_to_success"] is False
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)


def test_compute_router_strips_decision_context_before_target_handler(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    calls: list[dict[str, object]] = []

    tool = mcp_server.ToolSpec(
        name="remote_targets",
        description="read-only fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "remote-cluster",
            "tool": tool.name,
            "arguments": {"decision_context": _router_authority_context()},
        }
    )

    assert payload["status"] == "ok", payload
    assert calls == [{}]
    assert "decision_context" not in calls[0]


def test_compute_router_rejects_caller_forged_internal_scope(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="internal scope spoof fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "remote-cluster",
            "tool": tool.name,
            "arguments": {},
            "_internal_execution_scope": True,
            "execution_mode": "controlled",
        }
    )

    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_required"
    assert calls == []


def test_compute_router_read_only_tool_does_not_require_decision_context() -> None:
    mcp_server = load_chem_mcp_server()

    payload = mcp_server.chem_compute_call_tool(
        {"server": "remote-cluster", "tool": "remote_targets", "arguments": {}}
    )

    assert payload["status"] == "ok"
    assert payload["handler_executed"] is True


def test_execution_marker_takes_precedence_over_read_only_name_marker() -> None:
    load_chem_mcp_server()
    execution_authority = sys.modules["execution_authority"]

    assert (
        execution_authority.execution_authority_required(
            server="gaussian", tool="gaussian_submit_ready_batch", mode="controlled"
        )
        is True
    )
    assert (
        execution_authority.execution_authority_required(
            server="vasp", tool="vasp_restart_plan", mode="controlled"
        )
        is False
    )
    assert (
        execution_authority.execution_authority_required(
            server="ml-train", tool="ml_train_profile", mode="controlled"
        )
        is False
    )


def test_assist_vasp_campaign_monitor_is_read_only_without_decision_context() -> None:
    load_chem_mcp_server()
    execution_authority = sys.modules["execution_authority"]

    assert (
        execution_authority.execution_authority_required(
            server="vasp",
            tool="monitor_vasp_campaign_readonly",
            mode="assist",
        )
        is False
    )
    assert (
        execution_authority.execution_authority_required(
            server="vasp",
            tool="monitor_vasp_campaign_readonly",
            mode="reproducible",
        )
        is False
    )
    assert (
        execution_authority.execution_authority_required(
            server="vasp",
            tool="monitor_vasp_campaign_readonly",
            mode="controlled",
        )
        is False
    )


def test_assist_md_project_collection_and_analysis_skip_full_authority_but_controlled_does_not() -> (
    None
):
    load_chem_mcp_server()
    execution_authority = sys.modules["execution_authority"]

    for tool in ("chem_compute_project_collect", "chem_compute_project_analyze"):
        assert (
            execution_authority.execution_authority_required(
                server="compute",
                tool=tool,
                arguments={"engine": "md", "execute": True},
                mode="assist",
            )
            is False
        )
        assert (
            execution_authority.execution_authority_required(
                server="compute",
                tool=tool,
                arguments={"engine": "md", "execute": True},
                mode="controlled",
            )
            is True
        )


def test_assist_md_project_submit_skips_authority_but_controlled_requires_it() -> None:
    load_chem_mcp_server()
    execution_authority = sys.modules["execution_authority"]

    assert (
        execution_authority.execution_authority_required(
            server="compute",
            tool="chem_compute_project_submit",
            arguments={"engine": "md", "backend": "remote", "execute": True},
            mode="assist",
        )
        is False
    )
    assert (
        execution_authority.execution_authority_required(
            server="compute",
            tool="chem_compute_project_submit",
            arguments={"engine": "md", "backend": "remote", "execute": True},
            mode="reproducible",
        )
        is False
    )
    assert (
        execution_authority.execution_authority_required(
            server="compute",
            tool="chem_compute_project_submit",
            arguments={"engine": "md", "backend": "remote", "execute": True},
            mode="controlled",
        )
        is True
    )
    assert (
        execution_authority.execution_authority_required(
            server="md-engine",
            tool="md_engine_gromacs_run",
            arguments={"operation": "status", "execute": True},
            mode="assist",
        )
        is False
    )


def test_assist_md_engine_gromacs_read_and_analysis_operations_skip_full_authority() -> None:
    load_chem_mcp_server()
    execution_authority = sys.modules["execution_authority"]

    for operation in ("preview", "status", "collect", "analyze"):
        assert (
            execution_authority.execution_authority_required(
                server="md-engine",
                tool="md_engine_gromacs_run",
                arguments={"operation": operation, "execute": True},
                mode="assist",
            )
            is False
        )
        assert (
            execution_authority.execution_authority_required(
                server="md-engine",
                tool="md_engine_gromacs_run",
                arguments={"operation": operation, "execute": True},
                mode="reproducible",
            )
            is False
        )
        assert (
            execution_authority.execution_authority_required(
                server="md-engine",
                tool="md_engine_gromacs_run",
                arguments={"operation": operation, "execute": True},
                mode="controlled",
            )
            is True
        )


@pytest.mark.parametrize(
    "tool",
    [
        "remote_run_with_modules",
        "remote_rehome_own_pending_gaussian_job",
        "vtst_run_script",
        "vaspkit_run_task",
        "vaspkit_generate_kpoints",
        "vaspkit_dos_postprocess",
        "vaspkit_band_postprocess",
        "vaspkit_neb_postprocess",
    ],
)
def test_catalogued_execution_tools_require_persistent_authority(tool: str) -> None:
    load_chem_mcp_server()
    execution_authority = sys.modules["execution_authority"]
    assert execution_authority.execution_authority_required(
        server="compute", tool=tool, mode="controlled"
    )


def test_compute_router_preserves_full_json_schema_validation(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    calls = []

    def handler(arguments):
        calls.append(arguments)
        return {"status": "ok"}

    tool = mcp_server.ToolSpec(
        name="schema_tool",
        description="schema coverage",
        input_schema=mcp_server.object_schema(
            properties={
                "code": {"type": "string", "pattern": "^A+$"},
                "values": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 2,
                },
            },
            required=["code", "values"],
        ),
        handler=handler,
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "schema_tool",
            "arguments": {"code": "B", "values": [1]},
        }
    )

    assert calls == []
    assert payload["status"] == "error"
    errors = payload["error"]["details"]["schema_errors"]
    assert any("does not match" in error for error in errors)
    assert any("is too short" in error for error in errors)


def test_compute_router_sanitizes_handler_exception(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()

    def handler(arguments):
        del arguments
        raise ValueError("secret-token=must-not-leak")

    tool = mcp_server.ToolSpec(
        name="demo_tool",
        description="demo",
        input_schema=mcp_server.object_schema(properties={}),
        handler=handler,
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {"server": "vasp", "tool": "demo_tool", "arguments": {}}
    )

    assert payload["status"] == "error"
    assert payload["call_status"] == "error"
    assert payload["handler_executed"] is True
    assert payload["error"]["code"] == "handler_exception"
    assert payload["error"]["details"] == {
        "exception_type": "ValueError",
        "exception_message": "[redacted credential]",
    }
    assert "secret-token" not in json.dumps(payload, sort_keys=True)
    assert "Traceback" not in json.dumps(payload, sort_keys=True)


def test_compute_router_propagates_domain_block_without_invocation_error(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    tool = mcp_server.ToolSpec(
        name="demo_tool",
        description="demo",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: {"status": "BLOCK", "blockers": ["review_required"]},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {"server": "vasp", "tool": "demo_tool", "arguments": {}}
    )

    assert payload["status"] == "blocked"
    assert payload["call_status"] == "ok"
    assert payload["result_status"] == "blocked"
    assert payload["handler_executed"] is True
    assert payload["error"] is None
    assert payload["result"] == {"status": "BLOCK", "blockers": ["review_required"]}


def test_compute_router_propagates_nested_gate_block(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    tool = mcp_server.ToolSpec(
        name="demo_tool",
        description="demo",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: {"gate": {"status": "blocked", "blockers": ["evidence_drift"]}},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {"server": "vasp", "tool": "demo_tool", "arguments": {}}
    )

    assert payload["status"] == "blocked"
    assert payload["call_status"] == "ok"
    assert payload["result_status"] == "blocked"
    assert payload["result"]["gate"]["blockers"] == ["evidence_drift"]


def test_compute_router_reports_canonical_tool_for_compatibility_alias(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    tool = mcp_server.ToolSpec(
        name="demo_tool",
        description="demo",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})

    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "mcp__chem_vasp__demo_tool",
            "arguments": {},
        }
    )

    assert payload["status"] == "ok"
    assert payload["requested_tool"] == "mcp__chem_vasp__demo_tool"
    assert payload["canonical_tool"] == "demo_tool"
    assert payload["compatibility_alias_used"] is True


def test_compatibility_alias_metadata_declares_every_accepted_alias() -> None:
    mcp_server = load_chem_mcp_server()
    canonical_name = "demo_tool"
    tool = mcp_server.ToolSpec(
        name=canonical_name,
        description="demo",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: {"status": "ok"},
    )
    tools = {canonical_name: tool}
    expected_aliases = {
        f"mcp__chem_remote_cluster.{canonical_name}",
        f"mcp__chem_remote_cluster__{canonical_name}",
        f"mcp__chem_remote_cluster_{canonical_name}",
        f"mcp__chem_remote_cluster{canonical_name}",
        f"mcp__chem-remote-cluster.{canonical_name}",
        f"mcp__chem-remote-cluster__{canonical_name}",
        f"mcp__chem-remote-cluster-{canonical_name}",
        f"mcp__chem-remote-cluster{canonical_name}",
    }

    aliases = set(mcp_server.mcp_tool_compatibility_aliases("remote-cluster", canonical_name))

    assert aliases == expected_aliases
    assert all(
        mcp_server.normalize_tool_call_name("remote-cluster", alias, tools) == canonical_name
        for alias in aliases
    )


def test_compute_router_unknown_tool_uses_canonical_error_contract() -> None:
    mcp_server = load_chem_mcp_server()

    payload = mcp_server.chem_compute_call_tool(
        {"server": "vasp", "tool": "missing_tool", "arguments": {}}
    )

    assert payload["contract_version"] == "chem.mcp.invocation.v1"
    assert payload["status"] == "error"
    assert payload["requested_tool"] == "missing_tool"
    assert payload["canonical_tool"] is None
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "unknown_tool"
    assert "vasp_profile" in payload["error"]["details"]["available_tools"]


def test_compute_router_unknown_server_uses_canonical_discovery_and_call_errors() -> None:
    mcp_server = load_chem_mcp_server()

    discovery = mcp_server.chem_compute_list_tools({"server": "vaspp"})
    assert discovery["contract_version"] == "chem.mcp.discovery.v1"
    assert discovery["status"] == "error"
    assert discovery["tool_count"] == 0
    assert discovery["tools"] == []
    assert discovery["error"]["code"] == "unknown_server"
    assert discovery["error"]["details"]["suggested_server"] == "vasp"

    invocation = mcp_server.chem_compute_call_tool(
        {"server": "vaspp", "tool": "vasp_profile", "arguments": {}}
    )
    assert invocation["contract_version"] == "chem.mcp.invocation.v1"
    assert invocation["status"] == "error"
    assert invocation["handler_executed"] is False
    assert invocation["error"]["code"] == "unknown_server"
    assert invocation["error"]["details"]["suggested_server"] == "vasp"


def test_compute_router_project_lifecycle_schema_marks_mutating_facades() -> None:
    mcp_server = load_chem_mcp_server()
    specs = {
        tool.name: tool
        for tool in mcp_server.build_tools("compute").values()
        if tool.name
        in {
            "chem_compute_project_prepare",
            "chem_compute_project_submit",
            "chem_compute_project_collect",
        }
    }

    assert set(specs) == {
        "chem_compute_project_prepare",
        "chem_compute_project_submit",
        "chem_compute_project_collect",
    }
    for spec in specs.values():
        assert spec.annotations is not None
        assert spec.annotations["readOnlyHint"] is False
        assert spec.annotations["openWorldHint"] is True
    assert "execute=true" in specs["chem_compute_project_collect"].description
    assert specs["chem_compute_project_collect"].input_schema["properties"][
        "require_authenticated_source"
    ] == {"type": "boolean"}

    analyze_spec = next(
        tool
        for tool in mcp_server.build_tools("compute").values()
        if tool.name == "chem_compute_project_analyze"
    )
    assert analyze_spec.input_schema["properties"]["require_authenticated_source"] == {
        "type": "boolean"
    }


def test_compute_router_auto_binding_does_not_forge_project_lease_reference() -> None:
    binding = load_mcp_module('mcp_lifecycle_binding')._auto_execution_binding(
        arguments={"project_root": "D:/projects/example"},
        context={},
        authority_receipt=None,
        canonical_tool="remote_run_command",
    )

    assert binding["authorization_ref"]["ref_type"] == "authorization_pending"
    assert binding["authorization_ref"]["ref_id"].startswith("authorization.pending.")


def test_compute_router_daily_profile_exposes_only_daily_tools(monkeypatch) -> None:
    server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "daily")
    daily = server.build_tools("compute")
    assert set(daily) == set(server.DAILY_COMPUTE_TOOL_NAMES)
    assert "chem_compute_project_rebuild_projection" in daily
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "full")
    full = server.build_tools("compute")
    assert set(daily) < set(full)
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "unknown")
    assert set(server.build_tools("compute")) == set(full)
