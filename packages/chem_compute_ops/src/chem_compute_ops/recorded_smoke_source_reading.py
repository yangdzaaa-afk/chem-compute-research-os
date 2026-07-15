from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


class RecordedSmokeSourceReadError(ValueError):
    pass


@dataclass(slots=True)
class RecordedSmokeSourceReadPlan:
    planned_bytes: int = 0
    _sizes_by_path: dict[Path, int] = field(default_factory=dict)

    def add(self, path: Path, *, reads: int = 1) -> int:
        if type(reads) is not int or reads < 1:
            raise ValueError("source read count must be a positive integer")
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise RecordedSmokeSourceReadError(
                f"recorded source file is unavailable during planning: {path.name}"
            ) from exc
        existing_size = self._sizes_by_path.get(path)
        if existing_size is not None and existing_size != size:
            raise RecordedSmokeSourceReadError(
                f"source file size changed during planning: {path.name}"
            )
        self._sizes_by_path[path] = size
        self.planned_bytes += size * reads
        return size

    def expected_size(self, path: Path) -> int:
        try:
            return self._sizes_by_path[path]
        except KeyError as exc:
            raise RecordedSmokeSourceReadError(
                f"source file is missing from the read plan: {path.name}"
            ) from exc


@dataclass(slots=True)
class BoundedRecordedSmokeSourceReader:
    max_bytes: int
    bytes_read: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        if type(self.max_bytes) is not int or self.max_bytes < 0:
            raise ValueError("source read budget must be a non-negative integer")

    def read_exact(self, path: Path, *, expected_size: int) -> bytes:
        if type(expected_size) is not int or expected_size < 0:
            raise ValueError("expected source size must be a non-negative integer")
        remaining = self.max_bytes - self.bytes_read
        try:
            path_size = path.stat().st_size
        except OSError as exc:
            raise RecordedSmokeSourceReadError(
                f"recorded source file is unavailable before reading: {path.name}"
            ) from exc
        if max(path_size, expected_size) > remaining:
            raise RecordedSmokeSourceReadError(
                f"source read budget exceeded before reading {path.name}"
            )
        if path_size != expected_size:
            raise RecordedSmokeSourceReadError(
                f"source file size changed after admission: {path.name}"
            )

        try:
            with path.open("rb") as stream:
                opened_size = os.fstat(stream.fileno()).st_size
                if max(opened_size, expected_size) > remaining:
                    raise RecordedSmokeSourceReadError(
                        f"source read budget exceeded before reading {path.name}"
                    )
                if opened_size != expected_size:
                    raise RecordedSmokeSourceReadError(
                        f"source file size changed after admission: {path.name}"
                    )
                content = stream.read(expected_size)
                self.bytes_read += len(content)
                final_size = os.fstat(stream.fileno()).st_size
        except RecordedSmokeSourceReadError:
            raise
        except OSError as exc:
            raise RecordedSmokeSourceReadError(
                f"recorded source file could not be read: {path.name}"
            ) from exc

        if len(content) != expected_size or final_size != expected_size:
            raise RecordedSmokeSourceReadError(
                f"source file size changed while reading: {path.name}"
            )
        return content


def source_read_budget(resource_limits: dict[str, object]) -> int:
    value = resource_limits.get("source_read_bytes")
    if type(value) is not int or value < 0:
        raise RecordedSmokeSourceReadError(
            "source_read_bytes must be a non-negative integer"
        )
    return value


__all__ = [
    "BoundedRecordedSmokeSourceReader",
    "RecordedSmokeSourceReadError",
    "RecordedSmokeSourceReadPlan",
    "source_read_budget",
]
