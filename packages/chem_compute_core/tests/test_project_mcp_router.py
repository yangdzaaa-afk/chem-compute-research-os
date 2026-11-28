from __future__ import annotations

import base64
import copy
import hashlib
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_test_helpers import (
    call_mcp_tool,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
    write_adsorption_vasp_input_set,
    write_completed_vasp_task,
)
from chem_compute_core.contracts import scientific_decision_content_sha256
from chem_compute_core.recovery_receipts import build_completion_output_receipt

import chem_compute_core as core

_CHEM_MCP_SERVER = None


@pytest.fixture(autouse=True)
def router_project_identity(monkeypatch, tmp_path: Path) -> None:
    project_root = tmp_path / "router-project"
    project_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_root))


def expected_router_run_directory(
    project_root: Path,
    *,
    task_id: str,
    engine: str,
    task_family: str | None = None,
) -> Path:
    from project_layout import run_names

    arguments: dict[str, object] = {
        "project_root": str(project_root),
        "task_id": task_id,
        "engine": engine,
    }
    if task_family is not None:
        arguments["task_family"] = task_family
    name, _remote_name = run_names(arguments)
    return project_root / "03_计算" / f"{name}_01"


def load_chem_mcp_server():
    global _CHEM_MCP_SERVER
    if _CHEM_MCP_SERVER is not None:
        return _CHEM_MCP_SERVER
    tools_mcp_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    sys.path.insert(0, str(tools_mcp_root))
    spec = importlib.util.spec_from_file_location(
        "test_chem_mcp_server", tools_mcp_root / "chem_mcp_server.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _CHEM_MCP_SERVER = module
    return module


def router_stub_result(mcp_server, arguments, result):
    tool = str(arguments.get("tool") or "")
    server = str(arguments.get("server") or "")
    outcome = {
        "requested_tool": tool,
        "canonical_tool": tool,
        "compatibility_alias_used": False,
        "handler_executed": True,
        "call_status": "ok",
        "result_status": mcp_server.mcp_business_result_status(result),
        "payload": result,
        "error": None,
    }
    return mcp_server.mcp_invocation_envelope(
        outcome,
        server=server,
        requested_server=server,
        server_alias_used=None,
    )


def router_stub_error(mcp_server, arguments, *, exception_type):
    tool = str(arguments.get("tool") or "")
    server = str(arguments.get("server") or "")
    outcome = {
        "requested_tool": tool,
        "canonical_tool": tool,
        "compatibility_alias_used": False,
        "handler_executed": True,
        "call_status": "error",
        "result_status": "failed",
        "payload": None,
        "error": mcp_server.canonical_mcp_error(
            code="handler_exception",
            message="The MCP tool handler raised an exception.",
            details={"exception_type": exception_type},
        ),
    }
    return mcp_server.mcp_invocation_envelope(
        outcome,
        server=server,
        requested_server=server,
        server_alias_used=None,
    )


def gaussian_probe_stdout(utilities, *, missing=(), gauss_exedir="/opt/gaussian/g16"):
    marker = "__CHEM_GAUSSIAN_PROBE__"
    lines = [f"{marker}|module_loaded|{gauss_exedir}"]
    for utility in utilities:
        if utility in missing:
            lines.append(f"{marker}|utility_missing|{utility}")
        else:
            lines.append(f"{marker}|utility_available|{utility}|/opt/gaussian/bin/{utility}")
    lines.append("__CHEM_GAUSSIAN_PROBE_DONE__")
    return "\n".join(lines) + "\n"


def test_remote_gaussian_module_probe_classifies_module_utility_and_transport_failures(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    utilities = ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
    missing_module = {
        "status": "failed",
        "exit_code": 20,
        "stdout": "__CHEM_GAUSSIAN_PROBE__|module_command_missing\n",
        "stderr": "",
    }
    module_load_failed = {
        "status": "failed",
        "exit_code": 21,
        "stdout": "__CHEM_GAUSSIAN_PROBE__|module_load_failed\n",
        "stderr": "",
    }
    utility_missing = {
        "status": "failed",
        "exit_code": 22,
        "stdout": gaussian_probe_stdout(utilities, missing={"formchk"}),
        "stderr": "",
    }
    empty_gauss_exedir = {
        "status": "completed",
        "exit_code": 0,
        "stdout": gaussian_probe_stdout(utilities, gauss_exedir=""),
        "stderr": "",
    }
    empty_output = {"status": "completed", "exit_code": 0, "stdout": "", "stderr": ""}
    malformed_output = {
        "status": "completed",
        "exit_code": 0,
        "stdout": "__CHEM_GAUSSIAN_PROBE__|module_loaded|/opt/gaussian/g16\n",
        "stderr": "",
    }
    ssh_failure = {"status": "failed", "exit_code": 255, "stdout": "", "stderr": "ssh: failed"}
    unexpected_nonzero = {
        "status": "failed",
        "exit_code": 7,
        "stdout": gaussian_probe_stdout(utilities),
        "stderr": "remote command failed",
    }
    cases = [
        (missing_module, "module_load_failed", "module_load_failed"),
        (module_load_failed, "module_load_failed", "module_load_failed"),
        (utility_missing, "executable_missing", "executable_missing"),
        (empty_gauss_exedir, "module_environment_incomplete", "gauss_exedir_missing"),
        (empty_output, "invalid_output", "gaussian_probe_output_invalid"),
        (malformed_output, "invalid_output", "gaussian_probe_output_invalid"),
        (ssh_failure, "transport_failed", "gaussian_probe_transport_failed"),
        (unexpected_nonzero, "transport_failed", "gaussian_probe_transport_failed"),
    ]

    for execution, expected_probe_status, expected_blocker in cases:
        monkeypatch.setattr(
            mcp_server,
            "run_remote_process",
            lambda execution=execution, **kwargs: execution,
        )
        payload = mcp_server.remote_gaussian_module_probe({})

        assert payload["status"] == "BLOCK"
        assert payload["probe_status"] == expected_probe_status
        assert expected_blocker in payload["blockers"]
        assert payload["scientific_gate_status"] == "unknown"
        assert payload["publication_ready"] is False
        assert payload["can_promote_to_success"] is False
        assert payload["can_promote_to_claim_evidence"] is False
        assert payload["claim_release_performed"] is False


def test_remote_gaussian_module_probe_success_preserves_defaults_alias_and_claim_boundary(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    utilities = ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
    execution = {
        "status": "completed",
        "exit_code": 0,
        "stdout": gaussian_probe_stdout(utilities),
        "stderr": "",
    }
    calls = []

    def fake_run_remote_process(**kwargs):
        calls.append(kwargs)
        return execution

    monkeypatch.setattr(mcp_server, "run_remote_process", fake_run_remote_process)
    response = mcp_server.chem_compute_call_tool(
        {
            "server": "remote-cluster",
            "tool": "mcp__chem_remote_cluster.remote_gaussian_module_probe",
            "arguments": {},
        }
    )

    assert response["status"] == "ok"
    assert response["canonical_tool"] == "remote_gaussian_module_probe"
    assert response["compatibility_alias_used"] is True
    result = response["result"]
    assert result["status"] == "ok"
    assert result["probe_status"] == "probe_ok"
    assert result["module_load_status"] == "loaded"
    assert result["gauss_exedir"] == "/opt/gaussian/g16"
    assert result["utilities"] == utilities
    assert result["missing_utilities"] == []
    assert result["scientific_gate_status"] == "unknown"
    assert result["publication_ready"] is False
    assert result["can_promote_to_success"] is False
    assert result["can_promote_to_claim_evidence"] is False
    assert result["claim_release_performed"] is False
    assert calls[0]["timeout_seconds"] == 120
    assert "Gaussian/16.A03" in calls[0]["remote_command"]
    assert "module load" in calls[0]["remote_command"]
    assert "|| true" not in calls[0]["remote_command"]


@pytest.mark.skipif(shutil.which("bash") is None, reason="Bash is required for shell probe fixtures")
def test_gaussian_module_probe_command_exit_markers_match_shell_outcomes(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    bash = shutil.which("bash")
    assert bash is not None
    environment = {**os.environ, "PATH": str(tmp_path)}

    def run_probe(*, utilities, module_function=""):
        command = mcp_server.gaussian_module_probe_command(
            module="Gaussian/16.A03", utilities=utilities
        )
        return subprocess.run(
            [bash, "--noprofile", "--norc", "-c", f"{module_function}{command}"],
            capture_output=True,
            check=False,
            env=environment,
            text=True,
            timeout=5,
        )

    module_missing = run_probe(utilities=["printf"])
    assert module_missing.returncode == 20
    assert "|module_command_missing" in module_missing.stdout

    load_failed = run_probe(utilities=["printf"], module_function="module() { return 1; }\n")
    assert load_failed.returncode == 21
    assert "|module_load_failed" in load_failed.stdout

    utility_missing = run_probe(
        utilities=["chem_gaussian_missing_utility_for_test"],
        module_function="module() { export GAUSS_EXEDIR=/opt/gaussian/g16; }\n",
    )
    assert utility_missing.returncode == 22
    assert "|utility_missing|chem_gaussian_missing_utility_for_test" in utility_missing.stdout

    success = run_probe(
        utilities=["printf"], module_function="module() { export GAUSS_EXEDIR=/opt/gaussian/g16; }\n"
    )
    assert success.returncode == 0
    parsed = mcp_server.parse_gaussian_module_probe(
        {"status": "completed", "exit_code": success.returncode, "stdout": success.stdout},
        utilities=["printf"],
    )
    assert parsed["probe_status"] == "probe_ok"
    assert parsed["available_utilities"]["printf"] == "printf"
    assert parsed["gauss_exedir_status"] == "present"


def test_gaussian_remote_version_smoke_compatibility_handler_fails_closed_on_missing_module(
    monkeypatch,
) -> None:
    load_chem_mcp_server()
    from servers import gaussian

    calls = []

    def fake_run_remote_process(**kwargs):
        calls.append(kwargs)
        return {
            "status": "failed",
            "exit_code": 20,
            "stdout": "__CHEM_GAUSSIAN_PROBE__|module_command_missing\n",
            "stderr": "",
        }

    monkeypatch.setattr(gaussian, "run_remote_process", fake_run_remote_process)
    payload = gaussian.gaussian_remote_version_smoke({})

    assert payload["status"] == "BLOCK"
    assert payload["probe_status"] == "module_load_failed"
    assert payload["blockers"] == ["module_load_failed"]
    assert payload["module"] == "Gaussian/16.A03"
    assert payload["executable"] == "g16"
    assert payload["scientific_gate_status"] == "not_evaluated"
    assert payload["publication_ready"] is False
    assert payload["can_promote_to_claim_evidence"] is False
    assert payload["claim_release_performed"] is False
    assert payload["exit_code"] == 20
    assert "module_command_missing" in payload["stdout"]
    assert calls[0]["timeout_seconds"] == 60
    assert "Gaussian/16.A03" in calls[0]["remote_command"]
    assert "g16" in calls[0]["remote_command"]
    assert "|| true" not in calls[0]["remote_command"]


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


def router_monitor_frame(
    *,
    source: str,
    key: str = "",
    payload: str = "",
) -> str:
    started = b"2026-07-20T06:00:00Z".hex()
    completed = b"2026-07-20T06:00:01Z".hex()
    return (
        "|".join(
            [
                "__CHEM_MONITOR_FRAME__",
                "v1",
                source,
                key.encode("utf-8").hex(),
                "observed",
                started,
                completed,
                "",
                str(len(payload.encode("utf-8"))),
            ]
        )
        + "\n"
        + payload
        + "\n"
    )


def router_vasp_snapshot_fixture(*, job_id: str, workdir: str, state: str) -> str:
    progress = "\n".join(
        [
            f"__CHEM_TASK__|{workdir}",
            f"__CHEM_FILE__|{workdir}/OUTCAR|42",
            f"__CHEM_FILE__|{workdir}/OSZICAR|12",
            "__CHEM_TAIL__|OSZICAR",
            "1 F= -.10 E0= -.10 d E =-.01",
            "__CHEM_ENDTAIL__",
        ]
    )
    return "".join(
        [
            router_monitor_frame(
                source="queue",
                payload=f"{job_id}|debug|vasp-neb|yangz|{state}|00:02|1|node001|{workdir}",
            ),
            router_monitor_frame(
                source="nodes",
                payload="node001|idle|52|0/52/0/52|debug",
            ),
            router_monitor_frame(
                source="partitions",
                payload="PartitionName=debug Nodes=node001 State=UP",
            ),
            router_monitor_frame(
                source="scontrol",
                key=job_id,
                payload=(
                    f"JobId={job_id} JobName=vasp-neb JobState={state} "
                    f"WorkDir={workdir} NodeList=node001"
                ),
            ),
            router_monitor_frame(
                source="sacct",
                key=job_id,
                payload=(
                    "JobID|JobName|State|ExitCode|NodeList|WorkDir\n"
                    f"{job_id}|vasp-neb|{state}|0:0|node001|{workdir}"
                ),
            ),
            router_monitor_frame(source="progress", key=workdir, payload=progress),
            router_monitor_frame(source="images", key=workdir, payload=""),
        ]
    )


def write_router_authorization_ticket(
    path: Path,
    *,
    authorization_id: str,
    allowed_command: str,
    remote_scope: str,
    ticket_root: Path | None = None,
) -> Path:
    resolved_ticket_root = (ticket_root or path.parent).resolve()
    ticket_root_policy_id = (
        "authorization-ticket-root.v1:"
        + hashlib.sha256(os.path.normcase(str(resolved_ticket_root)).encode("utf-8")).hexdigest()[
            :16
        ]
    )
    path.write_text(
        "\n".join(
            [
                f"authorization_id: {authorization_id}",
                f"ticket_root: {resolved_ticket_root}",
                f"ticket_root_policy_id: {ticket_root_policy_id}",
                "purpose: fixture-only router authorization",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=52 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                f"- {allowed_command}",
                "expected_artifacts:",
                "- OUTCAR",
                "- OSZICAR",
                f"stop_condition: stop if path outside {remote_scope}",
                "created_at: '2026-07-20T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path


def create_router_project_lease(
    project_root: Path, *, remote_root: str, evidence_root: Path | None = None
) -> dict[str, object]:
    project_root.mkdir(parents=True, exist_ok=True)
    authorization = importlib.import_module("servers.authorization")
    resolved_evidence_root = evidence_root or project_root.parent / "evidence"
    resolved_evidence_root.mkdir(parents=True, exist_ok=True)
    return authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(resolved_evidence_root),
            "target": "yzw-cluster",
            "remote_root": remote_root,
            "engines": ["gaussian"],
            "allowed_operations": ["submit", "collect"],
            "resource_budget": "max_nodes=1 max_ntasks=1",
            "walltime_budget": "max_walltime=00:10:00",
            "ttl_seconds": 3600,
        }
    )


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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
        mcp_server._configure_persistent_authority_from_environment()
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
        status = mcp_server._configure_persistent_authority_from_environment()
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
        status = mcp_server._configure_persistent_authority_from_environment()
        assert execution_authority.configured_decision_authority_resolver() is None
        assert execution_authority.configured_task_authority_resolver() is None
        assert status["status"] == "error"
        assert status["configured"] is False
        assert status["error"]["code"] == "authority_configuration_incomplete"
        assert status["evidence_root"] == str(evidence_root.resolve())
        assert status["source_path"].endswith("chem_mcp_server.py")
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
        status = mcp_server._configure_persistent_authority_from_environment()
        assert status["status"] == "not_required"
        assert status["execution_mode"] == "assist"
        payload = mcp_server.chem_compute_authority_status({})
        assert payload["contract_version"] == "chem.mcp.authority-status.v1"
        assert payload["configured"] is False
        assert payload["project_root"] == str(project.resolve())
        assert payload["authority_database"] is None
        assert payload["execution_mode"] == "assist"
        assert payload["authority_required"] is False
        assert payload["module_path"].endswith("chem_mcp_server.py")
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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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


class _RouterAuthorityFixture:
    def __init__(self, failure: str | None = None) -> None:
        self.failure = failure
        self.calls: list[dict[str, object]] = []
        self.store = object()

    def resolve(self, **kwargs):
        self.calls.append(kwargs)
        if self.failure:
            raise ValueError(self.failure)
        return (object(), object(), 1)


class _RouterTaskAuthorityFixture:
    def __init__(self, decision_resolver: _RouterAuthorityFixture) -> None:
        self.decision_resolver = decision_resolver
        self.store = decision_resolver.store

    def resolve_execution_context(self, context: dict[str, object]) -> dict[str, object]:
        for decision_kind in (
            "research_decision_package",
            "method_decision",
            "modeling_decision",
            "parameter_decision_set",
        ):
            self.decision_resolver.resolve(decision_kind=decision_kind)
        return {
            "decisions": [
                "research_decision_package",
                "method_decision",
                "modeling_decision",
                "parameter_decision_set",
            ],
            "task_center_admission_ref": context["task_center_admission_ref"],
            "task_graph_ref": context["task_graph_ref"],
            "task_node_ref": context["task_node_ref"],
            "state_center_snapshot_ref": context["state_center_snapshot_ref"],
            "state_center_snapshot_sha256": context["state_center_snapshot_sha256"],
        }


def _persistent_router_decision_payloads() -> dict[str, dict[str, object]]:
    return {
        "research_decision_package": {
            "research_decision_package_id": "rdp-1",
            "method_decision_ref": "method-1",
            "modeling_decision_ref": "model-1",
            "parameter_decision_set_refs": ["params-1"],
        },
        "method_decision": {
            "method_decision_id": "method-1",
            "selected_workflow_ref": "workflow-1",
            "method_profile_ref": "method-profile-1",
        },
        "modeling_decision": {
            "modeling_decision_id": "model-1",
            "selected_workflow_ref": "workflow-1",
        },
        "parameter_decision_set": {
            "parameter_decision_set_id": "params-1",
            "selected_workflow_ref": "workflow-1",
            "domain": "md",
        },
    }


def _persistent_authority_models():
    from chem_compute_campaign.research_decision import (
        CampaignSpecModel,
        MethodDecisionModel,
        ModelingDecisionModel,
        ParameterDecisionSetModel,
        ResearchDecisionPackageModel,
    )
    from chem_compute_campaign.task_graph import ResearchDecisionTaskGraphModel

    from chem_compute_ops import PersistentExecutionAuthorityModels

    return PersistentExecutionAuthorityModels(
        research_decision_package=ResearchDecisionPackageModel,
        method_decision=MethodDecisionModel,
        modeling_decision=ModelingDecisionModel,
        parameter_decision_set=ParameterDecisionSetModel,
        campaign_spec=CampaignSpecModel,
        task_graph=ResearchDecisionTaskGraphModel,
    )


def _router_authority_context() -> dict[str, object]:
    payloads = _persistent_router_decision_payloads()
    return {
        "research_decision_package_ref": "rdp-1",
        "research_decision_package_version": 1,
        "research_decision_package_sha256": scientific_decision_content_sha256(
            "research_decision_package", "rdp-1", 1, payloads["research_decision_package"]
        ),
        "method_decision_ref": "method-1",
        "method_decision_version": 1,
        "method_decision_sha256": scientific_decision_content_sha256(
            "method_decision", "method-1", 1, payloads["method_decision"]
        ),
        "modeling_decision_ref": "model-1",
        "modeling_decision_version": 1,
        "modeling_decision_sha256": scientific_decision_content_sha256(
            "modeling_decision", "model-1", 1, payloads["modeling_decision"]
        ),
        "parameter_decision_set_refs": ["params-1"],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": [
            scientific_decision_content_sha256(
                "parameter_decision_set", "params-1", 1, payloads["parameter_decision_set"]
            )
        ],
        "task_graph_ref": "graph-1",
        "task_node_ref": "node-1",
        "task_center_admission_ref": "admission-1",
        "state_center_snapshot_ref": "snapshot-1",
        "state_center_snapshot_sha256": "e" * 64,
    }


def test_compute_router_authority_readback_requires_lifecycle_writer_before_handler(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    resolver = _RouterAuthorityFixture()
    task_resolver = _RouterTaskAuthorityFixture(resolver)
    mcp_server.configure_decision_authority_resolver(resolver)
    mcp_server.configure_task_authority_resolver(task_resolver)
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="lifecycle writer unavailable fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": _router_authority_context(),
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.authority-without-writer",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.authority-without-writer",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [
                        {"ref_id": "input.authority-without-writer", "ref_type": "artifact"}
                    ],
                    "input_sha256": "1" * 64,
                },
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)
    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "execution_lifecycle_authority_unavailable"
    assert len(resolver.calls) == 4
    assert calls == []


@pytest.mark.parametrize(
    "failure", ["missing", "revoked", "binding mismatch", "cross-ref mismatch"]
)
def test_compute_router_authority_readback_fail_closed(monkeypatch, failure: str) -> None:
    mcp_server = load_chem_mcp_server()
    resolver = _RouterAuthorityFixture(failure)
    task_resolver = _RouterTaskAuthorityFixture(resolver)
    mcp_server.configure_decision_authority_resolver(resolver)
    mcp_server.configure_task_authority_resolver(task_resolver)
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="execution fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": _router_authority_context(),
                "arguments": {},
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)
    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_unresolved"
    assert calls == []


def test_compute_router_authority_readback_requires_configured_resolver(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    mcp_server.configure_decision_authority_resolver(None)
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="execution fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "remote-cluster",
            "tool": tool.name,
            "decision_context": _router_authority_context(),
            "arguments": {},
            "execution_mode": "controlled",
        }
    )
    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_unresolved"
    assert calls == []


class _PersistentRouterDecisionResolver:
    def __init__(self, store: object) -> None:
        self.store = store

    def resolve_decision_bundle(self, **kwargs: object) -> dict[str, object]:
        payloads = _persistent_router_decision_payloads()
        return {
            "research_decision_package": {
                "record": SimpleNamespace(
                    decision_ref=kwargs["research_decision_package_ref"],
                    version=kwargs["research_decision_package_version"],
                    content_sha256=scientific_decision_content_sha256(
                        "research_decision_package",
                        "rdp-1",
                        1,
                        payloads["research_decision_package"],
                    ),
                    payload=payloads["research_decision_package"],
                ),
                "model": SimpleNamespace(
                    model_dump=lambda **dump_kwargs: {"research_decision_package_id": "rdp-1"}
                ),
            },
            "method_decision": {
                "record": SimpleNamespace(
                    decision_ref="method-1",
                    version=1,
                    content_sha256=scientific_decision_content_sha256(
                        "method_decision", "method-1", 1, payloads["method_decision"]
                    ),
                    payload=payloads["method_decision"],
                )
            },
            "modeling_decision": {
                "record": SimpleNamespace(
                    decision_ref="model-1",
                    version=1,
                    content_sha256=scientific_decision_content_sha256(
                        "modeling_decision", "model-1", 1, payloads["modeling_decision"]
                    ),
                    payload=payloads["modeling_decision"],
                )
            },
            "parameter_decision_sets": [
                {
                    "record": SimpleNamespace(
                        decision_ref="params-1",
                        version=1,
                        content_sha256=scientific_decision_content_sha256(
                            "parameter_decision_set",
                            "params-1",
                            1,
                            payloads["parameter_decision_set"],
                        ),
                        payload=payloads["parameter_decision_set"],
                    )
                }
            ],
        }


class _PersistentRouterTaskAuthority:
    def __init__(self, store: object, *, graph_id: str = "graph-1") -> None:
        self.store = store
        self.graph_id = graph_id

    def read_authority_snapshot(self, admission_id: str, **kwargs: object) -> object:
        context = _router_authority_context()
        return SimpleNamespace(
            admission=SimpleNamespace(
                admission_id=admission_id,
                research_decision_package_ref="rdp-1",
                task_node_refs=["node-1"],
                authorization_ticket_refs=["authorization.router.sqlite"],
            ),
            research_decision_package=SimpleNamespace(
                model_dump=lambda **dump_kwargs: {"research_decision_package_id": "rdp-1"}
            ),
            task_graph=SimpleNamespace(
                model_dump=lambda **dump_kwargs: {
                    "task_graph_id": self.graph_id,
                    "decision_authority_source": "durable_authority",
                    "research_decision_package_version": 1,
                    "research_decision_package_sha256": context["research_decision_package_sha256"],
                    "method_decision_ref": "method-1",
                    "method_decision_version": 1,
                    "method_decision_sha256": context["method_decision_sha256"],
                    "modeling_decision_ref": "model-1",
                    "modeling_decision_version": 1,
                    "modeling_decision_sha256": context["modeling_decision_sha256"],
                    "parameter_decision_set_refs": ["params-1"],
                    "parameter_decision_set_versions": [1],
                    "parameter_decision_set_sha256": context["parameter_decision_set_sha256"],
                    "nodes": [
                        {
                            "node_id": "node-1",
                            "node_type": "engine_task_plan",
                            "engine_family": "vasp",
                            "owner_package": "chem_compute_vasp",
                            "task_ref_id": "task-1",
                            "task_ref_type": "vasp_task",
                            "is_executable": True,
                            "research_decision_package_ref": "rdp-1",
                            "method_decision_ref": "method-1",
                            "modeling_decision_ref": "model-1",
                            "parameter_decision_set_refs": ["params-1"],
                        }
                    ],
                }
            ),
            revision=3,
            payload_sha256="e" * 64,
        )


def _persistent_router_resolver(*, graph_id: str = "graph-1"):
    from chem_compute_ops.persistent_task_authority import (
        PersistentExecutionAuthorityResolver,
        authority_snapshot_ref,
    )

    store = object()
    decision_resolver = _PersistentRouterDecisionResolver(store)
    task_authority = _PersistentRouterTaskAuthority(store, graph_id=graph_id)
    resolver = PersistentExecutionAuthorityResolver(
        decision_resolver=decision_resolver,
        task_authority=task_authority,
        models=_persistent_authority_models(),
    )
    context = _router_authority_context()
    context["state_center_snapshot_ref"] = authority_snapshot_ref("admission-1", 3)
    context["state_center_snapshot_sha256"] = "e" * 64
    return resolver, context


def test_compute_router_uses_real_persistent_composite_authority(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    resolver, context = _persistent_router_resolver()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_targets",
        description="persistent authority fixture",
        input_schema=mcp_server.passthrough_object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "ok", payload
    assert payload["handler_executed"] is True
    assert calls == [{}]


def test_compute_router_blocks_execution_without_lifecycle_write_authority(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    resolver, context = _persistent_router_resolver()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="lifecycle write authority fixture",
        input_schema=mcp_server.passthrough_object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.without-writer",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.without-writer",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.without-writer", "ref_type": "artifact"}],
                    "input_sha256": "1" * 64,
                },
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "error", payload
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "execution_lifecycle_authority_unavailable"
    assert calls == []


def test_compute_router_blocks_real_persistent_composite_authority_drift(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    resolver, context = _persistent_router_resolver(graph_id="graph-other")
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="persistent authority drift fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_unresolved"
    assert calls == []


def test_compute_router_reads_real_sqlite_authority_after_resolver_rebuild(
    monkeypatch, tmp_path: Path
) -> None:
    """Prove the router gate uses durable decision and task/state records."""

    from chem_compute_campaign.research_decision import (
        MethodDecisionModel,
        ModelingDecisionModel,
        ParameterDecisionSetModel,
        ResearchDecisionPackageModel,
        compile_campaign_spec_from_research_decision,
        compile_task_graph_from_research_decision,
    )
    from chem_compute_core.execution_lifecycle import ExecutionLifecycleStage
    from chem_compute_core.state_center import (
        StateTransitionRequest,
        build_state_explanation,
        record_state_transition,
    )
    from chem_compute_ops.task_center import (
        TaskCenterAdmissionRequest,
        admit_task_graph_to_task_center,
    )

    from chem_compute_core import CanonicalExecutionChain, DomainRef, SideEffectLevel
    from chem_compute_ops import (
        DecisionAuthorityResolver,
        PersistentTaskAuthority,
        SqliteDurableStateStore,
        authority_snapshot_ref,
        decision_content_sha256,
    )

    fixture_root = Path(__file__).resolve().parents[3] / "fixtures" / "campaign"
    package = ResearchDecisionPackageModel.model_validate(
        json.loads(
            (fixture_root / "research_decision_package_adsorption.json").read_text(encoding="utf-8")
        )["payload"]
    )
    decision_bundle = json.loads(
        (fixture_root / "method_modeling_parameter_adsorption.json").read_text(encoding="utf-8")
    )["payload"]
    method = MethodDecisionModel.model_validate(decision_bundle["method_decision"])
    modeling = ModelingDecisionModel.model_validate(decision_bundle["modeling_decision"])
    parameter = ParameterDecisionSetModel.model_validate(decision_bundle["parameter_decision_set"])
    hashes = {
        kind: decision_content_sha256(
            kind,
            getattr(
                decision,
                {
                    "research_decision_package": "research_decision_package_id",
                    "method_decision": "method_decision_id",
                    "modeling_decision": "modeling_decision_id",
                    "parameter_decision_set": "parameter_decision_set_id",
                }[kind],
            ),
            1,
            decision.model_dump(mode="json"),
        )
        for kind, decision in (
            ("research_decision_package", package),
            ("method_decision", method),
            ("modeling_decision", modeling),
            ("parameter_decision_set", parameter),
        )
    }
    campaign = compile_campaign_spec_from_research_decision({"research_decision_package": package})
    task_graph = compile_task_graph_from_research_decision(
        {
            "research_decision_package": package,
            "decision_authority_bindings": {
                "research_decision_package": {
                    "decision_kind": "research_decision_package",
                    "decision_ref": package.research_decision_package_id,
                    "version": 1,
                    "content_sha256": hashes["research_decision_package"],
                },
                "method_decision": {
                    "decision_kind": "method_decision",
                    "decision_ref": method.method_decision_id,
                    "version": 1,
                    "content_sha256": hashes["method_decision"],
                },
                "modeling_decision": {
                    "decision_kind": "modeling_decision",
                    "decision_ref": modeling.modeling_decision_id,
                    "version": 1,
                    "content_sha256": hashes["modeling_decision"],
                },
                "parameter_decision_sets": [
                    {
                        "decision_kind": "parameter_decision_set",
                        "decision_ref": parameter.parameter_decision_set_id,
                        "version": 1,
                        "content_sha256": hashes["parameter_decision_set"],
                    }
                ],
            },
        }
    )
    domain_node = campaign.domain_nodes[0]
    admission_request = TaskCenterAdmissionRequest(
        admission_id="admission.router.sqlite",
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=task_graph,
        research_decision_package_ref=package.research_decision_package_id,
        campaign_ref=campaign.campaign_id,
        task_graph_ref=task_graph.task_graph_id,
        task_node_refs=[node.node_id for node in task_graph.nodes if node.is_executable],
        node_payloads=campaign.domain_nodes,
        authorization_ticket_refs=["authorization.router.sqlite"],
        artifact_expectation_refs=domain_node["artifact_expectation_refs"],
        provenance_expectation_refs=package.provenance_refs,
        evidence_expectation_refs=domain_node["evidence_expectation_refs"],
        requested_side_effect_level=SideEffectLevel.P0,
        qualification_ceiling="engineering_validation_only",
        operator="operator.router.sqlite",
    )
    admission = admit_task_graph_to_task_center(admission_request)
    transition = record_state_transition(
        StateTransitionRequest(
            transition_id="transition.router.sqlite",
            authoritative_ref=task_graph.task_graph_id,
            state_family="task_graph",
            previous_state="validated",
            current_state="persistence_pending",
            actor="operator.router.sqlite",
            next_actions=admission.next_actions,
            evidence_refs=admission.evidence_expectation_refs,
            metadata={"admission_id": admission.admission_id},
        )
    )
    explanation = build_state_explanation(transition)
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    database_path = evidence_root / "authority.sqlite3"
    write_store = SqliteDurableStateStore(database_path=database_path)
    decision_authority = DecisionAuthorityResolver(store=write_store)
    for kind, decision in (
        ("research_decision_package", package),
        ("method_decision", method),
        ("modeling_decision", modeling),
        ("parameter_decision_set", parameter),
    ):
        decision_authority.write_decision(
            decision_kind=kind,
            decision=decision,
            version=1,
            issuer_ref="issuer.router.sqlite",
            source_refs=[f"fixture:{kind}"],
        )
    task_authority = PersistentTaskAuthority(store=write_store)
    task_authority.write_research_decision_package(package)
    task_authority.write_task_center_admission(admission_request)
    task_authority.write_state_transition(transition)
    task_authority.write_state_explanation(explanation)
    task_authority.write_authority_snapshot(
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=task_graph,
        admission=admission,
        transition=transition,
        explanation=explanation,
    )

    read_store = SqliteDurableStateStore(database_path=database_path)
    rebuilt_tasks = PersistentTaskAuthority(store=read_store)
    context = {
        "research_decision_package_ref": package.research_decision_package_id,
        "research_decision_package_version": 1,
        "research_decision_package_sha256": hashes["research_decision_package"],
        "method_decision_ref": method.method_decision_id,
        "method_decision_version": 1,
        "method_decision_sha256": hashes["method_decision"],
        "modeling_decision_ref": modeling.modeling_decision_id,
        "modeling_decision_version": 1,
        "modeling_decision_sha256": hashes["modeling_decision"],
        "parameter_decision_set_refs": [parameter.parameter_decision_set_id],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": [hashes["parameter_decision_set"]],
        "task_graph_ref": task_graph.task_graph_id,
        "task_node_ref": next(node.node_id for node in task_graph.nodes if node.is_executable),
        "task_center_admission_ref": admission.admission_id,
        "state_center_snapshot_ref": authority_snapshot_ref(admission.admission_id, 1),
        "state_center_snapshot_sha256": "",  # filled from the durable readback below
    }
    snapshot = rebuilt_tasks.read_authority_snapshot(
        admission.admission_id,
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(task_graph),
        snapshot_ref=context["state_center_snapshot_ref"],
    )
    assert snapshot is not None
    context["state_center_snapshot_sha256"] = snapshot.payload_sha256

    mcp_server = load_chem_mcp_server()
    import execution_authority

    try:
        monkeypatch.setenv("CHEM_COMPUTE_AUTHORITY_DB", str(database_path))
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
        monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)
        mcp_server._configure_persistent_authority_from_environment()
        rebuilt_decisions = execution_authority.configured_decision_authority_resolver()
        resolver = execution_authority.configured_task_authority_resolver()
        assert rebuilt_decisions is not None
        assert resolver is not None
        assert rebuilt_decisions.store is resolver.store

        calls: list[dict[str, object]] = []
        chain_ref_drift: str | None = None

        def handler(arguments: dict[str, object]) -> dict[str, object]:
            nonlocal chain_ref_drift
            receipt = execution_authority.active_decision_authority_receipt()
            assert receipt is not None
            receipt["decision_consumption"]["method_decision"]["decision_ref"] = "tampered-copy"
            fresh_receipt = execution_authority.active_decision_authority_receipt()
            assert fresh_receipt is not None
            assert (
                fresh_receipt["decision_consumption"]["method_decision"]["decision_ref"]
                == method.method_decision_id
            )
            receipt = fresh_receipt
            calls.append({"arguments": arguments, "authority_receipt": receipt})
            current_attempt = resolver.task_authority.read_execution_attempt(
                "attempt.router.sqlite"
            )
            assert current_attempt is not None
            parser_ref = None
            qualification_ref = None
            canonical_chain = None
            if current_attempt.stage == ExecutionLifecycleStage.COLLECTED:
                parser_ref = DomainRef(
                    ref_id=(
                        "parser.drift" if chain_ref_drift == "parser" else "parser.router.sqlite"
                    ),
                    ref_type="parser_receipt",
                )
                canonical_chain = CanonicalExecutionChain.issue(
                    research_decision_package_ref=current_attempt.decision_package_ref,
                    task_graph_ref=current_attempt.task_graph_ref,
                    task_ref=current_attempt.task_ref,
                    submission_request_ref=DomainRef(
                        ref_id="submission.router.sqlite", ref_type="submission_request"
                    ),
                    run_ref=current_attempt.run_ref,
                    parser_receipt_ref=DomainRef(
                        ref_id="parser.router.sqlite", ref_type="parser_receipt"
                    ),
                )
            elif current_attempt.stage == ExecutionLifecycleStage.PARSED:
                parser_ref = DomainRef(
                    ref_id=(
                        "parser.drift"
                        if chain_ref_drift == "persisted_parser"
                        else "parser.router.sqlite"
                    ),
                    ref_type="parser_receipt",
                )
                qualification_ref = DomainRef(
                    ref_id=(
                        "qualification.drift"
                        if chain_ref_drift == "qualification"
                        else "qualification.router.sqlite"
                    ),
                    ref_type="qualification_result",
                )
                canonical_chain = CanonicalExecutionChain.issue(
                    research_decision_package_ref=current_attempt.decision_package_ref,
                    task_graph_ref=current_attempt.task_graph_ref,
                    task_ref=current_attempt.task_ref,
                    submission_request_ref=DomainRef(
                        ref_id="submission.router.sqlite", ref_type="submission_request"
                    ),
                    run_ref=current_attempt.run_ref,
                    parser_receipt_ref=current_attempt.parser_receipt_ref,
                    qualification_result_ref=DomainRef(
                        ref_id="qualification.router.sqlite",
                        ref_type="qualification_result",
                    ),
                )
            result = {
                "status": "ok",
                "run_ref": {"ref_id": "run.router.sqlite", "ref_type": "run"},
                "scheduler_job_ref": {
                    "ref_id": "job.router.sqlite",
                    "ref_type": "scheduler_job",
                },
                "artifact_refs": [{"ref_id": "artifact.router.sqlite", "ref_type": "artifact"}],
            }
            if parser_ref is not None:
                result["parser_receipt_ref"] = parser_ref.model_dump(mode="json")
            if qualification_ref is not None:
                result["qualification_result_ref"] = qualification_ref.model_dump(mode="json")
            if canonical_chain is not None:
                result["canonical_execution_chain"] = canonical_chain.model_dump(mode="json")
                if chain_ref_drift == "nested_chain":
                    result["result"] = {
                        "canonical_execution_chain": CanonicalExecutionChain.issue(
                            research_decision_package_ref=canonical_chain.research_decision_package_ref,
                            task_graph_ref=canonical_chain.task_graph_ref,
                            task_ref=canonical_chain.task_ref,
                            submission_request_ref=DomainRef(
                                ref_id="submission.drift", ref_type="submission_request"
                            ),
                            run_ref=canonical_chain.run_ref,
                            parser_receipt_ref=canonical_chain.parser_receipt_ref,
                            qualification_result_ref=canonical_chain.qualification_result_ref,
                        ).model_dump(mode="json")
                    }
                elif chain_ref_drift == "nested_parser":
                    result["result"] = {
                        "parser_receipt_ref": {
                            "ref_id": "parser.drift",
                            "ref_type": "parser_receipt",
                        }
                    }
            return result

        tool = mcp_server.ToolSpec(
            name="remote_run_command",
            description="real sqlite authority fixture",
            input_schema=mcp_server.object_schema(properties={}),
            handler=handler,
        )
        monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
        accepted = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.router.sqlite",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.router.sqlite",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
                    "input_sha256": "1" * 64,
                },
            }
        )
        auto_binding = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
            }
        )
        assert auto_binding["status"] == "ok", auto_binding
        assert auto_binding["handler_executed"] is True
        auto_lifecycle = auto_binding["result"]["execution_lifecycle"]
        assert auto_lifecycle["attempt_ref"].startswith("attempt.auto.")
        assert [
            item.stage.value
            for item in resolver.task_authority.read_execution_attempt_history(
                "attempt.router.sqlite"
            )
        ] == ["prepared"]
        assert len(calls) == 2

        out_of_order = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.router.sqlite",
                    "action_kind": "observe",
                    "authorization_ref": {
                        "ref_id": "authorization.router.sqlite",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
                    "input_sha256": "1" * 64,
                },
            }
        )
        assert out_of_order["status"] == "error"
        assert out_of_order["handler_executed"] is False
        assert out_of_order["error"]["code"] == "execution_lifecycle_transition_invalid"
        assert len(calls) == 2

        drifted_binding = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.router.sqlite",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.router.sqlite",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
                    "input_sha256": "2" * 64,
                },
            }
        )
        assert drifted_binding["status"] == "error"
        assert drifted_binding["handler_executed"] is False
        assert drifted_binding["error"]["code"] == "execution_lifecycle_binding_drift"
        assert len(calls) == 2

        assert accepted["handler_executed"] is True, accepted
        lifecycle = accepted["result"].get("execution_lifecycle")
        assert lifecycle["stage"] == "prepared"
        assert [
            item.stage.value
            for item in resolver.task_authority.read_execution_attempt_history(
                "attempt.router.sqlite"
            )
        ] == ["prepared"]

        lifecycle_binding = {
            "attempt_ref": "attempt.router.sqlite",
            "authorization_ref": {
                "ref_id": "authorization.router.sqlite",
                "ref_type": "authorization_ticket",
            },
            "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
            "input_sha256": "1" * 64,
        }

        def advance_lifecycle(action_kind: str) -> dict[str, object]:
            advanced = mcp_server.chem_compute_call_tool(
                {
                    "server": "remote-cluster",
                    "tool": tool.name,
                    "decision_context": context,
                    "arguments": {},
                    "execution_binding": {
                        **lifecycle_binding,
                        "action_kind": action_kind,
                    },
                }
            )
            return advanced

        for action_kind in ("submit", "observe", "collect"):
            advanced = advance_lifecycle(action_kind)
            assert advanced["status"] == "ok", advanced
            assert advanced["handler_executed"] is True, advanced

        chain_ref_drift = "parser"
        rejected_parse = advance_lifecycle("parse")
        assert rejected_parse["status"] == "error"
        assert rejected_parse["handler_executed"] is True
        assert rejected_parse["error"]["code"] == "execution_lifecycle_persist_failed", (
            rejected_parse
        )
        assert resolver.task_authority.read_execution_attempt("attempt.router.sqlite").stage == (
            ExecutionLifecycleStage.COLLECTED
        )

        for drift in ("nested_chain", "nested_parser"):
            chain_ref_drift = drift
            rejected_nested = advance_lifecycle("parse")
            assert rejected_nested["status"] == "error", rejected_nested
            assert rejected_nested["error"]["code"] == "execution_lifecycle_persist_failed"
            assert resolver.task_authority.read_execution_attempt(
                "attempt.router.sqlite"
            ).stage == (ExecutionLifecycleStage.COLLECTED)

        chain_ref_drift = None
        parsed = advance_lifecycle("parse")
        assert parsed["status"] == "ok", parsed
        assert parsed["handler_executed"] is True, parsed

        for drift in ("qualification", "persisted_parser"):
            chain_ref_drift = drift
            rejected_qualification = advance_lifecycle("qualification")
            assert rejected_qualification["status"] == "error", rejected_qualification
            assert rejected_qualification["handler_executed"] is True
            assert rejected_qualification["error"]["code"] == "execution_lifecycle_persist_failed"
            assert resolver.task_authority.read_execution_attempt(
                "attempt.router.sqlite"
            ).stage == (ExecutionLifecycleStage.PARSED)

        chain_ref_drift = None
        qualified = advance_lifecycle("qualification")
        assert qualified["status"] == "ok", qualified
        assert qualified["handler_executed"] is True, qualified

        attempt_history = resolver.task_authority.read_execution_attempt_history(
            "attempt.router.sqlite"
        )
        assert [item.stage.value for item in attempt_history] == [
            "prepared",
            "submitted",
            "observed",
            "collected",
            "parsed",
            "qualified",
        ]
        assert attempt_history[-2].canonical_execution_chain is not None
        assert attempt_history[-2].canonical_execution_chain.parser_receipt_ref == (
            attempt_history[-2].parser_receipt_ref
        )
        assert attempt_history[-2].canonical_execution_chain.qualification_result_ref is None
        assert attempt_history[-1].canonical_execution_chain is not None
        assert attempt_history[-1].canonical_execution_chain.parser_receipt_ref == (
            attempt_history[-1].parser_receipt_ref
        )
        assert attempt_history[-1].canonical_execution_chain.qualification_result_ref == (
            attempt_history[-1].qualification_result_ref
        )
        restarted_authority = PersistentTaskAuthority(
            store=SqliteDurableStateStore(database_path=database_path)
        )
        restarted_history = restarted_authority.read_execution_attempt_history(
            "attempt.router.sqlite"
        )
        assert [item.stage.value for item in restarted_history] == [
            "prepared",
            "submitted",
            "observed",
            "collected",
            "parsed",
            "qualified",
        ]
        assert restarted_history[-2].canonical_execution_chain == (
            attempt_history[-2].canonical_execution_chain
        )
        assert restarted_history[-1].canonical_execution_chain == (
            attempt_history[-1].canonical_execution_chain
        )
        assert len(calls) == 12
        consumption = calls[0]["authority_receipt"]["decision_consumption"]
        assert consumption["research_decision_package"]["decision_ref"] == (
            package.research_decision_package_id
        )
        assert consumption["method_decision"]["content_sha256"] == hashes["method_decision"]
        assert calls[0]["authority_receipt"]["task_node_ref"] == context["task_node_ref"]
        assert execution_authority.active_decision_authority_receipt() is None

        unknown_node = dict(context)
        unknown_node["task_node_ref"] = "node.unknown"
        rejected_node = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": unknown_node,
                "arguments": {},
            }
        )
        assert rejected_node["status"] == "error"
        assert rejected_node["handler_executed"] is False
        assert rejected_node["error"]["code"] == "decision_authority_unresolved"
        assert len(calls) == 12

        rebuilt_decisions.revoke(
            decision_kind="method_decision",
            decision_ref=method.method_decision_id,
            version=1,
            reason="fixture revocation",
            expected_store_revision=1,
        )
        assert accepted["handler_executed"] is True
        assert len(calls) == 12

        rejected = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
            }
        )
        assert rejected["status"] == "error"
        assert rejected["handler_executed"] is False
        assert rejected["error"]["code"] == "decision_authority_unresolved"
        assert len(calls) == 12
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)


