import json

from chem_compute_ops.workbench_projection import record_project_operation_result


def _result(rows, *, sha="a" * 64):
    return {
        "status": "running",
        "intermediate_observation": True,
        "analysis_id": "analysis." + "b" * 64,
        "output_identity": {"OUTCAR": {"sha256": sha, "byte_size": 400}},
        "output_origin": "local_import",
        "analysis_result": {
            "outcar_summary": {
                "source_sha256": sha,
                "aimd_temperature_history_schema_version": (
                    "chem.compute.vasp.outcar-aimd-temperature.v1"
                ),
                "aimd_temperature_history": rows,
            }
        },
    }


def _figures(payload):
    return [
        figure
        for figure in payload["figures"]
        if "AIMD" in figure["title"] and "温度" in figure["title"]
    ]


def test_temperature_history_is_source_bound_and_preliminary(tmp_path):
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="aimd",
        engine="vasp",
        action="analyze",
        result=_result(
            [
                {"observation": 1, "temperature_k": 300.0},
                {"observation": 2, "temperature_k": 305.5},
            ]
        ),
    )
    payload = json.loads(path.read_text())
    figures = _figures(payload)

    assert len(figures) == 1
    figure = figures[0]
    assert [point["x"] for point in figure["series"][0]["points"]] == [1, 2]
    assert [point["y"] for point in figure["series"][0]["points"]] == [300.0, 305.5]
    assert figure["y_axis_unit"] == "K"
    assert figure["data_status"] == "preliminary"
    assert figure["source_ref"] == {"ref_id": "sha256:" + "a" * 64, "ref_type": "artifact"}
    assert "恒温器" in figure["data_note"]
    assert "热平衡" in figure["data_note"]
    assert "采样充分" in figure["data_note"]


def test_temperature_history_invalid_values_and_unbound_source_are_not_published(tmp_path):
    first = record_project_operation_result(
        project_root=tmp_path,
        task_id="aimd",
        engine="vasp",
        action="analyze",
        result=_result([{"observation": 1, "temperature_k": 300.0}]),
    )
    first_payload = json.loads(first.read_text())
    first_figure = _figures(first_payload)[0]

    invalid = _result(
        [
            {"observation": 1, "temperature_k": -1},
            {"observation": 2, "temperature_k": float("nan")},
            {"observation": 3, "temperature_k": True},
        ],
        sha="c" * 64,
    )
    invalid["analysis_id"] = "analysis." + "d" * 64
    invalid["analysis_result"]["outcar_summary"]["source_sha256"] = "b" * 64
    current = record_project_operation_result(
        project_root=tmp_path,
        task_id="aimd",
        engine="vasp",
        action="analyze",
        result=invalid,
    )
    current_payload = json.loads(current.read_text())
    current_figure = _figures(current_payload)[0]

    assert current_figure["figure_id"] == first_figure["figure_id"]
    assert current_figure["series"] == []
    assert current_figure["data_status"] == "unavailable"
    assert "不能沿用旧曲线" in current_figure["data_note"]


def test_missing_temperature_summary_clears_previous_curve(tmp_path):
    record_project_operation_result(
        project_root=tmp_path,
        task_id="aimd",
        engine="vasp",
        action="analyze",
        result=_result([{"observation": 1, "temperature_k": 300.0}]),
    )
    empty = _result([], sha="d" * 64)
    empty["analysis_id"] = "analysis." + "e" * 64
    empty["analysis_result"] = {}
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="aimd",
        engine="vasp",
        action="analyze",
        result=empty,
    )
    figure = _figures(json.loads(path.read_text()))[0]

    assert figure["series"] == []
    assert figure["data_status"] == "unavailable"
    assert figure["source_ref"] == {"ref_id": "sha256:" + "d" * 64, "ref_type": "artifact"}
