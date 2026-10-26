import json
from pathlib import Path

from chem_compute_ops.workbench_projection import (
    ResearchWorkbenchProjection,
    record_project_operation_result,
)


def test_operation_binds_every_result_and_keeps_task_energy_figures_separate(
    tmp_path: Path,
) -> None:
    for task_id, value in (("a", -10.0), ("b", -25.0), ("a", -11.0)):
        path = record_project_operation_result(
            project_root=tmp_path,
            task_id=task_id,
            engine="vasp",
            action="analyze",
            result={"status": "ok", "analysis_result": {"energy_ev": value}},
        )
    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text())
    assert len(projection.figures) == 2
    assert {tuple(figure.task_ids) for figure in projection.figures} == {
        ("vasp:a",),
        ("vasp:b",),
    }
    values = {}
    for figure in projection.figures:
        for series in figure.series:
            for point in series.points:
                assert point.task_ids == figure.task_ids
                values[tuple(figure.task_ids)] = point.y
    assert values == {("vasp:a",): -11.0, ("vasp:b",): -25.0}
    assert {tuple(result["task_ids"]) for result in projection.raw_results} == {
        ("vasp:a",),
        ("vasp:b",),
    }


def test_explicit_free_energy_point_retains_its_task_ownership(tmp_path: Path) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="intermediate",
        engine="vasp",
        action="analyze",
        result={
            "status": "ok",
            "analysis_result": {
                "relative_free_energy_ev": 0.4,
                "reference_state_ref": "reference.path-a",
            },
        },
    )
    payload = json.loads(path.read_text())
    assert payload["energy_path"][0]["task_ids"] == ["vasp:intermediate"]
    assert payload["energy_path"][0]["relative_energy"] == 0.4


def test_legacy_projection_still_accepts_unbound_data() -> None:
    projection = ResearchWorkbenchProjection(
        workspace_id="old",
        title="old",
        structures=[{"structure_id": "s", "label": "S", "format": "xyz"}],
    )
    assert projection.structures[0].task_ids == []
