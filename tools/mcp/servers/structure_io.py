"""Optional ASE, atomsk and packmol structure conversion and bulk generation."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from chem_mcp_shared import B_DRIVE_MAIN_PYTHON, JsonDict, local_command_path

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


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


def structure_python_probe(arguments: JsonDict, *, process_executor) -> JsonDict:
    result = process_executor(
        command=[MAIN_PYTHON, "-c", PYTHON_SNIPPET],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="python-structure-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="structure library import probe only",
    )
    if result["status"] == "completed":
        result["libraries"] = json.loads(result["stdout"])
    return result


_ASE_EXCLUSIVE_WRITE = """
import os, tempfile
from pathlib import Path
from ase.io import write as _ase_write
def write(filename, atoms, **kwargs):
    destination = Path(filename).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(str(destination))
    with tempfile.TemporaryDirectory(prefix=".ase-new-", dir=destination.parent) as staging:
        staged = Path(staging) / destination.name
        _ase_write(str(staged), atoms, **kwargs)
        os.link(staged, destination)
"""


def structure_convert_with_ase(arguments: JsonDict, *, process_executor) -> JsonDict:
    if arguments.get("append_input_paths") and "frame" in arguments:
        raise ValueError("trajectory_append_and_single_frame_are_mutually_exclusive")
    code = (
        _ASE_EXCLUSIVE_WRITE
        + """
from ase.io import iread, read
import sys
input_path, output_path, input_format, output_format, frame = sys.argv[1:6]
append_paths = sys.argv[6:]
if append_paths:
    atoms = []
    identity = None
    for source in [input_path, *append_paths]:
        for snapshot in iread(source, index=":", format=input_format or None):
            signature = (tuple(snapshot.numbers), tuple(snapshot.pbc))
            if identity is not None and identity != signature:
                raise ValueError("trajectory_atoms_or_periodicity_changed")
            identity = signature
            atoms.append(snapshot)
            if len(atoms) > 10000:
                raise ValueError("trajectory_frame_limit_exceeded")
    if not atoms:
        raise ValueError("trajectory_has_no_frames")
else:
    atoms = read(input_path, format=input_format or None, index=int(frame) if frame else None)
write(output_path, atoms, format=output_format or None)
print(f"converted {len(atoms)} frames" if append_paths else f"converted {len(atoms)} atoms")
"""
    )
    input_format = str(arguments.get("input_format") or "")
    output_format = str(arguments.get("output_format") or "")
    workdir = str(Path(str(arguments["output_path"])).absolute().parent)
    return process_executor(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(arguments["input_path"]),
            str(arguments["output_path"]),
            input_format,
            output_format,
            str(arguments["frame"]) if "frame" in arguments else "",
            *arguments.get("append_input_paths", []),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])],
        workdir=workdir,
        tool_id="ase-convert",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="ASE conversion result only",
    )


def structure_build_bulk_with_ase(arguments: JsonDict, *, process_executor) -> JsonDict:
    code = (
        _ASE_EXCLUSIVE_WRITE
        + """
from ase.build import bulk
import sys
symbol, crystalstructure, a_text, output_path, output_format = sys.argv[1:6]
atoms = bulk(symbol, crystalstructure or "fcc", a=float(a_text) if a_text else None)
write(output_path, atoms, format=output_format or None)
print(f"built {symbol} {crystalstructure or 'fcc'} atoms={len(atoms)}")
"""
    )
    workdir = str(Path(str(arguments["output_path"])).absolute().parent)
    return process_executor(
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
        workdir=workdir,
        tool_id="ase-build-bulk",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="ASE structure generation result only",
    )


def structure_run_atomsk(arguments: JsonDict, *, process_executor) -> JsonDict:
    return process_executor(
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


def structure_run_packmol(arguments: JsonDict, *, process_executor) -> JsonDict:
    args = [str(arg) for arg in arguments.get("args") or []]
    stdin_path = None
    if len(args) == 2 and args[0] in {"-i", "--input"}:
        stdin_path = args[1]
        args = []
    return process_executor(
        command=[packmol_binary_path(), *args],
        workdir=arguments.get("workdir"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="packmol",
        env_id="windows-wrapper",
        side_effect_level="P2_local_science_tool",
        stdin_text=arguments.get("stdin_text"),
        stdin_path=stdin_path,
        qualification_boundary="packmol command result only",
    )


def packmol_binary_path() -> str:
    try:
        from packmol.cli import get_binary_path

        return str(get_binary_path())
    except (ImportError, FileNotFoundError):
        return local_command_path("packmol")
