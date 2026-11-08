#!/usr/bin/env python3
"""Scan a local research corpus for restricted VASP/POTCAR material."""

from __future__ import annotations

import argparse
import json
import tarfile
import zipfile
from pathlib import Path


FORBIDDEN = ("potcar", "vasp_std", "vasp_gam", "vasp_ncl")


def forbidden(name: str) -> bool:
    lower = name.lower().replace("\\", "/")
    return any(part == item or part.startswith(item + ".") for part in lower.split("/") for item in FORBIDDEN)


def scan(root: Path) -> dict[str, object]:
    findings: list[dict[str, object]] = []
    for path in root.rglob("*"):
        if path.is_file() and forbidden(path.name):
            findings.append({"path": str(path), "kind": "file"})
        if path.is_file() and path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as archive:
                    names = [name for name in archive.namelist() if forbidden(name)]
                if names:
                    findings.append({"path": str(path), "kind": "archive", "entries": names[:100], "entry_count": len(names)})
            except (OSError, zipfile.BadZipFile) as exc:
                findings.append({"path": str(path), "kind": "unreadable_archive", "error": str(exc)})
        if path.is_file() and (path.name.lower().endswith((".tar", ".tgz", ".tar.gz", ".tar.bz2", ".tbz2"))):
            try:
                with tarfile.open(path, "r:*") as archive:
                    names = [member.name for member in archive.getmembers() if forbidden(member.name)]
                if names:
                    findings.append({"path": str(path), "kind": "archive", "entries": names[:100], "entry_count": len(names)})
            except (OSError, EOFError, tarfile.TarError) as exc:
                findings.append({"path": str(path), "kind": "unreadable_archive", "error": str(exc)})
    return {"root": str(root.resolve()), "restricted_matches": findings, "restricted_match_count": len(findings), "policy": "exclude from skill index and distribution; local metadata-only inspection is allowed"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = scan(args.root)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
