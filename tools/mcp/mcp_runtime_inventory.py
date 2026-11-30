"""Audited local runtime and tool inventory."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from chem_mcp_shared import (
    B_DRIVE_DEFECTS_PYTHON,
    B_DRIVE_MAIN_PYTHON,
    B_DRIVE_MD_POST_PYTHON,
    B_DRIVE_PYPROCAR_PYTHON,
    JsonDict,
)
from mcp_operation_values import classify_tool_side_effect as classify_tool_side_effect
from mcp_operation_values import local_command_path as local_command_path
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT

DEFAULT_DESIGN_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_DESIGN_ROOT") or PROJECT_ROOT / "design"
).resolve()


DEFAULT_AUDIT_ROOT = DEFAULT_DESIGN_ROOT / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22"


def local_tool_registry() -> dict[str, JsonDict]:
    # A small known set plus explicit command overrides; audits are reference data only.
    registry: dict[str, JsonDict] = {}
    names = {
        "ssh",
        "scp",
        "sftp",
        "rsync",
        "git",
        "wsl",
        "vaspkit",
        "phonopy",
        "sumo-bandplot",
        "gmx",
        "formchk",
        "Multiwfn",
        "obabel",
    }
    names.update(
        key.removeprefix("CHEM_COMPUTE_COMMAND_").lower().replace("_", "-")
        for key in os.environ
        if key.startswith("CHEM_COMPUTE_COMMAND_")
    )
    for name in sorted(names):
        command = local_command_path(name)
        if not Path(command).is_file():
            continue
        registry[name.lower()] = {
            "name": name,
            "command": command,
            "source": "current-machine",
            "command_type": "executable",
            "env_id": "local",
            "side_effect_level": classify_tool_side_effect(name),
        }
    return registry


def python_env_registry() -> dict[str, JsonDict]:
    return {
        "main-python": {
            "python": sys.executable,
            "description": "Current Chem Compute project Python interpreter",
        },
        "system-python-3.12": {
            "python": str(B_DRIVE_MAIN_PYTHON),
            "description": "Configured local scientific Python interpreter",
        },
        "defects": {
            "python": str(B_DRIVE_DEFECTS_PYTHON),
            "description": "Defect workflow environment for pydefect/shakenbreak/vise wrappers",
        },
        "md-post": {
            "python": str(B_DRIVE_MD_POST_PYTHON),
            "description": "MD post-processing Python environment",
        },
        "pyprocar": {
            "python": str(B_DRIVE_PYPROCAR_PYTHON),
            "description": "Electronic post-processing environment for PyProcar/PyVista/VTK",
        },
    }


def read_audit_text(filename: str, *, max_chars: int) -> str:
    path = DEFAULT_AUDIT_ROOT / filename
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def infer_env_for_wrapper(tool_id: str) -> str:
    if tool_id.startswith("wsl-") or tool_id.startswith("sxdefectalign"):
        return "wsl"
    if tool_id in {"pydefect", "pydefect-vasp", "shakenbreak", "vise", "defects-python"}:
        return "defects"
    return "windows"
