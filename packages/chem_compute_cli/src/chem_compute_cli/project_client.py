"""Call the installed MCP project facade without importing development tools."""

from __future__ import annotations

import json
import os
import platform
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


def resolve_manager_root(
    manager_root: Path | None = None,
    *,
    environ: dict[str, str] | None = None,
    platform_name: str | None = None,
    home: Path | None = None,
) -> Path:
    """Resolve the active manager without moving or creating a user's installation."""
    environment = os.environ if environ is None else environ
    explicit = manager_root if manager_root is not None else environment.get(
        "CHEM_COMPUTE_MANAGER_ROOT"
    )
    if explicit is not None and str(explicit).strip():
        return Path(explicit).expanduser().absolute()

    system = platform_name or platform.system()
    if home is None:
        home_value = (
            environment.get("USERPROFILE") or environment.get("HOME")
            if system == "Windows"
            else environment.get("HOME")
        )
        home = Path(home_value).expanduser() if home_value else Path.home()
    else:
        home = Path(home).expanduser()

    if system in {"Darwin", "macOS"}:
        default = home / "Library" / "Application Support" / "ChemCompute" / "manager"
    elif system == "Windows":
        app_data = environment.get("LOCALAPPDATA") or environment.get("APPDATA")
        base = Path(app_data).expanduser() if app_data else home / "AppData" / "Local"
        default = base / "ChemCompute" / "manager"
    else:
        xdg_data = environment.get("XDG_DATA_HOME")
        base = Path(xdg_data).expanduser() if xdg_data else home / ".local" / "share"
        default = base / "chem-compute" / "manager"

    legacy = home / ".local" / "share" / "chem-compute"
    if not default.exists() and (
        (legacy / "active-release.json").is_file() or (legacy / "launch_active.py").is_file()
    ):
        return legacy.absolute()
    return default.absolute()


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
    root = resolve_manager_root(manager_root)
    active_release = root / "active-release.json"
    try:
        state = json.loads(active_release.read_text(encoding="utf-8"))["current"]
    except FileNotFoundError as exc:
        raise ValueError(f"active_release_missing:{active_release}") from exc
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
