from __future__ import annotations

import hashlib
import io

import numpy as np
import pytest
from chem_compute_core.project_field import ProjectFieldError, ProjectFieldRegistry
from chem_compute_vasp.workbench_fields import VaspFieldReader

CELL = np.array([[2.0, 0.0, 0.0], [0.5, 2.0, 0.0], [0.2, 0.3, 3.0]])


def native_field(blocks, *, cell=CELL, symbols="H", positions="0 0 0", counts="1", augment=False):
    rows = ["synthetic native field", "1.0", *(" ".join(map(str, row)) for row in cell), symbols, counts, "Direct", positions, ""]
    for index, data in enumerate(blocks):
        rows.append(" ".join(map(str, data.shape)))
        flat = data.ravel(order="F")
        rows.extend(" ".join(f"{value:.12e}" for value in flat[start:start + 5]) for start in range(0, len(flat), 5))
        if augment:
            rows.extend([f"augmentation occupancies {index + 1} 4", "1.0 2.0 3.0 4.0"])
        rows.append("")
    return ("\n".join(rows) + "\n").encode()


def read(path, raw, **options):
    return ProjectFieldRegistry([VaspFieldReader()]).read_field(path, io.BytesIO(raw), **options)


def test_chgcar_values_match_pymatgen_and_weas_order_without_changing_source(tmp_path):
    from pymatgen.io.vasp.outputs import Chgcar

    values = np.fromfunction(lambda x, y, z: 100 * x + 10 * y + z - 50, (2, 3, 4))
    raw = native_field([values], augment=True)
    source = tmp_path / "CHGCAR"
    source.write_bytes(raw)
    with source.open("rb") as stream:
        stream.seek(5)
        field = ProjectFieldRegistry([VaspFieldReader()]).read_field("CHGCAR", stream)
        assert stream.tell() == 5
    authority = Chgcar.from_file(source)
    observed = np.array(field["values"]).reshape(field["dimensions"])
    np.testing.assert_allclose(observed, authority.data["total"] / authority.structure.volume)
    np.testing.assert_allclose(field["cell"], CELL)
    np.testing.assert_allclose(field["step_vectors"], CELL / np.array([2, 3, 4])[:, None])
    assert field["values"][1] == pytest.approx(-49 / 12)
    assert field["values"][12] == pytest.approx(50 / 12)
    assert field["value_range"][0] < 0 < field["value_range"][1]
    assert field["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert field["source_byte_size"] == len(raw)
    assert field["unit"] == "1/angstrom^3"
    assert source.read_bytes() == raw


@pytest.mark.parametrize("name,unit", [("LOCPOT", "eV"), ("ELFCAR", "dimensionless")])
def test_spin_channels_are_direct_for_potential_and_elf(name, unit):
    raw = native_field([np.full((2, 2, 2), -2.0), np.full((2, 2, 2), 3.0)])
    field = read(name, raw, component="spin_down")
    assert field["available_components"] == ["spin_up", "spin_down"]
    assert field["values"] == [3.0] * 8 and field["unit"] == unit
    assert read(name, raw)["component"] == "spin_up"
    with pytest.raises(ProjectFieldError, match="field_component_not_available") as error:
        read(name, raw, component="diff")
    assert error.value.details["available_components"] == ["spin_up", "spin_down"]


def test_charge_magnetization_and_noncollinear_blocks_remain_distinct():
    grids = [np.full((2, 2, 2), value) for value in [24.0, -12.0, 6.0, -3.0]]
    collinear = read("CHGCAR", native_field(grids[:2]), component="diff")
    assert collinear["values"] == pytest.approx([-1.0] * 8)
    for index, component in enumerate(["total", "diff_x", "diff_y", "diff_z"]):
        field = read("CHGCAR", native_field(grids, augment=True), component=component)
        assert field["values"] == pytest.approx([grids[index][0, 0, 0] / 12] * 8)
        assert field["component_semantics"]["component_axes_are_cartesian"] is False
    potential = read("LOCPOT", native_field(grids), component="b2")
    assert potential["values"] == [6.0] * 8


def test_explicit_downsample_keeps_nonorthogonal_cell_and_maps_source_indices():
    values = np.fromfunction(lambda x, y, z: 100 * x + 10 * y + z, (5, 4, 3))
    field = read("LOCPOT", native_field([values]), resolution=[3, 2, 2], max_points=12)
    assert field["dimensions"] == [3, 2, 2]
    assert field["source_dimensions"] == [5, 4, 3]
    assert field["sample_indices"] == [[0, 2, 3], [0, 2], [0, 2]]
    np.testing.assert_allclose(np.array(field["values"]).reshape(3, 2, 2), values[np.ix_(*field["sample_indices"])])
    np.testing.assert_allclose(field["cell"], CELL)
    np.testing.assert_allclose(field["step_vectors"], CELL / np.array([3, 2, 2])[:, None])
    assert field["downsample"]["applied"] and not field["downsample"]["averaging_performed"]


def test_truncated_nonfinite_and_misaligned_component_grids_are_rejected():
    raw = native_field([np.ones((2, 2, 2))])
    with pytest.raises(ProjectFieldError, match="field_grid_truncated"):
        read("CHGCAR", raw[:raw.rfind(b"1.000000000000e+00")])
    with pytest.raises(ProjectFieldError, match="field_invalid_or_nonfinite_scalar"):
        read("CHGCAR", raw.replace(b"1.000000000000e+00", b"nan", 1))
    with pytest.raises(ProjectFieldError, match="field_invalid_or_nonfinite_scalar"):
        read("CHGCAR", raw.replace(b"1.000000000000e+00", b"1.000,invalid", 1))
    with pytest.raises(ProjectFieldError, match="field_component_grid_shape_mismatch"):
        read("CHGCAR", native_field([np.ones((2, 2, 2)), np.ones((3, 2, 2))]))


def test_native_file_names_never_route_potcar_or_compressed_text():
    reader = VaspFieldReader()
    assert reader.supports("outputs/CHGCAR.system") and reader.supports("CHGDIFF")
    assert not reader.supports("POTCAR") and not reader.supports("CHGCAR.gz")


@pytest.mark.parametrize("mismatch", ["shape", "lattice", "geometry"])
def test_charge_difference_reuses_existing_alignment_checks_and_keeps_sources(tmp_path, mismatch):
    from chem_compute_vasp.charge_difference import planar_charge_difference

    grids = np.full((2, 2, 2), 24.0)
    system, slab, fragment = [tmp_path / name for name in ["CHGCAR.system", "CHGCAR.slab", "CHGCAR.fragment"]]
    system.write_bytes(native_field([grids], counts="2", positions="0 0 0\n0.5 0.5 0.5"))
    slab.write_bytes(native_field([grids / 4]))
    fragment.write_bytes(native_field([grids / 4], positions="0.5 0.5 0.5"))
    before = {path: path.read_bytes() for path in [system, slab, fragment]}
    output = tmp_path / "CHGDIFF"
    analysis = planar_charge_difference(system, slab, fragment, volume_output=output)
    field = read("CHGDIFF", output.read_bytes())
    assert field["values"] == pytest.approx([1.0] * 8)
    assert analysis["delta_density_e_per_angstrom3"] == pytest.approx([1.0, 1.0])
    assert all(path.read_bytes() == raw for path, raw in before.items())
    if mismatch == "shape":
        fragment.write_bytes(native_field([np.ones((3, 2, 2))], positions="0.5 0.5 0.5"))
    elif mismatch == "lattice":
        fragment.write_bytes(native_field([grids / 4], cell=CELL * 2, positions="0.5 0.5 0.5"))
    else:
        fragment.write_bytes(native_field([grids / 4], positions="0.6 0.5 0.5"))
    with pytest.raises(ValueError, match="charge_grid_" + mismatch + "_mismatch" if mismatch != "geometry" else "charge_fragment_geometry_mismatch"):
        planar_charge_difference(system, slab, fragment)
