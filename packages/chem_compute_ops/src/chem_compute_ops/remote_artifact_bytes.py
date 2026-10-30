"""Exact binary reads through the existing text-based remote-command transport."""

from __future__ import annotations

import base64
import json
import re
from hashlib import sha256

from chem_compute_ops.remote_artifact_manifest import (
    _reject_constant,
    _unique_object,
    validate_manifest_request,
)

ARTIFACT_BYTES_VERSION = "chem.compute.remote-artifact-bytes.v1"

# As in the manifest protocol, only fixed source is executable. File identity
# and size are separate argv. The remote program never writes or follows links.
_READ_BYTES_PROGRAM = """import base64
import hashlib
import json
import os
import stat
import sys

def identity(value):
    return (value.st_dev, value.st_ino, value.st_mode, value.st_size,
            value.st_mtime_ns, value.st_ctime_ns)

name, size_text, expected_hash = sys.argv[1:]
size = int(size_text)
if (size < 0 or name in ("", ".", "..") or "/" in name
        or any(c in name for c in "\\r\\n\\0")
        or len(expected_hash) != 64
        or any(c not in "0123456789abcdef" for c in expected_hash)):
    raise ValueError("invalid artifact byte request")
path_before = os.stat(name, follow_symlinks=False)
if not stat.S_ISREG(path_before.st_mode) or path_before.st_size != size:
    raise ValueError("artifact is not a regular file with its original size")
fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
with os.fdopen(fd, "rb", buffering=0) as stream:
    before = os.fstat(stream.fileno())
    if not stat.S_ISREG(before.st_mode) or identity(before) != identity(path_before):
        raise ValueError("artifact changed before reading")
    chunks = []
    digest = hashlib.sha256()
    received = 0
    while True:
        block = stream.read(min(1048576, size - received + 1))
        if not block:
            break
        received += len(block)
        if received > size:
            raise ValueError("artifact exceeded its original size")
        digest.update(block)
        chunks.append(block)
    after = os.fstat(stream.fileno())
    path_after = os.stat(name, follow_symlinks=False)
    if (identity(before) != identity(after) or identity(after) != identity(path_after)
            or received != size or digest.hexdigest() != expected_hash):
        raise ValueError("artifact bytes differ from original collection")
print(json.dumps({"schema_version": "chem.compute.remote-artifact-bytes.v1",
                  "filename": name, "sha256": expected_hash, "byte_size": size,
                  "content_base64": base64.b64encode(b"".join(chunks)).decode("ascii")},
                 separators=(",", ":"), allow_nan=False))
"""


def artifact_bytes_command(filename: str, *, expected_sha256: str, byte_size: int) -> list[str]:
    """Command identity for explicit current authorization, not an authority grant."""
    validate_manifest_request([filename], byte_size)
    if (
        not isinstance(expected_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None
    ):
        raise ValueError("artifact byte request requires the original SHA-256")
    return [
        "python3",
        "-c",
        "exec(" + repr(_READ_BYTES_PROGRAM) + ")",
        filename,
        str(byte_size),
        expected_sha256,
    ]


def parse_artifact_bytes(
    stdout: str, *, filename: str, expected_sha256: str, byte_size: int
) -> bytes:
    artifact_bytes_command(filename, expected_sha256=expected_sha256, byte_size=byte_size)
    encoded_length = 4 * ((byte_size + 2) // 3)
    # Permit JSON whitespace within a fixed envelope, never an unbounded base64
    # value or unrelated payload. Transport capture itself is not a RAM sandbox.
    if not isinstance(stdout, str) or len(stdout) > (
        encoded_length + len(json.dumps(filename)) + 512
    ):
        raise ValueError("artifact byte response exceeds its declared envelope")
    try:
        payload = json.loads(
            stdout, object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
    except RecursionError as exc:
        raise ValueError("artifact byte response nesting is invalid") from exc
    if (
        not isinstance(payload, dict)
        or set(payload) != {"schema_version", "filename", "sha256", "byte_size", "content_base64"}
        or payload["schema_version"] != ARTIFACT_BYTES_VERSION
        or payload["filename"] != filename
        or payload["sha256"] != expected_sha256
        or type(payload["byte_size"]) is not int
        or payload["byte_size"] != byte_size
        or not isinstance(payload["content_base64"], str)
        or len(payload["content_base64"]) != encoded_length
    ):
        raise ValueError("artifact byte response identity, size or encoding is invalid")
    try:
        content = base64.b64decode(payload["content_base64"], validate=True)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("artifact byte response base64 is invalid") from exc
    if (
        len(content) != byte_size
        or base64.b64encode(content).decode("ascii") != payload["content_base64"]
        or sha256(content).hexdigest() != expected_sha256
    ):
        raise ValueError("artifact bytes differ from original collection hash or size")
    return content
