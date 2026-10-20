from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import B_DRIVE_MAIN_PYTHON, JsonDict, ToolSpec, object_schema, run_process

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="notebook_experiment_profile",
            description="Return notebook execution/export libraries available locally.",
            input_schema=object_schema({}),
            handler=notebook_experiment_profile,
        ),
        ToolSpec(
            name="notebook_create_minimal",
            description="Create a minimal notebook with one code cell.",
            input_schema=object_schema(
                {"output_path": {"type": "string"}, "code": {"type": "string"}},
                required=["output_path"],
            ),
            handler=notebook_create_minimal,
        ),
        ToolSpec(
            name="notebook_execute",
            description="Execute a notebook with nbclient.",
            input_schema=object_schema(
                {
                    "input_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["input_path", "output_path"],
            ),
            handler=notebook_execute,
        ),
        ToolSpec(
            name="notebook_export_html",
            description="Export a notebook to HTML with nbconvert.",
            input_schema=object_schema(
                {"input_path": {"type": "string"}, "output_path": {"type": "string"}},
                required=["input_path", "output_path"],
            ),
            handler=notebook_export_html,
        ),
        ToolSpec(
            name="notebook_clean_outputs",
            description="Remove cell outputs and execution counts from a notebook.",
            input_schema=object_schema(
                {"input_path": {"type": "string"}, "output_path": {"type": "string"}},
                required=["input_path", "output_path"],
            ),
            handler=notebook_clean_outputs,
        ),
    ]


def notebook_experiment_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "libraries": {
            "nbformat": "main-python",
            "nbclient": "main-python",
            "nbconvert": "main-python",
            "ipykernel": "main-python",
        },
    }


def notebook_create_minimal(arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).absolute()
    code = str(arguments.get("code") or "print('chem-notebook-ok')")
    script = """
import sys
import nbformat as nbf
output_path, code = sys.argv[1:3]
nb = nbf.v4.new_notebook()
nb.cells.append(nbf.v4.new_code_cell(code))
nbf.write(nb, output_path)
print(output_path)
"""
    return run_process(
        command=[MAIN_PYTHON, "-c", script, str(output_path), code],
        workdir=str(output_path.parent),
        timeout_seconds=60,
        expected_outputs=[str(output_path)],
        tool_id="nbformat-create",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="notebook creation result only",
    )


def notebook_execute(arguments: JsonDict) -> JsonDict:
    input_path = Path(str(arguments["input_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    script = """
import asyncio
import sys
import nbformat
from nbclient import NotebookClient
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
input_path, output_path = sys.argv[1:3]
nb = nbformat.read(input_path, as_version=4)
client = NotebookClient(nb, timeout=60, kernel_name="python3")
client.execute()
nbformat.write(nb, output_path)
print(output_path)
"""
    return run_process(
        command=[MAIN_PYTHON, "-c", script, str(input_path), str(output_path)],
        workdir=str(output_path.parent),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(output_path)],
        tool_id="nbclient-execute",
        env_id="main-python",
        side_effect_level="P2_local_kernel_execution",
        qualification_boundary="notebook execution result only",
    )


def notebook_export_html(arguments: JsonDict) -> JsonDict:
    input_path = Path(str(arguments["input_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    script = """
import sys
import nbformat
from nbconvert import HTMLExporter
input_path, output_path = sys.argv[1:3]
nb = nbformat.read(input_path, as_version=4)
body, _resources = HTMLExporter().from_notebook_node(nb)
open(output_path, "x", encoding="utf-8").write(body)
print(output_path)
"""
    return run_process(
        command=[MAIN_PYTHON, "-c", script, str(input_path), str(output_path)],
        workdir=str(output_path.parent),
        timeout_seconds=120,
        expected_outputs=[str(output_path)],
        tool_id="nbconvert-html",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="notebook HTML export result only",
    )


def notebook_clean_outputs(arguments: JsonDict) -> JsonDict:
    input_path = Path(str(arguments["input_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    nb = json.loads(input_path.read_text(encoding="utf-8"))
    for cell in nb.get("cells", []):
        cell["outputs"] = []
        cell["execution_count"] = None
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_new_text(output_path, json.dumps(nb, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"status": "ok", "output_path": str(output_path), "cell_count": len(nb.get("cells", []))}
