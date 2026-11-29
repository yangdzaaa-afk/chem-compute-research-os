"""SDK stdio lifecycle; dispatch and tool bindings are supplied by the host."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from chem_mcp_shared import JsonDict, ToolSpec
from mcp.server import InitializationOptions, NotificationOptions, Server
from mcp.server.stdio import stdio_server
from mcp_schemas import mcp_sdk_tool as mcp_sdk_tool
from project_background import recover_background_monitors

from mcp import types as mcp_types


async def run_sdk_mcp_server(
    server: str,
    tools: dict[str, ToolSpec],
    call_tool_handler: Callable,
    server_version: str,
) -> None:
    server_name = f"chem-{server}-mcp"
    app = Server(server_name)
    # Reattach active monitor registrations after an MCP process restart. The
    # registry is evidence-root scoped and workers remain read-only/bounded.
    recover_background_monitors()

    @app.list_tools()
    async def list_tools() -> list[mcp_types.Tool]:
        return [mcp_sdk_tool(server, tools[name]) for name in sorted(tools)]

    @app.call_tool(validate_input=False)
    async def call_tool(
        name: str, arguments: dict[str, Any] | None
    ) -> mcp_types.CallToolResult | JsonDict:
        return await call_tool_handler(app, server, tools, name, arguments)

    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name=server_name,
                server_version=server_version,
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )
