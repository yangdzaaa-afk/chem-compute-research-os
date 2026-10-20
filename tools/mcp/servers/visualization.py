from __future__ import annotations

import math
import tempfile
from pathlib import Path

from chem_mcp_shared import (
    B_DRIVE_MAIN_PYTHON,
    JsonDict,
    ToolSpec,
    local_command_path,
    object_schema,
    run_process,
)

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="visualization_profile",
            description="Return audited visualization and rendering helpers.",
            input_schema=object_schema({}),
            handler=visualization_profile,
        ),
        ToolSpec(
            name="visualization_render_structure_png",
            description="Render a simple structure preview PNG using ASE and matplotlib.",
            input_schema=object_schema(
                {
                    "input_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "input_format": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["input_path", "output_path"],
            ),
            handler=visualization_render_structure_png,
        ),
        ToolSpec(
            name="visualization_render_xy_plot",
            description="Render a small XY plot PNG using matplotlib.",
            input_schema=object_schema(
                {
                    "x": {"type": "array", "items": {"type": "number"}},
                    "y": {"type": "array", "items": {"type": "number"}},
                    "output_path": {"type": "string"},
                    "title": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["x", "y", "output_path"],
            ),
            handler=visualization_render_xy_plot,
        ),
        ToolSpec(
            name="visualization_vesta_entrypoint",
            description="Return or optionally launch the audited VESTA GUI wrapper.",
            input_schema=object_schema(
                {
                    "launch": {"type": "boolean"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 60},
                }
            ),
            handler=visualization_vesta_entrypoint,
        ),
    ]


def visualization_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "tools": {
            "vesta": local_command_path("vesta"),
            "matplotlib": "main-python",
            "ase": "main-python",
        },
    }


def visualization_render_structure_png(arguments: JsonDict) -> JsonDict:
    code = """
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ase.io import read
from ase.visualize.plot import plot_atoms
input_path, output_path, input_format = sys.argv[1:4]
atoms = read(input_path, format=input_format or None)
fig, ax = plt.subplots(figsize=(4, 4))
plot_atoms(atoms, ax, radii=0.35, rotation=("45x,30y,0z"))
ax.set_axis_off()
fig.tight_layout()
with open(output_path, "xb") as output:
    fig.savefig(output, format=Path(output_path).suffix.lstrip(".") or "png", dpi=150)
print(f"rendered atoms={len(atoms)}")
"""
    return run_process(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(arguments["input_path"]),
            str(arguments["output_path"]),
            str(arguments.get("input_format") or ""),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])],
        workdir=str(Path(str(arguments["output_path"])).resolve().parent),
        tool_id="ase-matplotlib-render",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="visual render file result only",
    )


def visualization_render_xy_plot(arguments: JsonDict) -> JsonDict:
    x, y = arguments["x"], arguments["y"]
    if (
        not isinstance(x, list)
        or not isinstance(y, list)
        or not x
        or len(x) != len(y)
        or len(x) > 100_000
        or any(
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
            for value in x + y
        )
    ):
        return {
            "status": "BLOCK",
            "blockers": ["finite_equal_nonempty_xy_arrays_required_max_100000"],
        }
    code = """
import json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
x = json.loads(sys.argv[1])
y = json.loads(sys.argv[2])
output_path = sys.argv[3]
title = sys.argv[4]
fig, ax = plt.subplots(figsize=(4, 3))
ax.plot(x, y, marker="o")
ax.set_title(title or "plot")
ax.set_xlabel("x")
ax.set_ylabel("y")
fig.tight_layout()
with open(output_path, "xb") as output:
    fig.savefig(output, format=Path(output_path).suffix.lstrip(".") or "png", dpi=150)
print(f"rendered points={len(x)}")
"""
    return run_process(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            __import__("json").dumps(arguments["x"]),
            __import__("json").dumps(arguments["y"]),
            str(arguments["output_path"]),
            str(arguments.get("title") or ""),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])],
        workdir=str(Path(str(arguments["output_path"])).resolve().parent),
        tool_id="matplotlib-xy-render",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="visual plot file result only",
    )


def visualization_vesta_entrypoint(arguments: JsonDict) -> JsonDict:
    command = local_command_path("vesta")
    if not arguments.get("launch", False):
        return {
            "status": "ok",
            "command": command,
            "launch": False,
            "note": "VESTA is a GUI wrapper; launch only on request.",
        }
    return run_process(
        command=[command, *[str(arg) for arg in arguments.get("args") or []]],
        workdir=str(arguments.get("workdir") or tempfile.gettempdir()),
        timeout_seconds=int(arguments.get("timeout_seconds") or 10),
        tool_id="vesta",
        env_id="windows-gui",
        side_effect_level="P2_local_gui_launch",
        qualification_boundary="VESTA GUI launch result only",
    )
