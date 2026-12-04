"""Bounded, read-only scalar-field contracts for project viewers.

Values use C order: ``(x * ny + y) * nz + z``. Cell rows are the three
physical grid vectors in angstrom; ``step_vectors[i] = cell[i] / dimensions[i]``.
The original file remains the scientific authority. Resampling is for display.
"""

from __future__ import annotations

import hashlib
import math
import os
from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, BinaryIO, Protocol

from chem_compute_core.project_scientific import ScientificEditError

FIELD_SCHEMA = "chem_compute.core.project_field.v1"
DEFAULT_MAX_POINTS = 500_000
HARD_MAX_POINTS = 2_000_000
MAX_LINE_BYTES = 262_144
MAX_HEADER_BYTES = 16 * 1024 * 1024
MAX_STRUCTURE_ATOMS = 100_000


class ProjectFieldError(ScientificEditError):
    def __init__(self, code: str, **details: Any) -> None:
        super().__init__(code)
        self.code = code
        self.details = details


class ProjectFieldReader(Protocol):
    engine: str

    def supports(self, path: str) -> bool: ...

    def read_field(
        self, path: str, stream: BinaryIO, *, component: str | None,
        max_points: int, resolution: int | Sequence[int] | None,
    ) -> dict[str, Any]: ...


class ProjectFieldRegistry:
    def __init__(self, readers: Iterable[ProjectFieldReader] = ()) -> None:
        self._readers: dict[str, ProjectFieldReader] = {}
        for reader in readers:
            if reader.engine in self._readers:
                raise ValueError("duplicate_project_field_engine:" + reader.engine)
            self._readers[reader.engine] = reader

    def read_field(
        self, path: str, stream: BinaryIO, *, engine: str | None = None,
        component: str | None = None, max_points: int = DEFAULT_MAX_POINTS,
        resolution: int | Sequence[int] | None = None,
    ) -> dict[str, Any]:
        validate_sampling_request(max_points, resolution)
        readers = ([self._readers[engine]] if engine in self._readers else []) if engine else self._readers.values()
        reader = next((candidate for candidate in readers if candidate.supports(path)), None)
        if reader is None:
            raise ProjectFieldError("field_format_not_supported")
        if not stream.seekable() or not stream.readable():
            raise ProjectFieldError("field_seekable_binary_stream_required")
        position = stream.tell()
        before = _stat(stream)
        try:
            sha256, byte_size = _hash(stream)
            stream.seek(0)
            result = reader.read_field(path, stream, component=component, max_points=max_points, resolution=resolution)
            after_sha256, after_size = _hash(stream)
            if (sha256, byte_size) != (after_sha256, after_size) or before != _stat(stream):
                raise ProjectFieldError("field_source_changed_during_read")
            return {"schema_version": FIELD_SCHEMA, **result, "engine": reader.engine,
                    "path": path, "source_sha256": sha256, "byte_size": byte_size,
                    "source_byte_size": byte_size, "length_unit": "angstrom",
                    "value_order": "C: (x * ny + y) * nz + z; z fastest",
                    "scientific_qualification_passed": False, "display_only": True}
        finally:
            stream.seek(position)


def _stat(stream: BinaryIO) -> tuple[int, ...] | None:
    with suppress(AttributeError, OSError, ValueError):
        stat = os.fstat(stream.fileno())
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    return None


def _hash(stream: BinaryIO) -> tuple[str, int]:
    stream.seek(0)
    digest, size = hashlib.sha256(), 0
    while chunk := stream.read(1024 * 1024):
        if not isinstance(chunk, bytes):
            raise ProjectFieldError("field_seekable_binary_stream_required")
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def bounded_line(stream: BinaryIO) -> bytes:
    raw = stream.readline(MAX_LINE_BYTES + 1)
    if not isinstance(raw, bytes):
        raise ProjectFieldError("field_seekable_binary_stream_required")
    if len(raw) > MAX_LINE_BYTES:
        raise ProjectFieldError("field_line_byte_limit_exceeded", limit=MAX_LINE_BYTES)
    return raw


def validate_sampling_request(max_points: int, resolution: int | Sequence[int] | None) -> list[int] | None:
    if type(max_points) is not int or not 1 <= max_points <= HARD_MAX_POINTS:
        raise ProjectFieldError("field_max_points_out_of_range", limit=HARD_MAX_POINTS)
    if resolution is None:
        return None
    limits = [resolution] * 3 if type(resolution) is int else resolution
    if (not isinstance(limits, (list, tuple)) or len(limits) != 3
        or any(type(value) is not int or not 1 <= value <= HARD_MAX_POINTS for value in limits)):
        raise ProjectFieldError("field_resolution_requires_three_positive_axis_limits")
    return list(limits)


def checked_dimensions(dimensions: Sequence[int]) -> list[int]:
    if (len(dimensions) != 3 or any(type(value) is not int or value <= 0 for value in dimensions)
        or math.prod(dimensions) > 2**63 - 1):
        raise ProjectFieldError("field_invalid_grid_dimensions")
    return list(dimensions)