def test_router_authority_to_bytes_to_parser_qualification_chain(monkeypatch) -> None:
    """Exercise one local MCP call across authority, bytes, parser, and qualification."""

    from chem_compute_core.contracts import EngineFamily, EvidenceLevel, GateStatus
    from chem_compute_core.input_manifest import (
        compiled_input_file_binding,
        issue_decision_bound_input_manifest,
    )

    from chem_compute_core import (
        CanonicalExecutionChain,
        CanonicalExecutionContext,
        ClaimEligibility,
        DomainRef,
        ParserReceipt,
        QualificationResult,
        ScientificDecisionContext,
    )

    mcp_server = load_chem_mcp_server()
    resolver, authority_context = _persistent_router_resolver()
    decision_context = ScientificDecisionContext.model_validate(authority_context)
    manifest = issue_decision_bound_input_manifest(
        engine_family=EngineFamily.MD,
        candidate_ref="md-input.integration",
        decision_context=decision_context,
        files=(
            compiled_input_file_binding(
                relative_path="md-protocol.json",
                role="md_compiled_protocol",
                content=b'{"temperature_k":300}',
            ),
        ),
    )
    execution_context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp-1", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph-1", ref_type="task_graph"),
        task_ref=DomainRef(ref_id="task-1", ref_type="calculation_task"),
        submission_request_ref=DomainRef(ref_id="submit-1", ref_type="submission_request"),
        run_ref=DomainRef(ref_id="run-1", ref_type="run"),
    )
    chain = CanonicalExecutionChain.issue(
        research_decision_package_ref=execution_context.research_decision_package_ref,
        task_graph_ref=execution_context.task_graph_ref,
        task_ref=execution_context.task_ref,
        submission_request_ref=execution_context.submission_request_ref,
        run_ref=execution_context.run_ref,
    )
    parser_receipt = ParserReceipt.issue(
        engine=EngineFamily.MD,
        task_ref=execution_context.task_ref,
        canonical_execution_context=execution_context,
        parsed_result_ref=DomainRef(ref_id="parsed-1", ref_type="parsed_result"),
        artifact_refs=[DomainRef(ref_id="artifact-1", ref_type="artifact")],
        evidence_ref=DomainRef(ref_id="evidence-1", ref_type="evidence_record"),
        gate_ref=DomainRef(ref_id="gate-1", ref_type="gate_result"),
        provenance_ref=DomainRef(ref_id="provenance-1", ref_type="provenance_event"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.PASS,
        limitations=["fixture replay only"],
    )
    qualification = QualificationResult.issue(
        parser_receipt=parser_receipt,
        qualification_gate_refs=[DomainRef(ref_id="qualification-gate-1", ref_type="gate_result")],
        evidence_ref=DomainRef(ref_id="evidence-1", ref_type="evidence_record"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.BLOCKED,
        limitations=["authorized real compute required"],
    )
    staged_chain = chain.bind_parser_receipt(parser_receipt).bind_qualification_result(
        qualification
    )
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="md_execute_fixture",
        description="fixture-only cross-stage authority chain",
        input_schema=mcp_server.passthrough_object_schema(properties={}),
        handler=lambda arguments: (
            calls.append(arguments)
            or {
                "status": "ok",
                "decision_to_bytes": {
                    "candidate_sha256": manifest.candidate_sha256,
                    "manifest_sha256": manifest.manifest_sha256,
                },
                "parser_receipt_ref": staged_chain.parser_receipt_ref.ref_id,
                "qualification_result_ref": staged_chain.qualification_result_ref.ref_id,
                "scientific_claims_permitted": qualification.scientific_claims_permitted,
            }
        ),
    )
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": authority_context,
                "arguments": {},
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "ok", payload.get("error")
    assert payload["handler_executed"] is True
    assert payload["result"]["decision_to_bytes"]["candidate_sha256"] == manifest.candidate_sha256
    assert payload["result"]["parser_receipt_ref"] == parser_receipt.ref().ref_id
    assert payload["result"]["qualification_result_ref"] == qualification.ref().ref_id
    assert payload["result"]["scientific_claims_permitted"] is False
    assert calls == [{}]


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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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
    monkeypatch.setattr(mcp_server, "build_tools", lambda server: {tool.name: tool})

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


def test_compute_router_exposes_generic_campaign_tools() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        names = {
            tool["name"]
            for tool in mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )["result"]["tools"]
        }
    finally:
        process.kill()

    assert "chem_compute_campaign_validate_ledger" in names
    assert "chem_compute_campaign_evaluate_resource_policy" in names
    assert "chem_compute_campaign_idempotency_check" in names
    assert "chem_compute_campaign_discover_artifacts" in names
    assert "chem_compute_campaign_plan_followups" in names
    assert "chem_compute_campaign_record_recovery_lineage" in names
    assert "chem_compute_campaign_plan_dag" in names
    assert "chem_compute_campaign_evaluate_triggers" in names
    assert "chem_compute_campaign_evidence_matrix" in names
    assert "chem_compute_campaign_hash_manifest" in names
    assert "chem_compute_campaign_plan_candidate_structures" in names
    assert "chem_compute_text_input_hygiene" in names
    assert "chem_compute_side_effect_policy" in names


def test_compute_campaign_validate_ledger_finds_ready_and_blocked_tasks() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_validate_ledger",
            {
                "ledger": {
                    "campaign_id": "generic-campaign",
                    "tasks": [
                        {
                            "task_id": "parent",
                            "engine": "gaussian",
                            "workdir": "/remote/parent",
                            "job_id": "41001",
                            "run_id": "run-parent",
                            "attempt_id": "attempt-parent",
                            "state": "COMPLETED",
                            "gate": {"status": "PASS"},
                            "evidence": [{"kind": "log", "path": "/remote/parent/a.log"}],
                            "completion_receipt": build_completion_output_receipt(
                                task_id="parent",
                                run_id="run-parent",
                                attempt_id="attempt-parent",
                                output_refs=["/remote/parent/a.log"],
                            ).model_dump(mode="json"),
                        },
                        {
                            "task_id": "child",
                            "engine": "vasp",
                            "deps": ["parent"],
                            "workdir": "/remote/child",
                            "state": "STAGED",
                            "gate": {"status": "PENDING"},
                        },
                        {
                            "task_id": "blocked",
                            "engine": "gaussian",
                            "deps": ["missing"],
                            "workdir": "/remote/blocked",
                            "state": "STAGED",
                        },
                    ],
                }
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["ready_task_ids"] == ["child"]
    assert payload["blocked_tasks"][0]["task_id"] == "blocked"
    assert payload["blocked_tasks"][0]["missing_deps"] == ["missing"]
    assert payload["schema"]["required_task_fields"] == [
        "task_id",
        "engine",
        "workdir",
        "state",
    ]


def test_compute_campaign_validate_ledger_reports_unknown_task_state() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_validate_ledger",
            {
                "ledger": {
                    "campaign_id": "unknown-state-campaign",
                    "tasks": [
                        {
                            "task_id": "typo-task",
                            "engine": "vasp",
                            "workdir": "/remote/typo-task",
                            "state": "RREAY",
                        }
                    ],
                }
            },
            1,
        )
    finally:
        process.kill()

    assert payload["ready_task_ids"] == []
    assert payload["blocked_tasks"] == [
        {
            "task_id": "typo-task",
            "state": "RREAY",
            "blockers": ["task_state_unrecognized"],
        }
    ]


def test_compute_campaign_resource_policy_evaluator_explains_rejections() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_evaluate_resource_policy",
            {
                "nodes": [
                    {
                        "node": "cn2",
                        "state": "idle",
                        "node_class": 52,
                        "eligible_partitions": ["52cores2"],
                        "eligible_for_full_node_submit": True,
                    },
                    {
                        "node": "cn5",
                        "state": "alloc",
                        "node_class": 64,
                        "eligible_partitions": ["64cores"],
                        "eligible_for_full_node_submit": False,
                    },
                    {
                        "node": "cn10",
                        "state": "idle",
                        "node_class": 104,
                        "eligible_partitions": ["104cores"],
                        "eligible_for_full_node_submit": True,
                    },
                ],
                "active_jobs": [
                    {
                        "job_id": "40655",
                        "name": "parent_dual_relax",
                        "state": "RUNNING",
                        "reason": "cn10",
                    }
                ],
                "policy": {
                    "allowed_node_classes": [52, 104],
                    "only_idle_nodes": True,
                    "avoid_nodes_with_running_jobs": True,
                    "avoid_job_name_regex": "vasp|relax",
                },
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert [node["node"] for node in payload["eligible_nodes"]] == ["cn2"]
    rejected = {node["node"]: node["reasons"] for node in payload["rejected_nodes"]}
    assert "node_has_avoided_running_job" in rejected["cn10"]
    assert "node_class_not_allowed" in rejected["cn5"]


def test_compute_campaign_idempotency_check_detects_existing_active_job() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_idempotency_check",
            {
                "task": {
                    "task_id": "task-a",
                    "workdir": "/remote/task-a",
                    "input_hash": "abc123",
                    "job_name": "task-a",
                },
                "active_jobs": [
                    {
                        "job_id": "41002",
                        "name": "task-a",
                        "state": "RUNNING",
                        "workdir": "/remote/task-a",
                        "input_hash": "abc123",
                    }
                ],
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "existing_active_job"
    assert payload["can_submit"] is False
    assert payload["existing_job"]["job_id"] == "41002"


def test_compute_campaign_artifact_followup_recovery_and_evidence_tools(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    log = workdir / "task.log"
    chk = workdir / "task.chk"
    log.write_text(
        "Step number 1\n Error termination via Lnk1e in l9999.exe\n"
        "Normal termination of Gaussian 16\n",
        encoding="utf-8",
    )
    chk.write_bytes(b"chk")
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        artifacts = call_mcp_tool(
            process,
            "chem_compute_campaign_discover_artifacts",
            {"workdir": str(workdir), "engine": "gaussian"},
            1,
        )
        followups = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_followups",
            {
                "task": {
                    "task_id": "ts1",
                    "task_family": "ts",
                    "engine": "gaussian",
                    "gate": {"status": "PASS"},
                }
            },
            2,
        )
        lineage = call_mcp_tool(
            process,
            "chem_compute_campaign_record_recovery_lineage",
            {
                "parent_task": {"task_id": "irc1", "route": "# irc"},
                "recovery_task": {"task_id": "irc1_recovery", "route": "# irc"},
                "failure_class": "irc_stepsize",
                "changed_parameters": {"StepSize": 5},
            },
            3,
        )
        evidence = call_mcp_tool(
            process,
            "chem_compute_campaign_evidence_matrix",
            {
                "tasks": [
                    {
                        "task_id": "ts1",
                        "claim": "TS validated",
                        "gate": {"status": "PASS_WITH_CAVEAT", "warnings": ["irc_required"]},
                        "evidence": [{"kind": "log", "path": str(log)}],
                    }
                ]
            },
            4,
        )
        hashes = call_mcp_tool(
            process,
            "chem_compute_campaign_hash_manifest",
            {"paths": [str(log), str(chk)], "source_root": str(workdir)},
            5,
        )
    finally:
        process.kill()

    assert artifacts["status"] == "ok"
    assert artifacts["artifacts"]["log"]["path"].endswith("task.log")
    assert artifacts["artifacts"]["chk"]["confidence"] == "high"
    assert followups["gate_status"] == "PASS_WITH_CAVEAT"
    assert {item["type"] for item in followups["required_followups"]} == {"irc", "endpoint"}
    assert lineage["status"] == "ok"
    assert lineage["scientific_system_changed"] is False
    assert evidence["rows"][0]["gate_status"] == "PASS_WITH_CAVEAT"
    assert hashes["files"][0]["sha256"]
    assert hashes["files"][0]["relative_path"] == "task.log"


def test_compute_campaign_dag_triggers_and_side_effect_policy() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        dag = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_dag",
            {
                "tasks": [
                    {
                        "task_id": "scan",
                        "run_id": "run-scan",
                        "attempt_id": "attempt-scan",
                        "state": "COMPLETED",
                        "gate": {"status": "PASS"},
                        "completion_receipt": build_completion_output_receipt(
                            task_id="scan",
                            run_id="run-scan",
                            attempt_id="attempt-scan",
                            output_refs=["scan.out"],
                        ).model_dump(mode="json"),
                    },
                    {"task_id": "ts", "deps": ["scan"], "state": "STAGED"},
                    {"task_id": "irc", "deps": ["ts"], "state": "STAGED"},
                ]
            },
            1,
        )
        triggers = call_mcp_tool(
            process,
            "chem_compute_campaign_evaluate_triggers",
            {
                "metrics": {"barrier_ev": 0.82, "model_conflict": True},
                "triggers": [
                    {"name": "high_barrier", "metric": "barrier_ev", "op": ">=", "threshold": 0.8},
                    {
                        "name": "model_conflict",
                        "metric": "model_conflict",
                        "op": "==",
                        "value": True,
                    },
                ],
            },
            2,
        )
        policy = call_mcp_tool(process, "chem_compute_side_effect_policy", {}, 3)
    finally:
        process.kill()

    assert dag["ready_task_ids"] == ["ts"]
    assert dag["blocked_task_ids"] == ["irc"]
    assert {trigger["name"] for trigger in triggers["triggered"]} == {
        "high_barrier",
        "model_conflict",
    }
    assert policy["levels"]["P0_readonly"]["writes"] is False
    assert policy["levels"]["P5_remote_scheduler_write"]["requires_authorization"] is True


@pytest.mark.parametrize(
    ("state", "extra", "expected_blocker"),
    [
        ("FAILED", {}, "dependency_parent_failed"),
        ("CANCELLED", {}, "dependency_parent_cancelled"),
        ("UNKNOWN", {}, "dependency_parent_unknown"),
        ("COMPLETED", {}, "dependency_completion_receipt_missing"),
        (
            "COMPLETED",
            {"monitor_snapshot": {"freshness_status": "stale"}},
            "dependency_snapshot_stale",
        ),
        (
            "COMPLETED",
            {"receipt_task_id": "other-parent"},
            "dependency_completion_task_mismatch",
        ),
        (
            "COMPLETED",
            {"receipt_run_id": "other-run"},
            "dependency_completion_run_mismatch",
        ),
        (
            "COMPLETED",
            {"receipt_attempt_id": "other-attempt"},
            "dependency_completion_attempt_mismatch",
        ),
        (
            "COMPLETED",
            {"completion_receipt": {"receipt_id": "malformed"}},
            "dependency_completion_receipt_invalid",
        ),
    ],
)
def test_compute_campaign_dependency_gate_blocks_without_fresh_completion_receipt(
    state: str,
    extra: dict[str, object],
    expected_blocker: str,
) -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        parent = {
            "task_id": "parent",
            "engine": "gaussian",
            "workdir": "/remote/parent",
            "run_id": "run-parent",
            "attempt_id": "attempt-parent",
            "state": state,
        }
        if (
            state == "COMPLETED"
            and expected_blocker != "dependency_completion_receipt_missing"
            and "completion_receipt" not in extra
        ):
            parent["completion_receipt"] = build_completion_output_receipt(
                task_id=str(extra.get("receipt_task_id") or "parent"),
                run_id=str(extra.get("receipt_run_id") or "run-parent"),
                attempt_id=str(extra.get("receipt_attempt_id") or "attempt-parent"),
                output_refs=["/remote/parent/out.log"],
            ).model_dump(mode="json")
        parent.update(extra)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_validate_ledger",
            {
                "ledger": {
                    "campaign_id": "dependency-gate-campaign",
                    "tasks": [
                        parent,
                        {
                            "task_id": "child",
                            "engine": "vasp",
                            "workdir": "/remote/child",
                            "state": "STAGED",
                            "deps": ["parent"],
                        },
                    ],
                }
            },
            1,
        )
        dag_payload = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_dag",
            {
                "tasks": [
                    parent,
                    {"task_id": "child", "state": "STAGED", "deps": ["parent"]},
                ]
            },
            2,
        )
    finally:
        process.kill()

    assert payload["ready_task_ids"] == []
    blocked = next(item for item in payload["blocked_tasks"] if item["task_id"] == "child")
    assert expected_blocker in blocked["dependency_blockers"]["parent"]
    assert "child" in dag_payload["blocked_task_ids"]
    assert expected_blocker in dag_payload["dependency_blockers"]["child"]["parent"]


def test_compute_campaign_dependency_gate_accepts_matching_completion_receipt() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        receipt = build_completion_output_receipt(
            task_id="parent",
            run_id="run-parent",
            attempt_id="attempt-parent",
            output_refs=["/remote/parent/out.log"],
        ).model_dump(mode="json")
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_dag",
            {
                "tasks": [
                    {
                        "task_id": "parent",
                        "state": "COMPLETED",
                        "run_id": "run-parent",
                        "attempt_id": "attempt-parent",
                        "completion_receipt": receipt,
                    },
                    {"task_id": "child", "state": "STAGED", "deps": ["parent"]},
                ]
            },
            1,
        )
    finally:
        process.kill()

    assert payload["ready_task_ids"] == ["child"]
    assert payload["dependency_blockers"] == {}


def test_compute_campaign_plan_candidate_structures_builds_engine_neutral_manifest() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_candidate_structures",
            {
                "campaign_id": "generic-candidates",
                "remote_root": "/remote/campaign",
                "seeds": [
                    {
                        "seed_id": "slab-a",
                        "engine": "vasp",
                        "task_family": "adsorption",
                        "parent_task_id": "clean-slab",
                        "structure_source": "clean_slab.vasp",
                        "adsorbates": ["CO", "benzaldehyde"],
                        "sites": ["top", "bridge"],
                        "selection_rationale": "cover symmetry-distinct sites",
                    },
                    {
                        "seed_id": "frag-a",
                        "engine": "gaussian",
                        "task_family": "fragment",
                        "fragments": ["radical_pair", "closed_shell_product"],
                    },
                    {
                        "seed_id": "scan-a",
                        "engine": "gaussian",
                        "task_family": "scan",
                        "scan_coordinate": "B",
                        "atoms": [1, 18],
                        "scan_values": [5.8, 5.7],
                    },
                ],
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["campaign_id"] == "generic-candidates"
    assert payload["candidate_count"] == 8
    assert payload["candidate_manifest"][0]["task_id"] == "slab-a__CO__top"
    assert payload["candidate_manifest"][0]["engine"] == "vasp"
    assert payload["candidate_manifest"][0]["workdir"] == "/remote/campaign/slab-a__CO__top"
    assert payload["candidate_manifest"][0]["selection_rationale"] == [
        "cover symmetry-distinct sites"
    ]
    scan_candidates = [
        item for item in payload["candidate_manifest"] if item["task_family"] == "scan"
    ]
    assert scan_candidates[0]["scan"]["coordinate"] == "B"
    assert scan_candidates[0]["scan"]["value"] == 5.8
    assert payload["can_promote_to_success"] is False


def test_compute_text_input_hygiene_scans_and_normalizes_current_workdir(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    (workdir / "INCAR").write_bytes(b"ENCUT=450\r\n")
    (workdir / "input.gjf").write_bytes(b"\xef\xbb\xbf#p wb97xd/def2svp\r\n")
    (workdir / "submit.sbatch").write_bytes(b"#!/bin/bash\r\n#SBATCH --nodes=1\r\n")
    (workdir / "WAVECAR").write_bytes(b"\x00binary\r\n")

    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        audit = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {"workdir": str(workdir), "mode": "preflight"},
            1,
        )
        fixed = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {"workdir": str(workdir), "mode": "submit"},
            2,
        )
    finally:
        process.kill()

    assert audit["status"] == "BLOCK"
    assert {finding["issue"] for finding in audit["findings"]} == {"crlf", "utf8_bom"}
    assert fixed["status"] == "ok"
    assert {record["action"] for record in fixed["provenance"]} == {
        "normalized_lf",
        "removed_utf8_bom",
    }
    assert b"\r\n" not in (workdir / "INCAR").read_bytes()
    assert not (workdir / "input.gjf").read_bytes().startswith(b"\xef\xbb\xbf")
    assert (workdir / "WAVECAR").read_bytes() == b"\x00binary\r\n"


