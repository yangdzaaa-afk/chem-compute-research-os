from __future__ import annotations

import json
from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec, local_command_path, object_schema, run_process

MAIN_PYTHON = r"D:\ProgramData\PyCharm\python\python3.12\python.exe"
PYTHON_SNIPPET = """
import importlib
mods = {}
for name in ["ase", "pymatgen"]:
    try:
        mod = importlib.import_module(name)
        mods[name] = {"available": True, "version": getattr(mod, "__version__", "unknown")}
    except Exception as exc:
        mods[name] = {"available": False, "error": type(exc).__name__ + ": " + str(exc)}
print(__import__("json").dumps(mods, ensure_ascii=False))
"""


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="structure_profile",
            description="Return available structure preparation commands and Python libraries.",
            input_schema=object_schema({}),
            handler=structure_profile,
        ),
        ToolSpec(
            name="structure_python_probe",
            description="Probe pymatgen and ASE import availability in the audited main Python environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=structure_python_probe,
        ),
        ToolSpec(
            name="structure_convert_with_ase",
            description="Convert a structure file using ASE read/write in the audited main Python environment.",
            input_schema=object_schema(
                {
                    "input_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "input_format": {"type": "string"},
                    "output_format": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["input_path", "output_path"],
            ),
            handler=structure_convert_with_ase,
        ),
        ToolSpec(
            name="structure_build_bulk_with_ase",
            description="Create a small bulk crystal file using ASE.",
            input_schema=object_schema(
                {
                    "symbol": {"type": "string"},
                    "crystalstructure": {"type": "string"},
                    "a": {"type": "number"},
                    "output_path": {"type": "string"},
                    "output_format": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["symbol", "output_path"],
            ),
            handler=structure_build_bulk_with_ase,
        ),
        ToolSpec(
            name="structure_run_atomsk",
            description="Run the audited atomsk wrapper with explicit arguments.",
            input_schema=object_schema(
                {
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                }
            ),
            handler=structure_run_atomsk,
        ),
        ToolSpec(
            name="structure_run_packmol",
            description="Run the audited packmol wrapper with optional stdin.",
            input_schema=object_schema(
                {
                    "args": {"type": "array", "items": {"type": "string"}},
                    "stdin_text": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                }
            ),
            handler=structure_run_packmol,
        ),
    ]


def structure_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "commands": {
            "atomsk": local_command_path("atomsk"),
            "packmol": local_command_path("packmol"),
            "ase": str(Path(MAIN_PYTHON).with_name("Scripts") / "ase.exe"),
        },
        "capabilities": [
            "ASE/pymatgen structure read-write",
            "ASE bulk fixture generation",
            "atomsk wrapper",
            "packmol wrapper",
        ],
    }


def structure_python_probe(arguments: JsonDict) -> JsonDict:
    result = run_process(
        command=[MAIN_PYTHON, "-c", PYTHON_SNIPPET],
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="python-structure-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="structure library import probe only",
    )
    if result["status"] == "completed":
        result["libraries"] = json.loads(result["stdout"])
    return result


def structure_convert_with_ase(arguments: JsonDict) -> JsonDict:
    code = """
from ase.io import read, write
import sys
input_path, output_path, input_format, output_format = sys.argv[1:5]
atoms = read(input_path, format=input_format or None)
write(output_path, atoms, format=output_format or None)
print(f"converted {len(atoms)} atoms")
"""
    input_format = str(arguments.get("input_format") or "")
    output_format = str(arguments.get("output_format") or "")
    return run_process(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(arguments["input_path"]),
            str(arguments["output_path"]),
            input_format,
            output_format,
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])],
        tool_id="ase-convert",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="ASE conversion result only",
    )


def structure_build_bulk_with_ase(arguments: JsonDict) -> JsonDict:
    code = """
from ase.build import bulk
from ase.io import write
import sys
symbol, crystalstructure, a_text, output_path, output_format = sys.argv[1:6]
atoms = bulk(symbol, crystalstructure or "fcc", a=float(a_text) if a_text else None)
write(output_path, atoms, format=output_format or None)
print(f"built {symbol} {crystalstructure or 'fcc'} atoms={len(atoms)}")
"""
    return run_process(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(arguments["symbol"]),
            str(arguments.get("crystalstructure") or "fcc"),
            str(arguments.get("a") or ""),
            str(arguments["output_path"]),
            str(arguments.get("output_format") or ""),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])],
        tool_id="ase-build-bulk",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="ASE structure generation result only",
    )


def structure_run_atomsk(arguments: JsonDict) -> JsonDict:
    return run_process(
        command=[
            local_command_path("atomsk"),
            *[str(arg) for arg in arguments.get("args") or ["--help"]],
        ],
        workdir=arguments.get("workdir"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="atomsk",
        env_id="windows-wrapper",
        side_effect_level="P2_local_science_tool",
        qualification_boundary="atomsk command result only",
    )


def structure_run_packmol(arguments: JsonDict) -> JsonDict:
    return run_process(
        command=[local_command_path("packmol"), *[str(arg) for arg in arguments.get("args") or []]],
        workdir=arguments.get("workdir"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="packmol",
        env_id="windows-wrapper",
        side_effect_level="P2_local_science_tool",
        stdin_text=arguments.get("stdin_text"),
        qualification_boundary="packmol command result only",
    )
