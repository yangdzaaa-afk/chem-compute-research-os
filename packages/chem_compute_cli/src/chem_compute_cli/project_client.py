"""Call the installed MCP project facade without importing development tools."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

CLIENT = r"""
import asyncio,json,sys
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    configuration=json.loads(sys.argv[1])
    request=json.loads(sys.stdin.read())
    parameters=StdioServerParameters(command=configuration["command"],args=configuration.get("args",[]),env=configuration.get("env"))
    async with stdio_client(parameters) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            result=await session.call_tool("chem_compute_project_"+request["action"],request["arguments"])
            if result.structuredContent is not None:
                print(json.dumps(result.structuredContent))
            else:
                print(json.dumps({"isError":result.isError,"content":[block.model_dump(mode="json") for block in result.content]}))
asyncio.run(main())
"""


def call_project_action(
    action: str, arguments: dict[str, Any], *, manager_root: Path | None = None
) -> dict[str, Any]:
    if action not in {
        "prepare",
        "submit",
        "status",
        "collect",
        "analyze",
        "tasks",
        "cancel",
        "reconcile",
        "recover",
        "batch",
        "workflow",
        "advance",
        "vasp_assess",
        "adopt",
        "route",
        "free_energy",
    }:
        raise ValueError("unsupported_project_action")
    root = manager_root or Path(
        os.environ.get("CHEM_COMPUTE_MANAGER_ROOT") or Path.home() / ".local/share/chem-compute"
    )
    state = json.loads((root / "active-release.json").read_text(encoding="utf-8"))["current"]
    python = Path(state["python"])
    launcher = root / "launch_active.py"
    if not python.is_file() or not launcher.is_file():
        raise ValueError("installed_project_runtime_missing")
    config = {
        "command": str(python),
        "args": ["-I", str(launcher), "--server", "compute"],
        "env": dict(os.environ),
    }
    result = subprocess.run(
        [str(python), "-I", "-c", CLIENT, json.dumps(config)],
        input=json.dumps({"action": action, "arguments": arguments}, allow_nan=False),
        capture_output=True,
        text=True,
        timeout=330,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("project_runtime_failed:" + result.stderr[-4000:])
    payload: dict[str, Any] = json.loads(result.stdout)
    return payload
