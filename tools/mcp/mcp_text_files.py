"""Bounded text source discovery and confined file reads."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from chem_mcp_shared import JsonDict

TEXT_SUFFIXES = {".md", ".txt", ".py", ".yaml", ".yml", ".json", ".toml", ".ps1", ".bat", ".cmd"}


SKIP_DIR_NAMES = {".git", ".venv", "__pycache__", "node_modules", ".mypy_cache", ".ruff_cache"}


def iter_text_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            yield path


def flatten_yaml_items(value: Any) -> Iterable[JsonDict]:
    if isinstance(value, dict):
        if any(str(key).endswith("id") or str(key) == "anchor_id" for key in value):
            yield value
        for child in value.values():
            yield from flatten_yaml_items(child)
    elif isinstance(value, list):
        for child in value:
            yield from flatten_yaml_items(child)


def bounded_path(root: Path, raw_path: str) -> Path:
    root_resolved = root.resolve()
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = root / raw_path
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"path is outside allowed root: {raw_path}") from exc
    if not resolved.exists():
        raise FileNotFoundError(str(resolved))
    return resolved


def resolve_under_any_root(raw_path: str, roots: list[Path]) -> Path:
    candidate = Path(raw_path)
    if candidate.is_absolute() and candidate.exists():
        resolved = candidate.resolve()
        for root in roots:
            try:
                resolved.relative_to(root.resolve())
                return resolved
            except ValueError:
                continue
    for root in roots:
        try:
            return bounded_path(root, raw_path)
        except (FileNotFoundError, ValueError):
            continue
    raise FileNotFoundError(raw_path)


def read_text_window(*, path: Path, start_line: int, max_lines: int, max_chars: int) -> JsonDict:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    start_index = max(0, start_line - 1)
    selected = lines[start_index : start_index + max_lines]
    content = "\n".join(selected)
    if len(content) > max_chars:
        content = content[: max_chars - 20] + "\n...[truncated]"
    return {
        "status": "ok",
        "path": str(path),
        "start_line": start_index + 1,
        "end_line": start_index + len(selected),
        "total_lines": len(lines),
        "content": content,
    }