def test_compute_text_input_hygiene_covers_generic_engine_text_roles(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    (workdir / "control").write_bytes(b"$chrg 0\r\n")
    (workdir / "input").write_bytes(b"coord=geom.xyz\r\n")
    (workdir / "structure.data").write_bytes(b"LAMMPS data file\r\n")

    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        fixed = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {
                "workdir": str(workdir),
                "mode": "submit",
                "preflight_issue_status": "WARN",
            },
            1,
        )
    finally:
        process.kill()

    assert fixed["status"] == "ok"
    assert {(record["file_name"], record["role"]) for record in fixed["provenance"]} == {
        ("control", "xtb_crest:text_input"),
        ("input", "xtb_crest:text_input"),
        ("structure.data", "lammps:data"),
    }
    assert b"\r\n" not in (workdir / "control").read_bytes()
    assert b"\r\n" not in (workdir / "input").read_bytes()
    assert b"\r\n" not in (workdir / "structure.data").read_bytes()


def test_compute_text_input_hygiene_remote_dry_run_is_current_workdir_scoped() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {
                "backend": "remote",
                "target": "default",
                "workdir": "/home/example/current-task",
                "mode": "submit",
                "dry_run": True,
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "dry_run"
    assert payload["target"] == "yzw-cluster"
    assert payload["side_effect_level"] == "P4_remote_file_write"
    assert payload["command_preview"][2].count("/home/example/current-task") == 1
    assert "os.listdir(workdir)" in payload["command_preview"][2]
    assert "os.walk" not in payload["command_preview"][2]


def test_compute_router_exposes_vasp_recommend_task_settings(tmp_path: Path) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        tools_payload = call_mcp_tool(process, "chem_compute_list_tools", {"server": "vasp"}, 1)
        assert "vasp_recommend_task_settings" in {tool["name"] for tool in tools_payload["tools"]}

        routed = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "vasp",
                "tool": "vasp_recommend_task_settings",
                "arguments": {
                    "workdir": str(tmp_path),
                    "task_family": "adsorption_relax",
                    "system_type": "slab_adsorbate",
                    "adsorbate_indices": [3],
                },
            },
            2,
        )
        assert routed["status"] == "ok"
        assert routed["result"]["tool"] == "vasp_recommend_task_settings"
        assert routed["result"]["recommendation"]["selective_dynamics"]["strategy"]
    finally:
        process.kill()


def test_compute_router_real_run_plan_lists_required_vasp_sequence() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert "chem_compute_real_run_plan" in names
        assert "chem_compute_real_run_preflight" in names
        assert "chem_compute_real_run_submit" in names
        assert "chem_compute_real_run_status" in names
        assert "chem_compute_real_run_preview" in names
        assert "chem_compute_real_run_collect" in names
        assert "chem_compute_real_run_parse" in names
        assert "chem_compute_real_run_qualify" in names
        assert "chem_compute_real_run_record" in names
        assert "chem_compute_real_run_cancel" in names
        assert "chem_compute_project_prepare" in names
        assert "chem_compute_project_status" in names
        assert "chem_compute_project_submit" in names
        assert "chem_compute_project_collect" in names
        assert "chem_compute_project_analyze" in names
        listed_by_name = {tool["name"]: tool for tool in listed["result"]["tools"]}
        for facade_name in (
            "chem_compute_project_prepare",
            "chem_compute_project_status",
            "chem_compute_project_submit",
            "chem_compute_project_collect",
            "chem_compute_project_analyze",
        ):
            output_schema = listed_by_name[facade_name]["outputSchema"]
            assert output_schema["properties"]["execute_requested"] == {"type": "boolean"}
            full_schema = (
                output_schema["anyOf"][0]
                if facade_name == "chem_compute_project_submit"
                else output_schema
            )
            assert "execute_requested" in full_schema["required"]
            assert output_schema["additionalProperties"] is True
        analyze_schema = listed_by_name["chem_compute_project_analyze"]["inputSchema"]
        assert analyze_schema["properties"]["analysis_kind"]["enum"] == [
            "energy",
            "msd",
            "rdf",
            "log",
            "output",
            "convergence",
            "dos",
            "neb",
            "band",
            "band_gap",
        ]
        assert "analysis_kind" not in analyze_schema["required"]

        payload = call_mcp_tool(
            process,
            "chem_compute_real_run_plan",
            {"engine": "vasp", "task_family": "neb", "execution_mode": "controlled"},
            2,
        )

        assert payload["status"] == "ok"
        assert payload["engine"] == "vasp"
        assert payload["task_family"] == "neb"
        step_names = [step["step"] for step in payload["steps"]]
        assert step_names[:5] == [
            "decision_source",
            "structure_package",
            "input_bundle",
            "parameter_reasons",
            "authorization",
        ]
        assert "submit" in step_names
        assert "result_qualification" in step_names
        assert "execution_record" in step_names
        assert "cancel_if_needed" in step_names
        assert payload["side_effects_executed"] is False
        assert payload["can_promote_to_success"] is False
        assert payload["publication_ready"] is False
    finally:
        process.kill()


def test_compute_router_real_run_plan_lists_required_gaussian_sequence() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_real_run_plan",
            {"engine": "gaussian", "task_family": "opt_freq", "execution_mode": "controlled"},
            1,
        )

        assert payload["status"] == "ok"
        assert payload["engine"] == "gaussian"
        step_names = [step["step"] for step in payload["steps"]]
        assert step_names[:4] == [
            "molecule_readiness",
            "route_and_parameter_reasons",
            "authorization",
            "remote_environment",
        ]
        assert "submit" in step_names
        assert "parse" in step_names
        assert "result_qualification" in step_names
        assert "execution_record" in step_names
        assert step_names.index("parse") < step_names.index("result_qualification")
        assert step_names.index("result_qualification") < step_names.index("execution_record")
        assert "cancel_if_needed" in step_names
        assert payload["side_effects_executed"] is False
        assert payload["scheduler_completed_is_scientific_success"] is False
    finally:
        process.kill()


def test_compute_router_project_facades_hide_internal_binding_and_do_not_submit(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    prepare = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "task_family": "relax",
        }
    )
    assert prepare["contract_version"] == "chem.mcp.project-facade.v1"
    assert prepare["status"] == "planned"
    assert prepare["action"] == "prepare"
    assert prepare["execution_allowed"] is True
    assert prepare["execute_requested"] is False
    assert prepare["side_effects_executed"] is False
    assert prepare["mutating_side_effects_executed"] is False
    assert "execution_binding" not in prepare
    assert "authorization_ref" not in prepare

    status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "execute": False,
        }
    )
    assert status["contract_version"] == "chem.mcp.project-facade.v1"
    assert status["status"] == "planned"
    assert status["action"] == "status"
    assert status["execution_allowed"] is False
    assert status["execute_requested"] is False
    assert status["side_effects_executed"] is False
    assert status["mutating_side_effects_executed"] is False


def test_research_orchestration_tool_dispatches_internal_project_steps(monkeypatch) -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )
    calls: list[str] = []

    def fake_invoke(server_name, tool_name, tools, arguments, **kwargs):
        calls.append(tool_name)
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {
                "status": "ok",
                "tool": tool_name,
                "side_effects_executed": tool_name.endswith("batch"),
            },
            "error": None,
        }

    monkeypatch.setattr(server, "invoke_mcp_tool", fake_invoke)
    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "characterization": "XPS indicates Cu and Ag are present.",
            "materials": ["cu.vasp", "ag.vasp"],
            "available_resources": {"cluster": "test-cluster", "partition": "short"},
            "steps": [
                {"step_id": "prepare", "tool_name": "chem_compute_project_prepare"},
                {
                    "step_id": "submit",
                    "tool_name": "chem_compute_project_batch",
                    "depends_on": ["prepare"],
                },
            ],
            "execute": True,
        }
    )

    assert result["status"] == "completed"
    assert calls == ["chem_compute_project_prepare", "chem_compute_project_batch"]
    assert result["side_effects_executed"] is True


def test_research_recipe_schema_matches_registered_recipe_registry() -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )
    from chem_compute_campaign.workflow_recipe_registry import (
        get_default_workflow_recipe_registry,
    )

    declared = tool.input_schema["properties"]["recipe_id"]["enum"]
    registered = [recipe.recipe_id for recipe in get_default_workflow_recipe_registry().recipes]
    assert declared == registered
    assert "ml.random-forest-compute.v1" in tool.description
    assert "gaussian.lifecycle.v1" in tool.description
    assert "md.gromacs-lifecycle.v1" in tool.description


def test_daily_profile_exposes_continuation_for_registered_recipes(monkeypatch) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "daily")
    tools = load_chem_mcp_server().build_tools("compute")
    assert {"chem_compute_research_orchestrate", "chem_compute_research_continue"} <= set(tools)


def test_research_orchestration_executes_generated_steps_when_steps_are_omitted(
    monkeypatch,
) -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )
    calls: list[str] = []

    def fake_invoke(server_name, tool_name, tools, arguments, **kwargs):
        calls.append(tool_name)
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {
                "status": "ok",
                "side_effects_executed": False,
            },
            "error": None,
        }

    monkeypatch.setattr(server, "invoke_mcp_tool", fake_invoke)
    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "characterization": "XPS indicates Cu and Ag are present.",
            "materials": ["cu.vasp", "ag.vasp"],
            "available_resources": {"cluster": "test-cluster", "partition": "short"},
            "execute": True,
        }
    )

    assert result["status"] == "completed"
    assert calls == [
        "chem_compute_project_prepare",
        "chem_compute_project_submit",
        "chem_compute_project_status",
        "chem_compute_project_collect",
        "chem_compute_project_analyze",
        "chem_compute_project_prepare",
        "chem_compute_project_submit",
        "chem_compute_project_status",
        "chem_compute_project_collect",
        "chem_compute_project_analyze",
    ]
    assert [step["step_id"] for step in result["completed_steps"]] == [
        "prepare-1",
        "submit-1",
        "monitor-1",
        "collect-1",
        "analyze-1",
        "prepare-2",
        "submit-2",
        "monitor-2",
        "collect-2",
        "analyze-2",
    ]


def test_research_orchestration_does_not_label_read_only_steps_as_side_effects(monkeypatch) -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )

    def fake_invoke(*args, **kwargs):
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {"status": "ok", "side_effects_executed": False},
            "error": None,
        }

    monkeypatch.setattr(server, "invoke_mcp_tool", fake_invoke)
    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "characterization": "XPS indicates Cu and Ag are present.",
            "materials": ["cu.vasp", "ag.vasp"],
            "available_resources": {"cluster": "test-cluster", "partition": "short"},
            "steps": [{"step_id": "status", "tool_name": "chem_compute_project_status"}],
            "execute": True,
        }
    )

    assert result["status"] == "completed"
    assert result["side_effects_executed"] is False


def test_research_route_preview_is_persisted_and_unavailable_execution_never_dispatches(
    tmp_path,
    monkeypatch,
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(server, "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    result = server.chem_compute_research_orchestrate(
        {
            "research_question": "计算声子色散",
            "materials": ["si.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )

    assert result["status"] == "needs_information"
    assert calls == []
    assert result["plan"]["route_candidates"][0]["workflow_type"] == "vasp_phonon"
    assert result["clarification_requests"]
    assert result["clarification_requests"] == result["plan"]["clarification_requests"]
    saved = ResearchPlanStore(tmp_path).read(result["plan"]["plan_id"])
    assert saved["route_candidates"] == result["plan"]["route_candidates"]
    assert saved["research_task_kinds"] == ["phonon"]
    assert saved["planning_steps"] == result["plan"]["planning_steps"]
    assert saved["planning_steps"][-1]["stage_kind"] == "decision_gate"
    assert saved["clarification_requests"] == result["clarification_requests"]


def test_research_information_response_exposes_persisted_identity_and_next_action(
    tmp_path,
    monkeypatch,
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(server, "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    result = server.chem_compute_research_orchestrate(
        {
            "research_question": "计算声子色散",
            "materials": ["si.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )

    assert result["status"] == "needs_information"
    assert result["plan_id"] == result["plan"]["plan_id"]
    assert result["planning_status"] == "needs_information"
    assert result["execution_skipped_reason"] == "needs_information"
    assert result["next_action"]
    assert "information_requests" in result["next_action"]
    assert calls == []
    saved = ResearchPlanStore(tmp_path).read(result["plan_id"])
    assert saved["plan_id"] == result["plan_id"]
    assert saved["planning_steps"] == result["plan"]["planning_steps"]


def test_research_replan_persists_child_lineage_without_dispatching_tools(
    tmp_path, monkeypatch
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(server, "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    parent_result = server.chem_compute_research_orchestrate(
        {
            "research_question": "Calculate adsorption energy on a Cu surface",
            "characterization": {
                "xps": "Cu 2p signal",
                "particle_size": {"value": 5.2, "unit": "nm"},
            },
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )
    parent_id = parent_result["plan_id"]
    child_result = server.chem_compute_research_replan(
        {
            "project_root": str(tmp_path),
            "parent_plan_id": parent_id,
            "answers": [
                {
                    "request_id": "clarification.materials_or_structure_source",
                    "value": ["structures/cu.vasp"],
                }
            ],
        }
    )

    assert child_result["status"] == "planned"
    assert child_result["planning_status"] == "ready"
    assert child_result["parent_plan_id"] == parent_id
    assert child_result["plan"]["parent_plan_id"] == parent_id
    assert child_result["plan"]["research_task_kind"] == "surface_adsorption"
    assert (
        child_result["plan"]["research_question"] == "Calculate adsorption energy on a Cu surface"
    )
    assert child_result["plan"]["steps"]
    assert child_result["plan"]["steps"][0]["arguments"]["structure_path"] == "structures/cu.vasp"
    assert child_result["plan"]["observations"]
    assert child_result["plan_id"] != parent_id
    assert child_result["resume_token"] is None
    assert child_result["side_effects_executed"] is False
    assert calls == []
    store = ResearchPlanStore(tmp_path)
    parent = store.read(parent_id)
    child = store.read(child_result["plan_id"])
    assert parent["parent_plan_id"] is None
    assert child["parent_plan_id"] == parent_id
    assert child["observations"] == parent["observations"]


def test_research_replan_rejects_unknown_answer_and_execute(tmp_path, monkeypatch) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    monkeypatch.setattr(
        server, "invoke_mcp_tool", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError())
    )
    parent_result = server.chem_compute_research_orchestrate(
        {
            "research_question": "Calculate adsorption energy on a Cu surface",
            "available_resources": {"project_root": str(tmp_path)},
            "execute": True,
        }
    )
    parent_id = parent_result["plan_id"]
    invalid = server.chem_compute_research_replan(
        {
            "project_root": str(tmp_path),
            "parent_plan_id": parent_id,
            "answers": [{"request_id": "clarification.unknown", "value": "x"}],
        }
    )
    assert invalid["status"] == "blocked"
    assert invalid["side_effects_executed"] is False
    assert "clarification_answer_request_id_unknown" in invalid["blockers"]
    rejected = server.chem_compute_research_replan(
        {
            "project_root": str(tmp_path),
            "parent_plan_id": parent_id,
            "answers": [],
            "execute": True,
        }
    )
    assert rejected["status"] == "blocked"
    assert "clarification_replan_execution_not_supported" in rejected["blockers"]
    assert ResearchPlanStore(tmp_path).list_summaries()["total"] == 1


def test_research_preview_response_exposes_plan_identity_and_preview_boundary(tmp_path) -> None:
    server = load_chem_mcp_server()
    result = server.chem_compute_research_orchestrate(
        {
            "research_question": "Compare adsorption energy on Cu surfaces.",
            "materials": ["cu.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert result["plan_id"] == result["plan"]["plan_id"]
    assert result["planning_status"] == "ready"
    assert result["execution_skipped_reason"] == "preview_only"
    assert result["next_action"]
    assert "execute=true" in result["next_action"]


def test_research_plan_discovery_lists_persisted_waiting_plan_without_execution(
    tmp_path, monkeypatch
) -> None:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    server = load_chem_mcp_server()
    calls = []
    monkeypatch.setattr(server, "invoke_mcp_tool", lambda *args, **kwargs: calls.append(args))
    preview = server.chem_compute_research_orchestrate(
        {
            "research_question": "Compare adsorption energy on Cu surfaces.",
            "materials": ["cu.vasp"],
            "available_resources": {"project_root": str(tmp_path)},
            "execute": False,
        }
    )
    plan_id = preview["plan_id"]
    store = ResearchPlanStore(tmp_path)
    store.write_receipt(
        plan_id,
        {
            "plan_id": plan_id,
            "status": "waiting",
            "current_stage": "monitor",
            "waiting_stages": ["monitor"],
            "needs_continuation": True,
            "resume_token": "resume.abcdef1234567890",
        },
    )

    result = server.chem_compute_research_list_plans(
        {"project_root": str(tmp_path), "status": "waiting"}
    )

    assert result["status"] == "ok"
    assert result["total"] == 1
    assert result["plans"][0]["plan_id"] == plan_id
    assert result["plans"][0]["resume_token"] == "resume.abcdef1234567890"
    assert result["plans"][0]["waiting_stages"] == ["monitor"]
    assert result["side_effects_executed"] is False
    assert calls == []


def test_research_plan_discovery_is_read_only_and_fail_closed_for_bad_filter(tmp_path) -> None:
    server = load_chem_mcp_server()

    result = server.chem_compute_research_list_plans(
        {"project_root": str(tmp_path), "status": "not-a-status"}
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["research_plan_status_invalid"]
    assert result["plans"] == []
    assert result["side_effects_executed"] is False


def test_research_orchestration_returns_structured_block_for_invalid_request() -> None:
    server = load_chem_mcp_server()
    tool = next(
        spec
        for spec in server.compute_router_tools()
        if spec.name == "chem_compute_research_orchestrate"
    )

    result = tool.handler(
        {
            "research_question": "Compare adsorption energy on Cu and Ag surfaces.",
            "available_resources": {},
        }
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["invalid_research_orchestration_request"]
    assert result["side_effects_executed"] is False


def test_compute_router_project_facade_blocks_workdir_outside_project(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "workdir": str(outside),
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["workdir_outside_project"]


def test_compute_router_project_facade_overrides_nested_context_and_normalizes_paths(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "ok", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-context-01",
            "engine": "vasp",
            "backend": "local",
            "workdir": "tasks/vasp-context-01",
            "parameters": {"encut": 400},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "parameters": {"encut": 200},
            },
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["project_root"] == str(project_root.resolve())
    assert delegated[0]["workdir"] == str((project_root / "tasks" / "vasp-context-01").resolve())
    assert delegated[0]["backend"] == "local"
    assert delegated[0]["parameters"] == {"encut": 200}
    assert delegated[0]["resources"] == {"nodes": 1}
    nested = delegated[0]["preflight_arguments"]
    assert nested["project_root"] == str(project_root.resolve())
    assert nested["workdir"] == str((project_root / "tasks" / "vasp-context-01").resolve())
    assert nested["backend"] == "local"
    assert nested["parameters"] == {"encut": 200}


def test_compute_router_project_gaussian_prepare_overrides_nested_context(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-context-01",
            "engine": "gaussian",
            "backend": "local",
            "task_family": "opt_freq",
            "parameters": {"method": "wb97xd"},
            "resources": {"cpus_per_task": 4},
            "preflight_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "task_family": "nested-family-must-not-win",
                "logical_task_id": "nested-logical-task-must-not-win",
                "parameters": {"basis": "def2-svp"},
                "resources": {"cpus_per_task": 2},
                "task_id": "nested-task-must-not-win",
            },
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["project_root"] == str(project_root.resolve())
    assert delegated[0]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="gaussian-context-01",
            engine="gaussian",
            task_family="opt_freq",
        )
    )
    assert delegated[0]["backend"] == "local"
    assert delegated[0]["task_family"] == "opt_freq"
    assert delegated[0]["logical_task_id"] == "gaussian-context-01"
    assert delegated[0]["parameters"] == {"basis": "def2-svp"}
    assert delegated[0]["resources"] == {"cpus_per_task": 2}
    assert delegated[0]["task_id"] == "gaussian-context-01"
    assert delegated[0]["preflight_arguments"]["project_root"] == str(project_root.resolve())
    assert delegated[0]["preflight_arguments"]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="gaussian-context-01",
            engine="gaussian",
            task_family="opt_freq",
        )
    )
    assert delegated[0]["preflight_arguments"]["backend"] == "local"
    assert delegated[0]["preflight_arguments"]["task_family"] == "opt_freq"
    assert delegated[0]["preflight_arguments"]["logical_task_id"] == "gaussian-context-01"
    assert delegated[0]["preflight_arguments"]["task_id"] == "gaussian-context-01"


def test_compute_router_project_facade_defaults_to_current_workspace(
    tmp_path: Path, monkeypatch
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)

    result = mcp_server.chem_compute_project_prepare(
        {
            "task_id": "vasp-relax-01",
            "engine": "vasp",
        }
    )

    assert result["project_root"] == str(tmp_path.resolve())
    assert result["workdir"] == str(
        expected_router_run_directory(
            tmp_path,
            task_id="vasp-relax-01",
            engine="vasp",
        )
    )
    assert result["side_effects_executed"] is False


def test_compute_router_project_structure_prepare_uses_real_task_family_preflight(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    structure_dir = project_root / "inputs"
    project_root.mkdir()
    write_adsorption_vasp_input_set(structure_dir)
    delegated: list[dict[str, object]] = []
    original_delegate = mcp_server.lifecycle_delegate_tool

    def capture_delegate(**kwargs):
        delegated.append(kwargs)
        return original_delegate(**kwargs)

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", capture_delegate)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "structure-adsorption-01",
            "engine": "structure",
            "backend": "local",
            "task_family": "adsorption",
            "structure_path": str(structure_dir / "POSCAR"),
            "parameters": {"surface": "111"},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "potcar_path": str(structure_dir / "POTCAR"),
                "parameters": {"surface": "100"},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
                "min_adsorbate_height": 1.0,
                "min_adsorbate_slab_distance": 1.0,
                "min_lateral_image_distance": 6.0,
                "min_vacuum_thickness": 10.0,
            },
        }
    )

    assert result["status"] in {"ok", "review"}, result
    assert result["execution_allowed"] is True
    assert delegated[0]["server"] == "structure"
    assert delegated[0]["tool"] == "structure_scientific_preflight_by_task_family"
    assert delegated[0]["arguments"] == {
        "task_family": "adsorption",
        "structure_path": str((structure_dir / "POSCAR").resolve()),
        "potcar_path": str((structure_dir / "POTCAR").resolve()),
        "parameters": {"surface": "100"},
        "resources": {"nodes": 2},
        "task_id": "structure-adsorption-01",
        "adsorbate_indices": [2],
        "slab_indices": [0, 1],
        "min_adsorbate_height": 1.0,
        "min_adsorbate_slab_distance": 1.0,
        "min_lateral_image_distance": 6.0,
        "min_vacuum_thickness": 10.0,
    }


def test_compute_router_project_structure_prepare_rejects_nested_potcar_path_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    structure_dir = project_root / "inputs"
    outside_dir = tmp_path / "outside"
    project_root.mkdir()
    write_adsorption_vasp_input_set(structure_dir)
    outside_dir.mkdir()
    outside_potcar = outside_dir / "POTCAR"
    outside_potcar.write_text("outside", encoding="utf-8")

    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("nested potcar path escape must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "structure-potcar-boundary",
            "engine": "structure",
            "backend": "local",
            "task_family": "adsorption",
            "structure_path": str(structure_dir / "POSCAR"),
            "preflight_arguments": {
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "potcar_path": str(outside_potcar),
            },
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["potcar_path_outside_project"]


def test_compute_router_project_structure_prepare_projects_invalid_preflight_without_execution(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    structure_dir = project_root / "inputs"
    project_root.mkdir()
    write_adsorption_vasp_input_set(structure_dir)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "structure-adsorption-invalid",
            "engine": "structure",
            "backend": "local",
            "task_family": "adsorption",
            "structure_path": str(structure_dir / "POSCAR"),
            "preflight_arguments": {
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "potcar_path": str(structure_dir / "POTCAR"),
                "min_adsorbate_height": 3.0,
                "min_adsorbate_slab_distance": 3.0,
                "min_lateral_image_distance": 6.0,
                "min_vacuum_thickness": 10.0,
            },
        }
    )

    assert result["status"] == "invalid"
    assert result["execution_allowed"] is False
    assert result["execution_performed"] is False
    assert result["side_effects_executed"] is False
    assert result["mutating_side_effects_executed"] is False
    assert result["can_promote_to_success"] is False


def test_compute_router_project_remote_prepare_preserves_remote_campaign_root(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-campaign-root",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "campaign_root": "/home/gengzi/apps/vasp/projects/campaign",
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["campaign_root"] == "/home/gengzi/apps/vasp/projects/campaign"


def test_compute_router_project_remote_prepare_rejects_nested_remote_path_traversal(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_preflight",
        lambda arguments: pytest.fail("remote path traversal must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-campaign-traversal",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "preflight_arguments": {
                "campaign_root": "/home/gengzi/apps/vasp/../outside",
            },
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["campaign_root_parent_traversal_forbidden"]


def test_compute_router_project_remote_prepare_rejects_relative_campaign_root(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_preflight",
        lambda arguments: pytest.fail("relative remote campaign root must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-campaign-relative",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "preflight_arguments": {"campaign_root": "campaign"},
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["campaign_root_absolute_required"]


def test_compute_router_project_submit_requires_real_lease_for_remote_execution(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-opt-01",
            "engine": "gaussian",
            "target": "yzw-cluster",
            "backend": "remote",
            "execute": True,
            "remote_workdir": "/scratch/project/gaussian-opt-01",
        }
    )

    assert result["status"] == "blocked"
    assert "project_lease_required" in result["blockers"]
    assert result["side_effects_executed"] is False
    assert result["mutating_side_effects_executed"] is False


def test_compute_router_project_md_assist_submit_bypasses_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    delegated: list[dict[str, object]] = []

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist short MD submit must not require a lease"),
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("assist short MD submit must not issue a ticket"),
    )

    def fake_delegate(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "submitted",
                "operation": "submit",
                "job_id": "12345",
                "submission_performed": True,
                "authorization": {"status": "not_required", "mode": "assist"},
            },
        )

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    with mcp_server.execution_mode_scope("assist"):
        result = mcp_server.chem_compute_project_submit(
            {
                "project_root": str(project_root),
                "task_id": "md-assist-submit",
                "engine": "md",
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": "/home/gengzi/yzw/md/assist-submit",
                "tpr_path": "md.tpr",
                "deffnm": "short-md",
                "resources": {"nodes": 1, "cpus_per_task": 4, "walltime": "00:10:00"},
                "execute": True,
                "background_monitor": False,
            }
        )

    assert result["status"] == "submitted"
    assert result["execution_mode"] == "assist"
    assert result["execution_allowed"] is True
    assert result["execution_performed"] is True
    assert "internal_authorization" not in result
    assert delegated[0]["arguments"]["execution_mode"] == "assist"


def test_compute_router_project_facade_reports_md_and_ml_capabilities_without_fake_success(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    md_prepare = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "md-01",
            "engine": "md",
        }
    )
    assert md_prepare["status"] == "blocked"
    assert "md_system_readiness_refs_missing" in md_prepare["blockers"]
    assert md_prepare["execution_allowed"] is False

    md_status = mcp_server.chem_compute_project_status(
        {"project_root": str(project_root), "task_id": "md-01", "engine": "md"}
    )
    assert md_status["status"] in {"ok", "planned", "blocked"}
    assert md_status["can_promote_to_success"] is False

    md_submit = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "md-01",
            "engine": "md",
            "execute": False,
        }
    )
    md_collect = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-01",
            "engine": "md",
            "execute": False,
        }
    )
    assert md_submit["status"] == "blocked"
    assert md_submit["blockers"] == ["gromacs_tpr_path_required", "remote_workdir_required"]
    assert md_collect["status"] == "blocked"
    assert md_collect["blockers"] == ["gromacs_tpr_path_required", "remote_workdir_required"]
    assert md_submit["can_promote_to_success"] is False
    assert md_collect["can_promote_to_success"] is False

    ml_prepare = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-01",
            "engine": "ml",
            "target": "yzw-cluster",
        }
    )
    assert ml_prepare["status"] in {"ok", "blocked"}
    assert ml_prepare["can_promote_to_success"] is False

    ml_submit = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-01",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "manifest_path": "batch.json",
            "execute": False,
        }
    )
    assert ml_submit["status"] in {"ok", "planned", "blocked"}
    assert ml_submit["can_promote_to_success"] is False


def test_compute_router_project_md_collect_transfers_declared_artifacts_and_builds_analysis_handoff(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        xtc_sha256 = hashlib.sha256(b"collected:nvt.xtc").hexdigest()
        log_sha256 = hashlib.sha256(b"collected:nvt.log").hexdigest()
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc", "nvt.log"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.xtc",
                            "remote_sha256": xtc_sha256,
                        },
                        {
                            "name": "nvt.log",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.log",
                            "remote_sha256": log_sha256,
                        },
                    ],
                },
                "scientific_warnings": ["trajectory_sampling_not_qualified"],
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"collected:" + destination.name.encode("ascii"))
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-collect-01",
            "engine": "md",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "local_dir": "04_分析/md-collect-01",
            "artifact_names": ["nvt.xtc", "nvt.log"],
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["side_effects_executed"] is True
    assert len(transfer_calls) == 2
    assert all(
        str(call["allowed_local_root"]).startswith(str(project_root.resolve()))
        for call in transfer_calls
    )
    assert result["gromacs_collection"]["collection_status"] == "completed"
    assert result["analysis_handoff"]["trajectory_paths"]
    assert result["scientific_warnings"] == ["trajectory_sampling_not_qualified"]


