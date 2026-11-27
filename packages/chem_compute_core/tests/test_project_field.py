from __future__ import annotations

import io

import pytest
from chem_compute_core.project_field import (
    HARD_MAX_POINTS,
    ProjectFieldError,
    ProjectFieldRegistry,
    field_sampling,
    read_scalar_block,
)


@pytest.mark.parametrize("options", [
    {"max_points": True}, {"max_points": 0}, {"max_points": HARD_MAX_POINTS + 1},
    {"resolution": []}, {"resolution": [1, 0, 2]}, {"resolution": [1.5, 2, 3]}, {"resolution": True},
])
def test_sampling_rejects_invalid_allocation_requests(options):
    with pytest.raises(ProjectFieldError):
        field_sampling([10, 10, 10], **options)


def test_sampling_bounds_large_source_grid_without_source_allocation():
    sampled = field_sampling([100_000, 100_000, 100], max_points=125, resolution=[100, 100, 100])
    assert sampled.point_count <= 125
    assert sum(map(len, sampled.sample_indices)) <= 127
    assert sampled.source_dimensions == [100_000, 100_000, 100]
    assert sampled.metadata()["integral_preservation_claimed"] is False
    narrow = field_sampling([1_000_000_000_000, 1, 1], max_points=2)
    assert narrow.dimensions == [2, 1, 1]
    assert narrow.sample_indices == [[0, 500_000_000_000], [0], [0]]


def test_registry_rejects_source_mutation_and_restores_stream_position():
    class MutatingReader:
        engine = "test"

        def supports(self, path):
            return True

        def read_field(self, path, stream, **kwargs):
            stream.seek(0)
            stream.write(b"changed")
            return {}

    stream = io.BytesIO(b"original")
    stream.seek(2)
    with pytest.raises(ProjectFieldError, match="field_source_changed_during_read"):
        ProjectFieldRegistry([MutatingReader()]).read_field("fixture", stream)
    assert stream.tell() == 2


def test_registry_refuses_text_streams_and_unregistered_formats():
    class Reader:
        engine = "test"

        def supports(self, path):
            return True

        def read_field(self, *args, **kwargs):
            raise AssertionError("must reject before reader")

    with pytest.raises(ProjectFieldError, match="field_seekable_binary_stream_required"):
        ProjectFieldRegistry([Reader()]).read_field("fixture", io.StringIO("header"))
    with pytest.raises(ProjectFieldError, match="field_format_not_supported"):
        ProjectFieldRegistry().read_field("POTCAR", io.BytesIO(b"protected"))


def test_sampled_reader_allocates_output_arrays_instead_of_original_volume(monkeypatch):
    import numpy as np

    dimensions = [20, 20, 20]
    sampling = field_sampling(dimensions, resolution=2, max_points=8)
    raw = (b"1.0 2.0 3.0 4.0 5.0\n" * 1600)
    allocations = []
    original = np.empty

    def bounded(shape, *args, **kwargs):
        count = int(np.prod(shape))
        allocations.append(count)
        assert count <= 8
        return original(shape, *args, **kwargs)

    monkeypatch.setattr(np, "empty", bounded)
    sampled = read_scalar_block(io.BytesIO(raw), dimensions, sampling=sampling)
    assert sampled.shape == (2, 2, 2)
    assert allocations == [8]
