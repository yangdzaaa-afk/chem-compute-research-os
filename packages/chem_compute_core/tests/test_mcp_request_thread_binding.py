from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters


class _RequestApp:
    def __init__(self, metadata=None, *, missing=False):
        self._metadata = metadata
        self._missing = missing

    @property
    def request_context(self):
        if self._missing:
            raise LookupError("no active request")
        return SimpleNamespace(meta=self._metadata)


def test_sdk_binding_uses_host_request_metadata():
    app = _RequestApp({"codex_thread_id": "thread.host"})

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app, "chem_compute_background_monitor", {}
    )

    assert thread_id == "thread.host"
    assert error is None


def test_sdk_binding_reads_nested_meta_alias_and_context_thread_attribute():
    nested = _RequestApp({"_meta": {"thread_id": "thread.nested"}})
    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        nested, "chem_compute_background_monitor", {}
    )
    assert thread_id == "thread.nested"
    assert error is None

    direct = SimpleNamespace(
        request_context=SimpleNamespace(meta=None, codex_thread_id="thread.attr")
    )
    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        direct, "chem_compute_background_monitor", {}
    )
    assert thread_id == "thread.attr"
    assert error is None


def test_sdk_binding_rejects_explicit_thread_conflicting_with_host():
    app = _RequestApp({"codex_thread_id": "thread.host"})

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app,
        "chem_compute_project_submit",
        {"codex_thread_id": "thread.other"},
    )

    assert thread_id is None
    assert error is not None
    assert error["code"] == "request_context_thread_id_conflict"


def test_sdk_binding_rejects_conflicting_identifiers_across_request_metadata_sources():
    app = SimpleNamespace(
        request_context=SimpleNamespace(
            meta={"codex_thread_id": "thread.host"},
            request=SimpleNamespace(
                params=SimpleNamespace(meta={"thread_id": "thread.other"})
            ),
        )
    )

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app, "chem_compute_background_monitor", {}
    )

    assert thread_id is None
    assert error is not None
    assert error["code"] == "request_context_thread_id_conflict"
    assert error["details"]["keys"] == ["codex_thread_id", "thread_id"]


def test_sdk_binding_accepts_same_identifier_repeated_across_metadata_sources():
    app = SimpleNamespace(
        request_context=SimpleNamespace(
            meta={"codex_thread_id": "thread.host"},
            request=SimpleNamespace(
                params=SimpleNamespace(meta={"thread_id": "thread.host"})
            ),
        )
    )

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app, "chem_compute_background_monitor", {}
    )

    assert thread_id == "thread.host"
    assert error is None


def test_sdk_binding_does_not_trust_explicit_thread_without_host_context():
    app = _RequestApp(missing=True)

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app,
        "chem_compute_background_monitor",
        {"codex_thread_id": "thread.argument"},
    )

    assert thread_id == ""
    assert error is None


def test_sdk_binding_rejects_invalid_host_thread_identifier():
    app = _RequestApp({"codex_thread_id": "thread with spaces"})

    with pytest.raises(ValueError, match="request_context_thread_id_invalid"):
        load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
            app, "chem_compute_background_monitor", {}
        )


def test_sdk_binding_ignores_empty_compatibility_metadata_alias():
    app = _RequestApp({"codex_thread_id": "thread.host", "thread_id": ""})

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app, "chem_compute_background_monitor", {}
    )

    assert thread_id == "thread.host"
    assert error is None


def test_sdk_binding_missing_context_blocks_process_environment_fallback(monkeypatch):
    monkeypatch.setenv("CODEX_THREAD_ID", "thread.shared-process")
    app = _RequestApp(missing=True)

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app, "chem_compute_background_monitor", {}
    )

    assert thread_id == ""
    assert error is None


def test_sdk_binding_does_not_inject_into_unrelated_tools(monkeypatch):
    monkeypatch.setenv("CODEX_THREAD_ID", "thread.shared-process")
    app = _RequestApp({"codex_thread_id": "thread.host"})

    thread_id, error = load_mcp_module('mcp_sdk_requests')._sdk_request_thread_binding(
        app, "chem_compute_project_status", {}
    )

    assert thread_id is None
    assert error is None


def test_direct_slurm_submit_tools_expose_scoped_monitor_options():
    server = load_chem_mcp_server()
    gaussian_tools = server.build_tools("gaussian")
    schema = server.mcp_tool_input_schema(
        "gaussian", gaussian_tools["gaussian_remote_slurm_smoke"]
    )

    assert schema["properties"]["project_root"]["type"] == "string"
    assert schema["properties"]["background_monitor"]["default"] is True
    assert schema["properties"]["monitor_max_seconds"]["maximum"] == 604800
    assert schema["properties"]["monitor_poll_seconds"]["minimum"] == 15

    parser_schema = server.mcp_tool_input_schema(
        "gaussian", gaussian_tools["gaussian_parse_log_summary"]
    )
    assert "background_monitor" not in parser_schema["properties"]


