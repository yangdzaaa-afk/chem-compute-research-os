from __future__ import annotations

import html
import json
import tempfile
from pathlib import Path

from chem_compute_core.file_output import write_new_text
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
            name="report_render_profile",
            description="Return report rendering tools available locally.",
            input_schema=object_schema({}),
            handler=report_render_profile,
        ),
        ToolSpec(
            name="report_render_markdown_to_html",
            description="Render a small Markdown file to HTML using markdown-it-py.",
            input_schema=object_schema(
                {"input_path": {"type": "string"}, "output_path": {"type": "string"}},
                required=["input_path", "output_path"],
            ),
            handler=report_render_markdown_to_html,
        ),
        ToolSpec(
            name="report_render_latex_smoke",
            description="Compile a minimal LaTeX document with pdflatex as a local availability smoke.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=report_render_latex_smoke,
        ),
        ToolSpec(
            name="report_render_pdf_smoke",
            description="Create a one-page PDF using reportlab.",
            input_schema=object_schema(
                {"output_path": {"type": "string"}, "title": {"type": "string"}},
                required=["output_path"],
            ),
            handler=report_render_pdf_smoke,
        ),
        ToolSpec(
            name="report_render_bundle_manifest",
            description="Create a report bundle manifest for generated files.",
            input_schema=object_schema(
                {
                    "output_path": {"type": "string"},
                    "files": {"type": "array", "items": {"type": "string"}},
                },
                required=["output_path", "files"],
            ),
            handler=report_render_bundle_manifest,
        ),
    ]


def report_render_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "commands": {
            "pdflatex": local_command_path("pdflatex"),
            "xelatex": local_command_path("xelatex"),
        },
        "libraries": {"markdown-it-py": "main-python", "reportlab": "main-python"},
    }


def report_render_markdown_to_html(arguments: JsonDict) -> JsonDict:
    input_path = Path(str(arguments["input_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    code = """
import sys
from markdown_it import MarkdownIt
input_path, output_path = sys.argv[1:3]
text = open(input_path, encoding="utf-8").read()
body = MarkdownIt().render(text)
open(output_path, "x", encoding="utf-8").write("<!doctype html><html><body>" + body + "</body></html>")
print(output_path)
"""
    return run_process(
        command=[MAIN_PYTHON, "-c", code, str(input_path), str(output_path)],
        workdir=str(output_path.parent),
        timeout_seconds=120,
        expected_outputs=[str(output_path)],
        tool_id="markdown-it-py",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="Markdown-to-HTML render result only",
    )


def report_render_latex_smoke(arguments: JsonDict) -> JsonDict:
    workdir = Path(tempfile.mkdtemp(prefix="chem-report-latex-"))
    tex_path = workdir / "smoke.tex"
    pdf_path = workdir / "smoke.pdf"
    write_new_text(
        tex_path,
        r"\documentclass{article}\begin{document}Chem Compute LaTeX smoke.\end{document}",
        encoding="utf-8",
    )
    result = run_process(
        command=[
            local_command_path("pdflatex"),
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-output-directory",
            str(workdir),
            str(tex_path),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="pdflatex",
        env_id="windows-command",
        side_effect_level="P2_local_file_write",
        expected_outputs=[str(pdf_path)],
        workdir=str(workdir),
        qualification_boundary="pdflatex minimal compile result only",
    )
    result["workdir"] = str(workdir)
    result["pdf_path"] = str(pdf_path)
    return result


def report_render_pdf_smoke(arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).absolute()
    title = str(arguments.get("title") or "Chem Compute report smoke")
    code = """
import sys
from reportlab.pdfgen import canvas
output_path, title = sys.argv[1:3]
with open(output_path, "xb") as output:
    c = canvas.Canvas(output)
    c.drawString(72, 720, title)
    c.save()
print(output_path)
"""
    return run_process(
        command=[MAIN_PYTHON, "-c", code, str(output_path), title],
        workdir=str(output_path.parent),
        timeout_seconds=120,
        expected_outputs=[str(output_path)],
        tool_id="reportlab",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="PDF smoke file result only",
    )


def report_render_bundle_manifest(arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).absolute()
    files = []
    for raw in arguments["files"]:
        path = Path(str(raw)).resolve()
        files.append(
            {
                "path": str(path),
                "exists": path.exists(),
                "size": path.stat().st_size if path.exists() else None,
            }
        )
    manifest = {
        "status": "ok",
        "files": files,
        "html_escaped_title": html.escape("Chem Compute report bundle"),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_new_text(
        output_path, json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"status": "ok", "manifest_path": str(output_path), "file_count": len(files)}
