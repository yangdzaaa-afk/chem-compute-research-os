"""OUTCAR force history remains source-bound observation data."""

import json

from chem_compute_ops.workbench_projection import record_project_operation_result


def _result(rows, *, sha="a" * 64):
    return {
        "status": "review",
        "analysis_id": "analysis." + "b" * 64,
        "output_identity": {"OUTCAR": {"sha256": sha, "byte_size": 400}},
        "output_origin": "local_import",
        "analysis_result": {
            "outcar_summary": {
                "force_history_schema_version": "chem.compute.vasp.outcar-force-history.v1",
                "force_history": rows,
            },
            "convergence": {"status": "not_converged"},
        },
    }


def _figures(payload):
    return [
        figure
        for figure in payload["figures"]
        if figure["figure_type"] == "convergence_curve" and "力" in figure["title"]
    ]


def test_force_history_is_source_bound_and_keeps_observation_boundary(tmp_path):
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="relax",
        engine="vasp",
        action="analyze",
        result=_result(
            [
                {"step": 1, "max_force_ev_per_ang": 0.8, "active_max_force_ev_per_ang": 0.7},
                {"step": 2, "max_force_ev_per_ang": 0.2, "active_max_force_ev_per_ang": 0.1},
            ]
        ),
    )
    payload = json.loads(path.read_text())
    figures = _figures(payload)
    assert len(figures) == 2
    assert [point["x"] for point in figures[0]["series"][0]["points"]] == [1, 2]
    assert [point["y"] for point in figures[0]["series"][0]["points"]] == [0.8, 0.2]
    assert [point["y"] for point in figures[1]["series"][0]["points"]] == [0.7, 0.1]
    for figure in figures:
        assert figure["source_ref"] == {"ref_id": "sha256:" + "a" * 64, "ref_type": "artifact"}
        assert figure["data_status"] == "preliminary"
        assert figure["point_update"] == "replace"
        assert "不代表收敛合格" in figure["data_note"]
        assert "科学资格" in figure["data_note"]


def test_force_history_restart_segments_and_new_source_replace_current_curve(tmp_path):
    first = _result(
        [
            {"step": 1, "max_force_ev_per_ang": 0.8},
            {"step": 2, "max_force_ev_per_ang": 0.5},
            {"step": 1, "max_force_ev_per_ang": 0.3},
        ]
    )
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="relax",
        engine="vasp",
        action="analyze",
        result=first,
    )
    payload = json.loads(path.read_text())
    assert [
        [point["x"] for point in series["points"]] for series in _figures(payload)[0]["series"]
    ] == [
        [1, 2],
        [1],
    ]
    second = _result([{"step": 1, "max_force_ev_per_ang": 0.04}], sha="c" * 64)
    second["analysis_id"] = "analysis." + "d" * 64
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="relax",
        engine="vasp",
        action="analyze",
        result=second,
    )
    payload = json.loads(path.read_text())
    current = [
        figure for figure in _figures(payload) if figure["analysis_id"] == second["analysis_id"]
    ]
    assert len(current) == 2
    assert current[0]["source_ref"] == {"ref_id": "sha256:" + "c" * 64, "ref_type": "artifact"}
    assert current[0]["series"][0]["points"][0]["y"] == 0.04


def test_empty_or_invalid_force_history_clears_current_curve(tmp_path):
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="relax",
        engine="vasp",
        action="analyze",
        result=_result([{"step": 1, "max_force_ev_per_ang": 0.8}]),
    )
    empty = _result([])
    empty["analysis_id"] = "analysis." + "e" * 64
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="relax",
        engine="vasp",
        action="analyze",
        result=empty,
    )
    payload = json.loads(path.read_text())
    current = [
        figure for figure in _figures(payload) if figure["analysis_id"] == empty["analysis_id"]
    ]
    assert len(current) == 2
    assert all(
        figure["series"] == [] and figure["data_status"] == "unavailable" for figure in current
    )
    assert all("不能沿用旧曲线" in figure["data_note"] for figure in current)
