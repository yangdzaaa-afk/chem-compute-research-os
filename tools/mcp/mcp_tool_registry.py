"""Resolve each existing tool catalog on demand, without importing the startup host."""
from __future__ import annotations

from chem_mcp_shared import ToolSpec
from mcp_loader import load_server_module_tools
from mcp_profiles import DAILY_COMPUTE_TOOL_NAMES, SERVER_MODULES, compute_tool_profile


def build_tools(server: str) -> dict[str, ToolSpec]:
    if server == "compute":
        from mcp_router_catalog import compute_router_tools

        tools = {tool.name: tool for tool in compute_router_tools()}
        if compute_tool_profile() == "daily":
            tools = {name: tool for name, tool in tools.items() if name in DAILY_COMPUTE_TOOL_NAMES}
        return tools
    if server == "design-kb":
        from mcp_design_knowledge import design_kb_tools

        return {tool.name: tool for tool in design_kb_tools()}
    if server == "legacy-reuse":
        from mcp_legacy_reuse import legacy_reuse_tools

        return {tool.name: tool for tool in legacy_reuse_tools()}
    if server == "local-runtime":
        from mcp_local_runtime import local_runtime_tools

        return {tool.name: tool for tool in local_runtime_tools()}
    if server == "wsl-runtime":
        from mcp_wsl_runtime import wsl_runtime_tools

        return {tool.name: tool for tool in wsl_runtime_tools()}
    if server == "remote-cluster":
        from mcp_remote_operations import remote_cluster_tools

        return {tool.name: tool for tool in remote_cluster_tools()}
    if server == "remote-transfer":
        from mcp_transfer_catalog import remote_transfer_tools

        return {tool.name: tool for tool in remote_transfer_tools()}
    if server == "vaspkit-vtst":
        from mcp_vaspkit_tools import vaspkit_vtst_tools

        return {tool.name: tool for tool in vaspkit_vtst_tools()}
    if server in SERVER_MODULES:
        return {tool.name: tool for tool in load_server_module_tools(server)}
    raise ValueError(f"unknown server: {server}")
