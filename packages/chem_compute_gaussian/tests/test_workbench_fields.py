from __future__ import annotations

import hashlib
import io
from pathlib import Path

import numpy as np
import pytest
from chem_compute_core.project_field import ProjectFieldError, ProjectFieldRegistry
from chem_compute_gaussian.workbench_fields import GaussianCubeFieldReader

FIXTURE = Path(__file__).parent / "fixtures/nonorthogonal_origin.cube"


def read(raw, **options):
    return ProjectFieldRegistry([GaussianCubeFieldReader()]).read_field("signed.cube", io.BytesIO(raw), **options)


def cube(values, *, angstrom=False, axes="XYZ", labels=None):
    # values are canonical xyz, with an optional final component axis.
    dimensions = values.shape[:3]
    ncomponents = values.shape[3] if values.ndim == 4 else 1
    sign = -1 if angstrom else 1
    rows = ["Synthetic cube", f"OUTER LOOP: {axes[0]}, MIDDLE LOOP: {axes[1]}, INNER LOOP: {axes[2]}",
            f"{-1 if labels else 1} 1.0 -2.0 3.0 {1 if labels else ncomponents}",
            f"{sign * dimensions[0]} 1.0 0.2 0.0", f"{sign * dimensions[1]} 0.3 1.0 0.1",
            f"{sign * dimensions[2]} 0.0 0.4 1.0", "1 1.0 4.0 5.0 6.0"]
    if labels:
        rows.append(f"{len(labels)} " + " ".join(map(str, labels)))
    order = ["XYZ".index(axis) for axis in axes] + ([3] if values.ndim == 4 else [])
    flat = values.transpose(order).ravel()
    rows.extend(" ".join(f"{value:.12E}" for value in flat[start:start + 6]) for start in range(0, len(flat), 6))
    return ("\n".join(rows) + "\n").encode()


def test_nonorthogonal_nonzero_origin_fixture_matches_weas_affine_contract():
    raw = FIXTURE.read_bytes()
    field = read(raw)
    assert field["dimensions"] == [4, 3, 3]
    np.testing.assert_allclose(field["origin"], [1.2, -2.3, 0.4])
    np.testing.assert_allclose(field["step_vectors"], [[0.8, 0.2, 0], [0.1, 0.7, 0.1], [0, 0.2, 0.9]])
    np.testing.assert_allclose(field["cell"], [[3.2, 0.8, 0], [0.3, 2.1, 0.3], [0, 0.6, 2.7]])
    # The same transform used in WEAS isosurface.js: origin + x*a/nx
    # + y*b/ny + z*c/nz. It must retain cross-axis terms and the origin.
    physical = np.asarray(field["origin"]) + np.asarray([2, 1, 2]) @ np.asarray(field["step_vectors"])
    np.testing.assert_allclose(physical, [2.9, -0.8, 2.3])
    grid = np.asarray(field["values"]).reshape(4, 3, 3)
    np.testing.assert_allclose(grid[:, 0, 0], [-1.5, -0.5, 0.5, 1.5])
    assert field["unit"] == "Not provided" and field["unit_status"] == "unknown"
    assert field["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert field["structure"]["symbols"] == ["O", "H"]
    assert field["structure"]["pbc"] == [False, False, False]
    assert FIXTURE.read_bytes() == raw


def test_bohr_header_matches_ase_and_scalar_signs_are_not_converted():
    from ase.io.cube import read_cube
    from ase.units import Bohr

    values = np.arange(24, dtype=float).reshape(2, 3, 4) - 10
    raw = cube(values)
    field = read(raw)
    native = read_cube(io.StringIO(raw.decode()))
    np.testing.assert_allclose(field["values"], native["data"].ravel(order="C"))
    np.testing.assert_allclose(field["origin"], np.array([1, -2, 3]) * Bohr)
    np.testing.assert_allclose(field["step_vectors"], native["spacing"])
    np.testing.assert_allclose(field["structure"]["positions"], native["atoms"].positions)
    assert field["source_length_unit"] == "bohr"
    assert field["values"][0] == -10 and field["values"][-1] == 13


@pytest.mark.parametrize("axes", ["XYZ", "ZYX", "YZX"])
def test_axis_order_is_canonical_xyz_even_for_alternative_loop_order(axes):
    values = np.fromfunction(lambda x, y, z: 100 * x + 10 * y + z, (2, 3, 4))
    field = read(cube(values, axes=axes))
    np.testing.assert_allclose(field["values"], values.ravel(order="C"))
    assert field["source_file_axes"] == list(axes.lower())


def test_multiorbital_negative_atom_count_selects_exact_interleaved_component():
    first = np.arange(8).reshape(2, 2, 2) + 1.0
    values = np.stack([first, -2 * first], axis=3)
    raw = cube(values, labels=[5, 7])
    field = read(raw, component="orbital:7")
    assert field["available_components"] == ["orbital:5", "orbital:7"]
    np.testing.assert_allclose(field["values"], (-2 * first).ravel())
    assert field["component"] == "orbital:7"
    with pytest.raises(ProjectFieldError, match="field_component_not_available"):
        read(raw, component="orbital:9")


def test_multiple_unlabelled_scalars_and_explicit_resolution():
    first = np.arange(60).reshape(5, 4, 3).astype(float)
    values = np.stack([first, -first], axis=3)
    field = read(cube(values, angstrom=True), component="component:1", resolution=[3, 2, 2], max_points=12)
    assert field["available_components"] == ["component:0", "component:1"]
    np.testing.assert_allclose(np.array(field["values"]).reshape(3, 2, 2), -first[np.ix_(*field["sample_indices"])])
    assert field["downsample"]["method"] == "nearest_neighbor_uniform_grid.v1"


def test_source_reader_never_uses_unbounded_read_or_writes():
    class BoundedReadOnly(io.BytesIO):
        def read(self, size=-1):
            assert 0 < size <= 1024 * 1024
            return super().read(size)

        def readline(self, size=-1):
            assert 0 < size <= 262_145
            return super().readline(size)

        def write(self, value):
            raise AssertionError("source must remain read only")

    raw = cube(np.ones((3, 3, 3)))
    field = ProjectFieldRegistry([GaussianCubeFieldReader()]).read_field("bounded.cube", BoundedReadOnly(raw), max_points=8)
    assert len(field["values"]) <= 8 and field["source_byte_size"] == len(raw)


@pytest.mark.parametrize("change,code", [
    (lambda raw: raw.replace(b"2 1.0 0.2", b"-2 1.0 0.2"), "gaussian_cube_mixed_or_zero_axis_unit_flags"),
    (lambda raw: raw.replace(b"0.000000000000E+00", b"nan", 1), "field_invalid_or_nonfinite_scalar"),
    (lambda raw: raw.rsplit(b" ", 1)[0] + b"\n", "field_grid_truncated"),
    (lambda raw: raw + b"0.0\n", "gaussian_cube_trailing_data"),
])
def test_invalid_unit_flags_truncation_and_nonfinite_values_are_rejected(change, code):
    raw = cube(np.arange(8, dtype=float).reshape(2, 2, 2))
    with pytest.raises(ProjectFieldError, match=code):
        read(change(raw))