def test_compute_router_project_md_assist_collect_bypasses_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/md/assist-read"
    artifact_bytes = b"assist:nvt.xtc"
    artifact_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not require a project lease"
        ),
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD collection must not issue an authorization ticket"
        ),
    )

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": f"{remote_workdir}/nvt.xtc",
                            "remote_sha256": artifact_sha256,
                        }
                    ],
                },
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(artifact_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-assist-collect",
            "engine": "md",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "tpr_path": "md.tpr",
            "local_dir": "04_分析/md-assist-collect",
            "artifact_names": ["nvt.xtc"],
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["execution_mode"] == "assist"
    assert result["gromacs_collection"]["collection_status"] == "completed"
    assert len(transfer_calls) == 1
    assert "internal_authorization" not in result


def test_compute_router_project_md_assist_analyze_bypasses_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/md/assist-analysis"
    xvg_bytes = b"@ title 'Potential'\n0 -1.0\n"
    xvg_sha256 = hashlib.sha256(xvg_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist MD analysis must not require a project lease"),
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail(
            "assist MD analysis must not issue an authorization ticket"
        ),
    )

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "analyze",
                "artifact_manifest": {
                    "expected": ["potential.xvg"],
                    "missing": [],
                    "present": [
                        {
                            "name": "potential.xvg",
                            "remote_path": f"{remote_workdir}/potential.xvg",
                            "remote_sha256": xvg_sha256,
                        }
                    ],
                },
                "analysis_result": {
                    "analysis_kind": "energy",
                    "observations": ["energy_xvg_generated"],
                    "scientific_interpretation": "conditional energy trace",
                },
                "scientific_warnings": ["thermodynamic_convergence_not_evaluated"],
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(xvg_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "md-assist-analyze",
            "engine": "md",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "tpr_path": "md.tpr",
            "analysis_kind": "energy",
            "analysis_source_path": "nvt.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            "local_dir": "04_分析/md-assist-analyze",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["execution_mode"] == "assist"
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["gromacs_analysis"]["collection_status"] == "completed"
    assert len(transfer_calls) == 1
    assert "internal_authorization" not in result


def test_compute_router_project_md_controlled_analyze_keeps_lease_and_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    xvg_bytes = b"controlled:potential.xvg"
    xvg_sha256 = hashlib.sha256(xvg_bytes).hexdigest()
    lease_calls: list[str] = []
    ticket_calls: list[str] = []
    lease_path = str(tmp_path / "controlled-lease.yaml")

    def fake_lease(*args, **kwargs):
        lease_calls.append(str(kwargs["engine"]))
        return None

    def fake_ticket(*args, **kwargs):
        ticket_calls.append(str(kwargs["action"]))
        return {
            "status": "authorized",
            "ticket_path": str(tmp_path / "controlled-ticket.yaml"),
        }

    def fake_validate(arguments, *, target, engine, operation, remote_paths, resources=None, **kwargs):
        lease_calls.append(str(engine))
        return {
            "status": "authorized",
            "mode": "project_lease",
            "lease_id": "controlled-lease",
            "lease_path": lease_path,
            "project_root": str(project_root),
            "target": target,
            "remote_root": "/home/gengzi/yzw/md",
            "resource_limits": {},
            "blockers": [],
        }

    def fake_delegate(**kwargs):
        assert kwargs["arguments"]["project_lease_path"] == lease_path
        assert "authorization_ticket_path" not in kwargs["arguments"]
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "analyze",
                "artifact_manifest": {
                    "expected": ["potential.xvg"],
                    "missing": [],
                    "present": [
                        {
                            "name": "potential.xvg",
                            "remote_path": "/home/gengzi/yzw/md/controlled/potential.xvg",
                            "remote_sha256": xvg_sha256,
                        }
                    ],
                },
                "analysis_result": {
                    "analysis_kind": "energy",
                    "observations": ["energy_xvg_generated"],
                },
            },
        )

    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", fake_lease)
    monkeypatch.setattr(mcp_server, "validate_project_lease_scope", fake_validate)
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("controlled project analysis must reuse its lease"),
    )
    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(xvg_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)

    with mcp_server.execution_mode_scope("controlled"):
        result = mcp_server.chem_compute_project_analyze(
            {
                "project_root": str(project_root),
                "task_id": "md-controlled-analyze",
                "engine": "md",
                "project_lease_path": lease_path,
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": "/home/gengzi/yzw/md/controlled",
                "tpr_path": "md.tpr",
                "analysis_kind": "energy",
                "analysis_source_path": "nvt.edr",
                "analysis_output_name": "potential.xvg",
                "analysis_selection": "Potential",
                "execute": True,
            }
        )

    assert result["status"] == "ok"
    assert lease_calls == ["md", "md"]
    assert ticket_calls == []
    assert result["project_authorization"]["lease_path"] == lease_path


def test_compute_router_project_md_collect_blocks_hash_mismatch_without_promotion(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "collect",
                "artifact_manifest": {
                    "expected": ["nvt.xtc"],
                    "missing": [],
                    "present": [
                        {
                            "name": "nvt.xtc",
                            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.xtc",
                            "remote_sha256": "0" * 64,
                        }
                    ],
                },
            },
        ),
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"different-bytes")
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-collect-hash-mismatch",
            "engine": "md",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "artifact_names": ["nvt.xtc"],
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "gromacs_artifact_hash_mismatch" in result["blockers"]
    assert result["can_promote_to_success"] is False


@pytest.mark.parametrize("valid_curve", [True, False])
def test_compute_router_project_md_analyze_transfers_xvg_and_returns_feedback(
    monkeypatch,
    tmp_path: Path,
    valid_curve: bool,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    xvg_bytes = b'@ title "Energy"\n@ xaxis label "Time (ps)"\n@ yaxis label "Energy (kJ/mol)"\n@ s0 legend "Potential"\n0 -1.0\n0.5 -0.9\n'
    if not valid_curve:
        xvg_bytes = b"0 nan\n"
    xvg_sha256 = hashlib.sha256(xvg_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "operation": "analyze",
                "artifact_manifest": {
                    "expected": ["potential.xvg"],
                    "missing": [],
                    "present": [
                        {
                            "name": "potential.xvg",
                            "remote_path": "/home/gengzi/yzw/md/task-1/potential.xvg",
                            "remote_sha256": xvg_sha256,
                        }
                    ],
                },
                "analysis_result": {
                    "analysis_kind": "energy",
                    "observations": ["energy_xvg_generated"],
                    "scientific_interpretation": "conditional energy trace",
                },
                "scientific_warnings": ["thermodynamic_convergence_not_evaluated"],
            },
        )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(xvg_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)
    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "md-analyze-01",
            "engine": "md",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "analysis_kind": "energy",
            "analysis_source_path": "nvt.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            "local_dir": "04_分析/md-analyze-01",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["action"] == "analyze"
    assert result["execution_performed"] is True
    assert result["analysis_result"]["observations"] == ["energy_xvg_generated"]
    projection = json.loads((project_root / ".chem-compute/workbench/projection.json").read_text())
    if valid_curve:
        assert result["analysis_result"]["plot_data"]["series"][0]["points"] == [
            [0, -1.0],
            [0.5, -0.9],
        ]
        assert len(projection["figures"]) == 1
        assert projection["figures"][0]["x_axis_label"] == "Time (ps)"
        assert projection["figures"][0]["y_axis_label"] == "Energy (kJ/mol)"
    else:
        assert "plot_data" not in result["analysis_result"]
        assert "曲线未更新" in result["analysis_result"]["plot_warning"]
        assert not projection["figures"]
        assert any("曲线未更新" in warning for warning in projection["warnings"])
    artifact_path = result["gromacs_analysis"]["artifacts"][0]["local_path"]
    assert Path(artifact_path).read_bytes() == xvg_bytes
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["analysis_feedback"]["publication_ready"] is False
    assert result["gromacs_analysis"]["collection_status"] == "completed"
    assert result["gromacs_analysis"]["artifacts"][0]["local_sha256"] == xvg_sha256
    assert len(transfer_calls) == 1
    assert str(transfer_calls[0]["allowed_local_root"]).startswith(str(project_root.resolve()))
    assert result["scientific_warnings"] == ["thermodynamic_convergence_not_evaluated"]


def test_compute_router_project_md_analyze_blocks_local_backend_without_engine_call(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("local GROMACS analysis must not call an engine"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "md-analyze-local",
            "engine": "md",
            "backend": "local",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "analysis_kind": "msd",
            "analysis_source_path": "nvt.xtc",
            "analysis_output_name": "msd.xvg",
            "analysis_selection": "System",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "md_gromacs_remote_backend_required" in result["blockers"]


def test_compute_router_project_gaussian_analyze_parses_local_log_and_returns_feedback(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    log_path = project_root / "04_分析" / "job.log"
    log_path.parent.mkdir()
    log_path.write_text("Gaussian log fixture", encoding="utf-8")
    delegated_calls: list[dict[str, object]] = []

    def fake_delegate(**kwargs):
        delegated_calls.append(kwargs)
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "error_termination": False,
                    "last_scf_energy_hartree": -40.123456,
                    "frequencies_cm1": [120.0, 240.0],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {
                        "zero_point_correction_hartree": 0.0123,
                        "sum_electronic_thermal_gibbs_hartree": -40.1111,
                    },
                    "route_metadata": {
                        "route_line": "#p B3LYP/6-31G(d) opt freq",
                        "method": "B3LYP",
                        "basis": "6-31G(d)",
                        "job_keywords": ["opt", "freq"],
                    },
                    "failure_class": "none",
                    "job_type": "opt_freq",
                },
            },
        )

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-local-feedback",
            "engine": "gaussian",
            "backend": "local",
            "log_path": "04_分析/job.log",
            "parser": "text_summary",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["action"] == "analyze"
    assert result["analysis_result"]["last_scf_energy_hartree"] == -40.123456
    assert result["analysis_result"]["route_metadata"]["method"] == "B3LYP"
    assert result["analysis_feedback"]["observations"]
    assert result["analysis_feedback"]["experiment_correspondence"]
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["analysis_feedback"]["publication_ready"] is False
    assert result["can_promote_to_success"] is False
    assert len(delegated_calls) == 1
    assert delegated_calls[0]["server"] == "gaussian"
    assert delegated_calls[0]["tool"] == "gaussian_parse_log_summary"
    assert Path(delegated_calls[0]["arguments"]["path"]).name == log_path.name
    assert delegated_calls[0]["arguments"]["path"] != str(log_path.resolve())
    assert (
        result["output_identity"][log_path.name]["sha256"]
        == hashlib.sha256(log_path.read_bytes()).hexdigest()
    )


