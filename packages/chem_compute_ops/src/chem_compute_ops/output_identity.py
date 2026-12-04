"""Narrow byte-binding adapter for existing daily collectors and parsers.

No storage authority or scientific qualification is created here. Parsers read a
private snapshot; directory discovery can never extend a remote collection.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

_NAME = re.compile(
    r"(?:[A-Za-z0-9_.-]{1,128}|[0-9]{2,3}/(?:POSCAR|CONTCAR|OUTCAR|OSZICAR|vasprun\.xml|vasp\.err))"
)
_DIGEST = re.compile(r"[a-fA-F0-9]{64}")
_MAX_BYTES = 128_000_000


def safe_file_identity(value: object) -> dict[str, dict[str, Any]]:
    """Keep only portable names and content facts, never paths or arbitrary text."""
    safe: dict[str, dict[str, Any]] = {}
    if not isinstance(value, Mapping):
        return safe
    for name, item in value.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name) or name in {".", ".."}:
            continue
        if not isinstance(item, Mapping):
            continue
        digest, size = item.get("sha256"), item.get("bytes")
        if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
            continue
        safe[name] = {
            "sha256": digest.lower(),
            "bytes": size if type(size) is int and size >= 0 else None,
        }
    return safe


def _read(path: Path, *, max_bytes: int = _MAX_BYTES) -> bytes:
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
        raise ValueError("output_symlink_forbidden")
    if not path.is_file():
        raise ValueError("output_missing_or_too_large")
    before = path.stat()
    if before.st_size > max_bytes:
        code = (
            "output_bytes_budget_exceeded" if max_bytes < _MAX_BYTES
            else "output_missing_or_too_large"
        )
        raise ValueError(code)
    with path.open("rb") as handle:
        data = handle.read(max_bytes + 1)
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) or len(data) != before.st_size:
        raise ValueError("output_changed_during_capture")
    return data


def collected_file_identity(collection: dict[str, Any], *, project_root: Path) -> dict[str, dict[str, Any]]:
    """Verify existing collection receipts by streaming, including large trajectories."""
    identity = {}
    for item in collection.get("artifacts", []):
        name = item.get("name") if isinstance(item, dict) else None
        raw_path = item.get("local_path") or item.get("path") if isinstance(item, dict) else None
        if (
            not isinstance(name, str)
            or not _NAME.fullmatch(name)
            or name in {".", ".."}
            or name in identity
        ):
            raise ValueError("output_manifest_name_invalid")
        if not raw_path:
            raise ValueError("output_manifest_path_missing")
        path = Path(raw_path)
        if (
            tuple(path.parts[-len(Path(name).parts):]) != Path(name).parts
            or not path.resolve().is_relative_to(project_root.resolve())
        ):
            raise ValueError("output_manifest_path_mismatch")
        if (
            path.is_symlink()
            or any(parent.is_symlink() for parent in path.parents)
            or not path.is_file()
        ):
            raise ValueError("output_missing_or_symlink")
        before = path.stat()
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        after = path.stat()
        if (before.st_ino, before.st_mtime_ns, before.st_ctime_ns, before.st_size) != (
            after.st_ino,
            after.st_mtime_ns,
            after.st_ctime_ns,
            after.st_size,
        ):
            raise ValueError("output_changed_during_capture")
        declared = item.get("local_sha256") or item.get("sha256")
        if not isinstance(declared, str) or declared.lower() != digest:
            raise ValueError("output_manifest_hash_mismatch")
        for key in ("local_sha256", "remote_sha256", "sha256"):
            if item.get(key) is not None and str(item[key]).lower() != digest:
                raise ValueError("output_manifest_hash_mismatch")
        size = item.get("size", item.get("bytes"))
        if size is not None and (type(size) is not int or size != before.st_size):
            raise ValueError("output_manifest_size_mismatch")
        identity[name] = {"sha256": digest, "bytes": before.st_size}
    return identity


@dataclass(frozen=True)
class OutputSnapshot:
    directory: Path
    identity: dict[str, dict[str, Any]]
    origin: str


@contextmanager
def verified_output_bytes_snapshot(
    contents: Mapping[str, bytes],
    *,
    identity: Mapping[str, dict[str, Any]],
    max_bytes: int,
    max_total_bytes: int,
    temporary_root: Path | None = None,
) -> Iterator[OutputSnapshot]:
    """Expose only exact, bounded memory bytes in a private temporary directory.

    Every source and budget is checked before creating the directory. This
    does not authenticate the supplied identity or grant persistent storage
    authority; callers retain and revalidate their original source receipts.
    Callers may select their verified external temporary root explicitly.
    """
    if (
        type(max_bytes) is not int
        or not 0 <= max_bytes <= _MAX_BYTES
        or type(max_total_bytes) is not int
        or max_total_bytes < 0
    ):
        raise ValueError("output_bytes_budget_invalid")
    if not isinstance(contents, Mapping) or not isinstance(identity, Mapping):
        raise ValueError("output_bytes_mapping_invalid")
    payloads = dict(contents)
    declared = dict(identity)
    if not payloads or payloads.keys() != declared.keys():
        raise ValueError("output_bytes_identity_keys_mismatch")
    checked = {}
    total_bytes = 0
    for name, data in payloads.items():
        if type(name) is not str or not _NAME.fullmatch(name) or name in {".", ".."}:
            raise ValueError("output_name_invalid")
        if type(data) is not bytes:
            raise ValueError("output_bytes_content_invalid")
        item = declared[name]
        if not isinstance(item, Mapping) or set(item) != {"sha256", "bytes"}:
            raise ValueError("output_bytes_identity_invalid")
        expected_digest, size = item["sha256"], item["bytes"]
        if (
            type(expected_digest) is not str
            or not _DIGEST.fullmatch(expected_digest)
            or type(size) is not int
            or size < 0
            or size != len(data)
        ):
            raise ValueError("output_bytes_identity_invalid")
        total_bytes += len(data)
        if len(data) > max_bytes or total_bytes > max_total_bytes:
            raise ValueError("output_bytes_budget_exceeded")
        actual_digest = hashlib.sha256(data).hexdigest()
        if actual_digest != expected_digest.lower():
            raise ValueError("output_bytes_hash_mismatch")
        checked[name] = {"sha256": actual_digest, "bytes": len(data)}
    with TemporaryDirectory(prefix="chem-output-parse-", dir=temporary_root) as temporary:
        directory = Path(temporary).resolve(strict=True)
        for name, data in payloads.items():
            (directory / name).parent.mkdir(parents=True, exist_ok=True)
            if (directory / name).write_bytes(data) != len(data):
                raise OSError("output_bytes_snapshot_write_incomplete")
        yield OutputSnapshot(directory, checked, "collected_bytes")


@contextmanager
def verified_output_snapshot(
    paths: Sequence[Path],
    *,
    collection: dict[str, Any] | None = None,
    relative_root: Path | None = None,
    max_total_bytes: int | None = None,
) -> Iterator[OutputSnapshot]:
    if max_total_bytes is not None and (type(max_total_bytes) is not int or max_total_bytes < 0):
        raise ValueError("output_bytes_budget_invalid")
    candidates = {
        path.relative_to(relative_root).as_posix() if relative_root is not None else path.name: path
        for path in paths
    }
    selected: dict[str, tuple[Path, dict[str, Any] | None]] = {}
    if collection is not None:
        if collection.get("collection_status") != "completed":
            raise ValueError("output_collection_incomplete")
        artifacts = collection.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts:
            raise ValueError("output_collection_empty")
        seen = set()
        for item in artifacts:
            if not isinstance(item, dict):
                raise ValueError("output_manifest_invalid")
            name = item.get("name")
            if not isinstance(name, str) or not _NAME.fullmatch(name) or name in seen:
                raise ValueError("output_manifest_name_invalid")
            seen.add(name)
            if name not in candidates:
                continue
            path = candidates[name]
            raw_path = item.get("local_path") or item.get("path")
            if not raw_path or Path(raw_path).absolute() != path.absolute():
                raise ValueError("output_manifest_path_mismatch")
            selected[name] = (path, item)
        if not selected:
            raise ValueError("output_parser_source_missing")
    else:
        selected = {
            name: (path, None)
            for name, path in candidates.items()
            if path.exists() or path.is_symlink()
        }
    identity: dict[str, dict[str, Any]] = {}
    remaining = max_total_bytes
    with TemporaryDirectory(prefix="chem-output-parse-") as temporary:
        directory = Path(temporary)
        for name, (path, item) in selected.items():
            if not _NAME.fullmatch(name) or name in {".", ".."}:
                raise ValueError("output_name_invalid")
            max_bytes = _MAX_BYTES if remaining is None else min(remaining, _MAX_BYTES)
            data = _read(path, max_bytes=max_bytes)
            if remaining is not None:
                remaining -= len(data)
            digest = hashlib.sha256(data).hexdigest()
            if item is not None:
                declared = item.get("local_sha256") or item.get("sha256")
                if not isinstance(declared, str) or declared.lower() != digest:
                    raise ValueError("output_manifest_hash_mismatch")
                for field in ("remote_sha256", "sha256", "local_sha256"):
                    if item.get(field) is not None and str(item[field]).lower() != digest:
                        raise ValueError("output_manifest_hash_mismatch")
                size = item.get("size", item.get("bytes"))
                if size is not None and (type(size) is not int or size != len(data)):
                    raise ValueError("output_manifest_size_mismatch")
            (directory / name).parent.mkdir(parents=True, exist_ok=True)
            (directory / name).write_bytes(data)
            identity[name] = {"sha256": digest, "bytes": len(data)}
        yield OutputSnapshot(
            directory, identity, "collected" if collection is not None else "local_import"
        )
        for name, (path, _item) in selected.items():
            try:
                recheck_limit = _MAX_BYTES if max_total_bytes is None else int(identity[name]["bytes"])
                digest = hashlib.sha256(_read(path, max_bytes=recheck_limit)).hexdigest()
            except (ValueError, OSError) as exc:
                raise ValueError("output_changed_during_parse") from exc
            if digest != identity[name]["sha256"]:
                raise ValueError("output_changed_during_parse")
