#!/usr/bin/env python3
"""Bounded SQLite FTS5 query for the local VASP knowledge index."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.intent import route_intent
from vasp_brain.retrieve import KnowledgeIndex, default_index_path

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src"


def excerpt(text: str, query: str, limit: int) -> str:
    terms = [term.lower() for term in query.split() if term]
    lower = text.lower()
    positions = [lower.find(term) for term in terms if lower.find(term) >= 0]
    position = min(positions, default=0)
    start = max(0, position - limit // 3)
    value = " ".join(text[start:start + limit].split())
    return ("..." if start else "") + value + ("..." if start + limit < len(text) else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=str(default_index_path()))
    query_group = parser.add_mutually_exclusive_group(required=True)
    query_group.add_argument("--query")
    query_group.add_argument("--task", help="Natural-language Chinese/English task; routed before searching")
    query_group.add_argument("--doc-id", type=int, help="Read a bounded source continuation by returned document ID")
    parser.add_argument("--start-char", type=int, default=0)
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--excerpt-chars", type=int, default=900)
    parser.add_argument("--exact", action="store_true")
    parser.add_argument("--source-type")
    parser.add_argument("--workflow")
    parser.add_argument("--version")
    parser.add_argument("--status")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.doc_id is not None:
        with KnowledgeIndex(Path(args.db), readonly=True) as index:
            document = index.read_document(args.doc_id, offset=args.start_char, limit=args.excerpt_chars)
        print(json.dumps(document, ensure_ascii=False, indent=2))
        return
    route = route_intent(args.task, vasp_version=args.version or "unknown") if args.task else None
    query = route.query if route else args.query
    # A route may combine observables (for example DFT+U bands). Apply a
    # workflow filter only when the caller explicitly requests one.
    workflow = args.workflow
    with KnowledgeIndex(Path(args.db), readonly=True) as index:
        search = index.query_routes if route else index.query
        rows = search(route if route else query, limit=args.limit, exact=args.exact, source_type=args.source_type, workflow=workflow, version=args.version, status=args.status)
    for row in rows:
        row["excerpt"] = excerpt(row.pop("body"), query, max(100, min(args.excerpt_chars, 4000)))
    if args.json:
        covered = {workflow for row in rows for workflow in row.get("candidate_for_workflows", [])}
        uncovered = [bundle["workflow"] for bundle in route.evidence_bundles if bundle["workflow"] not in covered] if route else []
        from vasp_brain.conflicts import method_conflicts
        payload = {"route": route.__dict__ if route else None, "query": query, "results": rows, "workflows_without_returned_candidates": uncovered, "method_conflicts": method_conflicts(route.objective, route.task_semantics) if route else [], "coverage_scope": "retrieval candidates only; verify scientific evidence per objective"}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if route:
            print(f"route: {route.intent_id} workflow={route.workflow} confidence={route.confidence}")
        for number, row in enumerate(rows, 1):
            print(f"[{number}] {row['title']} | {row['source_type']} | {row['url']}")
            print(row["excerpt"])
            print()


if __name__ == "__main__":
    main()
