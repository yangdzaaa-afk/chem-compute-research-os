import json

import pytest
from chem_compute_ops.workbench_projection import record_project_operation_result


def result(points, digest="a" * 64):
    return {
        "status": "ok",
        "analysis_result": {
            "analysis_kind": "energy",
            "selection": "Potential",
            "plot_data": {
                "schema_version": "chem.compute.md.xvg-plot.v1",
                "source_sha256": digest,
                "title": "Potential energy",
                "x_axis_label": "Time (ps)",
                "y_axis_label": "Energy (kJ/mol)",
                "row_count": len(points),
                "sampled": False,
                "warnings": [],
                "series": [{"label": "Potential", "points": points}],
            },
        },
    }


def test_md_curve_appears_with_first_point_and_replaces_snapshot(tmp_path):
    paths = []
    ids = []
    for points in ([[0, -2]], [[0, -2], [1, -1], [2, -3]], [[0, -2], [1, -1.5]]):
        path = record_project_operation_result(
            project_root=tmp_path, engine="md", task_id="A", action="analyze", result=result(points)
        )
        view = json.loads(path.read_text())
        assert len(view["figures"]) == 1
        figure = view["figures"][0]
        ids.append(figure["figure_id"])
        assert figure["figure_type"] == "md_timeseries"
        assert figure["x_axis_label"] == "Time (ps)"
        assert figure["y_axis_label"] == "Energy (kJ/mol)"
        assert [[p["x"], p["y"]] for p in figure["series"][0]["points"]] == points
        assert figure["task_ids"] == ["md:A"]
        assert figure["source_ref"]["ref_id"] == "sha256:" + "a" * 64
        paths.append(path)
    assert len(set(ids)) == 1


def test_md_tasks_and_observables_do_not_share_curves(tmp_path):
    for task in ("A", "B"):
        path = record_project_operation_result(
            project_root=tmp_path,
            engine="md",
            task_id=task,
            action="analyze",
            result=result([[0, -2], [1, -1]]),
        )
    other = result([[0, 300], [1, 301]], "b" * 64)
    other["analysis_result"]["selection"] = "Temperature"
    other["analysis_result"]["plot_data"]["y_axis_label"] = "Temperature (K)"
    path = record_project_operation_result(
        project_root=tmp_path, engine="md", task_id="A", action="analyze", result=other
    )
    view = json.loads(path.read_text())
    assert len(view["figures"]) == 3
    assert len({f["figure_id"] for f in view["figures"]}) == 3


@pytest.mark.parametrize("missing_selection", [True, False])
def test_different_units_never_replace_existing_curve(tmp_path, missing_selection):
    for unit in ("kJ/mol", "kcal/mol"):
        observation = result([[0, -2]])
        analysis = observation["analysis_result"]
        if missing_selection:
            analysis.pop("selection")
        analysis["plot_data"]["y_axis_label"] = f"Energy ({unit})"
        path = record_project_operation_result(
            project_root=tmp_path, engine="md", task_id="A", action="analyze", result=observation
        )
    assert len(json.loads(path.read_text())["figures"]) == 2


def test_failed_curve_update_keeps_prior_points_and_visible_warning(tmp_path):
    path = record_project_operation_result(
        project_root=tmp_path, engine="md", task_id="A", action="analyze", result=result([[0, -2]])
    )
    before = json.loads(path.read_text())["figures"]
    failed_plot = result([[0, -1]])
    failed_plot["analysis_result"].pop("plot_data")
    failed_plot["analysis_result"]["scientific_warnings"] = ["曲线未更新; 保留上次图与原文件"]
    record_project_operation_result(
        project_root=tmp_path, engine="md", task_id="A", action="analyze", result=failed_plot
    )
    after = json.loads(path.read_text())
    assert after["figures"] == before
    assert "曲线未更新; 保留上次图与原文件" in after["warnings"]
    assert after["tasks"][0]["needs_attention"] is True


def test_rdf_different_windows_and_groups_keep_separate_curves(tmp_path):
    for reference, end in (("Oxygen", 1.0), ("Water", 1.0), ("Oxygen", 2.0)):
        observation = result([[0, 0], [0.2, 1.1]])
        data = observation["analysis_result"]
        data.update(
            analysis_kind="rdf",
            selection="Water",
            rdf_parameters={
                "profile_id": "gromacs.rdf.atom-pair.v1",
                "analysis_reference": reference,
                "analysis_selection": "Water",
                "analysis_end_ps": end,
            },
        )
        data["plot_data"].update(x_axis_label="r (nm)", y_axis_label="g(r)")
        path = record_project_operation_result(
            project_root=tmp_path, engine="md", task_id="A", action="analyze", result=observation
        )
    figures = json.loads(path.read_text())["figures"]
    assert len(figures) == 3
    assert len({fig["figure_id"] for fig in figures}) == 3
    assert all(fig["figure_type"] == "rdf" for fig in figures)


def test_analysis_input_versions_preserve_old_curves_and_portable_sources(tmp_path):
    ids = []
    for digest in ("b", "c", "b"):
        observation = result([[0, -2]])
        identity = {"source": {"sha256": digest * 64, "bytes": 100}}
        observation["analysis_input_identity"] = identity
        observation["analysis_result"]["analysis_input_identity"] = identity
        path = record_project_operation_result(
            project_root=tmp_path, engine="md", task_id="A", action="analyze", result=observation
        )
        view = json.loads(path.read_text())
        ids.append(view["figures"][-1]["figure_id"])
    figures = view["figures"]
    assert len(figures) == 2
    assert {f["analysis_input_identity"]["source"]["sha256"] for f in figures} == {
        "b" * 64,
        "c" * 64,
    }
    assert any(
        "前后内容" in finding
        for stage in view["tasks"][0]["stages"]
        for finding in (stage.get("result_note") or {}).get("findings", [])
    )
