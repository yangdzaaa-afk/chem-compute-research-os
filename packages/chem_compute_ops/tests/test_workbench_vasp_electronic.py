"""Electronic plots preserve signed raw values, identities and missing observations."""

import json

from chem_compute_ops.workbench_projection import record_project_operation_result


def result(cycles, **history):
    return {
        "status": "running",
        "intermediate_observation": True,
        "analysis_id": "analysis." + "a" * 64,
        "output_identity": {"OSZICAR": {"sha256": "b" * 64, "byte_size": 100}},
        "analysis_result": {
            "oszicar_summary": {
                "electronic_history": {
                    "schema_version": "chem.compute.vasp.oszicar-electronic.v1",
                    "source_sha256": "b" * 64,
                    "status": "available",
                    "cycles": [
                        {"record_index": i + 1, "steps": rows} for i, rows in enumerate(cycles)
                    ],
                    **history,
                }
            }
        },
    }


def project(tmp_path, data):
    p = record_project_operation_result(
        project_root=tmp_path, task_id="scf", engine="vasp", action="status", result=data
    )
    payload = json.loads(p.read_text())
    return payload, [f for f in payload["figures"] if "电子自洽" in f["title"]]


def test_before_ionic_summary_two_raw_scientific_plots_and_running_state(tmp_path):
    payload, figures = project(
        tmp_path,
        result(
            [
                [
                    {"N": 1, "E": -12.123456789, "dE": -1.2, "deps": -0.3},
                    {"N": 2, "E": -12.1, "dE": 0.023456789},
                ]
            ]
        ),
    )
    assert len(figures) == 2
    assert [[p["y"] for p in s["points"]] for s in figures[0]["series"]] == [[-12.123456789, -12.1]]
    assert [[p["y"] for p in s["points"]] for s in figures[1]["series"]] == [
        [-1.2, 0.023456789],
        [-0.3, None],
    ]
    assert payload["tasks"][0]["status"] == "running"
    for f in figures:
        assert f["analysis_id"] == "analysis." + "a" * 64 and f["point_update"] == "replace"
        assert f["source_ref"]["ref_id"] == "sha256:" + "b" * 64
        assert f["y_axis_unit"] == "eV" and f["data_status"] == "preliminary"
        assert "不代表收敛合格" in f["data_note"]


def test_cycles_and_nonincreasing_or_invalid_iteration_break_segments(tmp_path):
    _, figures = project(
        tmp_path,
        result(
            [
                [
                    {"N": 1, "E": -1},
                    {"N": 2, "E": -2},
                    {"N": 2, "E": -3},
                    {"N": False, "E": -4},
                    {"N": 3, "E": -5},
                ],
                [{"N": 1, "E": -6}],
            ]
        ),
    )
    assert [[p["x"] for p in s["points"]] for s in figures[0]["series"]] == [[1, 2], [2], [3], [1]]
    assert [[p["y"] for p in s["points"]] for s in figures[0]["series"]] == [
        [-1, -2],
        [-3],
        [-5],
        [-6],
    ]


def test_display_limits_preserve_original_iteration_and_report_truncation(tmp_path):
    cycles = [[{"N": n, "E": -n} for n in range(1, 151)] for _ in range(10)]
    _, figures = project(tmp_path, result(cycles))
    assert len(figures[0]["series"]) == 8
    assert all(len(s["points"]) == 128 and s["points"][0]["x"] == 23 for s in figures[0]["series"])
    assert "截断" in figures[0]["data_note"] and "循环记录 3" in figures[0]["series"][0]["label"]


def test_unavailable_or_mismatched_new_snapshot_clears_current_curves(tmp_path):
    _, first = project(tmp_path, result([[{"N": 1, "E": -1}]]))
    for history in [
        {"status": "unavailable", "reason": "vasp_electronic_parse_failed"},
        {"source_sha256": "c" * 64},
    ]:
        _, current = project(tmp_path, result([], **history))
        assert [f["figure_id"] for f in current] == [f["figure_id"] for f in first]
        assert all(not f["series"] and f["data_status"] == "unavailable" for f in current)
        assert all("不能沿用" in f["data_note"] for f in current)


def test_missing_one_quantity_does_not_hide_other_values_or_claim_it_is_available(tmp_path):
    _, figures = project(
        tmp_path, result([[{"N": 1, "E": float("inf"), "dE": -0.1, "deps": True}]])
    )
    assert figures[0]["data_status"] == "unavailable" and figures[0]["series"] == []
    assert figures[1]["data_status"] == "preliminary"
    assert [s["points"][0]["y"] for s in figures[1]["series"]] == [-0.1, None]


def test_excessive_restarts_are_explicitly_bounded_without_joining_or_reusing_point_ids(tmp_path):
    _, figures = project(tmp_path, result([[{"N": 2, "E": -i} for i in range(20)]]))
    assert len(figures[0]["series"]) == 8 and len(figures[1]["series"]) == 0
    ids = [p["point_id"] for s in figures[0]["series"] for p in s["points"]]
    assert len(ids) == len(set(ids)) == 8
    assert [s["points"][0]["y"] for s in figures[0]["series"]] == list(range(-12, -20, -1))
    assert "截断" in figures[0]["data_note"]


def test_new_output_without_electronic_history_clears_old_values(tmp_path):
    _, first = project(tmp_path, result([[{"N": 1, "E": -1}]]))
    data = result([])
    data["analysis_result"] = {"energy_ev": -2}
    data["output_identity"] = {"OUTCAR": {"sha256": "c" * 64, "byte_size": 100}}
    _, current = project(tmp_path, data)
    assert [f["figure_id"] for f in current] == [f["figure_id"] for f in first]
    assert all(f["series"] == [] and f["data_status"] == "unavailable" for f in current)