def test_compute_router_project_gaussian_analyze_blocks_log_path_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside_log = tmp_path / "outside.log"
    outside_log.write_text("outside project fixture", encoding="utf-8")
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("Gaussian log path escape must stop before parser call"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-path-escape",
            "engine": "gaussian",
            "backend": "local",
            "log_path": str(outside_log),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "log_path_outside_project" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_analyze_keeps_parser_warnings_non_blocking(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    log_path = project_root / "incomplete.log"
    log_path.write_text("Gaussian incomplete fixture", encoding="utf-8")

    def fake_delegate(**kwargs):
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "parsed": {
                    "normal_termination": False,
                    "error_termination": True,
                    "last_scf_energy_hartree": -12.0,
                    "frequencies_cm1": [-88.0, 130.0],
                    "imaginary_frequency_count": 1,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G opt"},
                    "failure_class": "scf_failure",
                    "job_type": "opt",
                },
            },
        )

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-warning-feedback",
            "engine": "gaussian",
            "backend": "local",
            "log_path": "incomplete.log",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["blockers"] == []
    assert "gaussian_normal_termination_missing" in result["scientific_warnings"]
    assert "imaginary_frequencies" in result["scientific_warnings"]
    assert result["analysis_feedback"]["uncertainty"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_analyze_collects_remote_log_before_parsing(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/feedback"
    local_dir = project_root / "04_分析" / "gaussian-remote"
    log_bytes = b"Gaussian remote fixture"
    log_sha256 = hashlib.sha256(log_bytes).hexdigest()
    call_order: list[str] = []

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        tool = str(kwargs["tool"])
        call_order.append(tool)
        if tool == "remote_collect_gaussian_outputs":
            destination = local_dir / "job.log"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(log_bytes)
            payload = {
                "status": "collected",
                "artifact_manifest": {
                    "expected": ["job.log"],
                    "missing": [],
                    "present": [
                        {
                            "name": "job.log",
                            "path": str(destination),
                            "local_sha256": log_sha256,
                            "remote_sha256": log_sha256,
                        }
                    ],
                },
                "artifacts": [
                    {
                        "name": "job.log",
                        "path": str(destination),
                        "local_sha256": log_sha256,
                        "remote_sha256": log_sha256,
                    }
                ],
            }
        else:
            payload = {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "last_scf_energy_hartree": -20.0,
                    "frequencies_cm1": [],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G sp"},
                    "failure_class": "none",
                },
            }
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-remote-feedback",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "controlled",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "local_dir": "04_分析/gaussian-remote",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["gaussian_collection"]["artifacts"][0]["local_sha256"] == log_sha256
    assert result["analysis_result"]["normal_termination"] is True
    assert result["analysis_feedback"]["possible_explanation"]
    assert result["can_promote_to_success"] is False
    assert call_order == ["remote_collect_gaussian_outputs", "gaussian_parse_log_summary"]


@pytest.mark.parametrize("collect_and_parse", [False, True])
def test_compute_router_project_gaussian_assist_analyze_reads_declared_log_per_file(
    monkeypatch,
    tmp_path: Path,
    collect_and_parse: bool,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"
    local_dir = project_root / "04_分析" / "gaussian-assist"
    log_bytes = b"Gaussian assist fixture"
    log_sha256 = hashlib.sha256(log_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []
    resolved_paths: list[str] = []

    def fail_lease(*args, **kwargs):
        pytest.fail("assist Gaussian analysis must not require a project lease")

    def fail_ticket(*args, **kwargs):
        pytest.fail("assist Gaussian analysis must not issue an authorization ticket")

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        resolved_paths.append(path)
        return {"status": "completed", "path": path}

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(log_bytes)
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    def fake_checksum(arguments: dict[str, object]) -> dict[str, object]:
        return {
            "status": "completed",
            "stdout": f"{log_sha256}  {arguments['path']}\n",
        }

    def fake_delegate(**kwargs):
        assert kwargs["tool"] == "gaussian_parse_log_summary"
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "last_scf_energy_hartree": -20.0,
                    "frequencies_cm1": [],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G sp"},
                    "failure_class": "none",
                },
            },
        )

    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", fail_lease)
    monkeypatch.setattr(mcp_server, "issue_project_operation_ticket", fail_ticket)
    monkeypatch.setattr(mcp_server, "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(mcp_server, "remote_checksum", fake_checksum)
    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    arguments = {
        "project_root": str(project_root),
        "task_id": "gaussian-assist-read",
        "engine": "gaussian",
        "backend": "remote",
        "execution_mode": "assist",
        "target": "yzw-cluster",
        "remote_workdir": remote_workdir,
        "local_dir": "04_分析/gaussian-assist",
        "execute": True,
    }
    if collect_and_parse:
        outcome = mcp_server.invoke_mcp_tool(
            "compute",
            "chem_compute_project_collect",
            mcp_server.build_tools("compute"),
            arguments | {"parse": True, "artifact_names": ["job.log"]},
        )
        assert outcome["call_status"] == "ok", outcome["error"]
        result = outcome["payload"]
        assert result["action"] == "collect"
        receipt = mcp_server.mcp_success_call_result(result).structuredContent
        assert receipt["analysis_result"]["last_scf_energy_hartree"] == -20.0
        assert receipt["collection"]["artifact_count"] == 1
    else:
        result = mcp_server.chem_compute_project_analyze(
            arguments | {"gaussian_log_name": "job.log"}
        )

    assert result["status"] == "ok"
    assert result["gaussian_collection"]["collection_status"] == "completed"
    assert result["gaussian_collection"]["artifacts"][0]["remote_sha256"] == log_sha256
    assert result["analysis_result"]["normal_termination"] is True
    assert result["can_promote_to_success"] is False
    assert resolved_paths == [remote_workdir, f"{remote_workdir}/job.log"]
    assert len(transfer_calls) == 1
    assert transfer_calls[0]["remote_path"] == f"{remote_workdir}/job.log"
    assert transfer_calls[0]["allowed_local_root"] == str(local_dir.resolve())


def test_compute_router_project_gaussian_controlled_analyze_keeps_authorized_archive_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "gaussian-controlled"
    remote_workdir = "/home/gengzi/yzw/gaussian/controlled-read"
    log_bytes = b"Gaussian controlled fixture"
    log_sha256 = hashlib.sha256(log_bytes).hexdigest()
    lease_calls: list[str] = []
    ticket_calls: list[str] = []
    delegated_tools: list[str] = []
    lease_path = str(tmp_path / "controlled-lease.yaml")

    def fake_lease(*args, **kwargs):
        lease_calls.append(str(kwargs["engine"]))
        return None

    def fake_ticket(*args, **kwargs):
        ticket_calls.append(str(kwargs["action"]))
        return {
            "status": "authorized",
            "ticket_path": str(tmp_path / "controlled-ticket.yaml"),
        }

    def fake_validate(arguments, *, target, engine, operation, remote_paths, resources=None, **kwargs):
        lease_calls.append(str(engine))
        return {
            "status": "authorized",
            "mode": "project_lease",
            "lease_id": "controlled-lease",
            "lease_path": lease_path,
            "project_root": str(project_root),
            "target": target,
            "remote_root": "/home/gengzi/yzw/gaussian",
            "resource_limits": {},
            "blockers": [],
        }

    def fake_delegate(**kwargs):
        delegated_tools.append(str(kwargs["tool"]))
        tool = str(kwargs["tool"])
        if tool == "remote_collect_gaussian_outputs":
            assert kwargs["arguments"]["project_lease_path"] == lease_path
            assert "authorization_ticket_path" not in kwargs["arguments"]
            destination = local_dir / "job.log"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(log_bytes)
            payload = {
                "status": "collected",
                "artifacts": [
                    {
                        "name": "job.log",
                        "path": str(destination),
                        "local_sha256": log_sha256,
                        "remote_sha256": log_sha256,
                    }
                ],
            }
        else:
            payload = {
                "status": "ok",
                "parsed": {
                    "normal_termination": True,
                    "last_scf_energy_hartree": -20.0,
                    "frequencies_cm1": [],
                    "imaginary_frequency_count": 0,
                    "thermochemistry": {},
                    "route_metadata": {"route_line": "#p HF/3-21G sp"},
                    "failure_class": "none",
                },
            }
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", fake_lease)
    monkeypatch.setattr(mcp_server, "validate_project_lease_scope", fake_validate)
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("controlled project analysis must reuse its lease"),
    )
    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    with mcp_server.execution_mode_scope("controlled"):
        result = mcp_server.chem_compute_project_analyze(
            {
                "project_root": str(project_root),
                "task_id": "gaussian-controlled-read",
                "engine": "gaussian",
                "project_lease_path": lease_path,
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": remote_workdir,
                "gaussian_log_name": "job.log",
                "local_dir": "04_分析/gaussian-controlled",
                "execute": True,
            }
        )

    assert result["status"] == "ok"
    assert lease_calls == ["gaussian", "gaussian"]
    assert ticket_calls == []
    assert delegated_tools == ["remote_collect_gaussian_outputs", "gaussian_parse_log_summary"]
    assert result["project_authorization"]["lease_path"] == lease_path
    assert result["gaussian_collection"]["collection_status"] == "completed"
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_assist_blocks_resolved_remote_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        if path == remote_workdir:
            return {"status": "completed", "path": remote_workdir}
        return {
            "status": "completed",
            "path": "/home/gengzi/yzw/gaussian/other/job.log",
        }

    monkeypatch.setattr(mcp_server, "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(
        mcp_server,
        "remote_transfer_get",
        lambda arguments: pytest.fail("remote escape must stop before transfer"),
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("remote escape must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-assist-remote-escape",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "assist",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "remote_artifact_outside_workdir:job.log" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_gaussian_assist_blocks_existing_local_log(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "gaussian-assist"
    local_dir.mkdir(parents=True)
    (local_dir / "job.log").write_bytes(b"existing")
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"

    monkeypatch.setattr(
        mcp_server,
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        mcp_server,
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{'0' * 64}  {arguments['path']}\n",
        },
    )
    monkeypatch.setattr(
        mcp_server,
        "remote_transfer_get",
        lambda arguments: pytest.fail("existing local log must not be overwritten"),
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("existing local log must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-assist-existing-log",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "assist",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "local_dir": "04_分析/gaussian-assist",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "collection_existing_content_conflict:job.log" in result["blockers"]
    assert (local_dir / "job.log").read_bytes() == b"existing"


def test_compute_router_project_gaussian_assist_blocks_remote_hash_mismatch(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/gaussian/assist-read"

    monkeypatch.setattr(
        mcp_server,
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"local bytes")
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(
        mcp_server,
        "remote_checksum",
        lambda arguments: {"status": "completed", "stdout": f"{'0' * 64}  {arguments['path']}\n"},
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("hash mismatch must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-assist-hash-mismatch",
            "engine": "gaussian",
            "backend": "remote",
            "execution_mode": "assist",
            "remote_workdir": remote_workdir,
            "gaussian_log_name": "job.log",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "gaussian_artifact_hash_mismatch:job.log" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_vasp_analyze_parses_local_outputs_and_returns_feedback(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    output_dir = project_root / "03_计算" / "vasp-relax"
    output_dir.mkdir(parents=True)
    (output_dir / "OUTCAR").write_text("OUTCAR fixture", encoding="utf-8")
    (output_dir / "OSZICAR").write_text("OSZICAR fixture", encoding="utf-8")
    (output_dir / "CONTCAR").write_text("CONTCAR fixture", encoding="utf-8")
    delegated_calls: list[dict[str, object]] = []

    def fake_delegate(**kwargs):
        delegated_calls.append(kwargs)
        tool = str(kwargs["tool"])
        if tool == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.021,
                    "total_energy_ev": -123.45,
                },
                "oszicar_summary": {"last_free_energy": -123.45, "ionic_step_count": 3},
                "contcar_summary": {"valid": True, "atom_count": 4},
            }
        elif tool == "vasp_parse_oszicar":
            payload = {
                "status": "ok",
                "last_free_energy": -123.45,
                "ionic_step_count": 3,
            }
        else:
            pytest.fail(f"unexpected VASP parser delegate: {tool}")
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-local-feedback",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "output",
            "vasp_output_dir": "03_计算/vasp-relax",
            "task_family": "relax",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["action"] == "analyze"
    assert result["analysis_result"]["energy_ev"] == -123.45
    assert result["analysis_result"]["max_force_ev_per_ang"] == 0.021
    assert result["analysis_result"]["convergence"]["status"] == "converged"
    assert result["analysis_feedback"]["observations"]
    assert result["analysis_feedback"]["experiment_correspondence"]
    assert result["analysis_feedback"]["can_promote_to_success"] is False
    assert result["analysis_feedback"]["publication_ready"] is False
    assert result["can_promote_to_success"] is False
    assert delegated_calls[0]["tool"] == "vasp_diagnose_convergence"
    assert delegated_calls[0]["arguments"]["workdir"] != str(output_dir.resolve())
    assert set(result["output_identity"]) == {"OUTCAR", "OSZICAR", "CONTCAR"}
    stage = mcp_server.stage_response_projection(result)
    assert stage["source_mode"] == "real.local"
    assert stage["stage"] == "output_parsed"
    assert stage["output_parsed"] is True
    assert stage["scientific_qualification_passed"] is False
    assert stage["claim_release_allowed"] is False


@pytest.mark.parametrize("failure", [False, True])
def test_compute_router_project_vasp_dos_is_hash_bound_and_nonblocking(
    monkeypatch, tmp_path, failure
):
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    output_dir = project_root / "03_计算" / "dos"
    output_dir.mkdir(parents=True)
    xml = output_dir / "vasprun.xml"
    xml.write_text("<modeling/>")
    calls = []

    def delegate(**kwargs):
        calls.append(kwargs)
        if kwargs["tool"] == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "convergence": {"status": "unknown"},
                "failure_class": "missing_outputs",
            }
        elif kwargs["tool"] == "vasp_parse_dos":
            payload = (
                {
                    "status": "blocked",
                    "reason": "vasp_dos_projection_missing",
                    "blockers": ["vasp_dos_unavailable"],
                }
                if failure
                else {
                    "status": "ok",
                    "plot_data": {"schema_version": "chem.compute.vasp.dos-plot.v1"},
                }
            )
        else:
            pytest.fail(kwargs["tool"])
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate)
    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "dos-A",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "dos",
            "dos_projection": "element_spd",
            "dos_elements": ["Fe"],
            "vasp_output_dir": "03_计算/dos",
        }
    )
    assert result["status"] == "ok"
    analysis = result["analysis_result"]
    assert analysis["analysis_kind"] == "dos"
    assert ("plot_data" in analysis) is not failure
    assert ("vasp_dos_unavailable" in analysis["scientific_warnings"]) is failure
    if not failure:
        assert "vasp_force_missing" not in analysis["scientific_warnings"]
        assert "vasp_dos_settings_not_evaluated" in analysis["scientific_warnings"]
        assert "vasp_dos_convergence_not_evaluated" in analysis["scientific_warnings"]
    assert result["can_promote_to_success"] is False
    assert calls[-1]["arguments"]["path"] != str(xml)
    assert Path(calls[-1]["arguments"]["path"]).name == xml.name
    assert {key: value for key, value in calls[-1]["arguments"].items() if key != "path"} == {
        "source_sha256": hashlib.sha256(xml.read_bytes()).hexdigest(),
        "projection": "element_spd",
        "elements": ["Fe"],
    }


def test_compute_router_vasp_dos_tool_rejects_changed_source(tmp_path):
    load_chem_mcp_server()
    from servers.vasp import vasp_parse_dos_curves

    path = tmp_path / "vasprun.xml"
    path.write_text("<modeling/>")
    result = vasp_parse_dos_curves({"path": str(path), "source_sha256": "0" * 64})
    assert result["status"] == "blocked"
    assert result["blockers"] == ["vasp_dos_unavailable"]
    assert "hash" in result["reason"]


def test_compute_router_project_vasp_analyze_reads_output_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    external_output = tmp_path / "existing-results"
    external_output.mkdir()
    (external_output / "OUTCAR").write_text("external output", encoding="utf-8")
    observed = []
    monkeypatch.setattr(
        mcp_server,
        "_project_facade_vasp_parse_local_outputs",
        lambda arguments, **kwargs: (
            observed.append((arguments, kwargs))
            or {"status": "ok", "analysis_result": {"observed": True}}
        ),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-external-output",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "output",
            "vasp_output_dir": str(external_output),
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert observed[0][1]["output_dir"] == external_output.resolve()
    assert observed[0][1]["project_root"] == project_root.resolve()


def test_compute_router_project_vasp_analyze_keeps_convergence_warnings_non_blocking(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    output_dir = project_root / "03_计算" / "vasp-incomplete"
    output_dir.mkdir(parents=True)
    (output_dir / "OUTCAR").write_text("OUTCAR fixture", encoding="utf-8")
    (output_dir / "OSZICAR").write_text("OSZICAR fixture", encoding="utf-8")

    def fake_delegate(**kwargs):
        tool = str(kwargs["tool"])
        if tool == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "failure_class": "completed_without_required_accuracy",
                "convergence": {"status": "not_converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": False,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.8,
                },
                "oszicar_summary": {"last_free_energy": -12.0, "ionic_step_count": 2},
                "contcar_summary": None,
            }
        elif tool == "vasp_parse_oszicar":
            payload = {"status": "ok", "last_free_energy": -12.0, "ionic_step_count": 2}
        else:
            pytest.fail(f"unexpected VASP parser delegate: {tool}")
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-warning-feedback",
            "engine": "vasp",
            "backend": "local",
            "analysis_kind": "output",
            "vasp_output_dir": "03_计算/vasp-incomplete",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["blockers"] == []
    assert "vasp_not_converged" in result["scientific_warnings"]
    assert "vasp_contcar_missing" in result["scientific_warnings"]
    assert result["analysis_feedback"]["uncertainty"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_vasp_analyze_collects_remote_outputs_before_parsing(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/feedback"
    local_dir = project_root / "04_分析" / "vasp-remote"
    outcar_bytes = b"OUTCAR remote fixture"
    outcar_sha256 = hashlib.sha256(outcar_bytes).hexdigest()
    call_order: list[str] = []

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: {
            "status": "authorized",
            "ticket_path": str(tmp_path / "internal-ticket.yaml"),
        },
    )

    def fake_delegate(**kwargs):
        tool = str(kwargs["tool"])
        call_order.append(tool)
        if tool == "remote_collect_vasp_artifacts":
            destination = local_dir / "OUTCAR"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(outcar_bytes)
            payload = {
                "status": "collected",
                "artifacts": [
                    {
                        "name": "OUTCAR",
                        "path": str(destination),
                        "local_sha256": outcar_sha256,
                        "remote_sha256": outcar_sha256,
                    }
                ],
            }
        elif tool == "vasp_diagnose_convergence":
            payload = {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.03,
                    "total_energy_ev": -22.0,
                },
                "oszicar_summary": {"last_free_energy": -22.0, "ionic_step_count": 1},
                "contcar_summary": None,
            }
        elif tool == "vasp_parse_oszicar":
            payload = {"status": "ok", "last_free_energy": -22.0, "ionic_step_count": 1}
        else:
            pytest.fail(f"unexpected VASP remote delegate: {tool}")
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-remote-feedback",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "controlled",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-remote",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["vasp_collection"]["artifacts"][0]["local_sha256"] == outcar_sha256
    assert result["analysis_result"]["energy_ev"] == -22.0
    assert result["analysis_feedback"]["possible_explanation"]
    assert result["can_promote_to_success"] is False
    assert call_order == [
        "remote_collect_vasp_artifacts",
        "vasp_diagnose_convergence",
    ]


def test_compute_router_project_vasp_read_only_collect_returns_observation(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_root = "/remote/project"
    remote_workdir = f"{remote_root}/assist-collect"
    output_bytes = b"OUTCAR collect fixture"
    output_sha256 = hashlib.sha256(output_bytes).hexdigest()

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_remote_lease_block",
        lambda *args, **kwargs: pytest.fail("assist collection must not require a lease"),
    )

    def fake_resolve(target, path, **kwargs):
        assert kwargs["remote_root"] == remote_root
        return {"status": "completed", "path": path}

    monkeypatch.setattr(mcp_server, "resolve_remote_transfer_source", fake_resolve)

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        assert arguments["remote_root"] == remote_root
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(output_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)

    def fake_checksum(arguments):
        assert arguments["remote_root"] == remote_root
        return {
            "status": "completed",
            "stdout": f"{output_sha256}  {arguments['path']}\n",
        }

    monkeypatch.setattr(mcp_server, "remote_checksum", fake_checksum)
    arguments = {
        "project_root": str(project_root),
        "task_id": "vasp-assist-collect",
        "engine": "vasp",
        "backend": "remote",
        "execution_mode": "assist",
        "target": "fixture-cluster",
        "remote_root": remote_root,
        "remote_workdir": remote_workdir,
        "artifact_names": ["OUTCAR"],
        "local_dir": "04_分析/vasp-assist-collect",
        "execute": True,
    }
    collect = mcp_server.build_tools("compute")["chem_compute_project_collect"]
    assert mcp_server.validate_mcp_arguments(collect.input_schema, arguments) == []
    result = collect.handler(arguments)

    observation = result["vasp_collection"]["collection_observation"]
    assert result["status"] == "collected"
    assert result["vasp_collection"]["collection_status"] == "completed"
    assert observation["source_issuance_authenticated"] is False
    assert observation["artifacts"][0]["local_sha256"] == output_sha256
    assert observation["artifacts"][0]["remote_sha256"] == output_sha256

    escaped = collect.handler({**arguments, "remote_workdir": "/remote/project-other/task"})
    assert escaped["status"] == "blocked"
    assert "remote_path_outside_configured_root" in escaped["blockers"]


def test_compute_router_project_vasp_read_only_collect_blocks_transfer_size_drift(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    output_bytes = b"OUTCAR size fixture"
    output_sha256 = hashlib.sha256(output_bytes).hexdigest()

    monkeypatch.setattr(
        mcp_server,
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(output_bytes)
        return {
            "status": "completed",
            "local_path": str(destination),
            "artifacts": [{"size": len(output_bytes) + 1}],
        }

    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(
        mcp_server,
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{output_sha256}  {arguments['path']}\n",
        },
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-size-drift",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "fixture-cluster",
            "remote_workdir": "/scratch/vasp/size-drift",
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-size-drift",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_size_mismatch:OUTCAR" in result["blockers"]
    assert "collection_observation" not in result["vasp_collection"]
    assert result["details"]["collection"]["status"] == "blocked"
    assert "vasp_artifact_size_mismatch:OUTCAR" in result["details"]["collection"]["blockers"]


def test_project_collection_readback_blocks_path_replacement_before_open(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    source = tmp_path / "OUTCAR"
    replacement = tmp_path / "replacement"
    source.write_bytes(b"original content")
    replacement.write_bytes(b"replacement content")
    original_open = Path.open

    def replace_before_open(path: Path, *args, **kwargs):
        if path == source:
            os.replace(replacement, source)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", replace_before_open)

    with pytest.raises(ValueError, match="changed during readback"):
        mcp_server._project_facade_readback_file_facts(source)


def test_compute_router_project_vasp_assist_analyze_reads_declared_outputs_per_file(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"
    local_dir = project_root / "04_分析" / "vasp-assist"
    outcar_bytes = b"OUTCAR assist fixture"
    outcar_sha256 = hashlib.sha256(outcar_bytes).hexdigest()
    transfer_calls: list[dict[str, object]] = []
    resolved_paths: list[str] = []

    def fail_lease(*args, **kwargs):
        pytest.fail("assist VASP analysis must not require a project lease")

    def fail_ticket(*args, **kwargs):
        pytest.fail("assist VASP analysis must not issue an authorization ticket")

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        resolved_paths.append(path)
        return {"status": "completed", "path": path}

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        transfer_calls.append(arguments)
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(outcar_bytes)
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    def fake_checksum(arguments: dict[str, object]) -> dict[str, object]:
        return {
            "status": "completed",
            "stdout": f"{outcar_sha256}  {arguments['path']}\n",
        }

    def fake_delegate(**kwargs):
        assert kwargs["tool"] == "vasp_diagnose_convergence"
        return router_stub_result(
            mcp_server,
            kwargs,
            {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.03,
                    "total_energy_ev": -22.0,
                },
                "oszicar_summary": None,
                "contcar_summary": None,
            },
        )

    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", fail_lease)
    monkeypatch.setattr(mcp_server, "issue_project_operation_ticket", fail_ticket)
    monkeypatch.setattr(mcp_server, "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(mcp_server, "remote_checksum", fake_checksum)
    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-read",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-assist",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["vasp_collection"]["collection_status"] == "completed"
    assert result["vasp_collection"]["artifacts"][0]["remote_sha256"] == outcar_sha256
    observation = result["vasp_collection"]["collection_observation"]
    assert observation["source_issuance_authenticated"] is False
    assert observation["manifest_sha256"]
    assert observation["collection_result_sha256"]
    assert observation["artifacts"] == [
        {
            "name": "OUTCAR",
            "role": "raw_output",
            "byte_size": len(outcar_bytes),
            "local_sha256": outcar_sha256,
            "remote_sha256": outcar_sha256,
        }
    ]
    assert result["analysis_result"]["energy_ev"] == -22.0
    assert result["can_promote_to_success"] is False
    assert resolved_paths == [remote_workdir, f"{remote_workdir}/OUTCAR"]
    assert len(transfer_calls) == 1
    assert transfer_calls[0]["remote_path"] == f"{remote_workdir}/OUTCAR"
    assert transfer_calls[0]["allowed_local_root"] == str(local_dir.resolve())


def test_compute_router_project_vasp_readback_drift_blocks_observation_and_parser(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-readback-drift"
    original_bytes = b"OUTCAR readback fixture"
    original_sha256 = hashlib.sha256(original_bytes).hexdigest()
    readback_calls = 0

    monkeypatch.setattr(
        mcp_server,
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original_bytes)
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(
        mcp_server,
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{original_sha256}  {arguments['path']}\n",
        },
    )
    read_file_facts = mcp_server._project_facade_readback_file_facts

    def mutate_before_final_collection_check(path: Path) -> tuple[int, str]:
        nonlocal readback_calls
        if path.name == "OUTCAR":
            readback_calls += 1
            if readback_calls == 2:
                path.write_bytes(b"changed after collection validation")
        return read_file_facts(path)

    monkeypatch.setattr(
        mcp_server,
        "_project_facade_readback_file_facts",
        mutate_before_final_collection_check,
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("readback drift must block parser delegation"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-readback-drift",
            "engine": "vasp",
            "backend": "remote",
            "execution_mode": "assist",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-assist",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_hash_mismatch" in result["blockers"]
    assert "collection_observation" not in result["vasp_collection"]


def test_compute_router_project_vasp_assist_requires_explicit_artifact_names(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "resolve_remote_transfer_source",
        lambda *args, **kwargs: pytest.fail(
            "missing artifact declaration must stop before transport"
        ),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-missing-artifacts",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/home/gengzi/yzw/vasp/assist-read",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_names_required_for_read_only_collection" in result["blockers"]


def test_compute_router_project_vasp_assist_blocks_resolved_remote_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"

    def fake_resolve(target, path, *, timeout_seconds=120, scan_descendants=True, remote_root=None):
        if path == remote_workdir:
            return {"status": "completed", "path": remote_workdir}
        return {
            "status": "completed",
            "path": "/home/gengzi/yzw/vasp/other/OUTCAR",
        }

    monkeypatch.setattr(mcp_server, "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(
        mcp_server,
        "remote_transfer_get",
        lambda arguments: pytest.fail("remote escape must stop before transfer"),
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("remote escape must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-remote-escape",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "remote_artifact_outside_workdir:OUTCAR" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_vasp_assist_blocks_existing_local_artifact(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "vasp-assist"
    local_dir.mkdir(parents=True)
    (local_dir / "OUTCAR").write_bytes(b"existing")
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"

    monkeypatch.setattr(
        mcp_server,
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        mcp_server,
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{'0' * 64}  {arguments['path']}\n",
        },
    )
    monkeypatch.setattr(
        mcp_server,
        "remote_transfer_get",
        lambda arguments: pytest.fail("existing local artifact must not be overwritten"),
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("existing local artifact must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-existing-artifact",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "local_dir": "04_分析/vasp-assist",
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "collection_existing_content_conflict:OUTCAR" in result["blockers"]
    assert (local_dir / "OUTCAR").read_bytes() == b"existing"


def test_compute_router_project_vasp_assist_blocks_remote_hash_mismatch(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_workdir = "/home/gengzi/yzw/vasp/assist-read"

    monkeypatch.setattr(
        mcp_server,
        "resolve_remote_transfer_source",
        lambda target, path, **kwargs: {"status": "completed", "path": path},
    )

    def fake_transfer(arguments: dict[str, object]) -> dict[str, object]:
        destination = Path(str(arguments["local_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"local bytes")
        return {"status": "completed", "local_path": str(destination)}

    monkeypatch.setattr(mcp_server, "remote_transfer_get", fake_transfer)
    monkeypatch.setattr(
        mcp_server,
        "remote_checksum",
        lambda arguments: {"status": "completed", "stdout": f"{'0' * 64}  {arguments['path']}\n"},
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("hash mismatch must stop before parser"),
    )

    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "vasp-assist-hash-mismatch",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": remote_workdir,
            "artifact_names": ["OUTCAR"],
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "vasp_artifact_hash_mismatch:OUTCAR" in result["blockers"]
    assert result["can_promote_to_success"] is False


def test_compute_router_project_vasp_controlled_analyze_keeps_authorized_archive_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    local_dir = project_root / "04_分析" / "vasp-controlled"
    remote_workdir = "/home/gengzi/yzw/vasp/controlled-read"
    outcar_bytes = b"OUTCAR controlled fixture"
    outcar_sha256 = hashlib.sha256(outcar_bytes).hexdigest()
    lease_calls: list[str] = []
    ticket_calls: list[str] = []
    delegated_tools: list[str] = []
    lease_path = str(tmp_path / "controlled-lease.yaml")

    def fake_lease(*args, **kwargs):
        lease_calls.append(str(kwargs["engine"]))
        return None

    def fake_ticket(*args, **kwargs):
        ticket_calls.append(str(kwargs["action"]))
        return {
            "status": "authorized",
            "ticket_path": str(tmp_path / "controlled-ticket.yaml"),
        }

    def fake_validate(arguments, *, target, engine, operation, remote_paths, resources=None, **kwargs):
        lease_calls.append(str(engine))
        return {
            "status": "authorized",
            "mode": "project_lease",
            "lease_id": "controlled-lease",
            "lease_path": lease_path,
            "project_root": str(project_root),
            "target": target,
            "remote_root": "/home/gengzi/yzw/vasp",
            "resource_limits": {},
            "blockers": [],
        }

    def fake_delegate(**kwargs):
        delegated_tools.append(str(kwargs["tool"]))
        tool = str(kwargs["tool"])
        if tool == "remote_collect_vasp_artifacts":
            assert kwargs["arguments"]["project_lease_path"] == lease_path
            assert "authorization_ticket_path" not in kwargs["arguments"]
            destination = local_dir / "OUTCAR"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(outcar_bytes)
            payload = {
                "status": "collected",
                "artifacts": [
                    {
                        "name": "OUTCAR",
                        "path": str(destination),
                        "local_sha256": outcar_sha256,
                        "remote_sha256": outcar_sha256,
                    }
                ],
            }
        else:
            payload = {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.03,
                    "total_energy_ev": -22.0,
                },
                "oszicar_summary": None,
                "contcar_summary": None,
            }
        return router_stub_result(mcp_server, kwargs, payload)

    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", fake_lease)
    monkeypatch.setattr(mcp_server, "validate_project_lease_scope", fake_validate)
    monkeypatch.setattr(
        mcp_server,
        "issue_project_operation_ticket",
        lambda *args, **kwargs: pytest.fail("controlled project analysis must reuse its lease"),
    )
    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", fake_delegate)

    with mcp_server.execution_mode_scope("controlled"):
        result = mcp_server.chem_compute_project_analyze(
            {
                "project_root": str(project_root),
                "task_id": "vasp-controlled-read",
                "engine": "vasp",
                "project_lease_path": lease_path,
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_workdir": remote_workdir,
                "artifact_names": ["OUTCAR"],
                "local_dir": "04_分析/vasp-controlled",
                "execute": True,
            }
        )

    assert result["status"] == "ok"
    assert lease_calls == ["vasp", "vasp"]
    assert ticket_calls == []
    assert delegated_tools == ["remote_collect_vasp_artifacts", "vasp_diagnose_convergence"]
    assert result["project_authorization"]["lease_path"] == lease_path
    assert result["vasp_collection"]["collection_status"] == "completed"
    assert result["can_promote_to_success"] is False


def test_compute_router_project_md_collect_rejects_local_destination_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("local destination escape must stop before engine call"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "md-collect-path-escape",
            "engine": "md",
            "backend": "remote",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "local_dir": str(tmp_path / "outside"),
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["local_dir_outside_project"]


def test_compute_router_project_md_prepare_normalizes_file_refs_and_preserves_logical_refs(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "PASS"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "md-logical-refs",
            "engine": "md",
            "backend": "local",
            "system_asset_ref": "inputs/system.yaml",
            "topology_ref": "topology:nacl-water",
            "coordinate_ref": "coordinate:nacl-water",
            "force_field_ref": "forcefield:opls",
            "box_ref": "box:orthorhombic",
            "backend_profile_ref": "profile:openmm-local",
            "trajectory_ref": "trajectory:fixture-001",
            "parameters": {"timestep_fs": 1.0},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "parameters": {"timestep_fs": 0.5},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
        }
    )

    assert result["status"] == "ok"
    assert result["execution_allowed"] is True
    assert result["execute_requested"] is False
    assert result["execution_performed"] is False
    assert delegated[0]["arguments"] == {
        "system_asset_ref": str((project_root / "inputs" / "system.yaml").resolve()),
        "topology_ref": "topology:nacl-water",
        "coordinate_ref": "coordinate:nacl-water",
        "force_field_ref": "forcefield:opls",
        "box_ref": "box:orthorhombic",
        "backend_profile_ref": "profile:openmm-local",
        "trajectory_ref": "trajectory:fixture-001",
        "parameters": {"timestep_fs": 0.5},
        "resources": {"nodes": 2},
        "task_id": "md-logical-refs",
    }


def test_compute_router_project_md_remote_refs_stay_logical_and_unknown_backend_blocks(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    remote_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-md-logical-refs",
            "engine": "md",
            "backend": "remote",
            "system_asset_ref": "artifact://systems/nacl-water",
            "topology_ref": "topology:nacl-water",
            "coordinate_ref": "coordinate:nacl-water",
            "force_field_ref": "forcefield.md.opls.fixture",
            "box_ref": "box:orthorhombic",
            "backend_profile_ref": "profile:openmm-remote",
            "trajectory_ref": "trajectory:fixture-001",
        }
    )

    unavailable_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "unsupported-engine",
            "engine": "future-engine",
            "backend": "local",
        }
    )

    assert remote_result["status"] == "ok"
    assert remote_result["execution_allowed"] is True
    assert delegated[0]["arguments"] == {
        "system_asset_ref": "artifact://systems/nacl-water",
        "topology_ref": "topology:nacl-water",
        "coordinate_ref": "coordinate:nacl-water",
        "force_field_ref": "forcefield.md.opls.fixture",
        "box_ref": "box:orthorhombic",
        "backend_profile_ref": "profile:openmm-remote",
        "trajectory_ref": "trajectory:fixture-001",
        "task_id": "remote-md-logical-refs",
    }
    assert unavailable_result["status"] == "blocked"
    assert unavailable_result["execution_allowed"] is False
    assert unavailable_result["can_promote_to_success"] is False
    assert unavailable_result["blockers"] == ["backend_not_configured"]


def test_compute_router_project_md_prepare_rejects_file_ref_parent_traversal(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("MD file-ref traversal must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "md-path-boundary",
            "engine": "md",
            "backend": "local",
            "system_asset_ref": "../outside/system.yaml",
            "topology_ref": "topology:nacl-water",
            "coordinate_ref": "coordinate:nacl-water",
            "force_field_ref": "forcefield:opls",
            "box_ref": "box:orthorhombic",
            "backend_profile_ref": "profile:openmm-local",
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["system_asset_ref_parent_traversal_forbidden"]


def test_compute_router_project_ml_prepare_normalizes_local_weight_path_and_preserves_uri(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    external_weights = tmp_path / "models" / "mace.pt"
    external_weights.parent.mkdir()
    external_weights.write_bytes(b"model fixture")
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    local_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-local-weight",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": str(external_weights),
        }
    )
    uri_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-uri-weight",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": "artifact://models/mace-v1",
        }
    )

    assert local_result["status"] == "ok"
    assert local_result["execution_allowed"] is True
    assert delegated[0]["arguments"]["weight_ref"] == str(external_weights.resolve())
    assert uri_result["status"] == "ok"
    assert uri_result["execution_allowed"] is True
    assert delegated[1]["arguments"]["weight_ref"] == "artifact://models/mace-v1"


def test_compute_router_project_ml_prepare_preserves_parameters_resources_and_task_id(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-project-task",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": "weights/mace.pt",
            "parameters": {"batch_size": 8},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "model": "sevennet",
                "weight_ref": "weights/sevennet.pt",
                "parameters": {"batch_size": 4},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["tool"] == "mlip_runtime_profile"
    assert delegated[0]["arguments"]["model"] == "sevennet"
    assert delegated[0]["arguments"]["weight_ref"] == str(
        (project_root / "weights" / "sevennet.pt").resolve()
    )
    assert delegated[0]["arguments"]["parameters"] == {"batch_size": 4}
    assert delegated[0]["arguments"]["resources"] == {"nodes": 2}
    assert delegated[0]["arguments"]["task_id"] == "ml-project-task"


def test_compute_router_project_ml_prepare_schema_accepts_model_and_weight_context(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-schema-context",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": "weights/mace.pt",
            "parameters": {"batch_size": 8},
            "resources": {"nodes": 1},
        }
    )

    assert result["status"] == "ok", result
    assert result["execution_allowed"] is True


def test_compute_router_project_ml_submit_execute_does_not_default_to_dry_run(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-01",
            "engine": "ml",
            "backend": "local",
            "manifest_path": str(project_root / "manifest.json"),
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["tool"] == "mlip_submit_batch"
    assert delegated[0]["arguments"]["dry_run"] is False


def test_compute_router_project_ml_remote_submit_rejects_relative_manifest_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-relative-manifest",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "manifest_path": "batch.json",
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["manifest_path_absolute_required"]


def test_compute_router_project_ml_remote_collect_rejects_nested_relative_manifest_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-relative-collect-manifest",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "collect_arguments": {"manifest_path": "batch.json"},
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["manifest_path_absolute_required"]


def test_compute_router_project_ml_remote_collect_preserves_absolute_nested_manifest_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    remote_manifest = "/remote/project/batch.json"
    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-absolute-collect-manifest",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "collect_arguments": {"manifest_path": remote_manifest},
            "execute": False,
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["tool"] == "mlip_collect_batch_results"
    assert delegated[0]["arguments"]["manifest_path"] == remote_manifest


def test_compute_router_project_ml_submit_preserves_parameters_resources_and_task_id(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-project-task",
            "engine": "ml",
            "backend": "local",
            "manifest_path": "manifest.json",
            "parameters": {"batch_size": 8},
            "resources": {"nodes": 1, "ntasks": 2},
            "submit_arguments": {
                "parameters": {"batch_size": 4},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["tool"] == "mlip_submit_batch"
    assert delegated[0]["arguments"]["parameters"] == {"batch_size": 4}
    assert delegated[0]["arguments"]["resources"] == {"nodes": 2}
    assert delegated[0]["arguments"]["task_id"] == "ml-project-task"


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_compute_router_project_submit_preserves_lifecycle_fields_for_engine(
    monkeypatch,
    tmp_path: Path,
    engine: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_submit(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_submit", fake_submit)

    expected_identity = {
        "INCAR": {"sha256": "a" * 64, "bytes": 20},
        "POSCAR": {"sha256": "b" * 64, "bytes": 30},
        "KPOINTS": {"sha256": "c" * 64, "bytes": 40},
        "POTCAR": {"sha256": "d" * 64, "bytes": 50},
        "candidate-source.json": {"sha256": "e" * 64, "bytes": 60},
    }

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "project-lifecycle-task",
            "engine": engine,
            "backend": "local",
            "parameters": {"top_level": True},
            "resources": {"nodes": 1},
            **({"expected_input_identity": expected_identity} if engine == "vasp" else {}),
            "submit_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "parameters": {"nested": True},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["parameters"] == {"nested": True}
    assert delegated[0]["resources"] == {"nodes": 2}
    assert delegated[0]["task_id"] == "project-lifecycle-task"
    assert delegated[0]["submit_arguments"]["parameters"] == {"nested": True}
    assert delegated[0]["submit_arguments"]["resources"] == {"nodes": 2}
    assert delegated[0]["submit_arguments"]["task_id"] == "project-lifecycle-task"
    assert delegated[0]["submit_arguments"]["project_root"] == str(project_root.resolve())
    assert delegated[0]["submit_arguments"]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="project-lifecycle-task",
            engine=engine,
        )
    )
    assert delegated[0]["submit_arguments"]["backend"] == "local"
    if engine == "vasp":
        assert delegated[0]["expected_input_identity"] == expected_identity


def test_project_facade_nested_resources_preserve_top_level_walltime(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    composed, error = mcp_server._project_facade_compose_arguments(
        {
            "project_root": str(project_root),
            "task_id": "walltime-task",
            "engine": "vasp",
            "backend": "remote",
            "remote_root": "/scratch/project",
            "remote_workdir": "/scratch/project/walltime-task",
            "resources": {
                "nodes": 1,
                "whole_node": True,
                "max_ntasks": 64,
                "walltime": "UNLIMITED",
                "partition": "64cores",
            },
            "submit_arguments": {
                "resources": {
                    "nodes": 1,
                    "whole_node": True,
                    "max_ntasks": 64,
                    "partition": "64cores",
                }
            },
        },
        project_root=project_root,
        task_id="walltime-task",
        workdir=project_root / ".chem-compute" / "tasks" / "walltime-task",
        backend="remote",
        nested_key="submit_arguments",
    )

    assert error is None
    assert composed["submit_arguments"]["resources"]["walltime"] == "UNLIMITED"


def test_project_facade_nested_preflight_cannot_replace_remote_root(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    composed, error = mcp_server._project_facade_compose_arguments(
        {
            "project_root": str(project_root),
            "task_id": "remote-root-task",
            "engine": "vasp",
            "backend": "remote",
            "remote_root": "/scratch/project",
            "remote_workdir": "/scratch/project/formal/remote-root-task",
            "preflight_arguments": {
                "remote_root": "/scratch/other-project",
                "remote_workdir": "/scratch/other-project/escape",
            },
        },
        project_root=project_root,
        task_id="remote-root-task",
        workdir=project_root / ".chem-compute" / "tasks" / "remote-root-task",
        backend="remote",
        nested_key="preflight_arguments",
    )

    assert error is None
    assert composed["remote_root"] == "/scratch/project"
    assert composed["preflight_arguments"]["remote_root"] == "/scratch/project"
    assert composed["preflight_arguments"]["remote_workdir"] == "/scratch/project/formal/remote-root-task"


def test_compute_router_project_submit_preserves_expected_input_identity(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    expected_identity = {
        "INCAR": {"sha256": "a" * 64, "bytes": 20},
        "POSCAR": {"sha256": "b" * 64, "bytes": 30},
        "KPOINTS": {"sha256": "c" * 64, "bytes": 40},
        "POTCAR": {"sha256": "d" * 64, "bytes": 50},
        "candidate-source.json": {"sha256": "e" * 64, "bytes": 60},
    }
    delegated: list[dict[str, object]] = []

    def fake_submit(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_submit", fake_submit)
    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "project-input-identity-task",
            "engine": "vasp",
            "backend": "local",
            "expected_input_identity": expected_identity,
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["expected_input_identity"] == expected_identity


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_compute_router_project_collect_preserves_lifecycle_fields_for_engine(
    monkeypatch,
    tmp_path: Path,
    engine: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "project-lifecycle-task",
            "engine": engine,
            "backend": "local",
            "parameters": {"temperature_k": 300},
            "resources": {"nodes": 2},
            "collect_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "parameters": {"temperature_k": 280},
                "resources": {"nodes": 1},
                "task_id": "nested-task-must-not-win",
            },
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["parameters"] == {"temperature_k": 280}
    assert delegated[0]["resources"] == {"nodes": 1}
    assert delegated[0]["task_id"] == "project-lifecycle-task"
    assert delegated[0]["collect_arguments"]["project_root"] == str(project_root.resolve())
    assert delegated[0]["collect_arguments"]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="project-lifecycle-task",
            engine=engine,
        )
    )
    assert delegated[0]["collect_arguments"]["backend"] == "local"
    assert delegated[0]["collect_arguments"]["parameters"] == {"temperature_k": 280}
    assert delegated[0]["collect_arguments"]["resources"] == {"nodes": 1}
    assert delegated[0]["collect_arguments"]["task_id"] == "project-lifecycle-task"


def test_compute_router_project_submit_schema_accepts_parameters_and_resources() -> None:
    mcp_server = load_chem_mcp_server()
    spec = next(
        tool
        for tool in mcp_server.build_tools("compute").values()
        if tool.name == "chem_compute_project_submit"
    )

    properties = spec.input_schema["properties"]
    assert properties["parameters"] == {"type": "object"}
    assert properties["resources"]["type"] == "object"
    assert "Explicit Slurm resources." in properties["resources"]["description"]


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


def test_compute_router_real_run_collect_schema_describes_explicit_execution() -> None:
    mcp_server = load_chem_mcp_server()
    specs = mcp_server.build_tools("compute")
    spec = next(tool for tool in specs.values() if tool.name == "chem_compute_real_run_collect")

    assert spec.annotations is not None
    assert spec.annotations["readOnlyHint"] is False
    assert spec.annotations["openWorldHint"] is True
    assert "execute=true" in spec.description


def test_compute_router_collection_attestation_schema_is_strict_and_resolved() -> None:
    from jsonschema import Draft202012Validator

    mcp_server = load_chem_mcp_server()
    specs = mcp_server.build_tools("compute")
    real_collect = next(
        tool for tool in specs.values() if tool.name == "chem_compute_real_run_collect"
    )
    project_collect = next(
        tool for tool in specs.values() if tool.name == "chem_compute_project_collect"
    )
    schema = real_collect.input_schema
    Draft202012Validator.check_schema(schema)
    attestation = schema["properties"]["source_attestation"]
    assert attestation["additionalProperties"] is False
    assert "RemoteCollectionSourceAttestationV1" in attestation["title"]
    assert schema["$defs"]["DomainRef"]["additionalProperties"] is False
    Draft202012Validator.check_schema(project_collect.input_schema)
    assert "source_attestation" in project_collect.input_schema["properties"]
    assert "VaspSubmissionLocatorRequest" in project_collect.input_schema["$defs"]
    Draft202012Validator(project_collect.input_schema).validate(
        {
            "task_id": "attested-task",
            "source_attestation": _signed_collection_source_attestation_fixture(),
        }
    )
    Draft202012Validator(project_collect.input_schema).validate(
        {
            "task_id": "native-task",
            "collector": "vasp_submission",
            "submission_output": {
                "submission": {
                    "request_id": "submission.native-task",
                    "submission_locator": "/tmp/project/native-task",
                    "submission_ref": {
                        "ref_id": "input.native-task",
                        "ref_type": "materialized_input_bundle",
                    },
                },
                "operation": "collect",
                "artifact_names": ["OUTCAR"],
                "max_transfer_bytes": 1024,
            },
        }
    )


def _signed_collection_source_attestation_fixture() -> dict[str, object]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    def ref(ref_id: str, ref_type: str) -> core.DomainRef:
        return core.DomainRef(ref_id=ref_id, ref_type=ref_type)

    binding = core.RemoteCollectionSourceBindingV1(
        project_ref=ref("project.fixture", "project"),
        task_ref=ref("task.fixture", "task"),
        run_ref=ref("run.fixture", "run"),
        execution_attempt_ref=ref("run.fixture", "execution_attempt"),
        calculation_ref=ref("calculation.fixture", "calculation"),
        runner_profile_ref="runner.fixture",
        runner_identity="runner-host.fixture",
        target="fixture-cluster",
        resolved_remote_workdir="/scratch/project/run",
        collection_request_ref=ref("request.fixture", "collection_request"),
        collection_package_ref=ref("package.fixture", "collection_package"),
        collection_result_sha256="a" * 64,
        manifest_sha256="b" * 64,
        artifacts=(
            core.RemoteCollectionArtifactV1(
                artifact_id="artifact.outcar",
                name="OUTCAR",
                role="raw_output",
                byte_size=1,
                sha256="c" * 64,
            ),
        ),
    )
    claims = core.RemoteCollectionSourceAttestationClaimsV1(
        binding=binding,
        issuer_authority_ref=ref("authority.fixture", "collection_source_authority"),
        issuer_key_id="ed25519." + "d" * 64,
        issued_at=datetime.now(UTC) - timedelta(seconds=1),
        expires_at=datetime.now(UTC) + timedelta(minutes=1),
    )
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    key_id = "ed25519." + hashlib.sha256(public_key).hexdigest()
    claims = claims.model_copy(update={"issuer_key_id": key_id})
    signature = private_key.sign(core.remote_collection_attestation_payload_bytes(claims))
    return core.RemoteCollectionSourceAttestationV1.issue(
        claims=claims,
        signature_b64=base64.b64encode(signature).decode("ascii"),
    ).model_dump(mode="json")


def test_compute_router_real_run_collect_rejects_malformed_source_attestation(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("malformed source attestation must stop before transfer"),
    )

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(tmp_path / "collected"),
            "source_attestation": {"unexpected": True},
            "execute": True,
        }
    )

    assert result == {
        "status": "BLOCK",
        "blockers": ["source_attestation_invalid"],
        "source_issuance_authenticated": False,
    }


def test_compute_router_real_run_collect_blocks_valid_attestation_without_trusted_verifier(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    attestation = _signed_collection_source_attestation_fixture()
    specs = mcp_server.build_tools("compute")
    collect_schema = next(
        tool.input_schema for tool in specs.values() if tool.name == "chem_compute_real_run_collect"
    )
    from jsonschema import Draft202012Validator, ValidationError

    Draft202012Validator(collect_schema).validate(
        {
            "engine": "vasp",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(tmp_path / "schema-collected"),
            "source_attestation": attestation,
        }
    )
    tampered = copy.deepcopy(attestation)
    tampered["claims"]["issuer_authority_ref"]["unexpected"] = "ignored by DomainRef model"
    with pytest.raises(ValidationError):
        Draft202012Validator(collect_schema).validate(
            {
                "engine": "vasp",
                "remote_workdir": "/scratch/project/outputs",
                "local_dir": str(tmp_path / "schema-collected"),
                "source_attestation": tampered,
            }
        )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("authenticated generic collection must stop before transfer"),
    )

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(tmp_path / "collected"),
            "source_attestation": attestation,
            "require_authenticated_source": True,
            "execute": True,
        }
    )

    assert result["status"] == "BLOCK"
    assert result["blockers"] == ["source_attestation_verifier_unavailable"]
    assert result["source_issuance_authenticated"] is False


@pytest.mark.parametrize(("engine", "nested"), [("vasp", False), ("md", True)])
def test_project_collect_blocks_source_attestation_before_specialized_collection_paths(
    monkeypatch, tmp_path: Path, engine: str, nested: bool
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    attestation = _signed_collection_source_attestation_fixture()
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("attestation must block before the lower collect facade"),
    )
    monkeypatch.setattr(
        mcp_server,
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("attestation must block before VASP read-only collection"),
    )
    monkeypatch.setattr(
        mcp_server,
        "_project_facade_engine_call",
        lambda **kwargs: pytest.fail("attestation must block before MD collection"),
    )
    arguments: dict[str, object] = {
        "project_root": str(project_root),
        "task_id": "attested-collect",
        "engine": engine,
        "backend": "remote",
        "target": "yzw-cluster",
        "remote_workdir": "/scratch/project/outputs",
        "local_dir": str(project_root / "04_分析" / "collected"),
        "artifact_names": ["OUTCAR"],
        "execute": True,
    }
    if nested:
        arguments["collect_arguments"] = {"source_attestation": attestation}
    else:
        arguments["source_attestation"] = attestation

    result = mcp_server.chem_compute_project_collect(arguments)

    assert result["status"] == "blocked"
    assert "source_attestation_verifier_unavailable" in result["blockers"]


def test_project_collect_blocks_deeply_nested_source_attestation_before_collection(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    attestation = _signed_collection_source_attestation_fixture()
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail(
            "deep source attestation must block before generic collection"
        ),
    )
    monkeypatch.setattr(
        mcp_server,
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("deep source attestation must block before VASP collection"),
    )
    nested_arguments: object = {"source_attestation": attestation}
    nested_arguments = {"collect_arguments": [nested_arguments]}
    for _ in range(2):
        nested_arguments = {"collect_arguments": nested_arguments}

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "attested-collect",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "collect_arguments": nested_arguments,
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "source_attestation_verifier_unavailable" in result["blockers"]


def test_project_collect_rejects_conflicting_nested_source_attestations(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    attestation = _signed_collection_source_attestation_fixture()
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail(
            "conflicting source attestations must block before collection"
        ),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "attested-collect",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "source_attestation": attestation,
            "collect_arguments": {"metadata": {"source_attestation": {"conflicting": True}}},
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "source_attestation_conflict" in result["blockers"]


def test_compute_router_project_ml_submit_reuses_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    authorization = importlib.import_module("servers.authorization")
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    lease = authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "target": "yzw-cluster",
            "remote_root": "/home/gengzi/apps/mlip_runtime/project",
            "engines": ["ml"],
            "allowed_operations": ["submit", "collect"],
            "resource_budget": "max_nodes=1 max_ntasks=1",
            "walltime_budget": "max_walltime=00:10:00",
            "ttl_seconds": 3600,
        }
    )
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(lease["ticket_root"]))
    lease_check = authorization.authorization_check_project_lease(
        {
            "lease_path": str(lease["lease_path"]),
            "project_root": str(project_root),
            "target": "yzw-cluster",
            "engine": "ml",
            "operation": "submit",
            "remote_paths": ["/home/gengzi/apps/mlip_runtime/project/ml/batch.json"],
        }
    )
    assert lease_check["status"] == "authorized", lease_check
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-lease-task",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "project_lease_path": str(lease["lease_path"]),
            "manifest_path": "/home/gengzi/apps/mlip_runtime/project/ml/batch.json",
            "execute": True,
        }
    )

    assert result["status"] == "ok", json.dumps(result, indent=2, default=str)
    assert result["execution_allowed"] is True
    assert result["project_authorization"]["status"] == "authorized"
    assert result["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated[0]["server"] == "mlip"
    assert delegated[0]["tool"] == "mlip_submit_batch"
    assert delegated[0]["arguments"]["manifest_path"] == (
        "/home/gengzi/apps/mlip_runtime/project/ml/batch.json"
    )
    assert delegated[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated[0]["arguments"]
    assert delegated[0]["arguments"]["dry_run"] is False


def test_compute_router_project_ml_submit_projects_nested_remote_execution_flag(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {"status": "ok", "remote_execution": {"status": "completed"}},
        ),
    )

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-executed",
            "engine": "ml",
            "backend": "local",
            "manifest_path": "ml-executed.json",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["execution_allowed"] is True
    assert result["execute_requested"] is True
    assert result["execution_performed"] is True


def test_compute_router_project_ml_collect_reuses_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    authorization = importlib.import_module("servers.authorization")
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    lease = authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "target": "yzw-cluster",
            "remote_root": "/home/gengzi/apps/mlip_runtime/project",
            "engines": ["ml"],
            "allowed_operations": ["submit", "collect"],
            "resource_budget": "max_nodes=1 max_ntasks=1",
            "walltime_budget": "max_walltime=00:10:00",
            "ttl_seconds": 3600,
        }
    )
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(lease["ticket_root"]))
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-lease-task",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "project_lease_path": str(lease["lease_path"]),
            "manifest_path": "/home/gengzi/apps/mlip_runtime/project/ml/batch.json",
            "execute": True,
        }
    )

    assert result["status"] == "ok", json.dumps(result, indent=2, default=str)
    assert result["execution_allowed"] is True
    assert result["project_authorization"]["status"] == "authorized"
    assert result["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated[0]["server"] == "mlip"
    assert delegated[0]["tool"] == "mlip_collect_batch_results"
    assert delegated[0]["arguments"]["manifest_path"] == (
        "/home/gengzi/apps/mlip_runtime/project/ml/batch.json"
    )
    assert delegated[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated[0]["arguments"]
    assert delegated[0]["arguments"]["dry_run"] is False


def test_compute_router_project_facade_routes_non_vasp_status_and_ml_collect(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)

    structure_status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "structure-status",
            "engine": "structure",
            "backend": "local",
        }
    )
    md_status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "md-status",
            "engine": "md",
            "backend": "local",
        }
    )
    ml_status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "ml-status",
            "engine": "ml",
            "backend": "local",
            "manifest_path": "manifest.json",
        }
    )
    ml_collect = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-collect",
            "engine": "ml",
            "backend": "local",
            "manifest_path": "manifest.json",
            "execute": False,
        }
    )

    assert structure_status["status"] == "ok"
    assert md_status["status"] == "ok"
    assert ml_status["status"] == "ok"
    assert ml_collect["status"] == "ok"
    assert [(item["server"], item["tool"]) for item in delegated] == [
        ("structure", "structure_profile"),
        ("md-engine", "md_engine_profile"),
        ("mlip", "mlip_batch_status"),
        ("mlip", "mlip_collect_batch_results"),
    ]
    assert delegated[-1]["arguments"]["dry_run"] is True


