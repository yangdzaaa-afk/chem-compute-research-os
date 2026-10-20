"""Exclusive creation for generated artifacts; never truncate an existing name."""

from __future__ import annotations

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
