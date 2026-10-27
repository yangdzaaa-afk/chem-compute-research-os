"""Versions retain original observations while current calculations move forward."""

import json

from chem_compute_ops.workbench_projection import (
    ResearchWorkbenchProjection,
    merge_workbench_projection,
    rebuild_project_projection_from_authority,
    record_project_operation_result,
)

CALC_A = "calculation." + "a" * 64
CALC_B = "calculation." + "b" * 64


def test_queries_do_not_rebind_analysis_and_new_analysis_retains_old_values(tmp_path):
    def record(action, calculation, **result):
        path = record_project_operation_result(
            project_root=tmp_path,
            task_id="sample",
            engine="vasp",
            action=action,
            result={"status": "ok", "calculation_id": calculation, **result},
        )
        return json.loads(path.read_text())

    first = record("analyze", CALC_A, run_id="analysis.1", analysis_result={"energy_ev": -10})
    queried = record("status", CALC_A, run_id="query.2")
    assert queried["tasks"][0]["current_calculation_id"] == CALC_A
    assert queried["tasks"][0]["stages"][0]["result_note"]["source_id"] == "analysis.1"
    started = record("submit", CALC_B, run_id="submit.3")
    energy = next(row for row in started["raw_results"] if row["type"] == "energy_ev")
    assert energy["calculation_id"] == CALC_A
    updated = record("analyze", CALC_B, run_id="analysis.4", analysis_result={"energy_ev": -20})
    values = [row for row in updated["raw_results"] if row["type"] == "energy_ev"]
    assert {row["calculation_id"]: row["value"] for row in values} == {
        CALC_A: "-10 eV",
        CALC_B: "-20 eV",
    }
    assert updated["tasks"][0]["result_history"][0]["calculation_id"] == CALC_A
    assert first["tasks"][0]["current_calculation_id"] == CALC_A


def test_new_figure_version_replaces_points_and_keeps_old_figure_separate():
    def projection(calculation, points):
        return {
            "workspace_id": "test",
            "title": "test",
            "figures": [
                {
                    "figure_id": "dos",
                    "calculation_id": calculation,
                    "figure_type": "dos",
                    "chart_type": "line",
                    "title": "DOS",
                    "x_axis_label": "Energy",
                    "y_axis_label": "DOS",
                    "series": [{"series_id": "total", "label": "Total", "points": points}],
                }
            ],
        }

    first = projection(
        CALC_A, [{"point_id": "a", "x": 0, "y": 1}, {"point_id": "b", "x": 1, "y": 2}]
    )
    next_version = projection(CALC_B, [{"point_id": "a", "x": 0, "y": 10}])
    merged = merge_workbench_projection(first, next_version)
    current = next(figure for figure in merged.figures if figure.figure_id == "dos")
    assert [point.y for point in current.series[0].points] == [10]
    archived = next(figure for figure in merged.figures if figure.figure_id != "dos")
    assert archived.calculation_id == CALC_A
    assert [point.y for point in archived.series[0].points] == [1, 2]
    delayed = merge_workbench_projection(merged, first)
    restored = merge_workbench_projection(delayed, next_version)
    assert len(restored.figures) == 2
    assert {figure.calculation_id for figure in restored.figures} == {CALC_A, CALC_B}


def test_delayed_result_does_not_replace_newer_task_identity():
    current = ResearchWorkbenchProjection(
        workspace_id="x",
        title="x",
        tasks=[
            {
                "task_id": "vasp:sample",
                "title": "sample",
                "current_calculation_id": CALC_B,
                "current_event_recorded_at_ns": 20,
            }
        ],
    )
    late = {
        "workspace_id": "x",
        "title": "x",
        "tasks": [
            {
                "task_id": "vasp:sample",
                "title": "sample",
                "current_calculation_id": CALC_A,
                "current_event_recorded_at_ns": 10,
            }
        ],
    }
    assert merge_workbench_projection(current, late).tasks[0].current_calculation_id == CALC_B


def test_rebuild_preserves_calculation_binding_instead_of_authority_operation_id(tmp_path):
    record_project_operation_result(
        project_root=tmp_path,
        task_id="sample",
        engine="vasp",
        action="analyze",
        result={"status": "ok", "calculation_id": CALC_A, "analysis_result": {"energy_ev": -10}},
    )
    path = rebuild_project_projection_from_authority(
        project_root=tmp_path,
        authority_records=[
            {
                "revision": 42,
                "payload": {
                    "task_id": "sample",
                    "engine": "vasp",
                    "status": "running",
                    "calculation_id": CALC_A,
                    "event_recorded_at_ns": 10,
                },
            }
        ],
    )
    task = json.loads(path.read_text())["tasks"][0]
    assert task["current_calculation_id"] == CALC_A
    assert task["current_event_recorded_at_ns"] == 10
    assert task["result_history"][0]["calculation_id"] == CALC_A