def test_compute_router_project_prepare_stages_vasp_before_full_preflight(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    local_bundle = expected_router_run_directory(
        project_root,
        task_id="vasp-01",
        engine="vasp",
        task_family="static",
    )
    local_bundle.mkdir(parents=True)
    local_potcar = local_bundle / "POTCAR"
    local_potcar.write_bytes(b"local POTCAR test fixture\n")
    remote_workdir = "/scratch/project/vasp-01"
    calls: list[tuple[str, str]] = []

    def delegate_tool(*, server: str, tool: str, arguments: dict[str, object]):
        calls.append((server, tool))
        if tool == "vasp_input_bundle_compile":
            return {
                "call_status": "ok",
                "result": {
                    "status": "compiled",
                    "submit_handoff": {
                        "input_bundle_ref": "bundle:vasp-01",
                        "input_bundle_manifest_ref": "manifest:vasp-01",
                        "input_bundle_gate_ref": "gate:vasp-01",
                        "input_bundle_gate_status": "PASS",
                    },
                },
            }
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        if tool == "vasp_materialize_input_bundle":
            return {
                "call_status": "ok",
                "result": {
                    "status": "ok",
                    "readback_verified": True,
                    "materialization_performed": True,
                    "files": [
                        {"relative_path": name, "sha256": f"{name}-hash"}
                        for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
                    ],
                },
            }
        raise AssertionError(f"unexpected delegated tool: {server}/{tool}")

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        calls.append(("compute", "chem_compute_real_run_preflight"))
        assert arguments["workdir"] == remote_workdir
        assert arguments["preflight_arguments"]["workdir"] == remote_workdir
        return {
            "status": "ok",
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
            "target_result_status": "ok",
        }

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(mcp_server, "chem_compute_real_run_preflight", fake_preflight)
    monkeypatch.setattr(
        mcp_server, "_project_facade_remote_lease_block", lambda *args, **kwargs: None
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-01",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "execute": True,
            "local_bundle_dir": str(local_bundle),
            "remote_workdir": remote_workdir,
            "manifest_path": str(project_root / "manifest.json"),
            "input_bundle_arguments": {
                "task_family": "static",
                "potcar_path": str(local_potcar),
                "write": True,
            },
            "preflight_arguments": {"fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\\n"},
        }
    )

    assert result["status"] == "ok", result.get("blockers", result)
    assert calls == [
        ("vasp", "vasp_input_bundle_compile"),
        ("vasp", "vasp_validate_input_set"),
        ("vasp", "vasp_materialize_input_bundle"),
        ("compute", "chem_compute_real_run_preflight"),
    ]
    assert result["prepare_stages"]["readback_verified"] is True


def test_vasp_materialization_reuses_matching_existing_bundle_without_overwrite(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    source = tmp_path / "bundle"
    destination = tmp_path / "remote-task"
    source.mkdir()
    for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
        (source / name).write_text(f"{name}\n", encoding="utf-8")
    arguments = {
        "backend": "local",
        "local_bundle_dir": str(source),
        "remote_workdir": str(destination),
        "manifest_path": str(tmp_path / "manifest.json"),
        "input_bundle_gate_status": "PASS",
    }
    first = mcp_server.materialize_vasp_input_bundle(arguments)
    assert first["status"] == "ok", first
    before = {name: (destination / name).read_bytes() for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR")}
    second = mcp_server.materialize_vasp_input_bundle(arguments)
    assert second["status"] == "ok", second
    assert second["reused_existing_inputs"] is True
    assert second["materialization_performed"] is False
    assert before == {name: (destination / name).read_bytes() for name in before}
    (destination / "OUTCAR").write_text("existing output\n", encoding="utf-8")
    conflict = mcp_server.materialize_vasp_input_bundle(arguments)
    assert conflict["status"] == "BLOCK"
    assert "vasp_materialization_existing_content_conflict" in conflict["blockers"]


@pytest.mark.parametrize("damage", [None, "changed", "extra", "symlink"])
def test_remote_materialization_directory_guard_checks_exact_input_tree(tmp_path: Path, damage) -> None:
    mcp_server = load_chem_mcp_server()
    destination = tmp_path / "remote-task"
    expected = []
    for name, data in (("INCAR", b"ENCUT=400\n"), ("POSCAR", b"Si\n")):
        expected.append({
            "relative_path": name,
            "sha256": hashlib.sha256(data).hexdigest(),
            "byte_size": len(data),
        })
    command = mcp_server._build_vasp_materialization_directory_command(str(destination), expected)
    fresh = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    assert fresh.returncode == 0
    (destination / "INCAR").write_bytes(b"ENCUT=400\n")
    (destination / "POSCAR").write_bytes(b"Si\n")
    if damage == "changed":
        (destination / "INCAR").write_bytes(b"ENCUT=401\n")
    elif damage == "extra":
        (destination / "OUTCAR").write_text("existing\n", encoding="utf-8")
    elif damage == "symlink":
        (destination / "POSCAR").unlink()
        (destination / "POSCAR").symlink_to(tmp_path / "outside-poscar")
    before = {path.name: path.read_bytes() for path in destination.iterdir() if path.is_file()}
    result = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    if damage is None:
        assert result.returncode == 0
        assert "__CHEM_VASP_MATERIALIZATION_REUSED__" in result.stdout
    else:
        assert result.returncode != 0
        assert "__CHEM_VASP_MATERIALIZATION_REUSED__" not in result.stdout
    assert before == {path.name: path.read_bytes() for path in destination.iterdir() if path.is_file()}


def test_remote_vasp_materialization_reuses_verified_task_directory(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    source = tmp_path / "bundle"
    destination = tmp_path / "remote-root" / "task-1"
    source.mkdir()
    for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
        (source / name).write_text(f"{name}\n", encoding="utf-8")
    monkeypatch.setattr(
        mcp_server, "validate_project_lease_scope",
        lambda *args, **kwargs: {"status": "authorized", "remote_root": str(destination.parent), "path_scopes": [str(destination.parent)]},
    )
    monkeypatch.setattr(
        mcp_server, "_prepare_authorized_stage_transfer",
        lambda arguments, **kwargs: (
            None,
            SimpleNamespace(
                resolved_workdir=str(destination),
                transfer=SimpleNamespace(
                    resolved_remote_path=str(destination / "vasp_input_bundle.tgz"),
                    local_path=str(kwargs["local_path"]),
                ),
                authorization={"status": "authorized"},
            ),
        ),
    )
    transfer_calls = []

    def transfer(transfer_request):
        transfer_calls.append(transfer_request)
        Path(transfer_request.resolved_remote_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(transfer_request.local_path, transfer_request.resolved_remote_path)
        return {"status": "completed"}

    monkeypatch.setattr(mcp_server, "_execute_remote_transfer_put", transfer)
    remote_calls = []

    def remote(**request):
        remote_calls.append(request["tool_id"])
        script = shlex.split(request["remote_command"])[2]
        result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        return {
            "status": "completed" if result.returncode == 0 else "failed",
            "return_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    monkeypatch.setattr(mcp_server, "run_remote_process", remote)
    arguments = {
        "backend": "remote",
        "target": "test-cluster",
        "remote_root": str(destination.parent),
        "project_root": str(tmp_path),
        "local_bundle_dir": str(source),
        "remote_workdir": str(destination),
        "manifest_path": str(tmp_path / "materialization.json"),
        "input_bundle_gate_status": "PASS",
    }
    first = mcp_server.materialize_vasp_input_bundle(arguments)
    assert first["status"] == "ok", first
    before = {path.name: path.read_bytes() for path in destination.iterdir()}
    second = mcp_server.materialize_vasp_input_bundle(arguments)
    assert second["status"] == "ok", second
    assert second["readback_verified"] is True
    assert second["reused_existing_inputs"] is True
    assert second["materialization_performed"] is False
    assert len(transfer_calls) == 1
    assert remote_calls.count("remote-vasp-materialization-unpack") == 1
    assert before == {path.name: path.read_bytes() for path in destination.iterdir()}
    (destination / "OUTCAR").write_text("existing output\n", encoding="utf-8")
    conflict = mcp_server.materialize_vasp_input_bundle(arguments)
    assert conflict["status"] == "BLOCK"
    assert "vasp_materialization_existing_content_conflict" in conflict["blockers"]
    assert len(transfer_calls) == 1


def test_compute_router_project_prepare_vasp_preview_does_not_require_generated_files(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    (project_root / "03_计算").mkdir()
    local_bundle = expected_router_run_directory(
        project_root,
        task_id="vasp-preview",
        engine="vasp",
        task_family="static",
    )
    calls: list[str] = []

    def delegate_tool(*, server: str, tool: str, arguments: dict[str, object]):
        calls.append(tool)
        if tool == "vasp_input_bundle_compile":
            return {"call_status": "ok", "result": {"status": "preview"}}
        if tool == "generate_potcar_default":
            assert arguments["write"] is False
            return {"call_status": "ok", "result": {"status": "preview"}}
        raise AssertionError(f"unexpected delegated tool: {server}/{tool}")

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        calls.append("chem_compute_real_run_preflight")
        assert arguments["workdir"] == "/scratch/project/vasp-preview"
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(mcp_server, "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-preview",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/scratch/project/vasp-preview",
            "local_bundle_dir": str(local_bundle),
            "input_bundle_arguments": {"task_family": "static"},
            "execute": False,
        }
    )

    assert result["status"] == "planned", result.get("blockers", result)
    assert result["execution_allowed"] is True
    assert result["execution_performed"] is False
    assert result["prepare_stages"]["local_check"]["status"] == "deferred"
    assert result["prepare_stages"]["remote_staging"]["status"] == "planned"
    assert calls == [
        "vasp_input_bundle_compile",
        "generate_potcar_default",
        "chem_compute_real_run_preflight",
    ]
    assert not local_bundle.exists()


def test_compute_router_project_prepare_allows_external_poscar_source_but_not_potcar(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside_root = tmp_path / "outside"
    outside_root.mkdir()
    outside_poscar = outside_root / "POSCAR"
    outside_poscar.write_text("outside", encoding="utf-8")
    delegated: list[tuple[str, str, dict[str, object]]] = []

    def delegate_tool(*, server: str, tool: str, arguments: dict[str, object]):
        delegated.append((server, tool, arguments))
        if tool == "vasp_input_bundle_compile":
            return {"call_status": "ok", "result": {"status": "compiled"}}
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        raise AssertionError(f"unexpected delegated tool: {server}/{tool}")

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_preflight",
        lambda _arguments: {"status": "planned", "blockers": []},
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-nested-path",
            "engine": "vasp",
            "backend": "local",
            "execute": False,
            "input_bundle_arguments": {
                "poscar_path": str(outside_poscar),
            },
        }
    )

    assert result["status"] == "planned", result
    compile_call = next(call for call in delegated if call[1] == "vasp_input_bundle_compile")
    assert compile_call[2]["poscar_path"] == str(outside_poscar.resolve())
    assert Path(compile_call[2]["workdir"]).is_relative_to(project_root)

    rejected = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-outside-potcar",
            "engine": "vasp",
            "backend": "local",
            "execute": False,
            "input_bundle_arguments": {"potcar_path": str(outside_root / "POTCAR")},
        }
    )
    assert rejected["status"] == "blocked", rejected
    assert rejected["blockers"] == ["potcar_path_outside_project"]


def test_compute_router_project_facade_projects_scientific_risk_as_warning(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    result = mcp_server._project_facade_projection(
        action="prepare",
        project_root=tmp_path,
        task_id="vasp-01",
        engine="vasp",
        workdir=tmp_path / "task",
        backend="local",
        delegated={"status": "blocked", "blockers": ["force_not_converged"]},
        execution_allowed=True,
    )

    assert result["status"] == "review"
    assert result["execution_allowed"] is True
    assert result["scientific_warnings"] == ["force_not_converged"]
    assert result["blockers"] == []
    assert result["can_promote_to_success"] is False


def test_compute_router_project_facade_keeps_security_blocker_with_scientific_text(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    result = mcp_server._project_facade_projection(
        action="prepare",
        project_root=tmp_path,
        task_id="vasp-01",
        engine="vasp",
        workdir=tmp_path / "task",
        backend="local",
        delegated={
            "status": "blocked",
            "blockers": ["authorization_force_not_converged_scope"],
        },
        execution_allowed=True,
        execute_requested=False,
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["execute_requested"] is False
    assert result["blockers"] == ["authorization_force_not_converged_scope"]
    assert result["scientific_warnings"] == []


def test_compute_router_project_facade_filters_non_scientific_warnings(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    result = mcp_server._project_facade_projection(
        action="prepare",
        project_root=tmp_path,
        task_id="md-warning-separation",
        engine="md",
        workdir=tmp_path / "task",
        backend="local",
        delegated={
            "status": "blocked",
            "blockers": ["authorization_scope_missing"],
            "warnings": ["authorization_scope_missing", "force_not_converged", "backend offline"],
            "scientific_warnings": ["imaginary_mode"],
            "result": {
                "status": "blocked",
                "warnings": ["security_path_escape"],
                "scientific_warnings": ["mlip_extrapolation"],
            },
        },
        execution_allowed=True,
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["authorization_scope_missing"]
    assert result["scientific_warnings"] == [
        "force_not_converged",
        "imaginary_mode",
        "mlip_extrapolation",
    ]


def test_compute_router_project_facade_planned_preview_is_allowed_when_safe(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    result = mcp_server._project_facade_projection(
        action="submit",
        project_root=tmp_path,
        task_id="vasp-01",
        engine="vasp",
        workdir=tmp_path / "task",
        backend="remote",
        delegated={"status": "planned", "blockers": []},
        execution_allowed=True,
        execute_requested=False,
    )

    assert result["status"] == "planned"
    assert result["execution_allowed"] is True
    assert result["execute_requested"] is False


def test_compute_router_project_submit_accepts_opaque_safe_job_id_only() -> None:
    mcp_server = load_chem_mcp_server()

    assert mcp_server._project_submission_job_id({"scheduler_job_id": "job-123"}) == "job-123"
    assert mcp_server._project_submission_job_id({"job_ids": ["123_4"]}) == "123_4"
    assert mcp_server._project_submission_job_id({"job_id": "job-123_4.step:1+1"}) == (
        "job-123_4.step:1+1"
    )
    assert mcp_server._project_submission_job_id({"job_id": 123}) == "123"
    assert mcp_server._project_submission_job_id({"scheduler_job_id": "job;rm -rf /"}) is None
    assert mcp_server._project_submission_job_id({"scheduler_job_id": ""}) is None


class _NonPrimitiveJobId:
    def __bool__(self) -> bool:
        pytest.fail("a scheduler job ID must be type-checked before truth testing")

    def __str__(self) -> str:
        return "looks-like-a-job"


@pytest.mark.parametrize("field", ["job_id", "scheduler_job_id", "job_ids"])
@pytest.mark.parametrize("invalid_job", [None, False, True, _NonPrimitiveJobId()])
def test_compute_router_untrusted_submit_job_keeps_submission_uncertain(
    tmp_path: Path, field: str, invalid_job: object,
) -> None:
    mcp_server = load_chem_mcp_server()

    result = mcp_server._project_facade_projection(
        action="submit",
        project_root=tmp_path,
        task_id="vasp-01",
        engine="vasp",
        workdir=tmp_path / "task",
        backend="remote",
        delegated={
            "status": "submitted",
            field: [invalid_job] if field == "job_ids" else invalid_job,
        },
        execution_allowed=True,
        execute_requested=True,
    )

    assert result["status"] == "uncertain"
    assert result["next_action"] == "reconcile"
    assert "job_id" not in result
    assert "job_ids" not in result


def test_compute_router_auto_binding_does_not_forge_project_lease_reference() -> None:
    mcp_server = load_chem_mcp_server()
    binding = mcp_server._auto_execution_binding(
        arguments={"project_root": "D:/projects/example"},
        context={},
        authority_receipt=None,
        canonical_tool="remote_run_command",
    )

    assert binding["authorization_ref"]["ref_type"] == "authorization_pending"
    assert binding["authorization_ref"]["ref_id"].startswith("authorization.pending.")


def test_compute_router_project_submit_and_collect_hide_internal_fields(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    submit = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "execute": False,
        }
    )
    assert submit["contract_version"] == "chem.mcp.project-facade.v1"
    assert submit["action"] == "submit"
    assert submit["status"] == "planned", submit.get("blockers")
    assert submit["execution_allowed"] is True
    assert submit["execute_requested"] is False
    assert submit["side_effects_executed"] is False
    assert "execution_binding" not in submit
    assert "authorization_ref" not in submit

    collect = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp-relax-01",
            "local_dir": "04_分析/vasp-relax-01",
            "dry_run": True,
        }
    )
    assert collect["contract_version"] == "chem.mcp.project-facade.v1"
    assert collect["action"] == "collect"
    assert collect["status"] in {"ok", "planned", "blocked"}
    assert collect["execute_requested"] is False
    assert collect["side_effects_executed"] is False
    assert collect["mutating_side_effects_executed"] is False
    assert "execution_binding" not in collect


def test_compute_router_project_vasp_collect_execute_does_not_default_to_dry_run(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {
            "status": "ok",
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
        }

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-collect-execute",
            "engine": "vasp",
            "backend": "local",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["execute_requested"] is True
    assert delegated[0]["dry_run"] is False

    explicit_preview = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-collect-preview",
            "engine": "vasp",
            "backend": "local",
            "dry_run": True,
            "execute": True,
        }
    )

    assert explicit_preview["status"] == "ok"
    assert delegated[1]["dry_run"] is True


def test_compute_router_project_local_collect_rejects_source_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("local source outside project must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "local-collect-boundary",
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(outside),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["remote_workdir_outside_project"]


def test_compute_router_project_local_collect_rejects_destination_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("local destination outside project must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "local-collect-destination-boundary",
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(project_root / "remote-source"),
            "local_dir": str(outside),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["local_dir_outside_project"]


def test_compute_router_project_remote_collect_preserves_posix_source_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "remote-collect-posix",
            "execution_mode": "controlled",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/scratch/project/remote-collect-posix",
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["remote_workdir"] == "/scratch/project/remote-collect-posix"


def test_compute_router_project_remote_collect_rejects_noncanonical_source_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("noncanonical remote source must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "remote-collect-invalid-source",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/scratch/project/../outside",
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["remote_workdir_parent_traversal_forbidden"]


def test_compute_router_project_local_collect_rejects_source_symlink_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    source_link = project_root / "source-link"
    try:
        source_link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"directory symlinks unavailable: {exc}")

    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("local source symlink escape must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "local-collect-symlink",
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(source_link),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["remote_workdir_outside_project"]


def test_compute_router_real_run_preflight_and_submit_facades_preserve_boundaries(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    preflight_plan = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(vasp_workdir),
            "task_family": "static",
            "execute": False,
        }
    )
    assert preflight_plan["status"] == "planned"
    assert preflight_plan["target_tool"]["server"] == "vasp"
    assert preflight_plan["target_tool"]["tool"] == "preflight_vasp_submission_strategy"
    assert preflight_plan["submit_target_tool"]["tool"] == "submit_canonical_vasp_task"
    assert preflight_plan["side_effects_executed"] is False
    assert preflight_plan["can_promote_to_success"] is False

    preflight = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(vasp_workdir),
            "campaign_root": str(vasp_workdir.parent),
            "logical_task_id": "vasp_static",
            "task_family": "static",
            "authorized_nodes": ["cn7"],
            "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            "execute": True,
        }
    )
    assert preflight["status"] == "ok"
    assert preflight["target_result_status"] == "ok"
    assert preflight["preflight_is_submit_authorization"] is False
    assert preflight["mutating_side_effects_executed"] is False

    submission_ref = {
        "ref_id": "sha256:" + "a" * 64,
        "ref_type": "vasp_submission_request",
    }
    submit_plan = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-plan-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": submission_ref,
            "execute": False,
        }
    )
    assert submit_plan["status"] == "planned"
    assert submit_plan["target_tool"]["server"] == "vasp"
    assert submit_plan["target_tool"]["tool"] == "submit_canonical_vasp_task"
    assert submit_plan["submit_execution_required"] is True
    assert submit_plan["authorization_required"] is True
    assert submit_plan["side_effects_executed"] is False

    submit_without_service = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-execute-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": submission_ref,
            "execute": True,
        }
    )
    assert submit_without_service["status"] == "BLOCK"
    assert submit_without_service["target_result_status"] == "BLOCK"
    assert submit_without_service["result"]["blockers"] == [
        "vasp_submission_configuration_identity_unavailable"
    ]
    assert submit_without_service["side_effects_executed"] is False
    assert submit_without_service["scheduler_submit_executed"] is False
    assert submit_without_service["can_promote_to_success"] is False

    gaussian_plan = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "manifest_path": str(tmp_path / "gaussian_manifest.json"),
            "execute": False,
        }
    )
    assert gaussian_plan["status"] == "planned"
    assert gaussian_plan["target_tool"]["server"] == "gaussian"
    assert gaussian_plan["target_tool"]["tool"] == "gaussian_submit_ready_task"
    assert gaussian_plan["target_tool"]["arguments"]["dry_run"] is True

    gaussian_workdir = tmp_path / "gaussian_task"
    gaussian_workdir.mkdir()
    gaussian_submit_without_auth = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "backend": "local",
            "workdir": str(gaussian_workdir),
            "execute": True,
        }
    )
    assert gaussian_submit_without_auth["status"] == "BLOCK"
    assert gaussian_submit_without_auth["target_tool"]["server"] == "remote-cluster"
    assert (
        gaussian_submit_without_auth["target_tool"]["tool"]
        == "remote_submit_canonical_gaussian_task"
    )
    assert gaussian_submit_without_auth["side_effects_executed"] is False
    assert gaussian_submit_without_auth["scheduler_submit_executed"] is False
    assert gaussian_submit_without_auth["can_promote_to_success"] is False

    gaussian_submit_missing_ticket_path = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "backend": "local",
            "workdir": str(gaussian_workdir),
            "authorization_ticket_path": str(tmp_path / "missing-gaussian-submit-auth.yaml"),
            "execute": True,
        }
    )
    assert gaussian_submit_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in gaussian_submit_missing_ticket_path["blockers"]
    assert gaussian_submit_missing_ticket_path["side_effects_executed"] is False
    assert gaussian_submit_missing_ticket_path["mutating_side_effects_executed"] is False
    assert gaussian_submit_missing_ticket_path["scheduler_submit_executed"] is False
    assert gaussian_submit_missing_ticket_path["can_promote_to_success"] is False


def test_compute_router_lifecycle_nested_context_cannot_override_top_level_context(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    workdir = tmp_path / "authoritative-workdir"
    wrong_workdir = tmp_path / "nested-workdir"

    preflight = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(workdir),
            "backend": "local",
            "target": "authoritative-target",
            "task_family": "static",
            "logical_task_id": "authoritative-logical-task",
            "campaign_root": "/authoritative/campaign",
            "preflight_arguments": {
                "workdir": str(wrong_workdir),
                "backend": "remote",
                "target": "nested-target",
                "task_family": "nested-family",
                "logical_task_id": "nested-logical-task",
                "campaign_root": "/nested/campaign",
                "resources": {"nodes": 1},
            },
            "execute": False,
        }
    )

    assert preflight["status"] == "planned"
    preflight_arguments = preflight["target_tool"]["arguments"]
    assert preflight_arguments["workdir"] == str(workdir)
    assert preflight_arguments["backend"] == "local"
    assert preflight_arguments["target"] == "authoritative-target"
    assert preflight_arguments["task_family"] == "static"
    assert preflight_arguments["logical_task_id"] == "authoritative-logical-task"
    assert preflight_arguments["campaign_root"] == "/authoritative/campaign"
    assert preflight_arguments["resources"] == {"nodes": 1}

    submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "workdir": str(workdir),
            "backend": "local",
            "target": "authoritative-target",
            "task_family": "default",
            "logical_task_id": "authoritative-logical-task",
            "input_file": "authoritative.gjf",
            "submit_arguments": {
                "workdir": str(wrong_workdir),
                "backend": "remote",
                "target": "nested-target",
                "task_family": "nested-family",
                "logical_task_id": "nested-logical-task",
                "input_file": "nested.gjf",
                "resources": {"nodes": 2},
            },
            "execute": False,
        }
    )

    assert submit["status"] == "planned"
    submit_arguments = submit["target_tool"]["arguments"]
    assert submit_arguments["workdir"] == str(workdir)
    assert submit_arguments["backend"] == "local"
    assert submit_arguments["target"] == "authoritative-target"
    assert submit_arguments["task_family"] == "default"
    assert submit_arguments["logical_task_id"] == "authoritative-logical-task"
    assert submit_arguments["input_file"] == "authoritative.gjf"
    assert submit_arguments["resources"] == {"nodes": 2}


def test_compute_router_vasp_submit_exposes_and_delegates_locator_ref_only(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    submit_spec = next(
        spec
        for spec in mcp_server.compute_router_tools()
        if spec.name == "chem_compute_real_run_submit"
    )
    expected_fields = {"request_id", "submission_locator", "submission_ref"}
    assert expected_fields.issubset(submit_spec.input_schema["properties"])

    delegated: list[dict[str, object]] = []

    def fake_submit(arguments):
        delegated.append(arguments)
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "evidence_recorded",
                "submission_attempted": True,
                "submission_performed": True,
                "resubmission_permitted": False,
                "can_promote_to_success": False,
                "can_release_claim": False,
            },
        )

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fake_submit)
    submission_ref = {
        "ref_id": "sha256:" + "a" * 64,
        "ref_type": "vasp_submission_request",
    }
    result = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-request-router-193",
            "submission_locator": "C:/sealed/vasp/request-193",
            "submission_ref": submission_ref,
            "workdir": "C:/legacy-mutable-inputs",
            "authorization_ticket_path": "C:/legacy-ticket.yaml",
            "execute": True,
        }
    )

    assert len(delegated) == 1
    assert delegated[0]["server"] == "vasp"
    assert delegated[0]["tool"] == "submit_canonical_vasp_task"
    assert delegated[0]["arguments"] == {
        "request_id": "submit-request-router-193",
        "submission_locator": "C:/sealed/vasp/request-193",
        "submission_ref": submission_ref,
    }
    assert result["status"] == "submitted"
    assert result["scheduler_submit_executed"] is True
    assert result["side_effects_executed"] is True
    assert result["can_promote_to_success"] is False


def test_compute_router_real_run_submit_registers_exact_job_and_task_record(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    task_record = project_root / "task-record.json"
    monitor_calls: list[tuple[dict[str, object], dict[str, object]]] = []

    def fake_submit(arguments):
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "evidence_recorded",
                "submission_attempted": True,
                "submission_performed": True,
                "job_id": "7312",
                "job_ids": ["7312"],
                "task_record_path": str(task_record),
                "resubmission_permitted": False,
            },
        )

    def fake_register(arguments, result):
        monitor_calls.append((dict(arguments), dict(result)))
        return {"status": "registered", "monitor_id": "monitor.real-submit"}

    import project_background

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fake_submit)
    monkeypatch.setattr(project_background, "register_submission_monitor", fake_register)
    result = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-request-router-monitor",
            "submission_locator": str(project_root),
            "submission_ref": {
                "ref_id": "sha256:" + "b" * 64,
                "ref_type": "vasp_submission_request",
            },
            "project_root": str(project_root),
            "target": "yzw-cluster",
            "background_monitor": True,
            "execute": True,
        }
    )

    assert result["status"] == "submitted"
    assert result["background_monitor"]["monitor_id"] == "monitor.real-submit"
    assert len(monitor_calls) == 1
    monitor_arguments, monitor_result = monitor_calls[0]
    assert monitor_arguments["target"] == "yzw-cluster"
    assert monitor_arguments["job_ids"] == ["7312"]
    assert monitor_arguments["task_record_ref"] == str(task_record)
    assert monitor_result["job_ids"] == ["7312"]
    assert monitor_result["task_record_ref"] == str(task_record)


def test_compute_router_real_run_preflight_and_submit_block_failed_target_results(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    original_call_tool = mcp_server.chem_compute_call_tool
    ticket_path = tmp_path / "vasp-submit-auth.yaml"
    workdir_scope = vasp_workdir.as_posix()
    ticket_path.write_text(
        "\n".join(
            [
                "authorization_id: auth.router-failed-submit",
                "purpose: fixture-only router submit failure projection",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=52 max_walltime=00:10:00 authorized nodes cn7",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                "- vasp_submit",
                "- vasp_preflight_read",
                "- remote_scheduler:sbatch",
                "- sbatch",
                "expected_artifacts:",
                "- OUTCAR",
                "- OSZICAR",
                f"stop_condition: stop if path outside {workdir_scope}",
                "created_at: '2026-07-20T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )

    def fail_preflight_and_submit(arguments):
        tool = arguments.get("tool")
        if tool in {"preflight_vasp_submission_strategy", "submit_canonical_vasp_task"}:
            return router_stub_result(
                mcp_server,
                arguments,
                {
                    "status": "ERROR",
                    "blockers": [f"{tool}_failed"],
                    "publication_ready": False,
                    "can_promote_to_success": False,
                },
            )
        return original_call_tool(arguments)

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fail_preflight_and_submit)

    preflight_arguments = {
        "engine": "vasp",
        "workdir": str(vasp_workdir),
        "campaign_root": str(vasp_workdir.parent),
        "logical_task_id": "vasp_static",
        "task_family": "static",
        "authorized_nodes": ["cn7"],
        "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
        "authorization_ticket_path": str(ticket_path),
        "execute": True,
    }
    preflight = mcp_server.chem_compute_real_run_preflight(preflight_arguments)
    assert preflight["status"] == "BLOCK"
    assert preflight["target_result_status"] == "ERROR"
    assert preflight["side_effects_executed"] is False
    assert preflight["mutating_side_effects_executed"] is False
    assert preflight["preflight_is_submit_authorization"] is False
    assert preflight["can_promote_to_success"] is False

    submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "failed-submit-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": {
                "ref_id": "sha256:" + "b" * 64,
                "ref_type": "vasp_submission_request",
            },
            "execute": True,
        }
    )
    assert submit["status"] == "BLOCK"
    assert "target_result_status" in submit, json.dumps(submit, sort_keys=True)
    assert submit["target_result_status"] == "ERROR"
    assert submit["side_effects_executed"] is False
    assert submit["scheduler_submit_executed"] is False
    assert submit["can_promote_to_success"] is False


def test_compute_router_real_run_preflight_without_ticket_delegates_read_only_probe(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def track_preflight_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        assert arguments.get("tool") == "preflight_vasp_submission_strategy"
        return router_stub_result(
            mcp_server,
            arguments,
            {"status": "ok", "can_submit": False, "blocking_reasons": ["fixture"]},
        )

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", track_preflight_delegation)

    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    preflight = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(vasp_workdir),
            "campaign_root": str(vasp_workdir.parent),
            "logical_task_id": "vasp_static",
            "task_family": "static",
            "authorized_nodes": ["cn7"],
            "execute": True,
        }
    )

    assert preflight["status"] == "ok"
    assert preflight["target_result_status"] == "ok"
    assert preflight["side_effects_executed"] is False
    assert preflight["mutating_side_effects_executed"] is False
    assert preflight["can_promote_to_success"] is False
    assert delegated_tools == ["preflight_vasp_submission_strategy"]


