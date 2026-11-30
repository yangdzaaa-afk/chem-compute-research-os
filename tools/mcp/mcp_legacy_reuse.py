"""Bounded read-only lookup of existing legacy source references."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import yaml
from chem_mcp_shared import JsonDict, ToolSpec
from mcp_operation_values import compact_text as compact_text
from mcp_operation_values import local_command_path as local_command_path
from mcp_operation_values import optional_string as optional_string
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from mcp_runtime_inventory import DEFAULT_DESIGN_ROOT as DEFAULT_DESIGN_ROOT
from mcp_support_catalog import legacy_reuse_tools as catalog_legacy_reuse_tools
from mcp_text_files import (
    flatten_yaml_items,
    iter_text_files,
    read_text_window,
    resolve_under_any_root,
)

DEFAULT_LEGACY_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_LEGACY_ROOT") or PROJECT_ROOT / "legacy"
).resolve()


def legacy_reuse_tools() -> list[ToolSpec]:
    return catalog_legacy_reuse_tools({
        'legacy_anchor_lookup': legacy_anchor_lookup,
        'legacy_list_roots': legacy_list_roots,
        'legacy_read_file': legacy_read_file,
        'legacy_search': legacy_search,
    })


def legacy_roots(arguments: JsonDict | None = None) -> list[Path]:
    roots = []
    if arguments:
        for raw in arguments.get("roots") or []:
            roots.append(Path(str(raw)))
    if not roots:
        roots.append(DEFAULT_LEGACY_ROOT)
    return [root for root in roots if root.exists()]


def legacy_search(arguments: JsonDict) -> JsonDict:
    query = str(arguments["query"])
    pattern = query.lower()
    max_results = int(arguments.get("max_results") or 30)
    max_file_bytes = int(arguments.get("max_file_bytes") or 1_000_000)
    results: list[JsonDict] = []
    for root in legacy_roots(arguments):
        rg = local_command_path("rg")
        if rg != "rg" or shutil.which("rg"):
            rg_result = subprocess.run(
                [
                    rg,
                    "--fixed-strings",
                    "--ignore-case",
                    "--line-number",
                    "--no-heading",
                    "--max-filesize",
                    str(max_file_bytes),
                    query,
                    str(root),
                ],
                cwd=str(PROJECT_ROOT),
                text=True,
                capture_output=True,
                timeout=20,
                check=False,
            )
            for line in rg_result.stdout.splitlines():
                if len(results) >= max_results:
                    break
                try:
                    raw_path, raw_line, preview = line.split(":", 2)
                except ValueError:
                    continue
                results.append(
                    {
                        "path": raw_path,
                        "root": str(root),
                        "line": int(raw_line) if raw_line.isdigit() else raw_line,
                        "preview": compact_text(preview),
                    }
                )
            if len(results) >= max_results:
                break
            if rg_result.returncode in {0, 1}:
                continue
        for path in iter_text_files(root):
            if len(results) >= max_results:
                break
            try:
                if path.stat().st_size > max_file_bytes:
                    continue
                for line_number, line in enumerate(
                    path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
                ):
                    if pattern in line.lower():
                        results.append(
                            {
                                "path": str(path),
                                "root": str(root),
                                "line": line_number,
                                "preview": compact_text(line),
                            }
                        )
                        break
            except OSError:
                continue
        if len(results) >= max_results:
            break
    return {
        "status": "ok",
        "query": query,
        "results": results,
        "boundary": "legacy hits are behavior references; do not import legacy packages as production dependencies",
    }


def legacy_read_file(arguments: JsonDict) -> JsonDict:
    allowed_roots = [*legacy_roots(), DEFAULT_DESIGN_ROOT]
    path = resolve_under_any_root(str(arguments["path"]), allowed_roots)
    return read_text_window(
        path=path,
        start_line=int(arguments.get("start_line") or 1),
        max_lines=int(arguments.get("max_lines") or 200),
        max_chars=int(arguments.get("max_chars") or 20000),
    )


def legacy_anchor_lookup(arguments: JsonDict) -> JsonDict:
    anchor_path = DEFAULT_DESIGN_ROOT / "08_实施规格" / "05_LEGACY_CODE_ANCHOR_MAP.yaml"
    if not anchor_path.exists():
        return {"status": "not_ready", "error": f"missing anchor map: {anchor_path}"}
    data = yaml.safe_load(anchor_path.read_text(encoding="utf-8")) or {}
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    anchor_id = optional_string(arguments.get("anchor_id"))
    query = optional_string(arguments.get("query"))
    max_results = int(arguments.get("max_results") or 20)
    matches: list[JsonDict] = []
    for item in flatten_yaml_items(data):
        rendered = yaml.safe_dump(item, allow_unicode=True, sort_keys=False)
        if anchor_id and anchor_id not in rendered:
            continue
        if query and query.lower() not in rendered.lower():
            continue
        matches.append(item)
        if len(matches) >= max_results:
            break
    if not anchor_id and not query:
        matches = [{"summary": "provide anchor_id or query", "map_bytes": len(text.encode())}]
    return {"status": "ok", "anchor_map": str(anchor_path), "results": matches}


def legacy_list_roots() -> JsonDict:
    return {
        "status": "ok",
        "roots": [
            {"path": str(DEFAULT_LEGACY_ROOT), "exists": DEFAULT_LEGACY_ROOT.exists()},
            {"path": str(DEFAULT_DESIGN_ROOT), "exists": DEFAULT_DESIGN_ROOT.exists()},
        ],
        "authority_hint": "Use legacy_search/read_file for old code and design_kb tools for target design.",
    }
