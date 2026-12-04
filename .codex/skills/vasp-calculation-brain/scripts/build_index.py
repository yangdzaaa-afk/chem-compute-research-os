#!/usr/bin/env python3
"""Build a disposable, low-memory SQLite FTS5 index from local VASP material."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.retrieve import DocumentRecord, KnowledgeIndex, iter_text_documents

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
FORBIDDEN_NAMES = {"potcar", "potcar.spec", "vasp_std", "vasp_gam", "vasp_ncl"}
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_REFERENCES = PACKAGE_ROOT / "references"

RESEARCH_METADATA_NAMES = {
    "source-catalog.json", "source-metadata-status.json", "corpus-inventory.json",
    "version-source-state.json", "retrieval_regression.json", "capability-matrix.json",
    "expanded-source-manifest.json", "acquisition-manifest.json", "source-manifest.json",
}

INTERNAL_CORPUS_TITLES = {
    "evaluation", "contracts", "retrieval", "source-and-license-policy",
    "expanded-source-manifest", "acquisition-manifest", "source-manifest",
    "source-catalog", "source-metadata-status", "corpus-inventory",
    "version-source-state", "capability-matrix", "workflow-quality-review",
    "adversarial-audit", "planning-semantics", "execution-authorization",
}


def internal_evidence(path: str) -> bool:
    candidate = Path(path).resolve()
    # These are skill-maintenance records only when they are inside this
    # package's references tree.  The old substring filter also rejected
    # useful repository documents merely because an upstream project used a
    # filename such as ``contracts.md`` or ``retrieval.md``.
    try:
        candidate.relative_to(PACKAGE_REFERENCES)
    except ValueError:
        return False
    if str(candidate).replace("\\", "/").endswith("/cases/proactive-gap-cases.json"):
        return True  # Evaluation answers must not become their own retrieval evidence.
    return any(part in path.replace("\\", "/") for part in ("capability-matrix", "/workflows/catalog.json", "/workflows/composition-review-registry.json", "/method-conflicts.json", "/planning-semantics.md", "/workflow-quality-review.md", "/execution-authorization.md", "/decision-rules/", "retrieval_regression", "adversarial-audit", "manifest.json", "source-catalog.json", "source-metadata-status.json", "corpus-inventory.json", "version-source-state.json", "/evaluation.md", "/contracts.md", "/retrieval.md", "/source-and-license-policy.md"))


def research_metadata(path: Path) -> bool:
    """Exclude acquisition bookkeeping while admitting source material."""

    parts = set(path.parts)
    if "manifests" in parts and "full-scrape" in parts:
        return True
    return path.name in RESEARCH_METADATA_NAMES


def classify_external(path: Path, metadata: dict[str, str]) -> dict[str, str]:
    """Assign a searchable-but-scoped source class to raw local material."""

    value = str(path).replace("\\", "/")
    if "/repositories/" in value or "/source-samples/" in value:
        # A repository file is implementation evidence even when a broad
        # fallback manifest previously labelled it ``local_reviewed``.
        metadata["source_type"] = "implementation_evidence"
        metadata["status"] = "reported"
        metadata.setdefault("applicability", "implementation details; does not prove physical correctness")
    elif metadata.get("source_type", "") in {"", "local_reviewed"}:
        metadata["source_type"] = "raw_context"
        metadata["status"] = "reported"
        metadata.setdefault("applicability", "raw local context; not independently validated")
    return metadata


def enrich_implementation_provenance(path: Path, metadata: dict[str, str], roots: list[Path], title: str) -> tuple[dict[str, str], str]:
    """Keep an implementation hit traceable to its archived repository file."""

    value = str(path).replace("\\", "/")
    marker = "/repositories/"
    sample_marker = "/source-samples/"
    if marker in value:
        suffix = value.split(marker, 1)[1]
        repo_slug, _, relative = suffix.partition("/")
        repo_root = path.parents[max(0, len(Path(relative).parts) - 1)] if relative else path.parent
        # The archive directory is a portable repository/revision label.
        label = repo_slug
        origin = repo_root / ".git/config"
        remote = ""
        if origin.exists():
            match = re.search(r"(?m)^\s*url\s*=\s*(\S+)", origin.read_text(encoding="utf-8", errors="ignore"))
            remote = match.group(1) if match else ""
        if remote.endswith(".git"):
            remote = remote[:-4]
        revision_match = re.search(r"--([0-9a-f]{7,40})$", repo_slug)
        revision = revision_match.group(1) if revision_match else "HEAD"
        if not remote:
            slug_match = re.match(r"^(.+?)--(.+?)--([0-9a-f]{7,40})$", repo_slug)
            if slug_match:
                remote = f"https://github.com/{slug_match.group(1)}/{slug_match.group(2)}"
        if remote.startswith("https://github.com/"):
            metadata["url"] = f"{remote}/blob/{revision}/{relative}"
        metadata["source_id"] = "impl-" + hashlib.sha256(f"{repo_slug}/{relative}".encode()).hexdigest()[:20]
        return metadata, f"{label}: {relative}"
    if sample_marker in value:
        suffix = value.split(sample_marker, 1)[1]
        sample_root, _, relative = suffix.partition("/")
        metadata["source_id"] = "impl-sample-" + hashlib.sha256(f"{sample_root}/{relative}".encode()).hexdigest()[:20]
        return metadata, f"{sample_root}: {relative}"
    return metadata, title


def refresh_duplicate_implementation(index: KnowledgeIndex, digest: str, metadata: dict[str, str], title: str) -> bool:
    """Upgrade an opaque normalized source row with its local source locator."""

    row = index.connection.execute(
        "SELECT doc_id, path, title, body, source_id, source_type, tags, errors, workflow, versions, applicability, status, content_hash "
        "FROM documents WHERE content_hash=? ORDER BY doc_id LIMIT 1", (digest,),
    ).fetchone()
    if not row or row["source_type"] not in {"implementation_evidence", "local_reviewed", "raw_context"}:
        return False
    if not str(row["path"]).startswith("corpus/"):
        return False
    doc_id = int(row["doc_id"])
    old_source_id = row["source_id"]
    new_source_id = metadata.get("source_id") or old_source_id
    url = metadata.get("url") or ""
    source_type = "implementation_evidence"
    status = "reported"
    applicability = metadata.get("applicability") or "implementation details; does not prove physical correctness"
    index.connection.execute(
        "INSERT OR IGNORE INTO sources(source_id,url,title,source_type,content_hash,license,retrieved_at) VALUES(?,?,?,?,?,?,?)",
        (new_source_id, url, title, source_type, digest, metadata.get("license") or "unknown; consult upstream terms", metadata.get("retrieved_at") or "unknown"),
    )
    index.connection.execute(
        "INSERT INTO documents_fts(documents_fts,rowid,title,body,tags,errors,workflow,applicability) VALUES('delete',?,?,?,?,?,?,?)",
        (doc_id, row["title"], row["body"], row["tags"], row["errors"], row["workflow"], row["applicability"]),
    )
    index.connection.execute(
        "UPDATE documents SET title=?,source_id=?,url=?,source_type=?,applicability=?,status=? WHERE doc_id=?",
        (title, new_source_id, url, source_type, applicability, status, doc_id),
    )
    index.connection.execute(
        "INSERT INTO documents_fts(rowid,title,body,tags,errors,workflow,applicability) VALUES(?,?,?,?,?,?,?)",
        (doc_id, title, row["body"], row["tags"], row["errors"], row["workflow"], applicability),
    )
    if old_source_id != new_source_id:
        index.connection.execute("DELETE FROM sources WHERE source_id=? AND NOT EXISTS (SELECT 1 FROM documents WHERE source_id=?)", (old_source_id, old_source_id))
    return True


def forbidden(path: Path) -> bool:
    return any(part.lower() in FORBIDDEN_NAMES for part in path.parts)


def database_content_sha256(path: Path) -> str:
    """Hash the portable logical contents of an index.

    SQLite's on-disk bytes are not stable across SQLite releases: the file
    header records the library version and FTS5 may choose a different,
    equivalent page layout.  A release still needs a reproducible integrity
    value, so hash the schema and sorted logical rows instead of page bytes.
    The packaged artifact keeps its separate ``database_sha256`` for exact
    file verification.
    """

    digest = hashlib.sha256()

    def update(value: object) -> None:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        encoded = text.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)

    connection = sqlite3.connect(path)
    try:
        for sql in (
            "SELECT type, name, sql FROM sqlite_master WHERE type IN ('table', 'index', 'trigger', 'view') ORDER BY type, name",
            "SELECT source_id, url, title, source_type, content_hash, license, retrieved_at FROM sources ORDER BY source_id",
            "SELECT doc_id, path, title, body, source_id, url, source_type, tags, errors, workflow, versions, applicability, status, content_hash FROM documents ORDER BY doc_id",
            "SELECT path, action, reason FROM audit ORDER BY path, action, reason",
        ):
            for row in connection.execute(sql):
                update(row)
    finally:
        connection.close()
    return digest.hexdigest()


def load_manifest(paths: list[Path]) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for record in data.get("records", []):
            if not isinstance(record, dict):
                continue
            # ``raw_path`` is used by the reviewed-source manifest because
            # the same record may refer to an archived page and its packaged
            # evidence card. Prefer an explicit build path when present, but
            # accept raw_path so provenance metadata survives a rebuild.
            path_value = record.get("path") or record.get("file") or record.get("raw_path")
            if not path_value:
                continue
            metadata = {
                "url": str(record.get("url", "")),
                "title": str(record.get("title", "")),
                "source_type": "official" if "vasp.at" in str(record.get("url", "")) else "reviewed_source",
                "content_hash": str(record.get("sha256", "")),
                "source_id": str(record.get("source_id", "")),
                "status": str(record.get("status", "confirmed")),
                "workflow": str(record.get("workflow", "")),
                "versions": str(record.get("versions", "")),
                "applicability": str(record.get("applicability", "")),
                "license": str(record.get("license", "")),
                "retrieved_at": str(record.get("retrieved_at", data.get("retrieved_at", ""))),
            }
            if record.get("source_type"):
                metadata["source_type"] = str(record["source_type"])
            normalized = str(path_value).replace("\\", "/")
            for key in {normalized, Path(normalized).name, str(Path(normalized).resolve())}:
                result[key] = metadata
    return result


def metadata_for(path: Path, manifest: dict[str, dict[str, str]]) -> dict[str, str]:
    return manifest.get(str(path.resolve())) or manifest.get(path.name) or {
        "url": "",
        "title": "",
        "source_type": "local_reviewed",
        "content_hash": "",
        "source_id": "",
        "status": "confirmed",
        "workflow": "",
        "versions": "",
        "applicability": "",
        "license": "",
        "retrieved_at": "",
    }


def frontmatter_metadata(body: str) -> dict[str, str]:
    """Read the small YAML-like header used by Markdown teaching notes.

    This intentionally handles only scalar/list text fields needed for search
    metadata; it is not a general YAML parser and never executes the content.
    """

    if not body.startswith("---"):
        return {}
    parts = body.split("---", 2)
    if len(parts) < 3:
        return {}
    result: dict[str, str] = {}
    for line in parts[1].splitlines():
        key, separator, value = line.partition(":")
        if not separator:
            continue
        key = key.strip().lower()
        value = value.strip().strip("'\"")
        if key in {"title", "tags", "categories", "category", "source_type", "status", "workflow", "versions", "applicability", "source_id", "url", "license", "retrieved_at"} and value:
            result[key] = value
    return result


def keywords(title: str, body: str) -> tuple[str, str, str, str]:
    tags = sorted(set(re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", title + "\n" + body[:20000])))
    errors = sorted(set(re.findall(r"\b(?:ZBRENT|NELM|NSW|EDIFFG|STOPCAR|BRMIX|ZHEGV|ERROR)\b", title + "\n" + body, flags=re.IGNORECASE)))
    workflows = {"phonon": "phonon", "声子": "phonon", "neb": "neb", "transition": "neb", "过渡态": "neb", "dimer": "dimer", "二聚体": "dimer", "surface": "surface", "表面": "surface", "defect": "defect", "缺陷": "defect", "magnet": "magnetism", "磁性": "magnetism", "hybrid": "hybrid", "bse": "bse", "gw": "gw", "nmr": "nmr", "xas": "xas", "md": "aimd", "分子动力学": "aimd", "mlff": "mlff", "converg": "convergence", "收敛": "convergence", "band": "bands", "能带": "bands", "dos": "dos", "态密度": "dos", "electron-phonon": "electron_phonon", "电子声子": "electron_phonon", "elph": "electron_phonon", "wannier": "wannier", "crpa": "crpa", "dft-d4": "dispersion", "metagga": "meta_gga", "meta-gga": "meta_gga", "bader": "bader", "电荷": "bader", "吸附": "surface", "功函数": "surface", "弹性": "elastic", "应变": "elastic"}
    lower = (title + " " + body[:5000]).lower()
    workflow = " ".join(sorted(value for key, value in workflows.items() if key in lower))
    versions = ",".join(sorted(set(re.findall(r"\bVASP(?:\s+version)?\s*(\d+\.\d+(?:\.\d+)?)\b", title + " " + body[:20000], flags=re.IGNORECASE))))
    return " ".join(tags), " ".join(errors), workflow, versions


def build(args: argparse.Namespace) -> dict[str, int | str]:
    roots = [Path(value).resolve() for value in args.input_root]
    manifest = load_manifest([Path(value).resolve() for value in args.manifest])
    target = Path(args.output).resolve()
    output = target.with_name(target.name + ".building")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    indexed = 0
    skipped = 0
    audit_rows: list[tuple[str, str, str]] = []
    with KnowledgeIndex(output) as index:
        corpus = getattr(args, "corpus", None)
        seen_hashes = set()
        override_ids = set()
        for root in roots:
            if root.is_dir():
                for card in root.rglob("*.md"):
                    source_id = frontmatter_metadata(card.read_text(encoding="utf-8")).get("source_id")
                    if source_id:
                        override_ids.add(source_id)
        if corpus:
            corpus_path = Path(corpus)
            expected = json.loads(corpus_path.with_suffix(".manifest.json").read_text())
            if hashlib.sha256(corpus_path.read_bytes()).hexdigest() != expected["sha256"]:
                raise ValueError("corpus hash mismatch")
            with gzip.open(corpus_path, "rt", encoding="utf-8") as handle:
                corpus_count = 0
                for line in handle:
                    record = json.loads(line)
                    corpus_count += 1
                    if record["source_id"] in override_ids or record["title"] in INTERNAL_CORPUS_TITLES:
                        continue
                    digest = hashlib.sha256(record["body"].encode()).hexdigest()
                    if digest != record["content_hash"]:
                        raise ValueError("corpus body hash mismatch")
                    if digest in seen_hashes:
                        continue
                    index.add(DocumentRecord(**record))
                    seen_hashes.add(digest)
                    indexed += 1
                if corpus_count != expected["documents"]:
                    raise ValueError("corpus document count mismatch")
        for root in roots:
            if root.is_dir():
                for candidate in root.rglob("*"):
                    if candidate.is_file() and forbidden(candidate):
                        audit_rows.append((str(candidate), "skipped", "restricted VASP/POTCAR path"))
        for path, title, body in iter_text_documents(roots, max_bytes=args.max_bytes):
            if internal_evidence(str(path)):
                audit_rows.append((path.name, "skipped", "internal metadata is not scientific evidence"))
                continue
            if research_metadata(path):
                audit_rows.append((str(path), "skipped", "acquisition metadata is not scientific evidence"))
                continue
            if forbidden(path):
                skipped += 1
                continue
            metadata = metadata_for(path, manifest)
            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
            header = frontmatter_metadata(body)
            if metadata["title"]:
                title = metadata["title"]
            elif header.get("title"):
                title = header["title"]
            for key in ("source_type", "status", "workflow", "versions", "applicability", "source_id", "url", "license", "retrieved_at"):
                if header.get(key):
                    metadata[key] = header[key]
            if not path.is_relative_to(PACKAGE_ROOT):
                metadata = classify_external(path, metadata)
            if metadata.get("source_type") == "implementation_evidence":
                metadata, title = enrich_implementation_provenance(path, metadata, roots, title)
            if digest in seen_hashes:
                if metadata.get("source_type") == "implementation_evidence":
                    refresh_duplicate_implementation(index, digest, metadata, title)
                continue
            seen_hashes.add(digest)
            tags, errors, workflow, versions = keywords(title, body)
            tags = " ".join(dict.fromkeys(filter(None, (tags, header.get("tags", ""), header.get("categories", "")))))
            workflow = " ".join(dict.fromkeys(filter(None, (workflow, metadata.get("workflow", "")))))
            versions = " ".join(dict.fromkeys(filter(None, (versions, metadata.get("versions", "")))))
            if "lvthw-selected" in str(path):
                metadata["source_type"] = "author_document"
                metadata["url"] = "https://github.com/BigBroSci-LVTHW/LVTHW/blob/master/source/_posts/" + path.name
            # Document hashes identify the indexed normalized text. Raw HTML
            # snapshot hashes remain in the provenance manifest.
            portable_path = "references/" + str(path.relative_to(root)) if root.name == "references" else "corpus/" + digest[:24] + path.suffix
            index.add(DocumentRecord(title=title, body=body, path=portable_path, url=metadata["url"], source_type=metadata["source_type"], source_id=metadata.get("source_id", ""), tags=tags, errors=errors, workflow=workflow, versions=versions, applicability=metadata.get("applicability", "") or workflow, status=metadata.get("status", "confirmed"), content_hash=hashlib.sha256(body.encode("utf-8")).hexdigest(), license=metadata.get("license") or "unknown; consult upstream terms", retrieved_at=metadata.get("retrieved_at") or "unknown"))
            indexed += 1
        for row in audit_rows:
            index.connection.execute("INSERT INTO audit VALUES (?, ?, ?)", row)
        acquisition_manifest = Path(__file__).resolve().parents[1] / "references/acquisition-manifest.json"
        if acquisition_manifest.exists():
            acquisition = json.loads(acquisition_manifest.read_text(encoding="utf-8"))
            for record in acquisition.get("records", []):
                index.connection.execute("UPDATE sources SET retrieved_at=? WHERE source_id=? AND (retrieved_at IS NULL OR retrieved_at='' OR retrieved_at LIKE 'unknown%')", (record["retrieved_at"], record["source_id"]))
        index.commit()
        skipped += len(audit_rows)
        source_count = index.connection.execute("SELECT count(*) FROM sources").fetchone()[0]
        official_count = index.connection.execute("SELECT count(*) FROM documents WHERE source_type = 'official'").fetchone()[0]
        reviewed_count = index.connection.execute("SELECT count(*) FROM documents WHERE source_type != 'official'").fetchone()[0]
    output.replace(target)
    output = target
    package_root = Path(__file__).resolve().parents[1]
    try:
        database_label = str(output.relative_to(package_root))
    except ValueError:
        # A disposable rebuild may write outside the package; its manifest is
        # still useful locally, but must not embed a machine-specific path.
        database_label = output.name
    digest = hashlib.sha256()
    with output.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    summary = {
        "schema_version": "1",
        "indexed": indexed,
        "skipped": skipped,
        "sources": source_count,
        "official": official_count,
        "reviewed": reviewed_count,
        "database": database_label,
        "database_bytes": output.stat().st_size,
        "database_sha256": digest.hexdigest(),
        "database_content_sha256": database_content_sha256(output),
        "built_at": datetime.now(UTC).isoformat(),
        "redistribution": "internal-use; review source terms before redistribution",
    }
    manifest_path = output.with_name(output.stem + ".manifest.json")
    manifest_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary["manifest"] = str(manifest_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", action="append", default=[])
    parser.add_argument("--corpus", help="Portable normalized .jsonl.gz corpus; defaults to packaged corpus when no inputs are supplied")
    parser.add_argument("--manifest", action="append", default=[])
    parser.add_argument("--output", required=True)
    parser.add_argument("--max-bytes", type=int, default=0, help="Maximum bytes for non-HTML text files; 0 means no limit")
    args = parser.parse_args()
    if not args.input_root and not args.corpus:
        args.corpus = str(Path(__file__).resolve().parents[1] / "assets/corpus.jsonl.gz")
        args.input_root = [str(Path(__file__).resolve().parents[1] / "references")]
    # A relocated package must rebuild with the same provenance mapping as the
    # packaged release.  Keeping these defaults here also makes the one-command
    # offline rebuild deterministic while still allowing explicit manifests.
    if not args.manifest:
        package_root = Path(__file__).resolve().parents[1]
        for candidate in (package_root / "references/expanded-source-manifest.json", package_root / "references/acquisition-manifest.json"):
            if candidate.exists():
                args.manifest.append(str(candidate))
    build(args)


if __name__ == "__main__":
    main()
