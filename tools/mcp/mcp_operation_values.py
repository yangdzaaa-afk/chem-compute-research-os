"""Shared scalar and path helpers for MCP operation adapters."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from chem_mcp_shared import JsonDict
from chem_mcp_shared import local_command_path as resolve_local_command
from chem_mcp_shared import normalize_remote_target as resolve_remote_target


def parse_marker(stdout: str, marker: str) -> str | None:
    prefix = marker + "|"
    for line in stdout.splitlines():
        if line.startswith(prefix):
            return line.split("|", 1)[1].strip()
    return None


def normalize_remote_path_text(value: str) -> str:
    return value.strip().rstrip("/")


def execution_status_ok(execution: JsonDict) -> bool:
    if execution.get("status") in {"fixture", "completed", "ok"}:
        return True
    return all(
        isinstance(item, dict) and item.get("status") in {"fixture", "completed", "ok"}
        for item in execution.get("results") or []
    )


def path_basename(path: str) -> str:
    normalized = path.rstrip("/\\")
    return re.split(r"[/\\]", normalized)[-1] if normalized else normalized


def positive_int(value: object, *, default: int) -> int:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def remote_path_under(path: str, parent: str) -> bool:
    normalized_path = normalize_remote_path_text(path)
    normalized_parent = normalize_remote_path_text(parent)
    return normalized_path == normalized_parent or normalized_path.startswith(
        normalized_parent + "/"
    )


def invalid_remote_artifact_pattern(name: str) -> bool:
    normalized = name.replace("\\", "/")
    return (
        not name
        or "\x00" in name
        or "\n" in name
        or "\r" in name
        or normalized.startswith("/")
        or ".." in normalized.split("/")
    )


def local_command_path(tool_id: str) -> str:
    return resolve_local_command(tool_id)


def quote_linux(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def quote_linux_args(values: list[str]) -> str:
    return " ".join(quote_linux(value) for value in values)


def local_checksum(*, path: Path, algorithm: str) -> JsonDict:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return {
        "status": "ok",
        "location": "local",
        "path": str(path),
        "algorithm": algorithm,
        "hexdigest": digest.hexdigest(),
        "size": path.stat().st_size,
        "qualification_boundary": "checksum verifies bytes only; not artifact promotion or scientific success",
        "can_promote_to_success": False,
    }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_float_values(text: str) -> list[float]:
    return [
        float(match) for match in re.findall(r"[+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?", text)
    ]


def normalize_remote_target(target: str | None) -> str:
    return resolve_remote_target(target)


def compact_text(text: str, max_chars: int = 500) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3] + "..."


def classify_tool_side_effect(tool_id: str) -> str:
    lower = tool_id.lower()
    if lower in {"git", "uv", "python", "pip", "node", "npm", "pnpm", "npx"}:
        return "P1_local_process"
    if lower in {"7z", "pdflatex", "xelatex", "lualatex", "latex", "bibtex", "biber"}:
        return "P2_local_file_write"
    if lower in {"rclone", "rsync", "scp", "sftp", "ssh"}:
        return "P3_transfer_or_remote"
    return "P2_local_science_tool"