def test_compute_router_real_run_gaussian_preflight_requires_authorized_remote_environment(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    probe_is_complete = {"value": True}
    successful_probe = {
        "status": "ok",
        "probe_status": "probe_ok",
        "module_load_status": "loaded",
        "utilities": ["g16", "formchk", "cubegen", "chkchk", "newzmat"],
        "available_utilities": {
            name: f"/opt/gaussian/bin/{name}"
            for name in ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
        },
        "missing_utilities": [],
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
    }

    def fake_gaussian_preflight(arguments):
        tool = arguments.get("tool")
        delegated_tools.append(tool)
        if tool == "gaussian_submit_ready_task":
            return router_stub_result(
                mcp_server,
                arguments,
                {"status": "ok", "publication_ready": False},
            )
        if tool in {"remote_gaussian_module_probe", "remote_gaussian_scratch_check"}:
            result = {"status": "ok", "execution": {"status": "completed"}}
            if tool == "remote_gaussian_module_probe":
                result.update(successful_probe)
                if not probe_is_complete["value"]:
                    result.pop("probe_status")
            return router_stub_result(
                mcp_server,
                arguments,
                result,
            )
        raise AssertionError(f"unexpected delegated tool: {tool}")

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fake_gaussian_preflight)

    without_ticket = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "backend": "remote",
            "manifest_path": "gaussian-manifest.json",
            "execute": True,
        }
    )

    assert without_ticket["status"] == "ok"
    assert without_ticket["remote_environment_status"] == "PASS"
    assert without_ticket["remote_preflight_read_executed"] is True
    assert without_ticket["side_effects_executed"] is False
    assert delegated_tools == [
        "gaussian_submit_ready_task",
        "remote_gaussian_module_probe",
        "remote_gaussian_scratch_check",
    ]

    ticket_path = tmp_path / "gaussian-preflight-auth.yaml"
    ticket_root = tmp_path.resolve()
    ticket_policy_id = (
        "authorization-ticket-root.v1:"
        + hashlib.sha256(os.path.normcase(str(ticket_root)).encode("utf-8")).hexdigest()[:16]
    )
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(ticket_root.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    ticket_path.write_text(
        "\n".join(
            [
                "authorization_id: auth.gaussian-preflight",
                f"ticket_root: {ticket_root}",
                f"ticket_root_policy_id: {ticket_policy_id}",
                "purpose: fixture-only Gaussian preflight",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=1 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                "- gaussian_preflight_read",
                "expected_artifacts: []",
                "stop_condition: stop if path outside /scratch/yangz/gaussian",
                "created_at: '2026-07-20T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    with_ticket = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "backend": "remote",
            "manifest_path": "gaussian-manifest.json",
            "target": "yzw-cluster",
            "scratch_path": "/scratch/yangz/gaussian",
            "authorization_ticket_path": str(ticket_path),
            "execute": True,
        }
    )

    assert with_ticket["status"] == "ok"
    assert delegated_tools == [
        "gaussian_submit_ready_task",
        "remote_gaussian_module_probe",
        "remote_gaussian_scratch_check",
        "gaussian_submit_ready_task",
        "remote_gaussian_module_probe",
        "remote_gaussian_scratch_check",
    ]
    assert with_ticket["remote_environment_status"] == "PASS"
    assert with_ticket["remote_preflight_read_executed"] is True
    assert with_ticket["side_effects_executed"] is False
    assert with_ticket["mutating_side_effects_executed"] is False
    assert with_ticket["preflight_is_submit_authorization"] is False
    assert with_ticket["can_promote_to_success"] is False

    probe_is_complete["value"] = False
    incomplete_probe = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "backend": "remote",
            "manifest_path": "gaussian-manifest.json",
            "execute": True,
        }
    )
    assert incomplete_probe["status"] == "BLOCK"
    assert incomplete_probe["remote_environment_status"] == "BLOCK"
    assert "gaussian_module_probe_failed" in incomplete_probe["remote_environment_blockers"]
    assert incomplete_probe["scientific_gate_status"] == "unknown"
    assert incomplete_probe["publication_ready"] is False
    assert incomplete_probe["can_promote_to_success"] is False
    assert incomplete_probe["can_promote_to_claim_evidence"] is False


def test_compute_router_vasp_submit_delegates_to_service_without_outer_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def track_submit_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return original_call_tool(arguments)

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", track_submit_delegation)

    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    vasp_submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "unconfigured-submit-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": {
                "ref_id": "sha256:" + "c" * 64,
                "ref_type": "vasp_submission_request",
            },
            "execute": True,
        }
    )

    gaussian_submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "backend": "local",
            "workdir": str(tmp_path / "gaussian_task"),
            "execute": True,
        }
    )

    assert vasp_submit["status"] == "BLOCK"
    assert vasp_submit["result"]["blockers"] == [
        "vasp_submission_configuration_identity_unavailable"
    ], vasp_submit["result"]
    assert vasp_submit["side_effects_executed"] is False
    assert vasp_submit["scheduler_submit_executed"] is False

    assert gaussian_submit["status"] == "BLOCK"
    assert "authorization_ticket_required" in gaussian_submit["blockers"]
    assert gaussian_submit["side_effects_executed"] is False
    assert gaussian_submit["mutating_side_effects_executed"] is False
    assert gaussian_submit["scheduler_submit_executed"] is False
    assert gaussian_submit["can_promote_to_success"] is False
    assert delegated_tools == ["submit_canonical_vasp_task"]


def test_compute_router_gaussian_submit_derives_internal_ticket_from_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    lease = create_router_project_lease(project_root, remote_root="/scratch/project")
    ticket_root = Path(str(lease["ticket_root"]))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(Path(str(lease["ticket_root"])).parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    delegated_arguments = []
    delegated_authorizations = []

    def fake_submit(arguments):
        delegated_arguments.append(arguments)
        delegated_authorizations.append(
            mcp_server.validate_gaussian_authorization(
                arguments["arguments"], action="submit_canonical_slurm"
            )
        )
        return router_stub_result(mcp_server, arguments, {"status": "submitted"})

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fake_submit)

    payload = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "project_root": str(project_root),
            "project_lease_path": str(lease["lease_path"]),
            "target": "yzw-cluster",
            "execute": True,
            "submit_arguments": {"workdir": "/scratch/project/gaussian-task"},
        }
    )

    assert payload["status"] == "REVIEW", (
        payload.get("blockers"),
        payload.get("authorization"),
        payload.get("internal_authorization"),
    )
    assert payload["project_authorization"]["status"] == "authorized"
    assert payload["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated_arguments[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated_arguments[0]["arguments"]
    assert delegated_authorizations[0]["status"] == "authorized"
    assert delegated_authorizations[0]["lease_path"] == str(lease["lease_path"])
    assert delegated_authorizations[0]["remote_paths"] == ["/scratch/project/gaussian-task"]


@pytest.mark.parametrize(
    ("allowed_command", "remote_scope"),
    [
        ("not_a_gaussian_submit", "/scratch/project"),
        ("submit_canonical_slurm", "/scratch/another-project"),
    ],
)
def test_compute_router_gaussian_submit_rejects_existing_ticket_outside_scope(
    monkeypatch,
    tmp_path: Path,
    allowed_command: str,
    remote_scope: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_path = tmp_path / "existing-ticket.yaml"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    write_router_authorization_ticket(
        ticket_path,
        authorization_id="existing.gaussian.ticket",
        allowed_command=allowed_command,
        remote_scope=remote_scope,
    )
    delegated_arguments = []

    def delegate_without_side_effects(**kwargs):
        delegated_arguments.append(kwargs)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "blocked", "blockers": ["fixture_boundary"]},
        )

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", delegate_without_side_effects)

    result = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "target": "yzw-cluster",
            "execute": True,
            "authorization_ticket_path": str(ticket_path),
            "submit_arguments": {"workdir": "/scratch/project/gaussian-task"},
        }
    )

    assert result["status"] == "BLOCK"
    assert delegated_arguments == []
    assert result["scheduler_submit_executed"] is False


def test_compute_router_gaussian_collect_validates_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    remote_root = "/home/gengzi/yzw/scratch/project"
    remote_workdir = remote_root + "/gaussian-task"
    lease = create_router_project_lease(project_root, remote_root=remote_root)
    ticket_root = Path(str(lease["ticket_root"]))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(Path(str(lease["ticket_root"])).parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    validated = []
    delegated_arguments = []
    lower_authorizations = []
    original_validate = mcp_server.validate_remote_authorization

    def validate(arguments, *, action):
        result = original_validate(arguments, action=action)
        validated.append((arguments, action, result))
        return result

    def collect_target(**kwargs):
        delegated_arguments.append(kwargs)
        target_arguments = kwargs["arguments"]
        artifact_names = target_arguments.get("artifact_names") or list(
            mcp_server.GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS
        )
        timeout_seconds = int(target_arguments.get("timeout_seconds") or 600)
        resources = dict(target_arguments.get("resources") or {})
        target = mcp_server.normalize_remote_target(target_arguments.get("target"))
        command_candidate = mcp_server.canonical_remote_mutation_command(
            "remote_collect_gaussian_outputs",
            backend="remote",
            target=target,
            remote_workdir=target_arguments["remote_workdir"],
            local_dir=str(Path(target_arguments["local_dir"]).resolve()),
            artifact_names=artifact_names,
            recursive=bool(target_arguments.get("recursive")),
            timeout_seconds=timeout_seconds,
            resources=resources,
            expected_artifacts=artifact_names,
        )
        _block, authorization = mcp_server.admit_remote_mutation(
            target_arguments,
            action="remote_collect_gaussian_outputs",
            command_candidate=command_candidate,
            target=target,
            remote_paths=[str(target_arguments["remote_workdir"])],
            timeout_seconds=timeout_seconds,
            side_effect_level="P4_remote_file_write",
            expected_artifacts=artifact_names,
        )
        lower_authorizations.append(authorization)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "blocked", "blockers": ["fixture_boundary"]},
        )

    monkeypatch.setattr(mcp_server, "validate_remote_authorization", validate)
    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", collect_target)

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "project_root": str(project_root),
            "project_lease_path": str(lease["lease_path"]),
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "local_dir": str(tmp_path / "collected"),
            "recursive": True,
            "timeout_seconds": 300,
            "resources": {"nodes": 1, "ntasks": 1},
            "execute": True,
        }
    )

    assert "project_authorization" in result, (
        result.get("blockers"),
        result.get("authorization"),
        result.get("project_authorization"),
    )
    assert result["project_authorization"]["status"] == "authorized"
    assert result["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated_arguments[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated_arguments[0]["arguments"]
    assert validated == []
    assert lower_authorizations[0]["status"] == "authorized", {
        "blockers": lower_authorizations[0].get("blockers"),
        "command_candidates": lower_authorizations[0].get("command_candidates"),
        "allowed_commands": lower_authorizations[0].get("allowed_commands"),
        "artifact_request": lower_authorizations[0].get("artifact_request"),
        "artifact_allowed": lower_authorizations[0].get("artifact_allowed"),
        "resource_request": lower_authorizations[0].get("resource_request"),
        "resource_limits": lower_authorizations[0].get("resource_limits"),
    }
    assert delegated_arguments
    delegated = delegated_arguments[0]["arguments"]
    assert delegated["recursive"] is True
    assert delegated["timeout_seconds"] == 300
    assert delegated["resources"] == {"nodes": 1, "ntasks": 1}
    assert lower_authorizations[0]["mode"] == "project_lease"
    assert lower_authorizations[0]["lease_path"] == str(lease["lease_path"])
    assert lower_authorizations[0]["operation_allowed"] is True
    assert lower_authorizations[0]["remote_path_allowed"] is True
    assert result["remote_artifact_transfer_executed"] is False


def test_compute_router_gaussian_collect_blocks_lease_outside_remote_root(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    lease = create_router_project_lease(project_root, remote_root="/scratch/project")
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(Path(str(lease["ticket_root"])).parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(lease["ticket_root"]))
    delegated_arguments = []

    def collect_target(**kwargs):
        delegated_arguments.append(kwargs)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "ok"},
        )

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", collect_target)

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "project_root": str(project_root),
            "project_lease_path": str(lease["lease_path"]),
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/another-project/gaussian-task",
            "local_dir": str(tmp_path / "collected"),
            "execute": True,
        }
    )

    assert result["status"] == "BLOCK"
    assert "project_lease_remote_path_out_of_scope" in result["blockers"]
    assert result["remote_artifact_transfer_executed"] is False
    assert delegated_arguments == []


def test_compute_router_project_status_forwards_explicit_remote_root(
    monkeypatch, tmp_path: Path
) -> None:
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    server = load_chem_mcp_server()
    remote_root = "/scratch/project"
    workdir = f"{remote_root}/run-1"
    delegated = []

    def snapshot_result(arguments):
        delegated.append(arguments)
        return router_stub_result(
            server,
            arguments,
            {"status": "completed", "progress": [{"workdir": workdir, "status": "ok"}]},
        )

    monkeypatch.setattr(server, "chem_compute_call_tool", snapshot_result)
    outcome = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_status",
        server.build_tools("compute"),
        {
            "project_root": str(tmp_path / "router-project"),
            "task_id": "vasp-run-1",
            "engine": "vasp",
            "target": "test-cluster",
            "remote_root": remote_root,
            "remote_workdir": workdir,
            "include_scheduler": False,
            "include_progress": True,
            "include_intermediate": False,
            "execute": True,
        },
        execution_mode="assist",
    )

    assert outcome["call_status"] == "ok", outcome.get("error")
    (request,) = delegated
    assert request["tool"] == "remote_vasp_monitor_snapshot"
    assert request["arguments"]["remote_root"] == remote_root
    assert request["arguments"]["workdirs"] == [workdir]


def test_compute_router_vasp_status_delegates_once_to_atomic_snapshot(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def snapshot_result(arguments):
        delegated_tools.append(arguments.get("tool"))
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "contract_version": "chem_compute_core.monitor_snapshot.v1",
                "snapshot_id": "monitor-snapshot:fixture-router",
                "status": "completed",
                "target": "yzw-cluster",
                "queue": {
                    "jobs": [
                        {
                            "job_id": "12345",
                            "name": "vasp-neb",
                            "state": "RUNNING",
                            "workdir": "/scratch/vasp/run-1",
                        }
                    ]
                },
                "jobs": {
                    "requested_job_ids": ["12345"],
                    "lookup_by_job": {
                        "12345": {
                            "JobId": "12345",
                            "JobState": "RUNNING",
                            "WorkDir": "/scratch/vasp/run-1",
                        }
                    },
                    "errors_by_job": {},
                    "accounting_by_job": {"12345": None},
                },
                "progress": [
                    {
                        "status": "ok",
                        "workdir": "/scratch/vasp/run-1",
                        "files": {},
                    }
                ],
                "transport_receipt": {"status": "completed"},
                "can_promote_to_success": False,
            },
        )

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", snapshot_result)

    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "snapshot_arguments": {"fixture_stdout": "framed-fixture"},
        }
    )

    assert delegated_tools == ["remote_vasp_monitor_snapshot"]
    assert payload["monitor_snapshot"]["tool"] == "remote_vasp_monitor_snapshot"
    assert payload["monitor_snapshot"]["result"]["snapshot_id"] == (
        "monitor-snapshot:fixture-router"
    )
    assert payload["scheduler"]["tool"] == "remote_job_detail"
    assert payload["progress"]["tool"] == "remote_vasp_progress"
    assert payload["scheduler"]["result"]["snapshot_id"] == ("monitor-snapshot:fixture-router")
    assert payload["progress"]["result"]["snapshot_id"] == ("monitor-snapshot:fixture-router")
    assert payload["scheduler"]["result"]["jobs"][0]["JobId"] == "12345"
    assert payload["progress"]["result"]["tasks"][0]["workdir"] == ("/scratch/vasp/run-1")
    assert payload["status"] == "ok"
    assert payload["status_evidence_complete"] is True
    assert payload["monitoring_evidence_status"] == "PASS"
    assert payload["can_promote_to_success"] is False


def test_compute_router_vasp_status_blocks_legacy_fixture_without_snapshot_fixture(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    ticket_path = write_router_authorization_ticket(
        tmp_path / "vasp-status-legacy-fixture-auth.yaml",
        authorization_id="auth.router-status-legacy-fixture",
        allowed_command="vasp_status_read",
        remote_scope="/scratch/vasp/run-1",
    )
    delegated_tools = []

    def record_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "completed",
                "snapshot_id": "monitor-snapshot:unreachable",
                "target": "yzw-cluster",
                "jobs": {
                    "requested_job_ids": ["12345"],
                    "lookup_by_job": {"12345": {"JobId": "12345"}},
                    "errors_by_job": {},
                    "accounting_by_job": {"12345": None},
                },
                "progress": [{"status": "ok", "workdir": "/scratch/vasp/run-1"}],
                "transport_receipt": {"status": "completed"},
                "can_promote_to_success": False,
            },
        )

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", record_delegation)

    for legacy_arguments in [
        {
            "scheduler_arguments": {
                "fixture_stdout": "JobId=12345 JobState=RUNNING WorkDir=/scratch/vasp/run-1"
            }
        },
        {"progress_arguments": {"fixture_stdout": "__CHEM_TASK__|/scratch/vasp/run-1"}},
    ]:
        delegated_tools.clear()
        payload = mcp_server.chem_compute_real_run_status(
            {
                "engine": "vasp",
                "job_ids": ["12345"],
                "workdirs": ["/scratch/vasp/run-1"],
                "execute": True,
                "authorization_ticket_path": str(ticket_path),
                "snapshot_arguments": {"lines": 40},
                **legacy_arguments,
            }
        )

        assert payload["status"] == "BLOCK"
        assert payload["blockers"] == ["legacy_vasp_fixture_requires_framed_snapshot_fixture"]
        assert payload["remote_status_read_executed"] is False
        assert payload["can_promote_to_success"] is False
        assert delegated_tools == []


def test_compute_router_vasp_status_excludes_disabled_snapshot_dimension(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_arguments = []

    def snapshot_result(arguments):
        delegated_arguments.append(arguments)
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "completed",
                "snapshot_id": "monitor-snapshot:dimension-filter",
                "target": "yzw-cluster",
                "jobs": {
                    "requested_job_ids": ["top-job"],
                    "lookup_by_job": {"top-job": {"JobId": "top-job"}},
                    "errors_by_job": {},
                    "accounting_by_job": {"top-job": None},
                },
                "progress": [{"status": "ok", "workdir": "/scratch/vasp/run-1"}],
                "transport_receipt": {"status": "completed"},
                "can_promote_to_success": False,
            },
        )

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", snapshot_result)

    scheduler_disabled = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "include_scheduler": False,
            "job_ids": ["top-job"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "scheduler_arguments": {"job_ids": ["scheduler-job"]},
            "snapshot_arguments": {
                "job_ids": ["snapshot-job"],
                "fixture_stdout": "framed-fixture",
            },
        }
    )

    assert delegated_arguments[-1]["arguments"]["job_ids"] == []
    assert delegated_arguments[-1]["arguments"]["workdirs"] == ["/scratch/vasp/run-1"]
    assert scheduler_disabled["scheduler"]["status"] == "SKIP"

    progress_disabled = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "include_progress": False,
            "job_ids": ["top-job"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "progress_arguments": {"workdirs": ["/scratch/vasp/other"]},
            "snapshot_arguments": {
                "workdirs": ["/scratch/vasp/snapshot"],
                "fixture_stdout": "framed-fixture",
            },
        }
    )

    assert delegated_arguments[-1]["arguments"]["job_ids"] == ["top-job"]
    assert delegated_arguments[-1]["arguments"]["workdirs"] == []
    assert progress_disabled["progress"]["status"] == "SKIP"


def test_compute_router_real_run_status_combines_vasp_scheduler_and_progress() -> None:
    mcp_server = load_chem_mcp_server()
    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "snapshot_arguments": {
                "fixture_stdout": router_vasp_snapshot_fixture(
                    job_id="12345",
                    workdir="/scratch/vasp/run-1",
                    state="RUNNING",
                ),
            },
        }
    )

    assert payload["status"] == "ok"
    assert payload["engine"] == "vasp"
    assert payload["scheduler"]["tool"] == "remote_job_detail"
    assert payload["progress"]["tool"] == "remote_vasp_progress"
    assert payload["scheduler"]["result"]["status"] in {"ok", "partial_ok"}
    assert payload["progress"]["result"]["tasks"][0]["workdir"] == "/scratch/vasp/run-1"
    assert payload["scheduler_completed_is_scientific_success"] is False
    assert payload["parser_success_is_scientific_success"] is False
    assert payload["mutating_side_effects_executed"] is False
    assert payload["can_promote_to_success"] is False
    assert payload["status_evidence_complete"] is True
    assert payload["monitoring_evidence_status"] == "PASS"

    scheduler_only = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "execute": True,
            "snapshot_arguments": {
                "fixture_stdout": router_vasp_snapshot_fixture(
                    job_id="12345",
                    workdir="/scratch/vasp/run-1",
                    state="COMPLETED",
                ),
            },
        }
    )
    assert scheduler_only["status"] == "REVIEW"
    assert scheduler_only["status_evidence_complete"] is False
    assert "engine_progress_evidence_missing" in scheduler_only["status_evidence_blockers"]
    assert scheduler_only["scheduler_completed_is_scientific_success"] is False
    assert scheduler_only["can_promote_to_success"] is False

    gaussian_payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "gaussian",
            "job_ids": ["23456"],
            "execute": False,
        }
    )

    assert gaussian_payload["status"] == "planned"
    assert gaussian_payload["engine"] == "gaussian"
    assert gaussian_payload["target_tool"]["tool"] == "remote_gaussian_status"
    assert gaussian_payload["progress_target_tool"]["tool"] == "remote_gaussian_progress"
    assert gaussian_payload["status_execution_required"] is True
    assert gaussian_payload["side_effects_executed"] is False
    assert gaussian_payload["scheduler_completed_is_scientific_success"] is False
    assert gaussian_payload["can_promote_to_success"] is False

    gaussian_scheduler_only = mcp_server.chem_compute_real_run_status(
        {
            "engine": "gaussian",
            "job_ids": ["23456"],
            "execute": True,
            "scheduler_arguments": {
                "fixture_stdout": "23456 user gaussian debug COMPLETED 0:00 1 node001"
            },
            "progress_arguments": {"job_ids": []},
        }
    )
    assert gaussian_scheduler_only["status"] == "REVIEW"
    assert gaussian_scheduler_only["status_evidence_complete"] is False
    assert "engine_progress_evidence_missing" in gaussian_scheduler_only["status_evidence_blockers"]
    assert gaussian_scheduler_only["scheduler_completed_is_scientific_success"] is False
    assert gaussian_scheduler_only["publication_ready"] is False


def test_compute_router_real_run_status_blocks_target_tool_exceptions(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    original_call_tool = mcp_server.chem_compute_call_tool
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    ticket_path = write_router_authorization_ticket(
        tmp_path / "vasp-status-auth.yaml",
        authorization_id="auth.router-status-exception",
        allowed_command="vasp_status_read",
        remote_scope="/scratch/vasp/run-1",
    )

    def fail_vasp_snapshot(arguments):
        if arguments.get("tool") == "remote_vasp_monitor_snapshot":
            return router_stub_error(mcp_server, arguments, exception_type="RuntimeError")
        return original_call_tool(arguments)

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fail_vasp_snapshot)

    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
            "authorization_ticket_path": str(ticket_path),
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["monitoring_evidence_status"] == "BLOCK"
    assert "engine_progress_tool_failed" in payload["status_evidence_blockers"]
    assert "target_tool_exception" in payload["status_evidence_blockers"]
    assert payload["progress"]["call_status"] == "error"
    assert payload["progress"]["result"] is None
    assert payload["progress"]["error"]["details"]["exception_type"] == "RuntimeError"
    assert payload["scheduler_completed_is_scientific_success"] is False
    assert payload["can_promote_to_success"] is False


def test_compute_router_real_run_status_without_ticket_delegates_read_only_snapshot(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def track_status_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        assert arguments.get("tool") == "remote_vasp_monitor_snapshot"
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "ok",
                "snapshot_id": "status-fixture",
                "jobs": {
                    "lookup_by_job": {"12345": {"job_id": "12345", "state": "RUNNING"}},
                    "errors_by_job": {},
                    "accounting_by_job": {},
                },
                "progress": [{"workdir": "/scratch/vasp/run-1", "status": "running"}],
            },
        )

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", track_status_delegation)

    payload = mcp_server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "workdirs": ["/scratch/vasp/run-1"],
            "execute": True,
        }
    )

    assert payload["status"] == "ok"
    assert payload["monitoring_evidence_status"] == "PASS"
    assert payload["side_effects_executed"] is False
    assert payload["mutating_side_effects_executed"] is False
    assert payload["can_promote_to_success"] is False
    assert delegated_tools == ["remote_vasp_monitor_snapshot"]


def test_compute_router_real_run_collect_failed_target_does_not_mark_transfer(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    original_call_tool = mcp_server.chem_compute_call_tool
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    ticket_path = write_router_authorization_ticket(
        tmp_path / "vasp-collect-auth.yaml",
        authorization_id="auth.router-collect-failure",
        allowed_command="vasp_collect_outputs",
        remote_scope="/home/gengzi/yzw/vasp/run-1",
    )

    def fail_vasp_collect(arguments):
        if arguments.get("tool") == "remote_collect_vasp_artifacts":
            return router_stub_result(
                mcp_server,
                arguments,
                {
                    "status": "ERROR",
                    "blockers": ["transfer_failed"],
                    "remote_artifact_transfer_executed": False,
                    "artifact_promotion_performed": False,
                    "publication_ready": False,
                    "can_promote_to_success": False,
                },
            )
        return original_call_tool(arguments)

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fail_vasp_collect)

    collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(tmp_path / "vasp_failed_collect"),
            "dry_run": False,
            "authorization_ticket_path": str(ticket_path),
            "execute": True,
        }
    )

    assert collect["status"] == "BLOCK"
    assert collect["target_result_status"] == "ERROR"
    assert collect["remote_artifact_transfer_executed"] is False
    assert collect["artifact_promotion_performed"] is False
    assert collect["side_effects_executed"] is False
    assert collect["can_promote_to_success"] is False


