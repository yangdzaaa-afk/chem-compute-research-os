"""Cross-platform relocated MCP install/activation/readback acceptance."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def smoke(base: Path):
    from mcp.client.stdio import stdio_client

    from mcp import ClientSession, StdioServerParameters

    if base.exists():
        raise ValueError("smoke_destination_must_be_new")
    base.mkdir(parents=True)
    installer = load("portable_installer_smoke", ROOT / "tools/mcp/install_portable_mcp.py")
    manager = load("portable_manager_smoke", ROOT / "tools/mcp/manage_portable_mcp.py")
    codex_install = load("codex_install_smoke", ROOT / "tools/codex_install.py")
    original = installer.install(base / "original")
    moved = base / "relocated source snapshot"
    original.rename(moved)
    second = installer.install(base / "second")
    verification = codex_install.verify_install(second)
    assert verification["status"] == "verified", verification
    assert verification["integrity_verified"] is True
    assert verification["manifest_integrity_verified"] is True
    assert verification["installed_integrity_verified"] is True
    assert verification["runtime_imports_verified"] is True
    assert verification["runtime_handshake_verified"] is False
    assert verification["runtime_handshake_status"] == "not_checked"

    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("CHEM_")
        and key not in {"PYTHONPATH", "XDG_DATA_HOME", "LOCALAPPDATA", "APPDATA"}
    }
    home = base / "temporary-home"
    home.mkdir()
    env["HOME"] = str(home)
    if os.name == "nt":
        env["USERPROFILE"] = str(home)
        env["LOCALAPPDATA"] = str(home / "AppData" / "Local")
    elif sys.platform.startswith("linux"):
        env["XDG_DATA_HOME"] = str(home / ".local" / "share")

    installed_client = load(
        "installed_project_client_smoke",
        moved / "packages" / "chem_compute_cli" / "src" / "chem_compute_cli" / "project_client.py",
    )
    runtime = installed_client.resolve_manager_root(environ=env, home=home)
    manager.activate(runtime, moved, Path(sys.executable))
    manager.activate(runtime, second, Path(sys.executable))
    manager.rollback(runtime)
    project = base / "project"
    project.mkdir()
    evidence = base / "evidence"
    evidence.mkdir()
    env["CHEM_COMPUTE_EVIDENCE_ROOT"] = str(evidence)
    env["CHEM_COMPUTE_PROJECT_ROOT"] = str(project)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", str(runtime / "launch_active.py"), "--server", "compute"],
        env=env,
        cwd=str(project),
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        init = await session.initialize()
        tools = await session.list_tools()
        names = [tool.name for tool in tools.tools]
        assert "chem_compute_project_cancel" in names
        assert "chem_compute_project_tasks" in names
        outcome = await session.call_tool(
            "chem_compute_project_tasks", {"project_root": str(project)}
        )
        assert not outcome.isError
    request = base / "tasks-request.json"
    request.write_text(json.dumps({"project_root": str(project)}), encoding="utf-8")
    cli = subprocess.run(
        [
            sys.executable,
            "-I",
            str(runtime / "launch_active.py"),
            "--cli",
            "project",
            "tasks",
            "--request",
            str(request),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert cli.returncode == 0, cli.stderr
    cli_result = json.loads(cli.stdout)
    assert cli_result.get("status") == "ok" or not cli_result.get("isError", True)
    receipt = {
        "status": "ok",
        "platform": sys.platform,
        "python": sys.version,
        "relocated_release": str(moved),
        "runtime": str(runtime),
        "server_version": init.serverInfo.version,
        "tool_count": len(names),
        "codex_verify": verification,
        "runtime_handshake": {
            "initialize_verified": True,
            "list_tools_verified": True,
            "tool_count": len(names),
        },
        "tasks_result": [block.model_dump(mode="json") for block in outcome.content],
        "installed_cli": cli_result,
        "diagnosis": manager.diagnose(moved, Path(sys.executable)),
    }
    (base / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {"receipt": str(base / "receipt.json"), "status": "ok", "tool_count": len(names)}
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(smoke(args.output))