def test_direct_submit_sdk_call_registers_only_returned_job_ids(monkeypatch, tmp_path):
    app = _RequestApp({"codex_thread_id": "thread.direct"})
    captured = {}
    registered = []

    def fake_invoke(server_name, requested_tool, tools, arguments, **kwargs):
        import project_monitor_values
        captured["thread"] = project_monitor_values.current_sdk_monitor_thread()
        return {
            "call_status": "ok",
            "result_status": "submitted",
            "payload": {
                "status": "submitted",
                "job_id": "12345",
                "job_ids": ["12345"],
            },
        }


    monkeypatch.setattr(load_mcp_module('mcp_sdk_requests'), "invoke_mcp_tool", fake_invoke)
    monkeypatch.setattr(
        __import__("project_background"),
        "register_submission_monitor",
        lambda arguments, result: registered.append((dict(arguments), dict(result)))
        or {"status": "registered", "monitor_id": "monitor.direct"},
    )
    response = anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool,
        app,
        "remote-cluster",
        {"remote_submit_gaussian_slurm": SimpleNamespace(input_schema={})},
        "remote_submit_gaussian_slurm",
        {"project_root": str(tmp_path), "target": "cluster-a"},
    )

    assert captured["thread"] == "thread.direct"
    assert response.structuredContent["background_monitor"]["status"] == "registered"
    assert len(registered) == 1
    monitor_arguments, submitted = registered[0]
    assert monitor_arguments["codex_thread_id"] == "thread.direct"
    assert submitted["job_ids"] == ["12345"]


def test_nested_call_tool_direct_submit_registers_exact_batch_ids(monkeypatch, tmp_path):
    app = _RequestApp({"thread_id": "thread.nested-submit"})
    registered = []

    def fake_invoke(server_name, requested_tool, tools, arguments, **kwargs):
        envelope = load_mcp_module('mcp_results').mcp_invocation_envelope(
            {
                "requested_tool": "remote_submit_gaussian_batch_from_manifest",
                "canonical_tool": "remote_submit_gaussian_batch_from_manifest",
                "compatibility_alias_used": False,
                "handler_executed": True,
                "call_status": "ok",
                "result_status": "ok",
                "payload": {
                    "status": "ok",
                    "submissions": [
                        {"status": "submitted", "job_id": "701"},
                        {"status": "submitted", "job_id": "702"},
                    ],
                },
                "error": None,
            }, server="gaussian", requested_server="gaussian",
        )
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": envelope,
        }


    monkeypatch.setattr(load_mcp_module('mcp_sdk_requests'), "invoke_mcp_tool", fake_invoke)
    monkeypatch.setattr(
        __import__("project_background"),
        "register_submission_monitor",
        lambda arguments, result: registered.append((dict(arguments), dict(result)))
        or {"status": "registered", "monitor_id": "monitor.nested"},
    )
    response = anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool,
        app,
        "compute",
        {"chem_compute_call_tool": SimpleNamespace(input_schema={})},
        "chem_compute_call_tool",
        {
            "server": "gaussian",
            "tool": "remote_submit_gaussian_batch_from_manifest",
            "arguments": {
                "project_root": str(tmp_path),
                "target": "cluster-a",
            },
        },
    )

    assert len(registered) == 1
    monitor_arguments, submitted = registered[0]
    assert monitor_arguments["codex_thread_id"] == "thread.nested-submit"
    assert submitted["job_ids"] == ["701", "702"]
    assert response.structuredContent["background_monitor"]["status"] == "registered"

    from jsonschema import validate

    validate(response.structuredContent, load_mcp_module('mcp_schemas').mcp_invocation_output_schema())


def test_direct_submit_without_host_context_ignores_argument_and_environment_thread(
    monkeypatch, tmp_path
):
    app = _RequestApp(missing=True)
    registered = []

    def fake_invoke(server_name, requested_tool, tools, arguments, **kwargs):
        return {
            "call_status": "ok",
            "result_status": "submitted",
            "payload": {"status": "submitted", "job_id": "12345"},
        }


    monkeypatch.setenv("CODEX_THREAD_ID", "thread.environment")
    monkeypatch.setattr(load_mcp_module('mcp_sdk_requests'), "invoke_mcp_tool", fake_invoke)
    monkeypatch.setattr(
        __import__("project_background"),
        "register_submission_monitor",
        lambda arguments, result: registered.append(dict(arguments))
        or {"status": "registered"},
    )
    anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool,
        app,
        "remote-cluster",
        {"remote_submit_gaussian_slurm": SimpleNamespace(input_schema={})},
        "remote_submit_gaussian_slurm",
        {
            "project_root": str(tmp_path),
            "target": "cluster-a",
            "codex_thread_id": "thread.argument",
        },
    )

    assert registered[0]["codex_thread_id"] == ""


