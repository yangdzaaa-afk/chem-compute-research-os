"""Real operation geometry is scoped, byte-bound and never silently truncated."""

import json

from chem_compute_ops.workbench_projection import record_project_operation_result

CALC_A = "calculation." + "a" * 64
CALC_B = "calculation." + "b" * 64
XYZ = "3\nprivate source comment\nO 0 0 0\nH 0 0 1\nH 0 1 0\n"


def record(root, *, action="analyze", calculation=CALC_A, task="water", **extra):
    result = {
        "status": "ok",
        "calculation_id": calculation,
        "output_identity": {"water.log": {"sha256": "c" * 64, "bytes": 100}},
        "input_identity": {"water.gjf": {"sha256": "d" * 64, "bytes": 99}},
        "output_origin": "collected",
        "analysis_result": {"last_scf_energy_hartree": -75.0},
        "visualization_structures": [
            {"role": "observed", "format": "xyz", "data": XYZ, "source_name": "water.log"}
        ],
        **extra,
    }
    path = record_project_operation_result(
        project_root=root, task_id=task, engine="gaussian", action=action, result=result
    )
    return json.loads(path.read_text())


def test_geometry_reaches_projection_and_result_link_with_original_source(tmp_path):
    view = record(tmp_path)
    structure = view["structures"][0]
    assert structure["task_ids"] == ["gaussian:water"]
    assert structure["calculation_id"] == CALC_A
    assert structure["geometry_role"] == "observed"
    assert "private" not in structure["data"]
    assert structure["source_ref"] == {"ref_type": "artifact", "ref_id": "sha256:" + "c" * 64}
    row = next(row for row in view["raw_results"] if row["type"] == "last_scf_energy_hartree")
    assert row["structure_ref"]["ref_id"] == structure["structure_id"]


def test_initial_geometry_available_before_calculation_output(tmp_path):
    view = record(
        tmp_path,
        action="prepare",
        output_identity={},
        visualization_structures=[
            {"role": "initial", "format": "xyz", "data": XYZ, "source_name": "water.gjf"}
        ],
    )
    assert view["structures"][0]["geometry_role"] == "initial"
    assert view["structures"][0]["source_ref"]["ref_id"] == "sha256:" + "d" * 64
    assert any(row.get("structure_ref") for row in view["raw_results"])


def test_unbound_invalid_partial_and_oversized_structures_are_not_projected(tmp_path):
    for index, data in enumerate((XYZ, "3\n\nH 0 0 0\n", "1\n\nH nan 0 0\n", "x" * 2_000_001)):
        root = tmp_path / str(index)
        root.mkdir()
        extra = {"output_identity": {}} if index == 0 else {}
        view = record(
            root,
            visualization_structures=[
                {"role": "observed", "format": "xyz", "data": data, "source_name": "water.log"}
            ],
            **extra,
        )
        assert view["structures"] == []
        assert view["warnings"]


def test_unavailable_parser_geometry_keeps_energy_with_visible_notice(tmp_path):
    view = record(tmp_path, visualization_structures=[], structure_preview_unavailable=True)
    assert view["structures"] == []
    assert view["warnings"]
    assert any(row["type"] == "last_scf_energy_hartree" for row in view["raw_results"])


def test_new_geometry_and_task_never_rebind_prior_structure(tmp_path):
    first = record(tmp_path)["structures"][0]
    updated = record(tmp_path, calculation=CALC_B)
    assert len(updated["structures"]) == 2
    assert (
        next(
            item for item in updated["structures"] if item["structure_id"] == first["structure_id"]
        )
        == first
    )
    other = record(tmp_path, task="other")
    assert len(other["structures"]) == 3
    queried = record(tmp_path, action="status", visualization_structures=[])
    assert queried["structures"] == other["structures"]


def test_more_than_twenty_atoms_remain_complete(tmp_path):
    data = "25\n\n" + "H 0 0 0\n" * 25
    view = record(
        tmp_path,
        visualization_structures=[
            {"role": "observed", "format": "xyz", "data": data, "source_name": "water.log"}
        ],
    )
    assert len(view["structures"][0]["data"].splitlines()[2:]) == 25
