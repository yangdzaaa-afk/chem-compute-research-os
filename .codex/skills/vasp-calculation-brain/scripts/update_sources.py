#!/usr/bin/env python3
"""Audit manifests for changed hashes and missing provenance without network access."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def audit(manifest: Path) -> dict[str, object]:
    data = json.loads(manifest.read_text(encoding="utf-8"))
    records = data.get("records", [])
    changed: list[dict[str, str]] = []
    missing: list[dict[str, str]] = []
    incomplete: list[dict[str, str]] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        # Reviewed-source records may retain a rebuild path under ``raw_path``
        # while generated scrape manifests use ``path``. Accept both so the
        # audit checks the actual local evidence instead of reporting every
        # reviewed card as incomplete provenance.
        path_value = record.get("file") or record.get("path") or record.get("destination") or record.get("raw_path")
        if path_value:
            path = Path(path_value)
            if not path.is_absolute():
                candidates = [manifest.parent.parent / path, manifest.parent / path, Path.cwd() / path]
                path = next((candidate for candidate in candidates if candidate.exists()), candidates[0])
            if not path.exists():
                missing.append({"path": str(path), "reason": "manifest path does not exist"})
            elif record.get("sha256") and digest(path) != record["sha256"]:
                changed.append({"path": str(path), "expected": str(record["sha256"]), "actual": digest(path)})
        if record.get("url"):
            absent = ["url"] if not record.get("url") else []
            if not record.get("sha256") and not path_value:
                absent.append("sha256_or_local_path")
        else:
            required = ("project", "commit")
            absent = [field for field in required if not record.get(field)]
        if absent:
            incomplete.append({"record": str(record.get("title") or record.get("project") or path_value or "unknown"), "missing": ",".join(absent)})
    return {"manifest": str(manifest.resolve()), "records": len(records), "changed": changed, "missing": missing, "incomplete_provenance": incomplete, "action": "review before rebuilding or publishing" if changed or missing or incomplete else "no changes detected"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, nargs="+")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = {"reports": [audit(path) for path in args.manifest]}
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    try:
        print(rendered)
    except BrokenPipeError:
        return


if __name__ == "__main__":
    main()
