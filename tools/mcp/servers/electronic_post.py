from __future__ import annotations

import json
from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec, local_command_path, object_schema, run_process

MAIN_PYTHON = r"D:\ProgramData\PyCharm\python\python3.12\python.exe"
MAIN_SCRIPTS = Path(r"D:\ProgramData\PyCharm\python\python3.12\Scripts")


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="electronic_post_profile",
            description="Return audited electronic post-processing tools.",
            input_schema=object_schema({}),
            handler=electronic_post_profile,
        ),
        ToolSpec(
            name="electronic_post_python_probe",
            description="Probe electronic post-processing Python libraries in main Python.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=electronic_post_python_probe,
        ),
        ToolSpec(
            name="electronic_run_tool",
            description="Run bader, critic2, lobster, Multiwfn, sumo, phonopy, ifermi, or BoltzTraP2 wrappers.",
            input_schema=object_schema(
                {
                    "tool_id": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "stdin_text": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["tool_id"],
            ),
            handler=electronic_run_tool,
        ),
    ]


def electronic_post_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "tools": {
            "bader": local_command_path("bader"),
            "critic2": local_command_path("critic2"),
            "lobster": local_command_path("lobster"),
            "Multiwfn": local_command_path("Multiwfn"),
            "sumo-bandplot": str(MAIN_SCRIPTS / "sumo-bandplot.exe"),
            "phonopy": str(MAIN_SCRIPTS / "phonopy.exe"),
            "wsl-ifermi": local_command_path("wsl-ifermi"),
            "wsl-boltztrap2": local_command_path("wsl-boltztrap2"),
        },
    }


def electronic_post_python_probe(arguments: JsonDict) -> JsonDict:
    code = """
import importlib, json
mods = {}
for name in ["phonopy", "sumo", "pyprocar", "pymatgen"]:
    try:
        mod = importlib.import_module(name)
        mods[name] = {"available": True, "version": getattr(mod, "__version__", "unknown")}
    except Exception as exc:
        mods[name] = {"available": False, "error": type(exc).__name__ + ": " + str(exc)}
print(json.dumps(mods, ensure_ascii=False))
"""
    result = run_process(
        command=[MAIN_PYTHON, "-c", code],
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="electronic-python-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="electronic post-processing import probe only",
    )
    if result["status"] == "completed":
        result["libraries"] = json.loads(result["stdout"])
    return result


def electronic_run_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"])
    allowed = {
        "bader": local_command_path("bader"),
        "critic2": local_command_path("critic2"),
        "lobster": local_command_path("lobster"),
        "Multiwfn": local_command_path("Multiwfn"),
        "multiwfn": local_command_path("Multiwfn"),
        "sumo-bandplot": str(MAIN_SCRIPTS / "sumo-bandplot.exe"),
        "phonopy": str(MAIN_SCRIPTS / "phonopy.exe"),
        "wsl-ifermi": local_command_path("wsl-ifermi"),
        "wsl-boltztrap2": local_command_path("wsl-boltztrap2"),
    }
    key = tool_id if tool_id in allowed else tool_id.lower()
    if key not in allowed:
        raise ValueError(f"unsupported electronic post-processing tool: {tool_id}")
    return run_process(
        command=[allowed[key], *[str(arg) for arg in arguments.get("args") or []]],
        workdir=arguments.get("workdir"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=tool_id,
        env_id="electronic-post",
        side_effect_level="P2_local_science_tool",
        stdin_text=arguments.get("stdin_text"),
        qualification_boundary="electronic post-processing command result only",
    )
