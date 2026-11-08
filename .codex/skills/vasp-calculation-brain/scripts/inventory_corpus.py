#!/usr/bin/env python3
"""Report the difference between downloaded material and runtime evidence.

The report deliberately keeps four quantities separate: raw acquisition
records, usable text records, deduplicated indexed documents, and structured
workflow/case records.  A document count alone cannot describe scientific
coverage.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlparse


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _records(path: Path) -> list[dict]:
    value = _read_json(path)
    if isinstance(value, dict) and isinstance(value.get("records"), list):
        return [item for item in value["records"] if isinstance(item, dict)]
    return []


def _namespace(title: str) -> str:
    return title.split(":", 1)[0] if ":" in title else "(main)"


def _placeholder(root: Path, record: dict) -> bool:
    path = root / "full-scrape" / str(record.get("path", ""))
    try:
        body = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return "Please log in to view other pages" in body or "Special:Badtitle" in body


def _tutorial_zip_snapshot(manifest_path: Path) -> dict[str, int]:
    """Separate discovered archives from locally validated and new downloads."""
    if not manifest_path.exists():
        return {
            "tutorial_zip_discovered": 0,
            "tutorial_zip_locally_present_validated": 0,
            "tutorial_zip_newly_downloaded_this_run": 0,
        }
    manifest = _read_json(manifest_path)
    records = manifest.get("records", []) if isinstance(manifest, dict) else []
    records = [record for record in records if isinstance(record, dict)]
    validated_present = sum(
        record.get("zip_test") == "passed"
        and bool(record.get("file"))
        and Path(str(record["file"])).is_file()
        for record in records
    )
    newly_downloaded = sum(record.get("status") == "downloaded" for record in records)
    return {
        "tutorial_zip_discovered": len(records),
        "tutorial_zip_locally_present_validated": validated_present,
        "tutorial_zip_newly_downloaded_this_run": newly_downloaded,
    }


def _index_snapshot(index_path: Path) -> dict:
    with sqlite3.connect(index_path) as db:
        db.row_factory = sqlite3.Row
        documents = list(db.execute("SELECT path, url, source_id, source_type, title FROM documents"))
        sources = list(db.execute("SELECT source_id, url, source_type, license, retrieved_at FROM sources"))
    path_buckets = collections.Counter(
        str(row["path"]).split("/", 1)[0] if "/" in str(row["path"]) else "other"
        for row in documents
    )
    hosts = collections.Counter(urlparse(str(row["url"])).netloc.lower() for row in documents if row["url"])
    source_types = collections.Counter(str(row["source_type"] or "unknown") for row in documents)
    tier_map = {
        "official": "verified", "official_guideline": "verified", "official_tutorial": "verified",
        "method_paper": "verified", "maintainer_project": "verified",
        "maintainer_project_plus_inferred": "verified", "reviewed_guideline": "verified",
        "implementation_evidence": "implementation", "raw_context": "context",
        "author_document": "context", "author_observation": "context",
        "research_group_note": "context", "community_case": "context", "forum": "context",
    }
    tiers = collections.Counter(tier_map.get(str(row["source_type"] or ""), "reviewed") for row in documents)
    return {
        "documents": len(documents),
        "unique_source_ids": len({row["source_id"] for row in documents}),
        "unique_nonempty_urls": len({row["url"] for row in documents if row["url"]}),
        "sources_table": len(sources),
        "path_buckets": dict(sorted(path_buckets.items())),
        "source_type_documents": dict(source_types.most_common()),
        "knowledge_tier_documents": dict(tiers.most_common()),
        "top_url_hosts": dict(hosts.most_common(25)),
        "unknown_source_metadata": {
            "license": sum(not row["license"] or str(row["license"]).startswith("unknown") for row in sources),
            "retrieved_at": sum(not row["retrieved_at"] or str(row["retrieved_at"]).startswith("unknown") for row in sources),
        },
    }


def _corpus_transform_snapshot(package_root: Path) -> dict:
    """Mirror the builder's streaming filters without loading the corpus."""
    override_ids: set[str] = set()
    for card in (package_root / "references").rglob("*.md"):
        body = card.read_text(encoding="utf-8", errors="ignore")
        if not body.startswith("---"):
            continue
        header = body.split("---", 2)[1]
        for line in header.splitlines():
            key, separator, value = line.partition(":")
            if separator and key.strip().lower() == "source_id" and value.strip():
                override_ids.add(value.strip().strip("'\""))
    internal_titles = {
        "evaluation", "contracts", "retrieval", "source-and-license-policy",
        "expanded-source-manifest", "acquisition-manifest", "source-manifest",
        "source-catalog", "source-metadata-status", "corpus-inventory",
        "version-source-state", "capability-matrix", "workflow-quality-review",
        "adversarial-audit", "planning-semantics", "execution-authorization",
    }
    corpus_path = package_root / "assets/corpus.jsonl.gz"
    total = duplicate = overridden = kept = 0
    seen: set[str] = set()
    with gzip.open(corpus_path, "rt", encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            total += 1
            if record.get("source_id") in override_ids or record.get("title") in internal_titles:
                overridden += 1
                continue
            digest = hashlib.sha256(str(record.get("body", "")).encode("utf-8")).hexdigest()
            if digest in seen:
                duplicate += 1
                continue
            seen.add(digest)
            kept += 1
    return {
        "compressed_jsonl_records": total,
        "duplicate_body_records_removed": duplicate,
        "overridden_or_internal_records_removed": overridden,
        "deduplicated_corpus_records": kept,
    }


def build_report(package_root: Path, research_root: Path | None = None) -> dict:
    refs = package_root / "references"
    index = _index_snapshot(package_root / "index/vasp_knowledge.sqlite3")
    corpus_manifest = _read_json(package_root / "assets/corpus.jsonl.manifest.json")
    corpus_records = int(corpus_manifest.get("documents", 0))
    expanded = _records(refs / "expanded-source-manifest.json")
    cases = _read_json(refs / "cases/curated-cases.json")
    workflows = _read_json(refs / "workflows/catalog.json")
    capabilities = _read_json(refs / "capability-matrix.json")
    evidence_files = len(list((refs / "evidence").glob("*.md")))
    transform = _corpus_transform_snapshot(package_root)
    report: dict = {
        "schema_version": "1",
        "generated_from": "packaged runtime plus optional research manifests",
        "runtime_index": index,
        "runtime_corpus_snapshot": {
            **transform,
            "compressed_sha256": hashlib.sha256((package_root / "assets/corpus.jsonl.gz").read_bytes()).hexdigest(),
            "expanded_source_manifest_records": len(expanded),
            "evidence_card_files": evidence_files,
            "curated_cases": len(cases.get("cases", [])) if isinstance(cases, dict) else 0,
            "workflow_catalog_entries": len(workflows.get("workflows", [])) if isinstance(workflows, dict) else 0,
            "capability_entries": len(capabilities.get("capabilities", [])) if isinstance(capabilities, dict) else 0,
        },
        "interpretation": {
            "indexed_document": "one deduplicated searchable text record, not one calculation case",
            "source": "one provenance row; a source may have multiple indexed records",
            "structured_case": "one reviewed planning/regression record; it does not prove arbitrary scientific completeness",
            "raw_acquisition": "a downloaded or crawled record, which may be a duplicate, attachment, template, placeholder, or archive",
        },
        "coverage_warning": "runtime document count is not a count of all downloaded material, unique scientific workflows, or possible VASP calculations",
    }
    if research_root:
        wiki_path = research_root / "full-scrape/manifests/wiki-manifest.json"
        tutorial_path = research_root / "full-scrape/manifests/tutorial-manifest.json"
        wiki = _records(wiki_path) if wiki_path.exists() else []
        tutorials = _records(tutorial_path) if tutorial_path.exists() else []
        namespace = collections.Counter(_namespace(str(item.get("title", ""))) for item in wiki)
        placeholders = [item for item in wiki if _placeholder(research_root, item)]
        main = [item for item in wiki if _namespace(str(item.get("title", ""))) == "(main)"]
        attachment_path = research_root / "downloads/official-wiki-files/wiki-file-assets-download-manifest.json"
        zip_path = research_root / "downloads/official-tutorial-zips/official-tutorial-zips-manifest.json"
        attachments = _read_json(attachment_path) if attachment_path.exists() else {}
        tutorial_zips = _tutorial_zip_snapshot(zip_path)
        report["raw_acquisition"] = {
            "wiki_manifest_records": len(wiki),
            "wiki_manifest_unique_urls": len({item.get("url") for item in wiki}),
            "wiki_namespace_records": dict(sorted(namespace.items())),
            "wiki_placeholder_records": len(placeholders),
            "wiki_main_namespace_records": len(main),
            "tutorial_manifest_records": len(tutorials),
            "tutorial_unique_urls": len({item.get("url") for item in tutorials}),
            "wiki_attachment_selected": int(attachments.get("count_selected_assets", 0)),
            "wiki_attachment_downloaded": int(attachments.get("count_downloaded", 0)),
            **tutorial_zips,
        }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_root", type=Path)
    parser.add_argument("--research-root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build_report(args.package_root.resolve(), args.research_root.resolve() if args.research_root else None)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
