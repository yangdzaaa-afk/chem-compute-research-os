"""Inherited research context must not alter strict read-only tool inputs."""

from __future__ import annotations

import importlib

import pytest
from _mcp_router_helpers import _router_authority_context, load_chem_mcp_server, load_mcp_module
from test_ml_vasp_parser_checkpoint import _result as ml_result
from test_vasp_submission_parser_checkpoint import _result as vasp_result

CASES = (
    (
        "ml-train",
        "ml_train_inspect_vasp_parser_checkpoint",
        "servers.ml_vasp_parser_checkpoint",
        "issue_ml_vasp_parser_checkpoint",
        ml_result,
    ),
    (
        "vasp",
        "vasp_submission_inspect_parser_checkpoint",
        "servers.vasp_submission_parser_checkpoint",
        "issue_vasp_parser_checkpoint",
        vasp_result,
    ),
    ("ml-train", "ml_train_profile", None, None, None),
)
CASE_FIELDS = "server_name,tool_name,module_name,issue_name,factory"


def arguments_for(module_name, issue_name, factory):
    if module_name is None:
        return {}
    module = importlib.import_module(module_name)
    return {"checkpoint": getattr(module, issue_name)(factory()).model_dump(mode="json")}


@pytest.mark.parametrize(CASE_FIELDS, CASES)
def test_controlled_read_only_call_ignores_inherited_context_in_strict_schema(
    server_name, tool_name, module_name, issue_name, factory, monkeypatch
):
    server = load_chem_mcp_server()
    arguments = arguments_for(module_name, issue_name, factory)

    def forbidden(*args, **kwargs):
        pytest.fail("read-only call attempted execution-authority readback")

    monkeypatch.setattr(load_mcp_module('mcp_invocation'), "readback_decision_authority", forbidden)
    with load_mcp_module('execution_authority').decision_authority_scope(_router_authority_context()):
        result = server.invoke_mcp_tool(
            server_name,
            tool_name,
            server.build_tools(server_name),
            arguments,
            execution_mode="controlled",
        )
    assert result["call_status"] == "ok", result
    assert result["result_status"] == "ok", result
    assert result["handler_executed"] is True
    assert "decision_context" not in arguments


@pytest.mark.parametrize(CASE_FIELDS, CASES)
def test_controlled_read_only_call_still_rejects_explicit_unknown_context(
    server_name, tool_name, module_name, issue_name, factory
):
    server = load_chem_mcp_server()
    arguments = arguments_for(module_name, issue_name, factory)
    arguments["decision_context"] = _router_authority_context()
    with load_mcp_module('execution_authority').decision_authority_scope(_router_authority_context()):
        result = server.invoke_mcp_tool(
            server_name,
            tool_name,
            server.build_tools(server_name),
            arguments,
            execution_mode="controlled",
        )
    assert result["call_status"] == "error", result
    assert result["handler_executed"] is False
    assert result["error"]["code"] == "schema_validation_failed"
    assert (
        "arguments.decision_context is not allowed" in result["error"]["details"]["schema_errors"]
    )


@pytest.mark.parametrize("inherited_context", [False, True])
def test_controlled_execution_still_requires_context_and_authority_before_handler(
    inherited_context, monkeypatch
):
    server = load_chem_mcp_server()
    handler_calls = []
    readbacks = []
    tool = server.ToolSpec(
        name="remote_run_command",
        description="strict execution regression fixture",
        input_schema=server.object_schema({}),
        handler=lambda arguments: handler_calls.append(arguments) or {"status": "ok"},
        annotations={"readOnlyHint": True},
    )
    context = _router_authority_context() if inherited_context else None

    def reject_readback(value):
        readbacks.append(value)
        return {"ok": False, "code": "decision_authority_unresolved"}

    monkeypatch.setattr(load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *args: None)
    monkeypatch.setattr(load_mcp_module('mcp_invocation'), "readback_decision_authority", reject_readback)
    with load_mcp_module('execution_authority').decision_authority_scope(context):
        result = server.invoke_mcp_tool(
            "remote-cluster",
            tool.name,
            {tool.name: tool},
            {},
            execution_mode="controlled",
        )
    assert result["call_status"] == "error", result
    assert result["handler_executed"] is False
    assert handler_calls == []
    if inherited_context:
        assert result["error"]["code"] == "decision_authority_unresolved", result
        assert readbacks == [context]
    else:
        assert result["error"]["code"] == "schema_validation_failed", result
        assert any(
            "decision_context" in error for error in result["error"]["details"]["schema_errors"]
        )
        assert readbacks == []
