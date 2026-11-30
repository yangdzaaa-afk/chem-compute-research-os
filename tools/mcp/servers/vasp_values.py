"""VASP path, identity and backend value normalization."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from chem_mcp_shared import JsonDict, optional_string

WINDOWS_PATHS = os.name == "nt"


def file_sha256_ref(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def stable_json_hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def path_redacted(path: Path) -> str:
    return f"<redacted>/{path.name}"


def slugify_logical_task_id(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "task"


def is_remote_backend(value: object) -> bool:
    return str(value or "local").strip().lower() in {"remote", "ssh"}


def resolve_vasp_backend(arguments: JsonDict) -> str:
    explicit = optional_string(arguments.get("backend"))
    if explicit:
        return explicit.strip().lower()
    for key in ["workdir", "project_root", "manifest_path"]:
        value = optional_string(arguments.get(key))
        if value and is_absolute_remote_path(value):
            return "remote"
    for value in arguments.get("task_dirs") or []:
        if is_absolute_remote_path(str(value)):
            return "remote"
    return "local"


def is_absolute_remote_path(value: str) -> bool:
    text = value.strip()
    if re.match(r"^[A-Za-z]:[\\/]", text):
        return False
    return text.startswith(("/home/", "/mnt/", "/scratch/", "/work/", "/public/"))


def path_display(raw_path: str, local_path: Path | None) -> str:
    return str(local_path) if local_path is not None else raw_path


def path_name(raw_path: str) -> str:
    normalized = raw_path.rstrip("/\\")
    return re.split(r"[\\/]", normalized)[-1] if normalized else ""


def path_parent(raw_path: str) -> str:
    normalized = raw_path.rstrip("/\\")
    parts = re.split(r"[\\/]", normalized)
    if len(parts) <= 1:
        return "."
    separator = "/" if "/" in raw_path else "\\"
    if raw_path.startswith("/") and separator == "/":
        return "/" + "/".join(parts[1:-1])
    return separator.join(parts[:-1])


def join_path(parent: str, name: str) -> str | Path:
    if parent in {"", "."}:
        return name
    separator = "/" if "/" in parent else "\\"
    return parent.rstrip("/\\") + separator + name