def test_arbitrary_calculation_text_does_not_enter_projection(tmp_path):
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="sample",
        engine="vasp",
        action="analyze",
        result={
            "status": "ok",
            "calculation_id": "/secret/project/password",
            "analysis_result": {"energy_ev": -10},
        },
    )
    assert "/secret" not in path.read_text()


def test_same_calculation_with_changed_analysis_input_is_marked_stale(tmp_path):
    calculation = CALC_A
    options = dict(
        project_root=tmp_path,
        task_id="sample",
        engine="vasp",
        action="analyze",
    )
    record_project_operation_result(
        **options,
        result={
            "status": "ok",
            "calculation_id": calculation,
            "input_identity": {"INCAR": {"sha256": "a" * 64, "bytes": 1}},
            "analysis_input_identity": {"OUTCAR": {"sha256": "c" * 64, "bytes": 1}},
            "analysis_result": {"energy_ev": -1.0},
        },
    )
    path = record_project_operation_result(
        **options,
        result={
            "status": "ok",
            "calculation_id": calculation,
            "input_identity": {"INCAR": {"sha256": "b" * 64, "bytes": 1}},
            "analysis_input_identity": {"OUTCAR": {"sha256": "d" * 64, "bytes": 1}},
            "analysis_result": {"energy_ev": -2.0},
        },
    )
    payload = json.loads(path.read_text())

    assert payload["stale"] is True
    assert payload["projection_state"] == "stale"
    assert payload["stale_reason"] == "当前结果来源身份发生变化; 请重新核对输入和分析版本。"
    assert "workbench_result_identity_changed" in payload["warnings"]

    status_path = record_project_operation_result(
        project_root=tmp_path,
        task_id="sample",
        engine="vasp",
        action="status",
        result={"status": "running", "calculation_id": calculation},
    )
    status_payload = json.loads(status_path.read_text())
    assert status_payload["stale"] is True
    assert status_payload["projection_state"] == "stale"

    recovered_path = record_project_operation_result(
        **options,
        result={
            "status": "ok",
            "calculation_id": calculation,
            "input_identity": {"INCAR": {"sha256": "b" * 64, "bytes": 1}},
            "analysis_input_identity": {"OUTCAR": {"sha256": "d" * 64, "bytes": 1}},
            "analysis_result": {"energy_ev": -2.1},
        },
    )
    recovered = json.loads(recovered_path.read_text())
    assert recovered["stale"] is False
    assert recovered["projection_state"] == "live"


def test_authority_status_rebuild_preserves_identity_drift_stale_marker(tmp_path):
    calculation = CALC_A
    options = dict(
        project_root=tmp_path,
        task_id="sample",
        engine="vasp",
        action="analyze",
    )
    record_project_operation_result(
        **options,
        result={
            "status": "ok",
            "calculation_id": calculation,
            "input_identity": {"INCAR": {"sha256": "a" * 64, "bytes": 1}},
            "analysis_input_identity": {"OUTCAR": {"sha256": "c" * 64, "bytes": 1}},
            "analysis_result": {"energy_ev": -1.0},
        },
    )
    record_project_operation_result(
        **options,
        result={
            "status": "ok",
            "calculation_id": calculation,
            "input_identity": {"INCAR": {"sha256": "b" * 64, "bytes": 1}},
            "analysis_input_identity": {"OUTCAR": {"sha256": "d" * 64, "bytes": 1}},
            "analysis_result": {"energy_ev": -2.0},
        },
    )
    path = rebuild_project_projection_from_authority(
        project_root=tmp_path,
        authority_records=[
            {
                "payload": {
                    "task_id": "sample",
                    "engine": "vasp",
                    "action": "status",
                    "status": "running",
                    "calculation_id": calculation,
                }
            }
        ],
    )
    payload = json.loads(path.read_text())
    assert payload["stale"] is True
    assert payload["projection_state"] == "stale"
    assert payload["stale_reason"] == "当前结果来源身份发生变化; 请重新核对输入和分析版本。"


def test_repeated_free_energy_analysis_updates_one_state_and_keeps_its_order(tmp_path):
    for run in ("one", "two"):
        path = record_project_operation_result(
            project_root=tmp_path,
            task_id="state-a",
            engine="vasp",
            action="analyze",
            result={
                "status": "ok",
                "calculation_id": CALC_A,
                "run_id": run,
                "analysis_result": {"relative_free_energy_ev": 0.5, "reference_state_ref": "ref.a"},
            },
        )
    points = json.loads(path.read_text())["energy_path"]
    assert len(points) == 1 and points[0]["order"] == 0
    assert points[0]["calculation_ref"]["ref_id"] == "two"
