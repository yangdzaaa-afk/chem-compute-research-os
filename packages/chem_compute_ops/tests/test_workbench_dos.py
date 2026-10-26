import json

import pytest
from chem_compute_ops.workbench_projection import record_project_operation_result


def result(projection="total", digest="a" * 64, y=2.0):
    return {
        "status": "ok",
        "analysis_result": {
            "analysis_kind": "dos",
            "plot_data": {
                "schema_version": "chem.compute.vasp.dos-plot.v1",
                "source_sha256": digest,
                "projection": projection,
                "elements": [],
                "energy_reference": "E-E_F",
                "fermi_energy_ev": 4.0,
                "x_axis_unit": "eV",
                "y_axis_unit": "states/eV/cell",
                "series": [{"label": "Total", "points": [[-1.0, y], [0.0, 3.0]]}],
            },
        },
    }


def test_dos_replaces_own_snapshot_and_preserves_last_valid(tmp_path):
    ids = []
    for y in [2.0, 5.0]:
        path = record_project_operation_result(
            project_root=tmp_path, engine="vasp", task_id="A", action="analyze", result=result(y=y)
        )
        figure = json.loads(path.read_text())["figures"][0]
        ids.append(figure["figure_id"])
        assert figure["series"][0]["points"][0]["y"] == y
        assert figure["figure_type"] == "dos"
        assert figure["x_axis_label"] == "E - E_F"
        assert figure["y_axis_unit"] == "states/eV/cell"
        assert figure["source_ref"]["ref_id"] == "sha256:" + "a" * 64
    assert ids[0] == ids[1]
    before = json.loads(path.read_text())["figures"]
    failed = result()
    failed["analysis_result"].pop("plot_data")
    failed["analysis_result"]["scientific_warnings"] = ["vasp_dos_unavailable"]
    record_project_operation_result(
        project_root=tmp_path, engine="vasp", task_id="A", action="analyze", result=failed
    )
    view = json.loads(path.read_text())
    assert view["figures"] == before
    assert view["tasks"][0]["needs_attention"]


def test_dos_tasks_and_selections_are_separate_and_bad_reference_rejected(tmp_path):
    for task, projection in [("A", "total"), ("B", "total"), ("A", "spd")]:
        path = record_project_operation_result(
            project_root=tmp_path,
            engine="vasp",
            task_id=task,
            action="analyze",
            result=result(projection),
        )
    assert len(json.loads(path.read_text())["figures"]) == 3


@pytest.mark.parametrize(
    "field,value",
    [
        ("energy_reference", "unknown"),
        ("projection", []),
        ("elements", [[]]),
        ("fermi_energy_ev", float("nan")),
        ("y_axis_unit", "unknown"),
        ("source_sha256", "bad"),
    ],
)
def test_malformed_dos_does_not_remove_prior_curve(tmp_path, field, value):
    path = record_project_operation_result(
        project_root=tmp_path, engine="vasp", task_id="A", action="analyze", result=result()
    )
    before = json.loads(path.read_text())["figures"]
    malformed = result()
    malformed["analysis_result"]["plot_data"][field] = value
    record_project_operation_result(
        project_root=tmp_path, engine="vasp", task_id="A", action="analyze", result=malformed
    )
    assert json.loads(path.read_text())["figures"] == before


@pytest.mark.parametrize(
    "warning,attention",
    [
        ("vasp_dos_settings_not_evaluated", False),
        ("vasp_dos_convergence_not_evaluated", False),
        ("vasp_not_converged", True),
        ("vasp_runtime_error", True),
    ],
)
def test_dos_unassessed_conditions_are_information_and_known_errors_still_need_review(
    tmp_path, warning, attention
):
    observation = result()
    observation["analysis_result"]["scientific_warnings"] = [warning]
    path = record_project_operation_result(
        project_root=tmp_path, engine="vasp", task_id="A", action="analyze", result=observation
    )
    task = json.loads(path.read_text())["tasks"][0]
    assert task["needs_attention"] is attention
    assert any("费米能" in finding for finding in task["stages"][0]["result_note"]["findings"])
