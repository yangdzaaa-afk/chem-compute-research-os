"""Source-bound ionic observations must not masquerade as convergence verdicts."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from chem_compute_ops.workbench_projection import record_project_operation_result
from chem_compute_ops.workbench_report import build_workbench_report
from chem_compute_ops.workbench_runtime import ProjectionFileStore

STATIC = Path(__file__).resolve().parents[3] / "apps/research_workbench"


def result(rows):
    return {
        "status": "review",
        "analysis_id": "analysis." + "a" * 64,
        "output_identity": {"OSZICAR": {"sha256": "b" * 64, "byte_size": 200}},
        "output_origin": "local_import",
        "analysis_result": {
            "oszicar_summary": {"ionic_steps": rows},
            "convergence": {"status": "not_converged"},
        },
    }


def project(tmp_path, data):
    path = record_project_operation_result(
        project_root=tmp_path, task_id="existing", engine="vasp", action="analyze", result=data
    )
    return path, json.loads(path.read_text())


def curves(data):
    return [f for f in data["figures"] if f["figure_type"] == "convergence_curve"]


def test_ionic_observations_preserve_values_source_and_scientific_boundary(tmp_path):
    data = result(
        [
            {"step": 1, "free_energy": -12.123456789, "delta_e": -0.01},
            {"step": 2, "free_energy": -12.12, "delta_e": 0.003456789},
        ]
    )
    before = deepcopy(data)
    path, payload = project(tmp_path, data)
    energy, change = curves(payload)
    assert [p["x"] for p in energy["series"][0]["points"]] == [1, 2]
    assert [p["y"] for p in energy["series"][0]["points"]] == [-12.123456789, -12.12]
    assert [p["y"] for p in change["series"][0]["points"]] == [-0.01, 0.003456789]
    for f in (energy, change):
        assert f["y_axis_unit"] == "eV" and f["point_update"] == "replace"
        assert f["analysis_id"] == data["analysis_id"]
        assert f["source_ref"] == {"ref_id": "sha256:" + "b" * 64, "ref_type": "artifact"}
        assert all(p["source_ref"] == f["source_ref"] for s in f["series"] for p in s["points"])
        assert f["data_status"] == "preliminary"
        assert "不代表收敛合格" in f["data_note"]
    assert "电子自由能" in energy["y_axis_label"]
    assert "离子步" in change["y_axis_label"]
    assert data == before and payload["qualification_ceiling"] != "accepted"
    report = build_workbench_report(ProjectionFileStore(path).read(), static_root=STATIC)
    assert b"-12.123456789" in report


def test_restart_step_numbers_are_separate_series_not_sorted_or_joined(tmp_path):
    _, payload = project(
        tmp_path,
        result(
            [
                {"step": 1, "free_energy": -1},
                {"step": 2, "free_energy": -2},
                {"step": 1, "free_energy": -3},
                {"step": 1, "free_energy": -4},
            ]
        ),
    )
    energy = curves(payload)[0]
    assert [[p["x"] for p in s["points"]] for s in energy["series"]] == [[1, 2], [1], [1]]
    assert "断段" in energy["data_note"]


def test_missing_nonfinite_and_invalid_records_never_become_zero_or_connect_gaps(tmp_path):
    _, payload = project(
        tmp_path,
        result(
            [
                {"step": 1, "free_energy": None, "delta_e": True},
                {"step": 2, "free_energy": float("inf"), "delta_e": float("nan")},
                {"step": False, "free_energy": 7},
                {"step": 3, "free_energy": -3},
            ]
        ),
    )
    energy, change = curves(payload)
    assert [[p["y"] for p in s["points"]] for s in energy["series"]] == [[None, None], [-3]]
    assert all(p["y"] is None for s in change["series"] for p in s["points"])


def test_last_128_observations_keep_original_step_numbers_and_refresh_replaces(tmp_path):
    data = result([{"step": i, "free_energy": -i} for i in range(1, 151)])
    _, first = project(tmp_path, data)
    energy = curves(first)[0]
    points = energy["series"][0]["points"]
    assert len(points) == 128 and points[0]["x"] == 23 and points[-1]["x"] == 150
    assert "128" in energy["data_note"] and "截断" in energy["data_note"]
    data["analysis_id"] = "analysis." + "c" * 64
    data["output_identity"]["OSZICAR"]["sha256"] = "d" * 64
    data["analysis_result"]["oszicar_summary"]["ionic_steps"] = [{"step": 1, "free_energy": -4}]
    _, second = project(tmp_path, data)
    latest = curves(second)[0]
    assert latest["figure_id"] == energy["figure_id"]
    assert len(latest["series"]) == 1 and len(latest["series"][0]["points"]) == 1
    assert latest["analysis_id"] == data["analysis_id"]


@pytest.mark.parametrize("identity", [{}, {"OSZICAR": {"sha256": "invalid"}}])
def test_unbound_rows_are_not_published_as_source_bound_curve(tmp_path, identity):
    data = result([{"step": 1, "free_energy": -1}])
    data["output_identity"] = identity
    _, payload = project(tmp_path, data)
    assert not curves(payload)


@pytest.mark.parametrize("missing_file", [False, True])
def test_empty_new_snapshot_clears_old_current_curve(tmp_path, missing_file):
    data = result([{"step": 1, "free_energy": -1}])
    project(tmp_path, data)
    data["analysis_result"]["oszicar_summary"] = {}
    data["analysis_result"]["files"] = {"OSZICAR": not missing_file}
    data["analysis_id"] = "analysis." + "c" * 64
    if missing_file:
        data["output_identity"] = {}
    _, payload = project(tmp_path, data)
    assert len(curves(payload)) == 2
    for figure in curves(payload):
        assert figure["series"] == []
        assert figure["data_status"] == "unavailable"
        assert figure["analysis_id"] == data["analysis_id"]
        assert "不能沿用旧曲线" in figure["data_note"]
