#!/usr/bin/env python3
"""Export normalized indexed evidence for a portable, offline rebuild."""
import argparse
import gzip
import hashlib
import json
import sqlite3
from pathlib import Path


INTERNAL_TITLES = {
    "evaluation", "contracts", "retrieval", "source-and-license-policy",
    "expanded-source-manifest", "acquisition-manifest", "source-manifest",
    "source-catalog", "source-metadata-status", "corpus-inventory",
    "version-source-state", "capability-matrix", "workflow-quality-review",
    "adversarial-audit", "planning-semantics", "execution-authorization",
}


def export(database: Path, output: Path) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with sqlite3.connect(database) as connection, output.open("wb") as raw:
        connection.row_factory = sqlite3.Row
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            for row in connection.execute("SELECT d.*, s.license, s.retrieved_at FROM documents d LEFT JOIN sources s USING(source_id) ORDER BY d.doc_id"):
                record = dict(row)
                record.pop("doc_id")
                old_path = record["path"].replace("\\", "/")
                if record.get("title") in INTERNAL_TITLES or any(part in old_path for part in ("capability-matrix", "/workflows/catalog.json", "/decision-rules/", "retrieval_regression", "adversarial-audit", "manifest.json", "source-catalog.json")):
                    continue
                record["path"] = "corpus/" + hashlib.sha256((record["url"] + old_path).encode()).hexdigest()[:24] + ".txt"
                record["license"] = record.get("license") or "unknown; consult upstream terms"
                record["retrieved_at"] = record.get("retrieved_at") or "unknown"
                compressed.write((json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode())
                count += 1
    metadata = {"schema_version": "1", "documents": count, "sha256": hashlib.sha256(output.read_bytes()).hexdigest(), "provenance": "normalized snapshot of existing index; unknown license/date fields remain unknown"}
    output.with_suffix(".manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(export(args.database, args.output), indent=2))
