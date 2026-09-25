from __future__ import annotations

import json
import tempfile

from chem_mcp_shared import (
    B_DRIVE_DEFECTS_PYTHON,
    JsonDict,
    ToolSpec,
    local_command_path,
    object_schema,
    run_process,
)

DEFECTS_PYTHON = str(B_DRIVE_DEFECTS_PYTHON)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="defect_profile",
            description="Return audited defect workflow tools and wrappers.",
            input_schema=object_schema({}),
            handler=defect_profile,
        ),
        ToolSpec(
            name="defect_python_probe",
            description="Probe pydefect, shakenbreak, vise, and pymatgen imports in the defects environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=defect_python_probe,
        ),
        ToolSpec(
            name="defect_run_tool",
            description="Run an audited defect wrapper with explicit arguments.",
            input_schema=object_schema(
                {
                    "tool_id": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["tool_id"],
            ),
            handler=defect_run_tool,
        ),
        ToolSpec(
            name="defect_run_sxdefectalign",
            description="Run sxdefectalign or sxdefectalign2d wrapper.",
            input_schema=object_schema(
                {
                    "mode": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                }
            ),
            handler=defect_run_sxdefectalign,
        ),
    ]


def defect_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": DEFECTS_PYTHON,
        "wrappers": {
            "pydefect": local_command_path("pydefect"),
            "shakenbreak": local_command_path("shakenbreak"),
            "vise": local_command_path("vise"),
            "sxdefectalign": local_command_path("sxdefectalign"),
            "sxdefectalign2d": local_command_path("sxdefectalign2d"),
        },
    }


def defect_python_probe(arguments: JsonDict) -> JsonDict:
    code = """
import importlib, json
mods = {}
for name in ["pymatgen", "pydefect", "shakenbreak", "vise"]:
    try:
        mod = importlib.import_module(name)
        mods[name] = {"available": True, "version": getattr(mod, "__version__", "unknown")}
    except Exception as exc:
        mods[name] = {"available": False, "error": type(exc).__name__ + ": " + str(exc)}
print(json.dumps(mods, ensure_ascii=False))
"""
    result = run_process(
        command=[DEFECTS_PYTHON, "-c", code],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="defects-python-probe",
        env_id="defects",
        side_effect_level="P1_local_process",
        qualification_boundary="defect environment import probe only",
    )
    if result["status"] == "completed":
        result["libraries"] = json.loads(result["stdout"])
    return result


def defect_run_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"]).lower()
    allowed = {"pydefect", "shakenbreak", "vise", "defects-python"}
    if tool_id not in allowed:
        raise ValueError(f"unsupported defect tool: {tool_id}")
    return run_process(
        command=[local_command_path(tool_id), *[str(arg) for arg in arguments.get("args") or []]],
        workdir=str(arguments.get("workdir") or tempfile.gettempdir()),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=tool_id,
        env_id="defects",
        side_effect_level="P2_local_science_tool",
        qualification_boundary="defect wrapper command result only",
    )


def defect_run_sxdefectalign(arguments: JsonDict) -> JsonDict:
    mode = str(arguments.get("mode") or "sxdefectalign").lower()
    if mode not in {"sxdefectalign", "sxdefectalign2d"}:
        raise ValueError("mode must be sxdefectalign or sxdefectalign2d")
    return run_process(
        command=[local_command_path(mode), *[str(arg) for arg in arguments.get("args") or []]],
        workdir=str(arguments.get("workdir") or tempfile.gettempdir()),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=mode,
        env_id="wsl-wrapper",
        side_effect_level="P2_local_science_tool",
        qualification_boundary="sxdefectalign command result only",
    )
