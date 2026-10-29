"""Bounded read-only manifest protocol for the profile-bound SSH runner."""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

ARTIFACT_MANIFEST_VERSION = "chem.compute.remote-artifact-manifest.v1"

# This fixed program is passed as one quoted argv value. repr preserves its
# newlines as literal escapes for transports that reject control characters;
# filenames and budget are separate argv, never interpolated into Python code.
_READ_MANIFEST_PROGRAM = """import hashlib
import json
import os
import stat
import sys

def identity(value):
    return (value.st_dev, value.st_ino, value.st_mode, value.st_size,
            value.st_mtime_ns, value.st_ctime_ns)

def collect(name, remaining):
    path_before = os.stat(name, follow_symlinks=False)
    if not stat.S_ISREG(path_before.st_mode) or path_before.st_size > remaining:
        raise ValueError("collection requires a regular file within the byte budget")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb", buffering=0) as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or identity(before) != identity(path_before):
            raise ValueError("collection file changed before reading")
        digest = hashlib.sha256()
        size = 0
        while True:
            block = stream.read(min(1048576, remaining - size + 1))
            if not block:
                break
            size += len(block)
            if size > remaining:
                raise ValueError("collection exceeds the byte budget")
            digest.update(block)
        after = os.fstat(stream.fileno())
        path_after = os.stat(name, follow_symlinks=False)
        if (identity(before) != identity(after) or identity(after) != identity(path_after)
                or size != after.st_size):
            raise ValueError("collection file changed while reading")
    return {"filename": name, "sha256": digest.hexdigest(), "byte_size": size}

budget = int(sys.argv[1])
names = sys.argv[2:]
if (budget < 0 or not names or len(names) != len(set(names))
        or any(n in ("", ".", "..") or "/" in n
               or any(c in n for c in "\\r\\n\\0") for n in names)):
    raise ValueError("invalid collection request")
artifacts = []
remaining = budget
for name in names:
    item = collect(name, remaining)
    artifacts.append(item)
    remaining -= item["byte_size"]
print(json.dumps({"schema_version": "chem.compute.remote-artifact-manifest.v1",
                  "artifacts": artifacts}, separators=(",", ":"), allow_nan=False))
"""


def validate_manifest_request(filenames: list[str], max_bytes: int) -> None:
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("collection byte budget must be a nonnegative integer")
    if (
        not filenames
        or len(filenames) != len(set(filenames))
        or any(
            not name
            or PurePosixPath(name).name != name
            or name in {".", ".."}
            or any(character in name for character in "\r\n\0")
            for name in filenames
        )
    ):
        raise ValueError("collection requires unique safe declared filenames")


def artifact_manifest_command(filenames: list[str], max_bytes: int) -> list[str]:
    return [
        "python3",
        "-c",
        "exec(" + repr(_READ_MANIFEST_PROGRAM) + ")",
        str(max_bytes),
        *filenames,
    ]


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate collection manifest key")
        value[key] = item
    return value


def _reject_constant(value: str) -> None:
    raise ValueError("non-finite collection manifest value")


def parse_artifact_manifest(
    stdout: str, *, filenames: list[str], max_bytes: int
) -> dict[str, tuple[str, int]]:
    validate_manifest_request(filenames, max_bytes)
    try:
        payload = json.loads(
            stdout, object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
    except RecursionError as exc:
        raise ValueError("collection manifest nesting is invalid") from exc
    if (
        not isinstance(payload, dict)
        or set(payload) != {"schema_version", "artifacts"}
        or payload["schema_version"] != ARTIFACT_MANIFEST_VERSION
        or not isinstance(payload["artifacts"], list)
        or len(payload["artifacts"]) != len(filenames)
    ):
        raise ValueError("collection manifest version or coverage is invalid")
    found: dict[str, tuple[str, int]] = {}
    for item in payload["artifacts"]:
        if not isinstance(item, dict) or set(item) != {"filename", "sha256", "byte_size"}:
            raise ValueError("collection manifest artifact is invalid")
        name, digest, size = item["filename"], item["sha256"], item["byte_size"]
        if (
            not isinstance(name, str)
            or name not in filenames
            or name in found
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or type(size) is not int
            or size < 0
        ):
            raise ValueError("collection manifest identity, hash or size is invalid")
        found[name] = (digest, size)
    if set(found) != set(filenames) or sum(size for _, size in found.values()) > max_bytes:
        raise ValueError("collection manifest coverage or byte budget is invalid")
    return found
