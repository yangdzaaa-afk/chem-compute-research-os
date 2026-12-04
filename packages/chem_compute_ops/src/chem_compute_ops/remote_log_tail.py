"""Bounded, read-only log observations over the existing remote runner.

Transport content is consumed in memory; callers persist metadata and recognized
diagnostic codes, never arbitrary log text. No remote file is written.
"""

from __future__ import annotations

import base64
import hashlib
import json
import posixpath
import re
from typing import Any

from chem_compute_core.runtime_support import quote_linux_args, remote_read_path_blocker

LOG_TAIL_MAX_BYTES = 32768
LOG_TAIL_MAX_FILES = 4
_SCHEMA = "chem.compute.log-tail.v1"
_TAIL_SOURCE = """import base64, errno, hashlib, json, os, stat, sys
workdir, names, limit = sys.argv[1], json.loads(sys.argv[2]), int(sys.argv[3])
rows = []
parent = None
try:
    parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    for part in workdir.strip("/").split("/"):
        child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        os.close(parent)
        parent = child
    for name in names:
        row = {"name": name}
        fd = None
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                row["status"] = "unsafe"
            else:
                offset = max(0, before.st_size - limit)
                data = os.pread(fd, min(limit, before.st_size), offset)
                after = os.fstat(fd)
                current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
                if signature(before) != signature(after) or signature(after) != signature(current) or len(data) != before.st_size - offset:
                    row["status"] = "changed"
                else:
                    row.update(status="observed", size_bytes=before.st_size,
                               offset_bytes=offset, captured_bytes=len(data),
                               truncated=offset > 0, mtime_ns=before.st_mtime_ns,
                               tail_sha256=hashlib.sha256(data).hexdigest(),
                               content_base64=base64.b64encode(data).decode("ascii"))
        except OSError as exc:
            row["status"] = "missing" if exc.errno == errno.ENOENT else "unsafe" if exc.errno in (errno.ELOOP, errno.ENOTDIR) else "unavailable"
        finally:
            if fd is not None:
                os.close(fd)
        rows.append(row)
except OSError:
    rows = [{"name": name, "status": "unavailable"} for name in names]
finally:
    if parent is not None:
        os.close(parent)
print(json.dumps({"schema": "chem.compute.log-tail.v1", "files": rows}, separators=(",", ":")))
"""


def build_remote_log_tail_command(*, workdir: str, names: list[str], remote_root: str) -> str:
    if remote_read_path_blocker(workdir, remote_root=remote_root):
        raise ValueError("log_tail_workdir_invalid")
    if (
        any(ord(char) < 32 or ord(char) == 127 for char in workdir)
        or posixpath.normpath(workdir) != workdir
        or not 1 <= len(names) <= LOG_TAIL_MAX_FILES
        or len(set(names)) != len(names)
        or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,159}", name) for name in names)
    ):
        raise ValueError("log_tail_request_invalid")
    return quote_linux_args(
        ["python3", "-c", _TAIL_SOURCE, workdir, json.dumps(names), str(LOG_TAIL_MAX_BYTES)]
    )


def decode_remote_log_tails(stdout: str, *, names: list[str]) -> list[dict[str, Any]]:
    """Reject incomplete, changed or oversized transport frames before domain use."""
    if len(stdout.encode("utf-8")) > LOG_TAIL_MAX_FILES * (LOG_TAIL_MAX_BYTES * 2 + 1024):
        raise ValueError("log_tail_response_too_large")
    try:
        value = json.loads(stdout)
        rows = value["files"]
        if value["schema"] != _SCHEMA or not isinstance(rows, list):
            raise ValueError
        if len(rows) != len(names) or [row["name"] for row in rows] != names:
            raise ValueError
        decoded = []
        for row in rows:
            status = row["status"]
            if status not in {"observed", "missing", "unsafe", "changed", "unavailable"}:
                raise ValueError
            metadata = {"name": row["name"], "status": status}
            if status == "observed":
                content = base64.b64decode(row["content_base64"], validate=True)
                for key in ("size_bytes", "offset_bytes", "captured_bytes", "mtime_ns"):
                    if type(row[key]) is not int or row[key] < 0:
                        raise ValueError
                if (
                    len(content) != row["captured_bytes"]
                    or len(content) > LOG_TAIL_MAX_BYTES
                    or row["offset_bytes"] != max(0, row["size_bytes"] - LOG_TAIL_MAX_BYTES)
                    or row["size_bytes"] - row["offset_bytes"] != len(content)
                    or row["truncated"] is not (row["offset_bytes"] > 0)
                    or row["tail_sha256"] != hashlib.sha256(content).hexdigest()
                ):
                    raise ValueError
                metadata.update(
                    {
                        key: row[key]
                        for key in (
                            "size_bytes",
                            "offset_bytes",
                            "captured_bytes",
                            "mtime_ns",
                            "truncated",
                            "tail_sha256",
                        )
                    }
                )
                metadata["text"] = content.decode("utf-8", errors="replace")
            decoded.append(metadata)
        return decoded
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError("log_tail_response_invalid") from exc
