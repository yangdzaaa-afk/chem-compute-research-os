"""MCP server aliases and cached tool discovery without business handlers."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from threading import Lock
from typing import Any

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict
from mcp_identity import runtime_server_version as runtime_server_version
from mcp_profiles import MCP_DISCOVERY_DETAILS as MCP_DISCOVERY_DETAILS
from mcp_profiles import MCP_DISCOVERY_STAGE_TOOLS as MCP_DISCOVERY_STAGE_TOOLS
from mcp_profiles import SERVER_CHOICES as SERVER_CHOICES
from mcp_profiles import compute_tool_profile as compute_tool_profile
from mcp_results import canonical_mcp_error as canonical_mcp_error
from mcp_schemas import _mcp_discovery_detail as _mcp_discovery_detail
from mcp_schemas import mcp_tool_discovery_row as mcp_tool_discovery_row
from mcp_schemas import normalize_tool_call_name as normalize_tool_call_name


def compute_domain_servers() -> list[str]:
    return [server for server in SERVER_CHOICES if server != "compute"]


def normalize_compute_server_name(value: Any) -> str:
    # Accept the underscore spelling used by MCP tool names before removing
    # the optional router prefix and suffix.
    text = str(value or "").strip().replace("_", "-")
    if text.startswith("chem-"):
        text = text[len("chem-") :]
    if text.endswith("-mcp"):
        text = text[: -len("-mcp")]
    aliases = {
        "remote": "remote-cluster",
        "remote-cluster": "remote-cluster",
        "cluster": "remote-cluster",
        "slurm": "remote-cluster",
        "transfer": "remote-transfer",
        "remote-transfer": "remote-transfer",
        "compute": "compute",
    }
    return aliases.get(text, text)


def raw_compute_server_name(value: Any) -> str:
    text = str(value or "").strip()
    if text.startswith("chem-"):
        text = text[len("chem-") :]
    if text.endswith("-mcp"):
        text = text[: -len("-mcp")]
    return text.replace("_", "-")


def suggest_compute_server(server: str) -> str | None:
    if server in {"remote", "cluster", "slurm"}:
        return "remote-cluster"
    if server in {"gauss", "g16"}:
        return "gaussian"
    if server in {"xfer", "transfer"}:
        return "remote-transfer"
    for available in compute_domain_servers():
        if server and (server in available or available in server):
            return available
    return None


def chem_compute_list_servers(arguments: JsonDict) -> JsonDict:
    _ = arguments
    servers = compute_domain_servers()
    server_metadata = {
        server: {
            "access": "diagnostic_direct_server",
            "recommended_entrypoint": "chem-compute",
            "production_registration": False,
        }
        for server in servers
    }
    return {
        "contract_version": "chem.mcp.router.v1",
        "server_version": runtime_server_version(),
        "status": "ok",
        "servers": servers,
        "server_count": len(servers),
        "router_server": "chem-compute",
        "router_only": True,
        "server_metadata": server_metadata,
        "boundary": (
            "router is the normal entrypoint; direct domain servers are diagnostic-only "
            "and retain their original side-effect, authorization, and scientific-evidence boundaries"
        ),
        "can_promote_to_success": False,
    }


@dataclass(frozen=True)
class _MCPDiscoveryView:
    available_names: tuple[str, ...]
    tool_count: int = 0
    rows_json: str = "[]"
    schema_version: str | None = None


_MCP_DISCOVERY_CACHE_LOCK = Lock()


@lru_cache(maxsize=64)
def _mcp_discovery_view(
    server: str,
    mode: ExecutionMode,
    profile: str,
    stage: str | None,
    requested_tool: str | None,
    detail: str,
    catalog: Callable,
) -> _MCPDiscoveryView:
    available_tools = catalog(server)
    available_names = tuple(sorted(available_tools))
    selected_names = available_names
    canonical_tool = None
    if requested_tool is not None:
        canonical_tool = normalize_tool_call_name(server, requested_tool, available_tools)
        if canonical_tool not in available_tools:
            return _MCPDiscoveryView(available_names)
        selected_names = (canonical_tool,)
    if stage is not None:
        selected_names = tuple(
            name for name in selected_names if name in MCP_DISCOVERY_STAGE_TOOLS[stage]
        )
    rows = [
        mcp_tool_discovery_row(server, available_tools[name], mode=mode, detail=detail)
        for name in selected_names
    ]
    rows_json = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    # The discovery schema varies with execution mode and the exposed tool
    # profile. Project leases constrain invocation, not schema visibility.
    selection = json.dumps(
        [
            runtime_server_version(), server, profile, mode.value, canonical_tool, stage, detail,
            available_names,
        ]
    )
    schema_version = hashlib.sha256((selection + rows_json).encode()).hexdigest()
    return _MCPDiscoveryView(available_names, len(selected_names), rows_json, schema_version)


def chem_compute_list_tools(arguments: JsonDict, *, catalog: Callable) -> JsonDict:
    raw_server = raw_compute_server_name(arguments.get("server"))
    server = normalize_compute_server_name(arguments.get("server"))
    requested_tool = str(arguments.get("tool") or "").strip() or None
    stage = str(arguments.get("stage") or "").strip().lower() or None
    result: JsonDict = {
        "contract_version": "chem.mcp.discovery.v1",
        "status": "error",
        "requested_server": raw_server,
        "server": server,
        "server_alias_used": raw_server if raw_server and raw_server != server else None,
        "requested_tool": requested_tool,
        "tool_count": 0,
        "available_tool_count": 0,
        "tools": [],
        "execution_mode": None,
        "detail": None,
        "error": None,
        "can_promote_to_success": False,
    }
    try:
        execution_mode = normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        detail = _mcp_discovery_detail(arguments)
    except ValueError as exc:
        invalid_mode = "execution mode" in str(exc)
        result["error"] = canonical_mcp_error(
            code="invalid_execution_mode" if invalid_mode else "invalid_discovery_detail",
            message=str(exc),
            details=(
                {"allowed_modes": [item.value for item in ExecutionMode]}
                if invalid_mode else {"allowed_details": list(MCP_DISCOVERY_DETAILS)}
            ),
        )
        return result
    result.update(execution_mode=execution_mode.value, detail=detail)
    if stage is not None and stage not in MCP_DISCOVERY_STAGE_TOOLS:
        result["error"] = canonical_mcp_error(
            code="invalid_discovery_stage",
            message="The requested Chem Compute workflow stage is not available.",
            details={"allowed_stages": list(MCP_DISCOVERY_STAGE_TOOLS)},
        )
        return result
    if server not in SERVER_CHOICES:
        result["error"] = canonical_mcp_error(
            code="unknown_server",
            message="The requested Chem Compute MCP server is not available.",
            details={
                "suggested_server": suggest_compute_server(raw_server),
                "available_servers": ["chem-compute", *compute_domain_servers()],
            },
        )
        return result
    refresh = arguments.get("refresh") is True
    with _MCP_DISCOVERY_CACHE_LOCK:
        if refresh:
            _mcp_discovery_view.cache_clear()
        view = _mcp_discovery_view(
            server, execution_mode, compute_tool_profile(), stage, requested_tool, detail, catalog
        )
    result["available_tool_count"] = len(view.available_names)
    if view.schema_version is None:
        result["error"] = canonical_mcp_error(
            code="unknown_tool",
            message="The requested Chem Compute MCP tool is not available.",
            details={"canonical_tool": requested_tool, "available_tools": list(view.available_names)},
        )
        return result
    not_modified = not refresh and arguments.get("if_schema_version") == view.schema_version
    result.update(
        status="ok",
        tool_count=0 if not_modified else view.tool_count,
        tools=[] if not_modified else json.loads(view.rows_json),
        stage=stage,
        schema_version=view.schema_version,
        not_modified=not_modified,
        call_with="direct" if server == "compute" else "chem_compute_call_tool",
    )
    return result
