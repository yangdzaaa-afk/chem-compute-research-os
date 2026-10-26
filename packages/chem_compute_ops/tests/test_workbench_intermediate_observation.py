"""Provisional observations are viewable without implying finished calculations."""

import json

from chem_compute_ops.workbench_projection import record_project_operation_result


def test_running_energy_and_geometry_reach_existing_view_with_sources(tmp_path):
    data = {
        "status": "running",
        "calculation_id": "calculation." + "a" * 64,
        "intermediate_observation": True,
        "output_identity": {"input.log": {"sha256": "b" * 64, "bytes": 100}},
        "analysis_id": "analysis." + "c" * 64,
        "parser_contract": "test.parser.v1",
        "analysis_result": {"last_scf_energy_hartree": -75.0},
        "visualization_structures": [
            {
                "role": "observed",
                "format": "xyz",
                "source_name": "input.log",
                "data": "1\n\nH 0 0 0\n",
            }
        ],
    }
    for energy in [-75.0, -75.1]:
        data["analysis_result"]["last_scf_energy_hartree"] = energy
        path = record_project_operation_result(
            project_root=tmp_path,
            task_id="water",
            engine="gaussian",
            action="status",
            result=data,
        )
    view = json.loads(path.read_text())
    assert view["tasks"][0]["status"] == "running"
    assert view["tasks"][0]["needs_attention"] is False
    assert "仍在运行" in view["tasks"][0]["stages"][0]["result_note"]["summary"]
    assert len(view["structures"]) == 1
    row = next(r for r in view["raw_results"] if r["type"] == "last_scf_energy_hartree")
    assert row["analysis_id"] == data["analysis_id"]
    assert row["output_identity"] == data["output_identity"]
    figure = view["figures"][0]
    assert "临时" in figure["data_note"]
    assert len(figure["series"][0]["points"]) == 1
    assert figure["series"][0]["points"][0]["y"] == -75.1
    assert view["energy_path"] == []
    assert any("运行中" in msg for msg in view["warnings"])
    # A final parser replaces the provisional scalar; its file identity must
    # never be applied to a retained point from the earlier observation.
    data.pop("intermediate_observation")
    data.update(status="ok", output_identity={"input.log": {"sha256": "d" * 64, "bytes": 200}})
    path = record_project_operation_result(
        project_root=tmp_path, task_id="water", engine="gaussian", action="analyze", result=data
    )
    final = json.loads(path.read_text())["figures"][0]
    assert len(final["series"][0]["points"]) == 1
    assert "临时" not in final["data_note"]
    assert final["output_identity"]["input.log"]["sha256"] == "d" * 64


def test_real_error_remains_attention_during_an_intermediate_observation(tmp_path):
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="water",
        engine="gaussian",
        action="status",
        result={
            "status": "running",
            "intermediate_observation": True,
            "warnings": ["gaussian_normal_termination_missing", "gaussian_error_termination"],
            "analysis_result": {"last_scf_energy_hartree": -75.0},
        },
    )
    task = json.loads(path.read_text())["tasks"][0]
    assert task["status"] == "running"
    assert task["needs_attention"] is True
    assert "gaussian_error_termination" in task["stages"][0]["warnings"]


def test_provisional_free_energy_fields_cannot_create_a_reaction_step(tmp_path):
    result = {
        "status": "running",
        "intermediate_observation": True,
        "analysis_result": {"relative_free_energy_ev": 0.2, "reference_state_ref": "ref.water"},
    }
    path = record_project_operation_result(
        project_root=tmp_path, task_id="water", engine="gaussian", action="status", result=result
    )
    assert json.loads(path.read_text())["energy_path"] == []
    # The same explicitly bound result is eligible for ordinary final presentation.
    result.pop("intermediate_observation")
    result["status"] = "ok"
    record_project_operation_result(
        project_root=tmp_path, task_id="water", engine="gaussian", action="analyze", result=result
    )
    assert len(json.loads(path.read_text())["energy_path"]) == 1
