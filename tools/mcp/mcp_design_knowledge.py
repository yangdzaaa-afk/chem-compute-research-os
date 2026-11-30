"""Existing design knowledge lookup and indexing tool adapters."""
from __future__ import annotations

import importlib.util
import sqlite3
import sys
from pathlib import Path
from typing import Any

from chem_mcp_shared import JsonDict, ToolSpec
from mcp_loader import first_existing_path as first_existing_path
from mcp_operation_values import optional_string as optional_string
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from mcp_paths import RUNTIME_ROOT as RUNTIME_ROOT
from mcp_runtime_inventory import DEFAULT_DESIGN_ROOT as DEFAULT_DESIGN_ROOT
from mcp_support_catalog import design_kb_tools as catalog_design_kb_tools
from mcp_text_files import bounded_path, read_text_window

DEFAULT_DESIGN_DB = DEFAULT_DESIGN_ROOT / ".kb" / "design_kb.sqlite"


DEFAULT_PROVIDER = "siliconflow"


DEFAULT_MODEL = "Qwen/Qwen3-VL-Embedding-8B"


def design_kb_tools() -> list[ToolSpec]:
    return catalog_design_kb_tools({
        'design_kb_query': design_kb_query,
        'design_kb_read_doc': design_kb_read_doc,
        'design_kb_refresh': design_kb_refresh,
        'design_kb_refresh_doc_index': design_kb_refresh_doc_index,
        'design_kb_slice_gate': design_kb_slice_gate,
        'design_kb_verify': design_kb_verify,
    })


def load_design_kb_module() -> Any:
    path = first_existing_path(
        [
            RUNTIME_ROOT / "design_kb.py",
            PROJECT_ROOT / "tools" / "design_kb.py",
        ]
    )
    spec = importlib.util.spec_from_file_location("chem_compute_design_kb_runtime", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load design KB module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def design_kb_verify(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    try:
        return module.verify_design_kb(
            docs_root=Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT)),
            db_path=Path(str(arguments.get("db") or DEFAULT_DESIGN_DB)),
            expected_provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
            expected_model=str(arguments.get("model") or DEFAULT_MODEL),
        )
    except sqlite3.DatabaseError as exc:
        return {
            "status": "failed",
            "error_type": "sqlite_database_error",
            "error": str(exc),
            "db": str(arguments.get("db") or DEFAULT_DESIGN_DB),
        }


def design_kb_refresh_doc_index(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    summary = module.refresh_doc_index(
        docs_root=Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT))
    )
    summary["status"] = "ok"
    summary["boundary"] = "DOC_INDEX refresh updates developer retrieval metadata only"
    return summary


def design_kb_refresh(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    docs_root = Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT))
    db_path = Path(str(arguments.get("db") or DEFAULT_DESIGN_DB))
    doc_index_summary = module.refresh_doc_index(docs_root=docs_root)
    if not bool(arguments.get("rebuild_vector_index")):
        return {
            "status": "doc_index_refreshed_vector_rebuild_skipped",
            "doc_index": doc_index_summary,
            "next_command": (
                "call again with rebuild_vector_index=true or run tools\\design_kb.py refresh "
                "to rebuild .kb/design_kb.sqlite"
            ),
            "boundary": "DOC_INDEX refresh alone does not update vector search results",
        }
    indexer = (
        module.index_design_tree
        if bool(arguments.get("full_rebuild"))
        else module.incremental_index_design_tree
    )
    vector_summary = indexer(
        docs_root=docs_root,
        db_path=db_path,
        provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
        model=str(arguments.get("model") or DEFAULT_MODEL),
        include_large_raw=bool(arguments.get("include_large_raw")),
        include_priorities=module.DEFAULT_INDEX_PRIORITIES,
        max_chunks=arguments.get("max_chunks"),
        progress=False,
    )
    return {
        "status": "ok",
        "doc_index": doc_index_summary,
        "vector_index": vector_summary,
        "boundary": "refresh updates developer retrieval only; query hits still require reading original files",
    }


def design_kb_query(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    query_mode = str(arguments.get("query_mode") or "lexical")
    try:
        results = module.query_design_kb(
            db_path=Path(str(arguments.get("db") or DEFAULT_DESIGN_DB)),
            query=str(arguments["query"]),
            provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
            model=str(arguments.get("model") or DEFAULT_MODEL),
            top_k=int(arguments.get("top_k") or 8),
            owner=optional_string(arguments.get("owner")),
            slice_id=optional_string(arguments.get("slice_id")),
            capability_id=optional_string(arguments.get("capability_id")),
            query_mode=query_mode,
        )
    except sqlite3.DatabaseError as exc:
        return {
            "status": "failed",
            "error_type": "sqlite_database_error",
            "error": str(exc),
            "db": str(arguments.get("db") or DEFAULT_DESIGN_DB),
            "results": [],
        }
    return {
        "status": "ok",
        "query_mode": query_mode,
        "results": [module.result_to_dict(result) for result in results],
        "boundary": "query hits are must-read pointers only, not capability promotion or scientific evidence",
    }


def design_kb_slice_gate(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    slice_id = str(arguments["slice_id"])
    try:
        report = module.build_slice_gate_report(
            db_path=Path(str(arguments.get("db") or DEFAULT_DESIGN_DB)),
            slice_id=slice_id,
            provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
            model=str(arguments.get("model") or DEFAULT_MODEL),
            top_k=int(arguments.get("top_k") or 5),
            query_mode=str(arguments.get("query_mode") or "lexical"),
        )
    except Exception as exc:
        # Keep the gate usable when the embedding provider or DB search path is slow/unavailable.
        report = {
            "status": "degraded",
            "slice_id": slice_id,
            "error": str(exc),
            "must_read": [
                str(DEFAULT_DESIGN_ROOT / "08_实施规格" / "04_SLICE_CARDS"),
                str(DEFAULT_DESIGN_ROOT / "08_实施规格" / "IMPLEMENTATION_QUEUE.yaml"),
            ],
        }
    report["boundary"] = (
        "read returned original files before editing; this is not implementation approval"
    )
    return report


def design_kb_read_doc(arguments: JsonDict) -> JsonDict:
    docs_root = Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT))
    path = bounded_path(docs_root, str(arguments["path"]))
    start_line = int(arguments.get("start_line") or 1)
    max_lines = int(arguments.get("max_lines") or 160)
    max_chars = int(arguments.get("max_chars") or 20000)
    return read_text_window(
        path=path, start_line=start_line, max_lines=max_lines, max_chars=max_chars
    )
