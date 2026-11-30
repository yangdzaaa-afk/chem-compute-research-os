"""Local tool inventory and explicitly selected process execution."""
from __future__ import annotations

import json
from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec
from mcp_operation_values import optional_string as optional_string
from mcp_process import run_process
from mcp_runtime_inventory import local_tool_registry as local_tool_registry
from mcp_runtime_inventory import python_env_registry as python_env_registry
from mcp_support_catalog import local_runtime_tools as catalog_local_runtime_tools


def local_runtime_tools() -> list[ToolSpec]:
    return catalog_local_runtime_tools({
        'local_get_tool': local_get_tool,
        'local_list_tools': local_list_tools,
        'local_run_python_env': local_run_python_env,
        'local_run_tool': local_run_tool,
        'python_env_registry': python_env_registry,
    })


def local_list_tools(arguments: JsonDict) -> JsonDict:
    registry = local_tool_registry()
    filter_text = optional_string(arguments.get("filter"))
    tools = []
    for tool_id, entry in sorted(registry.items()):
        rendered = json.dumps(entry, ensure_ascii=False).lower()
        if (
            filter_text
            and filter_text.lower() not in rendered
            and filter_text.lower() not in tool_id
        ):
            continue
        tools.append({"tool_id": tool_id, **entry})
    return {"status": "ok", "tools": tools}


def local_get_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"])
    registry = local_tool_registry()
    if tool_id not in registry:
        return {"status": "not_found", "tool_id": tool_id, "known_tool_count": len(registry)}
    return {"status": "ok", "tool_id": tool_id, **registry[tool_id]}


def local_run_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"])
    registry = local_tool_registry()
    if tool_id not in registry:
        raise ValueError(f"unknown registered local tool: {tool_id}")
    entry = registry[tool_id]
    command = Path(str(entry["command"]))
    if not command.exists() and not str(entry["command"]):
        raise ValueError(f"tool has no resolved command path: {tool_id}")
    args = [str(arg) for arg in arguments.get("args") or []]
    return run_process(
        command=[str(command), *args],
        workdir=optional_string(arguments.get("workdir")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=tool_id,
        env_id=str(entry.get("env_id") or "local"),
        side_effect_level=str(entry.get("side_effect_level") or "P1_local_process"),
    )


def local_run_python_env(arguments: JsonDict) -> JsonDict:
    env_id = str(arguments["env_id"])
    registry = python_env_registry()
    if env_id not in registry:
        raise ValueError(f"unknown python env: {env_id}")
    python_path = Path(str(registry[env_id]["python"]))
    if not python_path.exists():
        raise ValueError(f"python env executable does not exist: {python_path}")
    code = optional_string(arguments.get("code"))
    script = optional_string(arguments.get("script"))
    module = optional_string(arguments.get("module"))
    selected = [value for value in [code, script, module] if value]
    if len(selected) != 1:
        raise ValueError("provide exactly one of code, script, or module")
    tail_args = [str(arg) for arg in arguments.get("args") or []]
    if code:
        command = [str(python_path), "-c", code, *tail_args]
    elif module:
        command = [str(python_path), "-m", module, *tail_args]
    else:
        command = [str(python_path), str(script), *tail_args]
    return run_process(
        command=command,
        workdir=optional_string(arguments.get("workdir")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="python",
        env_id=env_id,
        side_effect_level="P1_local_process",
    )
