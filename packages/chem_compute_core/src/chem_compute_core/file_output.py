"""Exclusive creation for generated artifacts; never truncate an existing name."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


def write_new_text(
    path: Path, text: str, *, encoding: str = "utf-8", errors: str = "strict"
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding=encoding, errors=errors) as handle:
        return handle.write(text)


def write_new_bytes(path: Path, data: bytes) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        return handle.write(data)


def publish_new_bytes(path: Path, data: bytes) -> int:
    """Expose complete new bytes under an exclusive final name.

    Stage in the destination directory, flush and sync the file, then publish
    using a hard link, which fails if the final name already exists. There is
    no replace/copy fallback on filesystems without hard-link support. This is
    one-file atomic visibility, not a multi-file or power-loss transaction.
    A killed process may leave a staging file; unknown staging files are never
    scanned or removed. Cleanup failure after publication leaves a complete
    destination and raises; recovery must inspect it, never remove it blindly.
    Callers own destination scope and write authorization.
    """
    if not isinstance(data, bytes):
        raise TypeError("published file content must be bytes")
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"cannot replace existing destination: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    staging_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=".chem-publish-", suffix=".tmp", delete=False
        ) as handle:
            staging_path = Path(handle.name)
            written = handle.write(data)
            if written != len(data):
                raise OSError("incomplete staging file write")
            handle.flush()
            os.fsync(handle.fileno())
        os.link(staging_path, path)
        return written
    finally:
        if staging_path is not None:
            primary_error = sys.exception()
            try:
                staging_path.unlink(missing_ok=True)
            except OSError as cleanup_error:
                if primary_error is None:
                    raise
                primary_error.add_note(f"staging cleanup failed: {cleanup_error}")
