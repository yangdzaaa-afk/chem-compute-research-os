from chem_compute_ops.workbench_projection import (
    ResearchWorkbenchProjection,
    merge_workbench_projection,
)


def _projection(*points: dict[str, object]) -> dict[str, object]:
    return {
        "workspace_id": "workspace.demo",
        "title": "催化反应路径",
        "tasks": [
            {
                "task_id": "task.path",
                "title": "自由能路径",
                "status": "running",
                "completed": len(points),
                "total": 3,
                "stages": [
                    {
                        "stage_id": "stage.optimization",
                        "label": "结构优化",
                        "status": "running",
                        "completed": len(points),
                        "total": 3,
                    }
                ],
            }
        ],
        "energy_path": list(points),
    }


def test_projection_accepts_partial_path_and_merges_later_points() -> None:
    first = ResearchWorkbenchProjection.model_validate(
        _projection(
            {
                "point_id": "state.a",
                "label": "A*",
                "order": 0,
                "energy": -10.2,
                "relative_energy": 0.0,
                "status": "qualified",
            }
        )
    )
    merged = merge_workbench_projection(
        first,
        _projection(
            {
                "point_id": "state.b",
                "label": "B*",
                "order": 1,
                "energy": -9.8,
                "relative_energy": 0.4,
                "status": "preliminary",
            }
        ),
    )

    assert [point.point_id for point in merged.energy_path] == ["state.a", "state.b"]
    assert merged.energy_path[1].status == "preliminary"
    assert merged.tasks[0].completed == 1


def test_projection_updates_existing_point_without_losing_history_shape() -> None:
    current = _projection(
        {
            "point_id": "state.b",
            "label": "B*",
            "order": 1,
            "relative_energy": 0.4,
            "status": "preliminary",
        }
    )
    updated = _projection(
        {
            "point_id": "state.b",
            "label": "B*",
            "order": 1,
            "relative_energy": 0.31,
            "status": "qualified",
        }
    )

    merged = merge_workbench_projection(current, updated)

    assert len(merged.energy_path) == 1
    assert merged.energy_path[0].relative_energy == 0.31
    assert merged.energy_path[0].status == "qualified"


def test_projection_merges_incremental_multi_series_paths() -> None:
    current = {
        "workspace_id": "workspace.demo",
        "title": "双路径",
        "energy_series": [
            {
                "series_id": "bare",
                "label": "TiOx",
                "points": [{"point_id": "a", "label": "A*", "order": 0, "relative_energy": 0.0}],
            },
            {
                "series_id": "decorated",
                "label": "Fe-TiOx",
                "points": [{"point_id": "a", "label": "A*", "order": 0, "relative_energy": -0.2}],
            },
        ],
    }
    update = {
        "workspace_id": "workspace.demo",
        "title": "双路径",
        "energy_series": [
            {
                "series_id": "bare",
                "label": "TiOx",
                "points": [{"point_id": "b", "label": "B*", "order": 1, "relative_energy": -1.2}],
            },
            {
                "series_id": "decorated",
                "label": "Fe-TiOx",
                "points": [{"point_id": "b", "label": "B*", "order": 1, "relative_energy": -1.5}],
            },
        ],
    }

    merged = merge_workbench_projection(current, update)

    assert [series.series_id for series in merged.energy_series] == ["bare", "decorated"]
    assert [point.point_id for point in merged.energy_series[0].points] == ["a", "b"]
    assert merged.energy_series[1].points[1].relative_energy == -1.5
