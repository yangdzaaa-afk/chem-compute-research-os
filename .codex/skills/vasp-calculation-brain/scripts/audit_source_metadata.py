#!/usr/bin/env python3
"""Classify source metadata without fabricating licenses or access dates."""
from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path


def classify_license(source_type: str, value: str | None, url: str | None) -> str:
    value = (value or "").strip().casefold()
    if value and not value.startswith("unknown") and "verify" not in value and "terms" not in value:
        return "explicit_license"
    if source_type == "official" or "vasp.at" in (url or ""):
        return "official_upstream_terms_unverified"
    if source_type in {"author_document", "author_observation", "research_group_note"}:
        return "author_terms_unverified"
    if source_type in {"community_case", "forum", "community"}:
        return "community_terms_unverified"
    if source_type in {"inferred", "local_synthesis", "internal"}:
        return "local_synthesis"
    return "no_redistribution_without_review"


def audit(root: Path) -> dict[str, object]:
    path = root / "index/vasp_knowledge.sqlite3"
    errors: list[str] = []
    license_counts: Counter[str] = Counter()
    retrieval_counts: Counter[str] = Counter()
    review_queue: list[dict[str, str]] = []
    try:
        with sqlite3.connect(path) as db:
            rows = db.execute("SELECT source_id, source_type, url, license, retrieved_at FROM sources ORDER BY source_id").fetchall()
            raw_unknowns = {
                field: db.execute(
                    f"SELECT count(*) FROM sources WHERE {field} IS NULL OR trim({field})='' OR lower({field}) LIKE 'unknown%'"
                ).fetchone()[0]
                for field in ("license", "retrieved_at")
            }
            has_documents = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='documents'"
            ).fetchone()
            indexed_sources = (
                db.execute("SELECT count(DISTINCT source_id) FROM documents").fetchone()[0]
                if has_documents else None
            )
    except (OSError, sqlite3.Error) as exc:
        return {"status": "failed", "errors": [str(exc)]}
    for source_id, source_type, url, license_value, retrieved_at in rows:
        license_status = classify_license(source_type or "", license_value, url)
        license_counts[license_status] += 1
        if retrieved_at and not str(retrieved_at).casefold().startswith("unknown"):
            retrieval_status = "recorded"
        else:
            retrieval_status = "unknown"
            review_queue.append({"source_id": source_id, "field": "retrieved_at"})
        retrieval_counts[retrieval_status] += 1
        if license_status in {"author_terms_unverified", "community_terms_unverified", "no_redistribution_without_review"}:
            review_queue.append({"source_id": source_id, "field": "license", "status": license_status})
    records_without_explicit_terms = sum(
        count for status, count in license_counts.items() if status != "explicit_license"
    )
    return {
        "status": "passed",
        "source_count": len(rows),
        "indexed_source_count": indexed_sources,
        "raw_unknown_field_counts": raw_unknowns,
        "license_status_counts": dict(license_counts),
        "retrieval_status_counts": dict(retrieval_counts),
        "review_queue_count": len(review_queue),
        "review_queue": review_queue[:200],
        "redistribution_gate": {
            "status": "blocked_pending_rights_review" if records_without_explicit_terms else "reviewed",
            "source_records_without_explicit_redistribution_terms": records_without_explicit_terms,
            "basis": "the source index contains records without an explicit redistribution grant; this gate concerns packaging or public redistribution, not the scientific usability of a local reference",
        },
        "internal_use": "This metadata audit neither certifies nor prohibits internal use; follow applicable source terms and institutional policy.",
        "policy": "unknown metadata is classified and reported; no license or retrieval date is fabricated",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = audit(args.root)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if result["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