def test_compute_router_real_run_preview_failed_target_does_not_mark_preview(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    original_call_tool = mcp_server.chem_compute_call_tool

    def fail_gaussian_preview(arguments):
        if arguments.get("tool") == "remote_gaussian_tail_log":
            return router_stub_result(
                mcp_server,
                arguments,
                {
                    "status": "ERROR",
                    "blockers": ["preview_failed"],
                    "publication_ready": False,
                    "can_promote_to_success": False,
                },
            )
        return original_call_tool(arguments)

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", fail_gaussian_preview)

    log_path = tmp_path / "gaussian.log"
    log_path.write_text("partial gaussian log\n", encoding="utf-8")
    preview = mcp_server.chem_compute_real_run_preview(
        {
            "engine": "gaussian",
            "path": str(log_path),
            "authorization_ticket": "auth-preview-smoke",
            "execute": True,
        }
    )

    assert preview["status"] == "BLOCK"
    assert preview["target_result_status"] == "ERROR"
    assert preview["read_only_preview_executed"] is False
    assert preview["content_is_claim_evidence"] is False
    assert preview["can_promote_to_success"] is False


def test_compute_router_real_run_preview_without_ticket_delegates_read_only_log_tail(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def track_preview_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        assert arguments.get("tool") == "remote_gaussian_tail_log"
        return router_stub_result(
            mcp_server,
            arguments,
            {"status": "ok", "lines": ["SCF Done: fixture"]},
        )

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", track_preview_delegation)

    preview = mcp_server.chem_compute_real_run_preview(
        {"engine": "gaussian", "path": "/scratch/gaussian/run-1/job.log", "execute": True}
    )

    assert preview["status"] == "ok"
    assert preview["side_effects_executed"] is False
    assert preview["mutating_side_effects_executed"] is False
    assert preview["read_only_preview_executed"] is True
    assert preview["remote_read_executed"] is True
    assert preview["can_promote_to_success"] is False
    assert delegated_tools == ["remote_gaussian_tail_log"]


def test_compute_router_real_run_cancel_without_ticket_does_not_delegate(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def track_cancel_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return original_call_tool(arguments)

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", track_cancel_delegation)

    cancel = mcp_server.chem_compute_real_run_cancel(
        {"engine": "gaussian", "job_id": "12345", "execute": True}
    )

    assert cancel["status"] == "BLOCK"
    assert "authorization_ticket_required" in cancel["blockers"]
    assert cancel["side_effects_executed"] is False
    assert cancel["mutating_side_effects_executed"] is False
    assert cancel["remote_scheduler_mutation_executed"] is False
    assert cancel["can_promote_to_success"] is False
    assert delegated_tools == []


def test_compute_router_real_run_qualify_without_result_evidence_does_not_delegate(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def track_qualify_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return original_call_tool(arguments)

    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", track_qualify_delegation)

    qualify = mcp_server.chem_compute_real_run_qualify(
        {"engine": "gaussian", "task_family": "opt", "execute": True}
    )

    assert qualify["status"] == "BLOCK"
    assert "qualification_required_input_missing" in qualify["blockers"]
    assert set(qualify["missing_input_options"]) == {
        "path",
        "log_text",
        "parsed_result_ref",
        "collected_manifest_ref",
        "gate_arguments",
    }
    assert qualify["qualification_input_evidence_required"] is True
    assert qualify["result_qualification_is_scientific_success"] is False
    assert qualify["claim_release_performed"] is False
    assert qualify["can_promote_to_success"] is False
    assert delegated_tools == []


def test_compute_router_lifecycle_facades_route_without_promotion(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    log_path = tmp_path / "gaussian.log"
    log_path.write_text("SCF Done: E(RB3LYP) = -40.0 A.U.\nNormal termination\n", encoding="utf-8")
    collect_dir = tmp_path / "collected"

    preview = mcp_server.chem_compute_real_run_preview(
        {
            "engine": "gaussian",
            "path": str(log_path),
            "lines": 10,
            "execute": False,
        }
    )
    assert preview["status"] == "planned"
    assert preview["target_tool"]["server"] == "remote-cluster"
    assert preview["target_tool"]["tool"] == "remote_gaussian_tail_log"
    assert preview["content_is_claim_evidence"] is False

    collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(collect_dir),
            "dry_run": True,
        }
    )
    assert collect["status"] == "planned"
    assert collect["target_tool"]["server"] == "remote-transfer"
    assert collect["target_tool"]["tool"] == "remote_collect_vasp_artifacts"
    assert collect["dry_run"] is True
    assert collect["remote_artifact_transfer_executed"] is False
    assert collect["can_promote_to_success"] is False

    vasp_remote_without_auth = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(tmp_path / "vasp_remote"),
            "dry_run": False,
            "execute": True,
        }
    )
    assert vasp_remote_without_auth["status"] == "BLOCK"
    assert "authorization_ticket_required" in vasp_remote_without_auth["blockers"]
    assert vasp_remote_without_auth["remote_artifact_transfer_executed"] is False
    assert vasp_remote_without_auth["can_promote_to_success"] is False

    vasp_remote_missing_ticket_path = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(tmp_path / "vasp_remote_missing_ticket"),
            "dry_run": False,
            "authorization_ticket_path": str(tmp_path / "missing-vasp-collect-auth.yaml"),
            "execute": True,
        }
    )
    assert vasp_remote_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in vasp_remote_missing_ticket_path["blockers"]
    assert vasp_remote_missing_ticket_path["remote_artifact_transfer_executed"] is False
    assert vasp_remote_missing_ticket_path["artifact_promotion_performed"] is False
    assert vasp_remote_missing_ticket_path["can_promote_to_success"] is False

    parse = mcp_server.chem_compute_real_run_parse(
        {
            "engine": "gaussian",
            "log_text": "SCF Done: E(RB3LYP) = -40.0 A.U.\nNormal termination\n",
        }
    )
    assert parse["status"] == "ok"
    assert parse["target_tool"]["server"] == "gaussian"
    assert parse["target_tool"]["tool"] == "gaussian_parse_log_summary"
    assert parse["parser_success_is_scientific_success"] is False
    assert parse["parser_backend_receipt"]["backend"] == "text_summary"
    assert parse["parser_backend_receipt"]["parser_success_is_scientific_success"] is False

    gaussian_cclib_plan = mcp_server.chem_compute_real_run_parse(
        {
            "engine": "gaussian",
            "parser": "cclib_fchk",
            "path": str(log_path),
            "execute": False,
        }
    )
    assert gaussian_cclib_plan["status"] == "planned"
    assert gaussian_cclib_plan["target_tool"]["tool"] == "gaussian_parse_fchk_with_cclib"
    assert gaussian_cclib_plan["parser_backend_receipt"]["backend"] == "cclib"
    assert gaussian_cclib_plan["parser_backend_receipt"]["publication_ready"] is False

    gaussian_unknown_parser = mcp_server.chem_compute_real_run_parse(
        {"engine": "gaussian", "parser": "spreadsheet"}
    )
    assert gaussian_unknown_parser["status"] == "BLOCK"
    assert "unsupported_gaussian_parser" in gaussian_unknown_parser["blockers"]
    assert gaussian_unknown_parser["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert gaussian_unknown_parser["can_promote_to_success"] is False

    gaussian_missing_parse_input = mcp_server.chem_compute_real_run_parse({"engine": "gaussian"})
    assert gaussian_missing_parse_input["status"] == "BLOCK"
    assert "parse_required_input_missing" in gaussian_missing_parse_input["blockers"]
    assert set(gaussian_missing_parse_input["missing_input_options"]) == {"path", "log_text"}
    assert gaussian_missing_parse_input["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert gaussian_missing_parse_input["parser_success_is_scientific_success"] is False
    assert gaussian_missing_parse_input["can_promote_to_success"] is False

    vasp_missing_parse_input = mcp_server.chem_compute_real_run_parse(
        {"engine": "vasp", "parser": "vasprun"}
    )
    assert vasp_missing_parse_input["status"] == "BLOCK"
    assert "parse_required_input_missing" in vasp_missing_parse_input["blockers"]
    assert vasp_missing_parse_input["missing_input_options"] == ["path"]
    assert vasp_missing_parse_input["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert vasp_missing_parse_input["parser_success_is_scientific_success"] is False
    assert vasp_missing_parse_input["can_promote_to_success"] is False

    vasp_missing_parse_file = mcp_server.chem_compute_real_run_parse(
        {"engine": "vasp", "parser": "vasprun", "path": str(tmp_path / "missing.xml")}
    )
    assert vasp_missing_parse_file["status"] == "BLOCK"
    assert vasp_missing_parse_file["target_call_status"] == "error"
    assert vasp_missing_parse_file["target_result_status"] == "failed"
    assert vasp_missing_parse_file["target_error"]["code"] == "handler_exception"
    assert (
        vasp_missing_parse_file["target_error"]["details"]["exception_type"] == "FileNotFoundError"
    )
    assert vasp_missing_parse_file["result"] is None
    assert vasp_missing_parse_file["parser_success_is_scientific_success"] is False
    assert vasp_missing_parse_file["can_promote_to_success"] is False

    qualify = mcp_server.chem_compute_real_run_qualify(
        {
            "engine": "vasp",
            "workdir": str(tmp_path),
            "task_family": "static",
            "execute": False,
        }
    )
    assert qualify["status"] == "planned"
    assert qualify["target_tool"]["server"] == "vasp"
    assert qualify["target_tool"]["tool"] == "vasp_acceptance_by_family"
    assert qualify["result_qualification_is_scientific_success"] is False

    rejected_vasp = tmp_path / "rejected_vasp"
    write_completed_vasp_task(rejected_vasp, task_family="static", logical_task_id="static-clean")
    rejected_qualify = mcp_server.chem_compute_real_run_qualify(
        {
            "engine": "vasp",
            "workdir": str(rejected_vasp),
            "task_family": "static",
            "execute": True,
        }
    )
    assert rejected_qualify["status"] == "BLOCK"
    assert rejected_qualify["target_call_status"] == "ok"
    assert rejected_qualify["target_result_status"] == "rejected"
    assert rejected_qualify["qualification_status"] == "rejected"
    assert "result_qualification_refs_missing" in rejected_qualify["qualification_blockers"]
    assert rejected_qualify["result_qualification_is_scientific_success"] is False
    assert rejected_qualify["publication_ready"] is False
    assert rejected_qualify["can_promote_to_success"] is False

    gaussian_collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "remote_workdir": "/scratch/gaussian/run-1",
            "local_dir": str(tmp_path / "gaussian_collected"),
        }
    )
    assert gaussian_collect["status"] == "planned"
    assert gaussian_collect["target_tool"]["server"] == "remote-transfer"
    assert gaussian_collect["target_tool"]["tool"] == "remote_collect_gaussian_outputs"
    assert gaussian_collect["side_effects_executed"] is False

    gaussian_source = tmp_path / "gaussian_source"
    gaussian_source.mkdir()
    (gaussian_source / "job.log").write_text(
        "SCF Done: E(RB3LYP) = -40.0 A.U.\nNormal termination\n",
        encoding="utf-8",
    )
    (gaussian_source / "job.chk").write_bytes(b"checkpoint")
    gaussian_collected = tmp_path / "gaussian_collected_local"
    gaussian_local_collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(gaussian_source),
            "local_dir": str(gaussian_collected),
            "execute": True,
        }
    )
    assert gaussian_local_collect["status"] == "ok"
    assert gaussian_local_collect["target_tool"]["tool"] == "remote_collect_gaussian_outputs"
    assert gaussian_local_collect["result"]["status"] == "ok"
    assert Path(gaussian_local_collect["result"]["manifest_path"]).exists()
    assert gaussian_local_collect["remote_artifact_transfer_executed"] is False
    assert gaussian_local_collect["artifact_promotion_performed"] is False
    assert gaussian_local_collect["can_promote_to_success"] is False

    gaussian_missing_local_collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(tmp_path / "missing_gaussian_source"),
            "local_dir": str(tmp_path / "gaussian_missing_collect"),
            "execute": True,
        }
    )
    assert gaussian_missing_local_collect["status"] == "BLOCK"
    assert gaussian_missing_local_collect["target_call_status"] == "ok"
    assert gaussian_missing_local_collect["target_result_status"] == "BLOCK"
    assert "source_dir_missing" in gaussian_missing_local_collect["result"]["blockers"]
    assert gaussian_missing_local_collect["remote_artifact_transfer_executed"] is False
    assert gaussian_missing_local_collect["artifact_promotion_performed"] is False
    assert gaussian_missing_local_collect["can_promote_to_success"] is False

    gaussian_remote_without_auth = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "remote_workdir": "/scratch/gaussian/run-1",
            "local_dir": str(tmp_path / "gaussian_remote"),
            "execute": True,
        }
    )
    assert gaussian_remote_without_auth["status"] == "BLOCK"
    assert "authorization_ticket_required" in gaussian_remote_without_auth["blockers"]
    assert gaussian_remote_without_auth["remote_artifact_transfer_executed"] is False
    assert gaussian_remote_without_auth["can_promote_to_success"] is False

    gaussian_remote_missing_ticket_path = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "remote_workdir": "/scratch/gaussian/run-1",
            "local_dir": str(tmp_path / "gaussian_remote_missing_ticket"),
            "authorization_ticket_path": str(tmp_path / "missing-gaussian-collect-auth.yaml"),
            "execute": True,
        }
    )
    assert gaussian_remote_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in gaussian_remote_missing_ticket_path["blockers"]
    assert gaussian_remote_missing_ticket_path["remote_artifact_transfer_executed"] is False
    assert gaussian_remote_missing_ticket_path["artifact_promotion_performed"] is False
    assert gaussian_remote_missing_ticket_path["can_promote_to_success"] is False


def test_compute_router_vasp_collect_execute_defaults_to_transfer(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_arguments = []

    def collect_target(**kwargs):
        delegated_arguments.append(kwargs)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "ok"},
        )

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", collect_target)

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(tmp_path / "vasp_source"),
            "local_dir": str(tmp_path / "vasp_collected"),
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert delegated_arguments
    assert delegated_arguments[0]["arguments"]["dry_run"] is False


def test_compute_router_real_run_collect_explicit_preview_skips_target_and_execute_collects(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_arguments: list[dict[str, object]] = []

    def collect_target(**kwargs):
        delegated_arguments.append(kwargs)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "ok"},
        )

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", collect_target)
    remote_workdir = "/scratch/project/collect-target"
    local_dir = tmp_path / "collected"

    preview = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "execute": False,
        }
    )
    assert preview["status"] == "planned"
    assert preview["side_effects_executed"] is False
    assert delegated_arguments == []

    executed = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(tmp_path / "source"),
            "local_dir": str(local_dir),
            "artifact_names": ["OUTCAR"],
            "execute": True,
        }
    )
    assert executed["status"] == "ok"
    assert len(delegated_arguments) == 1
    delegated = delegated_arguments[0]
    assert delegated["server"] == "remote-transfer"
    assert delegated["tool"] == "remote_collect_vasp_artifacts"
    assert delegated["arguments"]["dry_run"] is False
    assert delegated["arguments"]["remote_workdir"] == str(tmp_path / "source")
    assert delegated["arguments"]["artifact_names"] == ["OUTCAR"]


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_compute_router_real_run_collect_explicit_dry_run_skips_remote_authorization(
    monkeypatch,
    tmp_path: Path,
    engine: str,
) -> None:
    mcp_server = load_chem_mcp_server()

    monkeypatch.setattr(
        mcp_server,
        "validate_remote_authorization",
        lambda arguments, *, action: {
            "status": "BLOCK",
            "blockers": ["authorization_ticket_required"],
        },
    )
    monkeypatch.setattr(
        mcp_server,
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("explicit dry-run must not delegate a transfer"),
    )

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": engine,
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/dry-run",
            "local_dir": str(tmp_path / "collected"),
            "dry_run": True,
            "execute": True,
        }
    )

    assert result["status"] == "planned"
    assert result["side_effects_executed"] is False
    assert result["mutating_side_effects_executed"] is False
    assert result["remote_artifact_transfer_executed"] is False


def test_compute_router_real_run_collect_local_dry_run_does_not_write_destination(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    source = tmp_path / "gaussian-source"
    source.mkdir()
    (source / "job.log").write_text("Normal termination\n", encoding="utf-8")
    destination = tmp_path / "gaussian-collected"

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(source),
            "local_dir": str(destination),
            "dry_run": True,
            "execute": True,
        }
    )

    assert result["status"] == "planned"
    assert result["side_effects_executed"] is False
    assert not destination.exists()


@pytest.mark.parametrize("mode", ["assist", "controlled"])
def test_compute_router_project_collect_explicit_dry_run_skips_project_lease(
    monkeypatch,
    tmp_path: Path,
    mode: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "dry-run-collect",
            "execution_mode": mode,
            "engine": "gaussian",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/dry-run",
            "dry_run": True,
            "execute": True,
        }
    )

    assert result["status"] == "planned"
    if mode == "controlled":
        assert result["execution_allowed"] is True
        assert delegated[0]["dry_run"] is True
        assert delegated[0]["execute"] is True
    else:
        assert result["execution_allowed"] is False
        assert result["execution_performed"] is False
        assert delegated == []


@pytest.mark.parametrize("backend", ["remote", "local"])
def test_compute_router_project_collect_authenticated_source_requirement_blocks_facade(
    monkeypatch,
    tmp_path: Path,
    backend: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("authenticated project collection must stop before delegate"),
    )
    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "authenticated-project-collect",
            "engine": "vasp",
            "backend": backend,
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs"
            if backend == "remote"
            else str(project_root),
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "require_authenticated_source": True,
            "execute": True,
        }
    )
    assert result["status"] == "blocked"
    assert "authenticated_source_required_for_project_collection" in result["blockers"]
    assert result["details"]["collection"]["collection_origin"] == (
        "local_import" if backend == "local" else "generic_remote_transfer"
    )
    assert result["details"]["collection"]["source_issuance_authenticated"] is False


def _original_project_collection_request(workdir: Path, task_id: str) -> dict[str, object]:
    return {
        "submission": {
            "request_id": f"submission.{task_id}",
            "submission_locator": str(workdir),
            "submission_ref": {
                "ref_id": f"input.{task_id}",
                "ref_type": "materialized_input_bundle",
            },
        },
        "operation": "collect",
        "artifact_names": ["OUTCAR"],
        "max_transfer_bytes": 1024,
        "execute": True,
    }


def _fake_original_project_source(
    project_root: Path,
    workdir: Path,
    task_id: str,
    *,
    target: str = "fixture-cluster",
    remote_workdir: str = "/scratch/fixture/run",
) -> SimpleNamespace:
    binding = SimpleNamespace(
        transport_target=target,
        remote_workdir=remote_workdir,
    )
    handle = SimpleNamespace(
        task_id=task_id,
        external_id="job-123",
        remote_execution_binding=binding,
    )
    native = SimpleNamespace(run_handle=handle)
    submission = SimpleNamespace(
        runner_result=native,
        saga=SimpleNamespace(task_key=task_id),
    )
    return SimpleNamespace(project_root=project_root, submission=submission)


def _fake_project_task_record(
    project_root: Path,
    workdir: Path,
    task_id: str,
    *,
    target: str = "fixture-cluster",
    remote_workdir: str = "/scratch/fixture/run",
    job_ids: list[str] | None = None,
    submission_uncertain: bool = False,
) -> dict[str, object]:
    return {
        "project_root": str(project_root.resolve()),
        "task_id": task_id,
        "context": {
            "engine": "vasp",
            "workdir": str(workdir.resolve()),
            "target": target,
            "remote_workdir": remote_workdir,
        },
        "job_ids": job_ids or ["job-123"],
        "submission_uncertain": submission_uncertain,
    }


def test_project_collect_uses_verified_original_vasp_source_and_current_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    import vasp_submission_factory

    project_root = tmp_path / "project"
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    source = _fake_original_project_source(project_root, workdir, "materialized-bundle-task")
    monkeypatch.setattr(
        mcp_server,
        "latest_task",
        lambda arguments: _fake_project_task_record(project_root, workdir, task_id),
    )
    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: source,
    )
    lease_calls: list[dict[str, object]] = []

    def check_lease(arguments, **kwargs):
        lease_calls.append({"arguments": arguments, **kwargs})
        return None

    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", check_lease)
    collect_calls: list[dict[str, object]] = []

    def collect(arguments):
        collect_calls.append(arguments)
        return {
            "status": "collected",
            "result": {
                "status": "collected",
                "collection_origin": "original_signed_submission",
                "source_issuance_authenticated": True,
                "collection_write_confirmed": True,
                "remote_read_attempted": True,
            },
        }

    monkeypatch.setattr(mcp_server, "chem_compute_real_run_collect", collect)
    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": task_id,
            "workdir": str(workdir),
            "engine": "vasp",
            "backend": "remote",
            "collector": "vasp_submission",
            "submission_output": _original_project_collection_request(workdir, task_id),
            "execute": True,
        }
    )

    assert result["status"] == "collected", (result.get("blockers"), result)
    assert result["source_issuance_authenticated"] is True
    assert result["collection_origin"] == "original_signed_submission"
    assert result["details"]["collection"]["status"] == "collected"
    assert collect_calls[0]["collector"] == "vasp_submission"
    assert collect_calls[0]["require_authenticated_source"] is True
    assert lease_calls[0]["arguments"]["target"] == "fixture-cluster"
    assert lease_calls[0]["engine"] == "vasp"
    assert lease_calls[0]["operation"] == "collect"
    assert lease_calls[0]["remote_paths"] == ["/scratch/fixture/run"]


def test_project_collect_rejects_verified_original_source_without_current_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    import vasp_submission_factory

    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    monkeypatch.setattr(
        mcp_server,
        "latest_task",
        lambda arguments: _fake_project_task_record(project_root, workdir, task_id),
    )
    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: _fake_original_project_source(
            project_root, workdir, "materialized-bundle-task"
        ),
    )
    lease_calls: list[dict[str, object]] = []

    def reject_lease(arguments, **kwargs):
        lease_calls.append({"arguments": arguments, **kwargs})
        return {"status": "blocked", "blockers": ["project_lease_required"]}

    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", reject_lease)
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("collection must stop without a current project lease"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": task_id,
            "workdir": str(workdir),
            "engine": "vasp",
            "backend": "remote",
            "collector": "vasp_submission",
            "submission_output": _original_project_collection_request(workdir, task_id),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["project_lease_required"]
    assert result["source_issuance_authenticated"] is False
    assert lease_calls[0]["arguments"]["target"] == "fixture-cluster"
    assert lease_calls[0]["remote_paths"] == ["/scratch/fixture/run"]


def test_project_vasp_submission_event_binds_original_signed_collection_source(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    import vasp_submission_factory

    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.setattr(mcp_server, "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_submit",
        lambda arguments: {
            "status": "submitted",
            "result": {
                "status": "evidence_recorded",
                "scheduler_job_id": "job-123",
                "submission_attempted": True,
                "submission_performed": True,
            },
        },
    )

    with mcp_server.execution_mode_scope("controlled"):
        submitted = mcp_server.chem_compute_project_submit(
            {
                "project_root": str(project_root),
                "task_id": task_id,
                "engine": "vasp",
                "backend": "remote",
                "target": "fixture-cluster",
                "remote_workdir": "/scratch/fixture/run",
                "workdir": str(workdir),
                "execute": True,
                "background_monitor": False,
            }
        )
    assert submitted["job_id"] == "job-123"
    task_record = mcp_server.latest_task({"project_root": str(project_root), "task_id": task_id})
    assert task_record is not None
    assert task_record["job_ids"] == ["job-123"]

    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: _fake_original_project_source(
            project_root, workdir, "materialized-bundle-task"
        ),
    )
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: {
            "status": "collected",
            "result": {
                "status": "collected",
                "collection_origin": "original_signed_submission",
                "source_issuance_authenticated": True,
            },
        },
    )
    collected = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": task_id,
            "engine": "vasp",
            "backend": "remote",
            "target": "fixture-cluster",
            "remote_workdir": "/scratch/fixture/run",
            "workdir": str(workdir),
            "collector": "vasp_submission",
            "submission_output": _original_project_collection_request(workdir, task_id),
            "execute": True,
        }
    )

    assert collected["status"] == "collected", collected
    assert collected["source_issuance_authenticated"] is True


@pytest.mark.parametrize(
    "mismatch",
    [
        "project",
        "task",
        "target",
        "remote_workdir",
        "workdir",
        "job",
        "missing_task_record",
        "submission_uncertain",
    ],
)
def test_project_collect_rejects_original_vasp_source_binding_drift_before_collection(
    monkeypatch,
    tmp_path: Path,
    mismatch: str,
) -> None:
    import vasp_submission_factory

    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    source_project = tmp_path / "other-project" if mismatch == "project" else project_root
    source_task = "materialized-bundle-task"
    source_target = "other-cluster" if mismatch == "target" else "fixture-cluster"
    source_remote_workdir = (
        "/scratch/other/run" if mismatch == "remote_workdir" else "/scratch/fixture/run"
    )
    source = _fake_original_project_source(
        source_project,
        workdir,
        source_task,
        target=source_target,
        remote_workdir=source_remote_workdir,
    )
    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: source,
    )
    task_record_id = "other-task" if mismatch == "task" else task_id
    task_job_ids = ["job-other"] if mismatch == "job" else ["job-123"]
    monkeypatch.setattr(
        mcp_server,
        "latest_task",
        lambda arguments: (
            None
            if mismatch == "missing_task_record"
            else _fake_project_task_record(
                project_root,
                workdir,
                task_record_id,
                job_ids=task_job_ids,
                submission_uncertain=mismatch == "submission_uncertain",
            )
        ),
    )
    monkeypatch.setattr(
        mcp_server,
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("mismatched signed source must block before collect"),
    )
    arguments: dict[str, object] = {
        "project_root": str(project_root),
        "task_id": task_id,
        "workdir": str(workdir),
        "engine": "vasp",
        "backend": "remote",
        "collector": "vasp_submission",
        "submission_output": _original_project_collection_request(workdir, task_id),
        "execute": True,
    }
    if mismatch == "target":
        arguments["target"] = "different-cluster"
    elif mismatch == "remote_workdir":
        arguments["remote_workdir"] = "/scratch/different/run"
    elif mismatch == "workdir":
        other_workdir = project_root / "03_计算" / "other-task_01"
        other_workdir.mkdir(parents=True)
        arguments["workdir"] = str(other_workdir)

    result = mcp_server.chem_compute_project_collect(arguments)

    assert result["status"] == "blocked"
    assert "original_vasp_submission_project_binding_invalid" in result["blockers"]
    assert result["source_issuance_authenticated"] is False
    assert result["details"]["collection"]["source_issuance_authenticated"] is False


def test_compute_router_project_analyze_authenticated_source_requirement_blocks_vasp_facade(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        mcp_server,
        "_project_facade_vasp_analyze",
        lambda *args, **kwargs: pytest.fail(
            "authenticated project analysis must stop before parser/transfer delegate"
        ),
    )
    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "authenticated-project-analyze",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "require_authenticated_source": True,
            "execute": True,
        }
    )
    assert result["status"] == "blocked"
    assert "authenticated_source_required_for_project_collection" in result["blockers"]
    assert result["details"]["collection"]["collection_origin"] == "generic_remote_transfer"


def test_compute_router_record_and_cancel_facades_preserve_boundaries(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_root = tmp_path / "authorization-root"
    ticket_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(ticket_root.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    ticket_path = ticket_root / "auth.test.yaml"
    write_router_authorization_ticket(
        ticket_path,
        authorization_id="auth.test",
        allowed_command="sbatch vasp.slurm",
        remote_scope=str(tmp_path),
        ticket_root=ticket_root,
    )

    record_args = {
        "engine": "vasp",
        "ticket_path": str(ticket_path),
        "run_id": "run-1",
        "command": "sbatch vasp.slurm",
        "status": "completed",
        "job_id": "12345",
        "return_code": 0,
        "artifact_ids": ["outcar.sha256:test"],
        "outcome_summary": "scheduler completed and artifacts collected",
        "resource_usage_summary": "elapsed=00:05:00 nodes=1",
    }
    record_plan = mcp_server.chem_compute_real_run_record(record_args)
    assert record_plan["status"] == "planned"
    assert record_plan["target_tool"]["server"] == "authorization"
    assert record_plan["target_tool"]["tool"] == "authorization_record_execution"
    assert record_plan["side_effects_executed"] is False
    assert record_plan["record_execution_required"] is True
    assert record_plan["can_promote_to_success"] is False

    record = mcp_server.chem_compute_real_run_record(record_args | {"execute": True})
    assert record["status"] == "ok"
    assert record["side_effects_executed"] is True
    assert record["record_side_effect_executed"] is True
    assert record["remote_or_scheduler_side_effects_executed"] is False
    assert record["record_is_claim_evidence"] is False
    assert record["can_promote_to_success"] is False
    record_path = Path(record["result"]["record_path"])
    assert record_path.exists()
    lines = record_path.read_text(encoding="utf-8").splitlines()
    record_line = json.loads(lines[-1])
    assert record_line["run_id"] == "run-1"
    assert record_line["job_id"] == "12345"
    assert record_line["artifact_ids"] == ["outcar.sha256:test"]
    assert record_line["outcome_summary"] == "scheduler completed and artifacts collected"

    missing_ticket_record = mcp_server.chem_compute_real_run_record(
        record_args | {"ticket_path": str(tmp_path / "missing-auth.yaml"), "execute": True}
    )
    assert missing_ticket_record["status"] == "BLOCK"
    assert missing_ticket_record["side_effects_executed"] is False
    assert missing_ticket_record["record_side_effect_executed"] is False
    assert "authorization_ticket_path_missing" in missing_ticket_record["blockers"]
    assert missing_ticket_record["record_is_claim_evidence"] is False
    assert missing_ticket_record["can_promote_to_success"] is False

    cancel_plan = mcp_server.chem_compute_real_run_cancel(
        {"engine": "gaussian", "job_id": "12345", "execute": False}
    )
    assert cancel_plan["status"] == "planned"
    assert cancel_plan["target_tool"]["server"] == "remote-cluster"
    assert cancel_plan["target_tool"]["tool"] == "remote_cancel_own_gaussian_job"
    assert cancel_plan["authorization_required"] is True
    assert cancel_plan["side_effects_executed"] is False

    vasp_cancel = mcp_server.chem_compute_real_run_cancel(
        {"engine": "vasp", "job_id": "12345", "execute": True}
    )
    assert vasp_cancel["status"] == "BLOCK"
    assert "no_registered_cancel_tool_for_engine" in vasp_cancel["blockers"]
    assert vasp_cancel["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert vasp_cancel["gap"]["engine"] == "vasp"
    assert vasp_cancel["gap"]["lifecycle_stage"] == "cancelled"
    assert vasp_cancel["side_effects_executed"] is False

    gaussian_cancel_without_ticket = mcp_server.chem_compute_real_run_cancel(
        {"engine": "gaussian", "job_id": "12345", "execute": True}
    )
    assert gaussian_cancel_without_ticket["status"] == "BLOCK"
    assert gaussian_cancel_without_ticket["side_effects_executed"] is False
    assert gaussian_cancel_without_ticket["remote_scheduler_mutation_executed"] is False
    assert "authorization_ticket_required" in gaussian_cancel_without_ticket["blockers"]
    assert gaussian_cancel_without_ticket["can_promote_to_success"] is False
    gaussian_cancel_missing_ticket_path = mcp_server.chem_compute_real_run_cancel(
        {
            "engine": "gaussian",
            "job_id": "12345",
            "authorization_ticket_path": str(tmp_path / "missing-cancel-auth.yaml"),
            "execute": True,
        }
    )
    assert gaussian_cancel_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in gaussian_cancel_missing_ticket_path["blockers"]
    assert gaussian_cancel_missing_ticket_path["side_effects_executed"] is False
    assert gaussian_cancel_missing_ticket_path["mutating_side_effects_executed"] is False
    assert gaussian_cancel_missing_ticket_path["remote_scheduler_mutation_executed"] is False
    assert gaussian_cancel_missing_ticket_path["can_promote_to_success"] is False


def test_compute_router_forwards_ssh_fallback_record_and_accepts_dry_run_receipt(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_path = tmp_path / "submit-ticket.yaml"
    ticket_path.write_text("authorization_id: fixture\n", encoding="utf-8")
    captured = []

    def record_tool(**kwargs):
        captured.append(kwargs)
        return {"call_status": "ok", "result": {"status": "ok", "record_path": "receipt.jsonl"}}

    monkeypatch.setattr(mcp_server, "lifecycle_delegate_tool", record_tool)
    command = "ssh yzw-cluster 'cd /scratch/project/task-1 && sbatch --nodes=1 --ntasks=60 --time=00:10:00 --test-only vasp.slurm'"
    resources = {"nodes": 1, "ntasks": 60, "walltime": "00:10:00", "mem": "64G"}
    arguments = {
        "engine": "vasp",
        "ticket_path": str(ticket_path),
        "run_id": "ssh-fallback-dry-run",
        "command": command,
        "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
        "status": "completed",
        "target": "yzw-cluster",
        "execution_source": "ssh_fallback",
        "remote_workdir": "/scratch/project/task-1",
        "resources": resources,
        "dry_run": True,
        "job_receipt": {"status": "completed", "return_code": 0, "target": "yzw-cluster", "workdir": "/scratch/project/task-1", "resources": resources},
        "execute": True,
    }
    schema_entry = next(
        spec for spec in mcp_server.compute_router_tools()
        if spec.name == "chem_compute_real_run_record"
    )
    properties = schema_entry.input_schema["properties"]
    assert {"execution_source", "command_sha256", "remote_workdir", "resources", "dry_run", "job_receipt", "target"} <= set(properties)
    result = mcp_server.chem_compute_real_run_record(arguments)
    assert result["status"] == "ok", result
    assert captured[0]["server"] == "authorization"
    assert captured[0]["tool"] == "authorization_record_execution"
    assert captured[0]["arguments"]["execution_source"] == "ssh_fallback"
    assert captured[0]["arguments"]["job_receipt"]["return_code"] == 0
    assert captured[0]["arguments"]["dry_run"] is True


def test_compute_router_real_run_record_requires_job_artifact_and_outcome_before_write(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_path = tmp_path / "auth.test.yaml"
    ticket_path.write_text("authorization_id: auth.test\n", encoding="utf-8")

    incomplete_record = mcp_server.chem_compute_real_run_record(
        {
            "engine": "vasp",
            "ticket_path": str(ticket_path),
            "run_id": "run-without-job-artifacts",
            "command": "sbatch vasp.slurm",
            "status": "completed",
            "execute": True,
        }
    )

    assert incomplete_record["status"] == "BLOCK"
    assert "record_required_evidence_missing" in incomplete_record["blockers"]
    assert set(incomplete_record["missing_evidence"]) == {
        "job_id_or_job_ids",
        "artifact_ids",
        "outcome_summary_or_return_code",
    }
    assert incomplete_record["record_side_effect_executed"] is False
    assert incomplete_record["record_is_claim_evidence"] is False
    assert incomplete_record["can_promote_to_success"] is False
    assert not ticket_path.with_suffix(".execution.jsonl").exists()


def test_compute_router_recommends_engine_settings_with_search_plan(
    tmp_path: Path,
) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert "chem_compute_recommend_engine_settings" in names

        payload = call_mcp_tool(
            process,
            "chem_compute_recommend_engine_settings",
            {
                "engine": "vasp",
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "system_type": "slab_adsorbate",
                "adsorbate_indices": [3],
                "evidence_mode": "hybrid_live_search_ready",
            },
            2,
        )

        assert payload["status"] == "REVIEW"
        assert payload["engine"] == "vasp"
        assert payload["tool"] == "chem_compute_recommend_engine_settings"
        assert payload["delegate_tool"] == "vasp_recommend_task_settings"
        assert payload["side_effect_level"] == "P0_readonly"
        assert payload["can_apply_automatically"] is False
        assert payload["can_promote_to_success"] is False
        providers = set(payload["evidence_search_plan"]["provider_candidates"])
        assert {
            "codex_web_search",
            "firecrawl_page_extraction",
            "crossref_metadata",
            "openalex_metadata",
            "semantic_scholar_metadata",
        }.issubset(providers)
        assert payload["evidence_search_plan"]["requires_external_evidence_results"] is True
        assert payload["recommendation_result"]["tool"] == "vasp_recommend_task_settings"
        assert payload["recommendation_result"]["recommendation"]["selective_dynamics"]["strategy"]
        assert payload["boundary"]["mcp_invokes_host_web_search"] is False
        assert "ResearchDecisionPackage" in payload["boundary"]["forbidden_outputs"]
    finally:
        process.kill()


def test_compute_router_gates_external_recommendation_evidence(tmp_path: Path) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_recommend_engine_settings",
            {
                "engine": "vasp",
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "system_type": "slab_adsorbate",
                "adsorbate_indices": [3],
                "external_evidence_results": [
                    {
                        "source_ref": "vasp-wiki-poscar",
                        "source_type": "official-documentation",
                        "title": "VASP Wiki POSCAR",
                        "url": "https://www.vasp.at/wiki/index.php/POSCAR",
                        "evidence_role": "parameter",
                        "supports": ["selective_dynamics"],
                    },
                    {
                        "source_ref": "background-review",
                        "source_type": "review",
                        "title": "Slab adsorption review",
                        "url": "https://example.invalid/review",
                        "evidence_role": "parameter",
                    },
                ],
            },
            2,
        )

        assert payload["source_quality"]["status"] == "WARN"
        assert "vasp-wiki-poscar" in payload["source_quality"]["accepted_source_refs"]
        assert "vasp-wiki-poscar" in payload["source_quality"]["parameter_evidence_source_refs"]
        assert "background-review" in payload["source_quality"]["rejected_source_refs"]
        assert "background-review" in payload["source_quality"]["background_only_source_refs"]
        assert (
            "background_only_parameter_source_rejected"
            in payload["source_quality"]["quality_flags"]
        )
        assert "parameter_evidence_available" in payload["source_quality"]["quality_flags"]
        assert payload["evidence_fusion"]["accepted_external_parameter_evidence_count"] == 1
        assert payload["evidence_fusion"]["rejected_external_evidence_count"] == 1
    finally:
        process.kill()


def test_compute_router_blocks_unsupported_engine_recommendation(tmp_path: Path) -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_recommend_engine_settings",
            {
                "engine": "orca",
                "workdir": str(tmp_path),
                "task_family": "single_point",
                "system_type": "molecule",
            },
            2,
        )

        assert payload["status"] == "BLOCK"
        assert payload["engine"] == "orca"
        assert payload["blockers"] == ["unsupported_engine_recommendation:orca"]
        assert payload["delegate_tool"] is None
        assert payload["can_apply_automatically"] is False
        assert payload["evidence_search_plan"]["query_intent"] == "parameter_and_method_evidence"
    finally:
        process.kill()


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
