"""Portable domain adapter loading while preserving production type identity."""
from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from chem_mcp_shared import JsonDict, ToolHandler, ToolSpec
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from mcp_paths import RUNTIME_ROOT as RUNTIME_ROOT
from mcp_profiles import SERVER_MODULES as SERVER_MODULES

_REMOTE_CLUSTER_HANDLERS: Any | None = None


VASP_REMOTE_CLUSTER_PROXY_TOOLS = {
    "classify_vasp_campaign",
    "classify_vasp_campaign_dag",
    "monitor_vasp_campaign_readonly",
    "preflight_vasp_submission_strategy",
    "remote_submit_canonical_vasp_task",
    "submit_canonical_vasp_task",
    "vasp_compute_task_audit",
    "vasp_task_family_check",
    "vasp_task_readiness_audit",
    "vasp_validate_input_set",
    "vasp_materialize_input_bundle",
}


def load_server_module_tools(server: str) -> list[ToolSpec]:
    return list(load_server_module(server).tools())


def load_server_module(server: str) -> Any:
    module_name = SERVER_MODULES.get(server, server.replace("-", "_"))
    module_path = first_existing_path(
        [
            RUNTIME_ROOT / "servers" / f"{module_name}.py",
            PROJECT_ROOT / "tools" / "mcp" / "servers" / f"{module_name}.py",
        ]
    )
    shared_path = first_existing_path(
        [
            RUNTIME_ROOT / "chem_mcp_shared.py",
            PROJECT_ROOT / "tools" / "mcp" / "chem_mcp_shared.py",
        ]
    )
    if "chem_mcp_shared" not in sys.modules:
        shared_spec = importlib.util.spec_from_file_location("chem_mcp_shared", shared_path)
        if shared_spec is None or shared_spec.loader is None:
            raise RuntimeError(f"cannot load shared MCP module from {shared_path}")
        shared_module = importlib.util.module_from_spec(shared_spec)
        sys.modules[shared_spec.name] = shared_module
        shared_spec.loader.exec_module(shared_module)
    invalidate_domain_module_cache(server)
    spec = importlib.util.spec_from_file_location(f"chem_compute_mcp_{module_name}", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load MCP server module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def invalidate_domain_module_cache(server: str) -> None:
    # Only drop the MCP server wrapper modules. Evicting the domain packages
    # (chem_compute_vasp / chem_compute_gaussian) would create a second copy of
    # every class, so objects built before the reload fail identity/isinstance
    # checks against the new classes.
    prefixes = ["chem_compute_mcp_"]
    if server == "remote-cluster":
        prefixes.extend(["servers.remote_cluster", "chem_compute_mcp_remote_cluster"])
    for name in list(sys.modules):
        if any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes):
            sys.modules.pop(name, None)


def vasp_remote_cluster_proxy_tools() -> list[ToolSpec]:
    specs = {
        tool.name: tool
        for tool in load_server_module_tools("vasp")
        if tool.name in VASP_REMOTE_CLUSTER_PROXY_TOOLS
    }
    if "submit_canonical_vasp_task" in specs:
        specs["remote_submit_canonical_vasp_task"] = specs["submit_canonical_vasp_task"]
    missing = VASP_REMOTE_CLUSTER_PROXY_TOOLS - set(specs)
    if missing:
        raise RuntimeError(f"missing VASP proxy tool specs: {sorted(missing)}")
    return [
        ToolSpec(
            name=name,
            description=(
                "Compatibility entry exposed by chem-remote-cluster for stable remote "
                f"VASP orchestration discovery; delegates to chem-vasp. {specs[name].description}"
            ),
            input_schema=specs[name].input_schema,
            handler=specs[name].handler,
            output_schema=specs[name].output_schema,
            annotations=specs[name].annotations,
            examples=specs[name].examples,
        )
        for name in sorted(VASP_REMOTE_CLUSTER_PROXY_TOOLS)
    ]


def get_remote_cluster_handlers() -> Any:
    global _REMOTE_CLUSTER_HANDLERS
    _REMOTE_CLUSTER_HANDLERS = load_server_module("remote-cluster")
    return _REMOTE_CLUSTER_HANDLERS


def remote_cluster_tool_handler(name: str) -> ToolHandler:
    def _handler(arguments: JsonDict) -> Any:
        return getattr(get_remote_cluster_handlers(), name)(arguments)

    return _handler


def first_existing_path(paths: Iterable[Path]) -> Path:
    for path in paths:
        if path.exists():
            return path
    rendered = ", ".join(str(path) for path in paths)
    raise FileNotFoundError(f"none of the expected runtime files exist: {rendered}")
