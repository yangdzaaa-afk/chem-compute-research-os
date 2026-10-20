"""Bounded-memory complete log consumption with byte identity and mutation checks."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any


def scan_text_log(
    path: Path, consume: Callable[[str], Any], *, buffer_bytes: int = 1_000_000
) -> dict[str, Any]:
    if buffer_bytes < 128:
        raise ValueError("buffer_bytes must be at least 128")
    digest = hashlib.sha256()
    consumed = 0
    with path.open("rb") as handle:
        initial = handle.fileno()
        import os

        before = os.fstat(initial)
        block = bytearray()
        while line := handle.readline(max(buffer_bytes, 65_536) + 1):
            if len(line) > max(buffer_bytes, 65_536):
                raise ValueError("log_line_exceeds_buffer_limit")
            digest.update(line)
            consumed += len(line)
            block.extend(line)
            if len(block) >= buffer_bytes:
                consume(block.decode("utf-8", errors="replace"))
                block.clear()
        if block:
            consume(block.decode("utf-8", errors="replace"))
        after = os.fstat(initial)
    current = path.stat()
    unchanged = (
        before.st_ino == current.st_ino
        and before.st_dev == current.st_dev
        and before.st_size == after.st_size == current.st_size == consumed
        and before.st_mtime_ns == after.st_mtime_ns == current.st_mtime_ns
    )
    return {
        "read_strategy": "stream",
        "source_bytes": before.st_size,
        "consumed_bytes": consumed,
        "consumed_byte_ranges": [[0, consumed]],
        "source_sha256": digest.hexdigest(),
        "source_unchanged": unchanged,
        "truncated": not unchanged,
    }
