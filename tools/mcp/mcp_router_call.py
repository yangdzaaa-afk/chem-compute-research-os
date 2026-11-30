"""Mode-aware domain dispatch and internal lifecycle delegation."""
from __future__ import annotations

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict
from execution_authority import (
    active_decision_authority_receipt,
    active_decision_context,
    authority_error,
    decision_authority_scope,
    execution_authority_required,
    internal_execution_scope,
    internal_execution_scope_active,
    readback_decision_authority,
)
from mcp_authority_runtime import (
    _authority_error_with_diagnostics as _authority_error_with_diagnostics,
)
from mcp_authority_runtime import _ensure_controlled_authority as _ensure_controlled_authority
from mcp_discovery import compute_domain_servers as compute_domain_servers
from mcp_discovery import normalize_compute_server_name as normalize_compute_server_name
from mcp_discovery import raw_compute_server_name as raw_compute_server_name
from mcp_discovery import suggest_compute_server as suggest_compute_server
from mcp_invocation import invoke_mcp_tool as invoke_mcp_tool
from mcp_results import canonical_mcp_error as canonical_mcp_error
from mcp_results import mcp_invocation_envelope as mcp_invocation_envelope
from mcp_schemas import normalize_tool_call_name as normalize_tool_call_name
from mcp_tool_registry import build_tools


def chem_compute_call_tool(arguments: JsonDict) -> JsonDict:
    raw_server = raw_compute_server_name(arguments.get("server"))
    server = normalize_compute_server_name(arguments.get("server"))
    raw_tool = str(arguments.get("tool") or "").strip()
    try:
        execution_mode = normalize_execution_mode(
            arguments.get("execution_mode"), default=configured_execution_mode()
        )
    except ValueError as exc:
        outcome = {
            "requested_tool": raw_tool,
            "canonical_tool": None,
            "compatibility_alias_used": False,
            "handler_executed": False,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="invalid_execution_mode",
                message=str(exc),
                details={"allowed_modes": [item.value for item in ExecutionMode]},
            ),
        }
        return mcp_invocation_envelope(
            outcome,
            server=server,
            requested_server=raw_server,
            server_alias_used=None,
            execution_mode=execution_mode.value if "execution_mode" in locals() else None,
        )
    if server not in compute_domain_servers():
        outcome: JsonDict = {
            "requested_tool": raw_tool,
            "canonical_tool": None,
            "compatibility_alias_used": False,
            "handler_executed": False,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="unknown_server",
                message="The requested Chem Compute MCP server is not available.",
                details={
                    "suggested_server": suggest_compute_server(raw_server),
                    "available_servers": compute_domain_servers(),
                },
            ),
        }
        return mcp_invocation_envelope(
            outcome,
            server=server,
            requested_server=raw_server,
            server_alias_used=raw_server if raw_server and raw_server != server else None,
            execution_mode=execution_mode.value,
        )
    tools = build_tools(server)
    effective_decision_context = arguments.get("decision_context")
    if effective_decision_context is None:
        effective_decision_context = active_decision_context()
    canonical_target_tool = normalize_tool_call_name(server, raw_tool, tools)
    # Internal delegation is carried by the process-local contextvar.  A
    # caller-supplied argument must never be able to forge this trust boundary.
    internal_scope = internal_execution_scope_active()
    authority_receipt = active_decision_authority_receipt()
    if (
        canonical_target_tool in tools
        and not internal_scope
        and execution_authority_required(
            server=server,
            tool=canonical_target_tool,
            arguments={
                **dict(arguments.get("arguments") or {}),
                "execution_mode": execution_mode.value,
            },
            mode=execution_mode,
        )
    ):
        _ensure_controlled_authority(execution_mode, effective_decision_context)
        if active_decision_context() != effective_decision_context or authority_receipt is None:
            authority_receipt = readback_decision_authority(effective_decision_context)
        error = _authority_error_with_diagnostics(
            authority_error(
                effective_decision_context,
                require_readback=True,
                readback=authority_receipt,
            )
        )
        if error is not None:
            outcome = {
                "requested_tool": raw_tool,
                "canonical_tool": canonical_target_tool,
                "compatibility_alias_used": raw_tool != canonical_target_tool,
                "handler_executed": False,
                "call_status": "error",
                "result_status": "failed",
                "payload": None,
                "error": error,
            }
            return mcp_invocation_envelope(
                outcome,
                server=server,
                requested_server=raw_server,
                server_alias_used=raw_server if raw_server and raw_server != server else None,
                execution_mode=execution_mode.value,
            )
    target_arguments = dict(arguments.get("arguments") or {})
    target_arguments.pop("decision_context", None)
    target_arguments.pop("execution_mode", None)
    execution_binding = arguments.get("execution_binding")
    scope = (
        internal_execution_scope()
        if internal_scope
        else decision_authority_scope(effective_decision_context, authority_receipt)
    )
    with scope:
        outcome = invoke_mcp_tool(
            server=server,
            requested_tool=raw_tool,
            tools=tools,
            arguments=target_arguments,
            execution_mode=execution_mode,
            execution_binding=execution_binding if isinstance(execution_binding, dict) else None,
        )
    return mcp_invocation_envelope(
        outcome,
        server=server,
        requested_server=raw_server,
        server_alias_used=raw_server if raw_server and raw_server != server else None,
        execution_mode=execution_mode.value,
    )


def lifecycle_delegate_tool(
    *,
    server: str,
    tool: str,
    arguments: JsonDict,
) -> JsonDict:
    delegated_arguments = dict(arguments)
    requested_mode = delegated_arguments.pop("execution_mode", None)
    mode = normalize_execution_mode(
        requested_mode,
        default=active_execution_mode() or configured_execution_mode(),
    )
    with internal_execution_scope():
        delegated = chem_compute_call_tool(
            {
                "server": server,
                "tool": tool,
                "arguments": delegated_arguments,
                "execution_mode": mode.value,
            }
        )
    return {
        "server": delegated.get("server", server),
        "tool": delegated.get("canonical_tool") or tool,
        "requested_tool": delegated.get("requested_tool", tool),
        "canonical_tool": delegated.get("canonical_tool"),
        "call_status": delegated.get("call_status"),
        "result_status": delegated.get("result_status"),
        "error": delegated.get("error"),
        "result": delegated.get("result"),
    }