@dataclass(frozen=True)
class FieldSampling:
    source_dimensions: list[int]
    dimensions: list[int]
    sample_indices: list[list[int]]
    max_points: int
    resolution: list[int] | None

    @property
    def point_count(self) -> int:
        return math.prod(self.dimensions)

    def metadata(self) -> dict[str, Any]:
        applied = self.dimensions != self.source_dimensions
        return {"applied": applied, "method": "nearest_neighbor_uniform_grid.v1" if applied else "none",
                "purpose": "display_only", "max_points": self.max_points, "resolution": self.resolution,
                "source_points": math.prod(self.source_dimensions), "returned_points": self.point_count,
                "sample_indices": self.sample_indices, "preserves_cell": True,
                "averaging_performed": False, "integral_preservation_claimed": False,
                "coordinate_rule": "output i is at i * source_dimension / output_dimension; nearest source voxel, ties upward"}


def field_sampling(
    dimensions: Sequence[int], *, max_points: int = DEFAULT_MAX_POINTS,
    resolution: int | Sequence[int] | None = None,
) -> FieldSampling:
    original = checked_dimensions(dimensions)
    limits = validate_sampling_request(max_points, resolution)
    reduced = [min(value, limits[index]) if limits else value for index, value in enumerate(original)]
    if math.prod(reduced) > max_points:
        factor = (max_points / math.prod(reduced)) ** (1 / 3)
        reduced = [max(1, int(value * factor)) for value in reduced]
        while math.prod(reduced) > max_points:
            axis = max(range(3), key=reduced.__getitem__)
            others = math.prod(reduced) // reduced[axis]
            reduced[axis] = max(1, min(reduced[axis] - 1, max_points // others))
    indices = [[min(n - 1, (2 * index * n + target) // (2 * target)) for index in range(target)]
               for n, target in zip(original, reduced, strict=True)]
    return FieldSampling(original, reduced, indices, max_points, limits)


def numeric_line(raw: bytes) -> Any:
    import numpy as np

    try:
        values = np.asarray([float(token.replace(b"D", b"E").replace(b"d", b"e")) for token in raw.split()], dtype=np.float64)
        if not np.isfinite(values).all():
            raise ValueError("invalid scalar")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProjectFieldError("field_invalid_or_nonfinite_scalar") from exc
    return values


def read_scalar_block(
    stream: BinaryIO, dimensions: Sequence[int], *, sampling: FieldSampling | None = None,
    file_axes: Sequence[int] = (0, 1, 2), values_per_voxel: int = 1, component_index: int = 0,
) -> Any:
    """Scan a block without allocating its original grid.

    Only two sampled float/int arrays plus bounded line buffers are allocated.
    ``file_axes`` lists outer-to-inner (slow-to-fast) source dimensions.
    """
    import numpy as np

    count = math.prod(checked_dimensions(dimensions)) * values_per_voxel
    if values_per_voxel < 1 or not 0 <= component_index < values_per_voxel or count > 2**63 - 1:
        raise ProjectFieldError("field_invalid_component_index")
    selected = result = None
    if sampling is not None:
        _a, b, c = file_axes
        ia, ib, ic = (np.asarray(sampling.sample_indices[axis], dtype=np.int64) for axis in file_axes)
        selected = (((ia[:, None, None] * dimensions[b] + ib[None, :, None]) * dimensions[c]
                    + ic[None, None, :]).ravel() * values_per_voxel + component_index)
        result = np.empty(sampling.point_count, dtype=np.float64)
    offset = 0
    while offset < count:
        raw = bounded_line(stream)
        if not raw:
            raise ProjectFieldError("field_grid_truncated", expected_values=count, observed_values=offset)
        values = numeric_line(raw)
        if offset + len(values) > count:
            raise ProjectFieldError("field_grid_extra_values")
        if selected is not None:
            assert result is not None
            left = int(np.searchsorted(selected, offset))
            right = int(np.searchsorted(selected, offset + len(values)))
            if right > left:
                result[left:right] = values[selected[left:right] - offset]
        offset += len(values)
    if result is None:
        return None
    assert sampling is not None
    shaped = result.reshape(tuple(sampling.dimensions[axis] for axis in file_axes))
    inverse = [list(file_axes).index(axis) for axis in range(3)]
    return shaped.transpose(inverse)


def field_grid_payload(
    *, sampling: FieldSampling, values: Any, origin: Sequence[float], cell: Sequence[Sequence[float]],
    structure: dict[str, Any], component: str, available_components: Sequence[str], unit: str,
    **metadata: Any,
) -> dict[str, Any]:
    import numpy as np

    lattice = np.asarray(cell, dtype=float)
    center = np.asarray(origin, dtype=float)
    if (lattice.shape != (3, 3) or center.shape != (3,) or not np.isfinite(lattice).all()
        or not np.isfinite(center).all() or abs(np.linalg.det(lattice)) <= 1e-12):
        raise ProjectFieldError("field_invalid_grid_cell_or_origin")
    if list(values.shape) != sampling.dimensions or not np.isfinite(values).all():
        raise ProjectFieldError("field_invalid_sampled_grid")
    steps = lattice / np.asarray(sampling.dimensions)[:, None]
    source_steps = lattice / np.asarray(sampling.source_dimensions)[:, None]
    return {"dimensions": sampling.dimensions, "origin": center.tolist(), "cell": lattice.tolist(),
            "step_vectors": steps.tolist(), "source_step_vectors": source_steps.tolist(),
            "source_dimensions": sampling.source_dimensions, "values": values.ravel(order="C").tolist(),
            "sample_indices": sampling.sample_indices, "component": component, "unit": unit,
            "available_components": list(available_components), "downsample": sampling.metadata(),
            "value_range": [float(values.min()), float(values.max())], "structure": structure, **metadata}
