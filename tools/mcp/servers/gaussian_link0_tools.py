"""Rewrite Gaussian Link0 resources while preserving section contents."""

from __future__ import annotations

import re
from pathlib import Path

from chem_compute_core.text_hygiene import write_text_lf
from chem_mcp_shared import JsonDict, optional_string, quote_linux, run_remote_process

from servers.gaussian_batch_tools import positive_int
from servers.gaussian_toolkit_runtime import toolkit


def gaussian_rewrite_link0_resources(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "local").lower()
    input_path = str(arguments["input_path"])
    output_path = str(arguments["output_path"])
    nprocshared = positive_int(arguments.get("nprocshared"), default=0)
    mem = optional_string(arguments.get("mem"))
    if nprocshared <= 0 and not mem:
        return toolkit.boundary_payload(
            {"blockers": ["nprocshared_or_mem_required"]},
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    if backend == "remote":
        script = gaussian_rewrite_link0_remote_script()
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="python3 -c "
            + quote_linux(script)
            + " "
            + quote_linux(input_path)
            + " "
            + quote_linux(output_path)
            + " "
            + quote_linux(str(nprocshared))
            + " "
            + quote_linux(mem or ""),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="gaussian-rewrite-link0",
            side_effect_level="P3_remote_file_write",
        )
        if result.get("status") != "completed":
            return toolkit.boundary_payload(
                {"blockers": ["remote_rewrite_failed"], "execution": result},
                status="BLOCK",
                scientific_gate_status="not_evaluated",
                side_effect_level="P3_remote_file_write",
            )
        return toolkit.boundary_payload(
            {
                "backend": "remote",
                "input_path": input_path,
                "output_path": output_path,
                "execution": result,
                "changes": [],
                "section_count": None,
            },
            status="ok",
            scientific_gate_status="not_evaluated",
            side_effect_level="P3_remote_file_write",
        )
    source = Path(input_path).resolve()
    output = Path(output_path).resolve()
    if not source.exists():
        return toolkit.boundary_payload(
            {"blockers": ["input_path_missing"], "input_path": str(source)},
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    original = source.read_text(encoding="utf-8", errors="replace")
    rewritten, changes = rewrite_gaussian_link0_text(
        original,
        nprocshared=nprocshared if nprocshared > 0 else None,
        mem=mem,
        apply_to_all=bool(arguments.get("apply_to_all_link1_sections", True)),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(output, rewritten)
    validation = None
    if arguments.get("validate_after_write"):
        validation = toolkit.audit_input_text({"text": rewritten})
    return toolkit.boundary_payload(
        {
            "backend": "local",
            "input_path": str(source),
            "output_path": str(output),
            "section_count": len(split_gaussian_link1_sections(original)),
            "changes": changes,
            "validation": validation,
            "preserved_route_geometry_charge_spin": bool(
                arguments.get("preserve_route_geometry_charge_spin", True)
            ),
            "blockers": [],
        },
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P2_local_file_write",
    )


def split_gaussian_link1_sections(text: str) -> list[str]:
    return re.split(r"(?im)^--Link1--\s*$", text)


def rewrite_gaussian_link0_text(
    text: str, *, nprocshared: int | None, mem: str | None, apply_to_all: bool
) -> tuple[str, list[JsonDict]]:
    sections = split_gaussian_link1_sections(text)
    rewritten_sections = []
    changes: list[JsonDict] = []
    for index, section in enumerate(sections):
        if index > 0 and not apply_to_all:
            rewritten_sections.append(section)
            continue
        rewritten, change = rewrite_gaussian_link0_section(
            section, section_index=index, nprocshared=nprocshared, mem=mem
        )
        rewritten_sections.append(rewritten)
        if change:
            changes.append(change)
    return "\n--Link1--\n".join(rewritten_sections), changes


def rewrite_gaussian_link0_section(
    section: str, *, section_index: int, nprocshared: int | None, mem: str | None
) -> tuple[str, JsonDict | None]:
    lines = section.splitlines()
    old: JsonDict = {}
    new: JsonDict = {}
    route_index = next(
        (idx for idx, line in enumerate(lines) if line.lstrip().startswith("#")), len(lines)
    )
    for idx, line in enumerate(lines[:route_index]):
        key_match = re.match(r"\s*%\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$", line)
        if not key_match:
            continue
        key = key_match.group(1).lower()
        if key in {"nprocshared", "nprocs", "nproc"} and nprocshared is not None:
            old["nprocshared"] = key_match.group(2)
            lines[idx] = f"%nprocshared={nprocshared}"
            new["nprocshared"] = str(nprocshared)
        if key == "mem" and mem is not None:
            old["mem"] = key_match.group(2)
            lines[idx] = f"%mem={mem}"
            new["mem"] = mem
    if nprocshared is not None and "nprocshared" not in new:
        insert_at = route_index
        lines.insert(insert_at, f"%nprocshared={nprocshared}")
        new["nprocshared"] = str(nprocshared)
    if mem is not None and "mem" not in new:
        insert_at = route_index + (1 if nprocshared is not None and "nprocshared" not in old else 0)
        lines.insert(insert_at, f"%mem={mem}")
        new["mem"] = mem
    change = {"section_index": section_index, "old": old, "new": new} if new else None
    trailing = "\n" if section.endswith("\n") else ""
    return "\n".join(lines) + trailing, change


def gaussian_rewrite_link0_remote_script() -> str:
    return (
        "import pathlib, re, sys\n"
        "inp, outp, nproc, mem = sys.argv[1:5]\n"
        "text = pathlib.Path(inp).read_text(encoding='utf-8', errors='replace')\n"
        "sections = re.split(r'(?im)^--Link1--\\s*$', text)\n"
        "def rewrite(sec):\n"
        "    lines = sec.splitlines()\n"
        "    route = next((i for i,l in enumerate(lines) if l.lstrip().startswith('#')), len(lines))\n"
        "    seen_np = seen_mem = False\n"
        "    for i,line in enumerate(lines[:route]):\n"
        "        m = re.match(r'\\s*%\\s*([A-Za-z0-9_]+)\\s*=\\s*(.*?)\\s*$', line)\n"
        "        if not m: continue\n"
        "        key = m.group(1).lower()\n"
        "        if key in {'nprocshared','nprocs','nproc'} and nproc != '0':\n"
        "            lines[i] = f'%nprocshared={nproc}'; seen_np = True\n"
        "        if key == 'mem' and mem:\n"
        "            lines[i] = f'%mem={mem}'; seen_mem = True\n"
        "    if nproc != '0' and not seen_np: lines.insert(route, f'%nprocshared={nproc}')\n"
        "    if mem and not seen_mem: lines.insert(route, f'%mem={mem}')\n"
        "    return '\\n'.join(lines) + ('\\n' if sec.endswith('\\n') else '')\n"
        "pathlib.Path(outp).parent.mkdir(parents=True, exist_ok=True)\n"
        "pathlib.Path(outp).write_text('\\n--Link1--\\n'.join(rewrite(s) for s in sections), encoding='utf-8')\n"
    )