def test_sdk_handler_injects_metadata_before_invocation(monkeypatch):
    app = _RequestApp({"codex_thread_id": "thread.host"})
    captured = {}

    def fake_invoke(server_name, requested_tool, tools, arguments, **kwargs):
        captured.update(
            server=server_name,
            requested_tool=requested_tool,
            arguments=arguments,
            kwargs=kwargs,
        )
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {"status": "ok"},
        }

    monkeypatch.setattr(load_mcp_module('mcp_sdk_requests'), "invoke_mcp_tool", fake_invoke)
    anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool,
        app,
        "compute",
        {"chem_compute_background_monitor": SimpleNamespace(input_schema={})},
        "chem_compute_background_monitor",
        {"action": "start"},
    )

    assert captured["arguments"]["codex_thread_id"] == "thread.host"


def test_sdk_monitor_update_does_not_inject_a_new_recipient(monkeypatch):
    app = _RequestApp({"codex_thread_id": "thread.new"})
    captured = {}

    def fake_invoke(_server, _tool, _tools, arguments, **_kwargs):
        captured.update(arguments)
        return {"call_status": "ok", "result_status": "ok", "payload": {"status": "updated"}}

    monkeypatch.setattr(load_mcp_module('mcp_sdk_requests'), "invoke_mcp_tool", fake_invoke)
    anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool, app, "compute",
        {"chem_compute_background_monitor": SimpleNamespace(input_schema={})},
        "chem_compute_background_monitor",
        {"action": "update", "monitor_id": "one", "notification_profile": "quiet_end"},
    )
    assert "codex_thread_id" not in captured
    assert captured["action"] == "update"


def test_sdk_handler_propagates_metadata_through_compute_router(monkeypatch):
    app = _RequestApp({"codex_thread_id": "thread.host"})
    captured = {}

    def fake_invoke(server_name, requested_tool, tools, arguments, **kwargs):
        captured.update(arguments=arguments)
        return {
            "call_status": "ok",
            "result_status": "ok",
            "payload": {"status": "ok"},
        }

    monkeypatch.setattr(load_mcp_module('mcp_sdk_requests'), "invoke_mcp_tool", fake_invoke)
    anyio.run(
        load_mcp_module('mcp_sdk_requests')._handle_sdk_call_tool,
        app,
        "compute",
        {"chem_compute_call_tool": SimpleNamespace(input_schema={})},
        "chem_compute_call_tool",
        {
            "server": "compute",
            "tool": "chem_compute_background_monitor",
            "arguments": {},
        },
    )

    assert captured["arguments"]["arguments"]["codex_thread_id"] == "thread.host"


@pytest.mark.anyio
async def test_stdio_mcp_request_meta_reaches_direct_monitor_binding():
    repo_root = Path(__file__).resolve().parents[3]
    server_program = f"""
import anyio
import sys
from pathlib import Path
from types import SimpleNamespace

repo_root = Path({str(repo_root)!r})
sys.path[:0] = [str(repo_root / "tools" / "mcp"), *(str(path) for path in (repo_root / "packages").glob("*/src"))]

import mcp_sdk_requests as chem
from mcp import types
from mcp.server import InitializationOptions, NotificationOptions, Server
from mcp.server.stdio import stdio_server

app = Server("request-thread-binding-test")
tools = {{"chem_compute_background_monitor": SimpleNamespace(input_schema={{"type": "object"}})}}

def fake_invoke(server_name, requested_tool, available_tools, arguments, **kwargs):
    return {{"call_status": "ok", "result_status": "ok", "payload": {{"thread_id": arguments.get("codex_thread_id")}}}}

chem.invoke_mcp_tool = fake_invoke

@app.list_tools()
async def list_tools():
    return [types.Tool(name="chem_compute_background_monitor", description="Test request-context binding.", inputSchema={{"type": "object"}})]

@app.call_tool(validate_input=False)
async def call_tool(name, arguments):
    return await chem._handle_sdk_call_tool(app, "compute", tools, name, arguments)

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="request-thread-binding-test",
                server_version="0.0.0-test",
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={{}},
                ),
            ),
        )

anyio.run(main)
"""

    async with (
        stdio_client(
            StdioServerParameters(
                command=sys.executable,
                args=["-I", "-c", server_program],
            )
        ) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as client,
    ):
        await client.initialize()
        result = await client.call_tool(
            "chem_compute_background_monitor",
            {"action": "start"},
            meta={"threadId": "thread.protocol", "turnId": "ignored-turn"},
        )

    assert result.isError is False
    assert result.structuredContent == {"thread_id": "thread.protocol"}
