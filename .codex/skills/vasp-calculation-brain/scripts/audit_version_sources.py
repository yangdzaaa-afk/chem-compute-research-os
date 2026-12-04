#!/usr/bin/env python3
"""Audit local VASP version snapshots; optionally compare official revisions.

The default audit is offline. ``--check-online`` makes a bounded MediaWiki API
request. Run it for a version-sensitive current-status question; it checks
official page revisions and Known Issues anchors, not the behavior of a local
VASP executable.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def _wiki_snapshot(record: dict, timeout: float = 20.0) -> tuple[int, str]:
    title = str(record.get("page_title", ""))
    if not title:
        raise ValueError("source has no page_title for MediaWiki revision check")
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "formatversion": "2",
        "prop": "revisions", "rvprop": "ids|content", "rvslots": "main",
        "rvlimit": "1", "titles": title,
    })
    api_url = "https://www.vasp.at/wiki/api.php?" + query
    request = urllib.request.Request(api_url, headers={"User-Agent": "vasp-calculation-brain-maintenance/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        # Some macOS Python builds lack the system Keychain CA bundle even
        # though curl can validate the same site with the system trust store.
        # Retry only certificate-verification failures, and keep TLS validation
        # enabled in curl. Never turn a trust error into an insecure request.
        if not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
        curl = shutil.which("curl")
        if not curl:
            raise RuntimeError("Python CA verification failed and curl is unavailable") from exc
        completed = subprocess.run(
            [
                curl, "--fail", "--silent", "--show-error", "--location",
                "--max-time", str(timeout), "--max-filesize", "5000000",
                "--header", "User-Agent: vasp-calculation-brain-maintenance/1.0",
                api_url,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout + 2,
        )
        if len(completed.stdout.encode("utf-8")) > 5_000_000:
            raise ValueError("official API response exceeded the 5 MB safety limit") from exc
        payload = json.loads(completed.stdout)
    pages = payload.get("query", {}).get("pages", [])
    if not pages or not pages[0].get("revisions"):
        raise ValueError("official API response has no latest revision")
    revision = pages[0]["revisions"][0]
    content = revision.get("slots", {}).get("main", {}).get("content", "")
    if content is None:
        content = revision.get("slots", {}).get("main", {}).get("*", "")
    return int(revision["revid"]), str(content)


def _known_issue_ids(content: str) -> list[int]:
    """Read issue IDs from the current Wiki template source or rendered anchors."""
    ids = [int(value) for value in re.findall(r"id=[\"']KnownIssue(\d+)[\"']", content, re.IGNORECASE)]
    templates = re.findall(r"\{\{KnownIssue\b(.*?)(?=\n\}\})", content, re.DOTALL | re.IGNORECASE)
    for template in templates:
        match = re.search(r"^\s*\|\s*ID\s*=\s*(\d+)\s*$", template, re.MULTILINE | re.IGNORECASE)
        if match:
            ids.append(int(match.group(1)))
    return sorted(set(ids))


def audit(root: Path, today: dt.date | None = None, check_online: bool = False) -> dict[str, object]:
    today = today or dt.date.today()
    path = root / "references/version-source-state.json"
    errors: list[str] = []
    stale: list[str] = []
    mismatches: list[dict[str, object]] = []
    checked_records: list[dict[str, object]] = []
    if not path.exists():
        return {"status": "failed", "errors": ["missing references/version-source-state.json"], "sources": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    interval = int(data.get("refresh_interval_days", 30))
    records = data.get("sources", [])
    if not records:
        errors.append("version source snapshot has no sources")
    for record in records:
        source_id = record.get("source_id", "<unknown>")
        source_report: dict[str, object] = {"source_id": source_id}
        for field in ("url", "checked_at", "revision", "revision_id", "status", "evidence_file", "evidence_sha256"):
            if not record.get(field):
                errors.append(f"{source_id}: missing {field}")
        try:
            checked = dt.date.fromisoformat(str(record.get("checked_at")))
            age = (today - checked).days
            source_report["snapshot_age_days"] = age
            if age < 0:
                errors.append(f"{source_id}: checked_at is in the future")
            elif age > interval:
                stale.append(source_id)
        except ValueError:
            errors.append(f"{source_id}: checked_at is not ISO date")
        evidence = record.get("evidence_file")
        if evidence:
            evidence_path = root / str(evidence)
            if not evidence_path.is_file():
                errors.append(f"{source_id}: missing evidence file {evidence}")
            elif record.get("evidence_sha256"):
                digest = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
                source_report["evidence_sha256"] = digest
                if digest != record.get("evidence_sha256"):
                    errors.append(f"{source_id}: evidence hash mismatch for {evidence}")
        if record.get("manual_refresh_required") is not True:
            errors.append(f"{source_id}: dynamic source must require manual refresh")
        if check_online:
            try:
                revision_id, content = _wiki_snapshot(record)
                source_report["official_revision_id"] = revision_id
                if revision_id != int(record.get("revision_id", -1)):
                    stale.append(source_id)
                    mismatches.append({"source_id": source_id, "local_revision_id": record.get("revision_id"), "official_revision_id": revision_id})
                if source_id == "vasp-known-issues":
                    issue_ids = _known_issue_ids(content)
                    if not issue_ids:
                        errors.append(f"{source_id}: could not read issue anchors from official page")
                    else:
                        source_report["official_top_issue_id"] = max(issue_ids)
                        if max(issue_ids) != int(record.get("top_issue_id", -1)):
                            stale.append(source_id)
                            mismatches.append({"source_id": source_id, "local_top_issue_id": record.get("top_issue_id"), "official_top_issue_id": max(issue_ids)})
            except Exception as exc:  # network, API or parse failure is not a current snapshot
                errors.append(f"{source_id}: online revision check failed: {type(exc).__name__}: {exc}")
        checked_records.append(source_report)
    stale = list(dict.fromkeys(stale))
    status = "failed" if errors else ("refresh_required" if stale else "passed")
    return {
        "status": status,
        "errors": errors,
        "stale_sources": stale,
        "revision_mismatches": mismatches,
        "sources": checked_records,
        "source_count": len(records),
        "runtime_network": bool(check_online),
        "policy": "offline by default; refresh_required means the local digest needs review; online success compares MediaWiki revision IDs and issue anchors only, not local VASP builds",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-online", action="store_true", help="compare current official MediaWiki revisions for a version-sensitive task")
    parser.add_argument("--today", help="override date as YYYY-MM-DD for deterministic audits")
    args = parser.parse_args()
    today = dt.date.fromisoformat(args.today) if args.today else None
    result = audit(args.root, today=today, check_online=args.check_online)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
