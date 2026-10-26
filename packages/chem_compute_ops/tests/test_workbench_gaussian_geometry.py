import json

from chem_compute_ops.workbench_gaussian_geometry import gaussian_geometry_findings
from chem_compute_ops.workbench_projection import record_project_operation_result

KEYS = ["maximum_force", "rms_force", "maximum_displacement", "rms_displacement"]


def observation(count=1):
    tables = [
        {
            "table_index": i,
            "start_line": 10 + i * 5,
            "rows": {
                key: {
                    "value": 0.1 / (i + 1),
                    "threshold": 0.01,
                    "reported_converged": False,
                    "ratio": 999999,
                }
                for key in KEYS
            },
            "issues": [],
        }
        for i in range(count)
    ]
    return {
        "schema_version": "chem.compute.gaussian.geometry-convergence.v1",
        "tables": tables,
        "latest": tables[-1] if tables else None,
        "table_count": count,
        "history_truncated": False,
    }


def record(tmp_path, geometry, *, action="status"):
    result = {
        "status": "running" if action == "status" else "ok",
        "calculation_id": "calculation." + "a" * 64,
        "current_calculation_id": "calculation." + "a" * 64,
        "analysis_id": "analysis." + "b" * 64,
        "output_identity": {"input.log": {"sha256": "c" * 64, "bytes": 100}},
        "analysis_result": {"geometry_convergence": geometry},
    }
    if action == "status":
        result["intermediate_observation"] = True
    path = record_project_operation_result(
        project_root=tmp_path, task_id="molecule", engine="gaussian", action=action, result=result
    )
    return json.loads(path.read_text())


def test_running_table_immediately_plots_four_criteria_with_actual_thresholds(tmp_path):
    view = record(tmp_path, observation())
    figure = next(f for f in view["figures"] if f["figure_type"] == "convergence_curve")
    assert len(figure["series"]) == 5
    assert figure["series"][0]["points"][0]["y"] == 10.0
    assert figure["series"][-1]["points"][0]["y"] == 1.0
    assert figure["output_identity"]["input.log"]["sha256"] == "c" * 64
    assert figure["analysis_id"] == "analysis." + "b" * 64
    assert view["tasks"][0]["status"] == "running"
    assert view["tasks"][0]["needs_attention"] is False
    note = view["tasks"][0]["stages"][0]["result_note"]
    assert any("4 项报告 NO" in f for f in note["findings"])
    assert any("0.1 / 0.01" in row["value"] for row in view["raw_results"])


def test_updates_replace_trajectory_and_partial_new_table_keeps_holes(tmp_path):
    record(tmp_path, observation())
    second = observation(2)
    second["tables"][-1]["rows"] = {"maximum_force": second["tables"][-1]["rows"]["maximum_force"]}
    second["latest"] = second["tables"][-1]
    view = record(tmp_path, second)
    figure = next(f for f in view["figures"] if f["figure_type"] == "convergence_curve")
    assert [p["y"] for p in figure["series"][0]["points"]] == [10.0, 5.0]
    assert [p["y"] for p in figure["series"][1]["points"]] == [10.0, None]
    assert all(len(s["points"]) == 2 for s in figure["series"])
    rows = {row["type"]: row for row in view["raw_results"]}
    assert rows["gaussian_geometry_rms_force"]["status"] == "pending"
    assert any("1/4" in f for f in view["tasks"][0]["stages"][0]["result_note"]["findings"])
    # A new current segment clears the old curve and values even within the same calculation.
    cleared = record(tmp_path, observation(0))
    assert (
        next(f for f in cleared["figures"] if f["figure_type"] == "convergence_curve")["series"]
        == []
    )
    assert all(
        row["status"] == "pending"
        for row in cleared["raw_results"]
        if row["type"].startswith("gaussian_geometry_")
    )


def test_invalid_and_unversioned_data_do_not_create_fake_numeric_points(tmp_path):
    broken = observation()
    for key in KEYS:
        broken["tables"][0]["rows"][key]["value"] = float("nan")
    broken["tables"][0]["issues"] = ["bad"]
    view = record(tmp_path, broken, action="analyze")
    figure = next(f for f in view["figures"] if f["figure_type"] == "convergence_curve")
    assert all(p["y"] is None for s in figure["series"][:4] for p in s["points"])
    assert any("无效" in f for f in view["tasks"][0]["stages"][0]["result_note"]["findings"])
    assert (
        gaussian_geometry_findings(
            {"geometry_convergence": {"schema_version": "unknown", "tables": []}}
        )
        == []
    )


def test_optimizer_completion_is_separate_from_printed_no_and_threshold_rounding():
    data = {"optimization_completed": True, "geometry_convergence": observation()}
    findings = gaussian_geometry_findings(data)
    assert any("不是单独的优化失败" in f for f in findings)
    for row in data["geometry_convergence"]["tables"][0]["rows"].values():
        row.update(value=0.0, reported_converged=True)
    assert any("均报告 YES" in f for f in gaussian_geometry_findings(data))


def test_malformed_latest_table_never_borrows_previous_table(tmp_path):
    from chem_compute_ops.workbench_gaussian_geometry import geometry_tables

    for broken in [None, {"table_index": True}, {"table_index": 0}]:
        data = observation(2)
        data["tables"][-1] = broken
        assert geometry_tables({"geometry_convergence": data}) == []
        view = record(tmp_path, data)
        figure = next(f for f in view["figures"] if f["figure_type"] == "convergence_curve")
        assert figure["series"] == []
        metrics = [
            row for row in view["raw_results"] if row["type"].startswith("gaussian_geometry_")
        ]
        assert len(metrics) == 4 and all(row["status"] == "pending" for row in metrics)


def test_extreme_integer_payload_does_not_crash_or_invent_values():
    from chem_compute_ops.workbench_gaussian_geometry import geometry_tables

    data = observation()
    data["tables"][0]["rows"]["maximum_force"]["value"] = 10**400
    tables = geometry_tables({"geometry_convergence": data})
    assert "maximum_force" not in tables[0]["rows"]
