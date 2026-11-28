# ruff: noqa: RUF001
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_ops.workbench_projection import (
    ResearchWorkbenchProjection,
    build_campaign_workbench_observer,
    merge_workbench_projection,
    rebuild_project_projection_from_authority,
    record_project_operation_result,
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


def test_rebuild_projection_discards_stale_tasks_and_uses_authority_records(tmp_path) -> None:
    record_project_operation_result(
        project_root=tmp_path,
        task_id="stale",
        engine="vasp",
        action="status",
        result={"status": "completed"},
    )

    path = rebuild_project_projection_from_authority(
        project_root=tmp_path,
        authority_records=[
            {
                "revision": 2,
                "payload": {
                    "task_id": "current",
                    "engine": "gaussian",
                    "status": "running",
                    "action": "status",
                    "job_ids": ["42"],
                    "submission_uncertain": False,
                    "scheduler_terminal_confirmed": False,
                },
            }
        ],
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    assert [task.task_id for task in projection.tasks] == ["gaussian:current"]
    assert projection.tasks[0].status == "running"
    assert projection.authoritative_refs
    assert projection.projection_state == "live"


def test_trusted_durable_assessment_completes_assess_stage(tmp_path: Path) -> None:
    assessment = {
        "action": "assess",
        "event_id": "a" * 32,
        "event_recorded_at_ns": 1,
        "calculation_id": "calculation." + "b" * 64,
        "status": "accepted",
        "qualification_ceiling": "engineering_validation",
        "scientific_qualification_passed": True,
        "publication_ready": False,
        "blockers": [],
        "source_mode": "real.local",
    }

    path = rebuild_project_projection_from_authority(
        project_root=tmp_path,
        authority_records=[
            {
                "revision": 1,
                "payload": {
                    "task_id": "assessment",
                    "engine": "vasp",
                    "action": "assess",
                    "status": "accepted",
                    "event_id": assessment["event_id"],
                    "recorded_at_ns": 1,
                    "calculation_id": assessment["calculation_id"],
                    "qualification_ceiling": "engineering_validation",
                    "scientific_qualification_passed": True,
                    "publication_ready": False,
                    "assessment": assessment,
                },
            }
        ],
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    task = projection.tasks[0]
    assert task.status == "completed"
    assert task.stages[0].status == "completed"
    assert task.stages[0].completed == 1
    assert projection.result_state == "engineering_only"
    assert projection.qualification_ceiling == "engineering_validation"


def test_accepted_assessment_without_durable_qualification_stays_review(tmp_path: Path) -> None:
    path = rebuild_project_projection_from_authority(
        project_root=tmp_path,
        authority_records=[
            {
                "revision": 1,
                "payload": {
                    "task_id": "assessment",
                    "engine": "vasp",
                    "action": "assess",
                    "status": "accepted",
                    "event_id": "a" * 32,
                    "recorded_at_ns": 1,
                },
            }
        ],
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    task = projection.tasks[0]
    assert task.status == "review"
    assert task.stages[0].status == "review"
    assert projection.result_state == "needs_review"
    assert projection.qualification_ceiling == "not_qualified"


def test_non_vasp_assessment_cannot_raise_qualification_ceiling(tmp_path: Path) -> None:
    assessment = {
        "action": "assess",
        "event_id": "a" * 32,
        "event_recorded_at_ns": 1,
        "calculation_id": "calculation." + "b" * 64,
        "status": "accepted",
        "qualification_ceiling": "engineering_validation",
        "scientific_qualification_passed": True,
        "publication_ready": False,
        "blockers": [],
        "source_mode": "real.local",
    }

    path = rebuild_project_projection_from_authority(
        project_root=tmp_path,
        authority_records=[
            {
                "revision": 1,
                "payload": {
                    "task_id": "gaussian-assessment",
                    "engine": "gaussian",
                    "action": "assess",
                    "status": "accepted",
                    "event_id": assessment["event_id"],
                    "recorded_at_ns": 1,
                    "calculation_id": assessment["calculation_id"],
                    "qualification_ceiling": "engineering_validation",
                    "scientific_qualification_passed": True,
                    "publication_ready": False,
                    "assessment": assessment,
                },
            }
        ],
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    assert projection.qualification_ceiling == "not_qualified"
    assert projection.tasks[0].status == "review"


def test_workbench_keeps_legacy_completed_status_separate_from_stage_response(tmp_path) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="completed.status",
        engine="vasp",
        action="status",
        result={"status": "completed"},
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text())
    stage = projection.stage_response

    assert projection.tasks[0].status == "completed"
    assert stage["source_mode"] == "workbench.projection"
    assert stage["execution_completed"] is False
    assert stage["output_collected"] is False
    assert stage["scientific_qualification_passed"] is False
    assert stage["claim_release_allowed"] is False


def test_local_fake_artifacts_never_enter_evidence_or_qualification_projection(tmp_path: Path) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="fake-boundary",
        engine="vasp",
        action="collect",
        result={
            "status": "collected",
            "source_mode": "local.fake",
            "simulation_only": True,
            "qualification_ceiling": "publication_ready",
            "evidence_refs": ["memory://run.fake/stdout", "evidence.real-looking"],
        },
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text())

    assert projection.stage_response["source_mode"] == "local.fake"
    assert projection.stage_response["qualification_ceiling"] == "fixture_only"
    assert projection.qualification_ceiling == "not_qualified"
    assert all(ref.ref_type != "evidence" for ref in projection.evidence_refs)
    assert all(not ref.ref_id.startswith("memory://") for ref in projection.evidence_refs)
    assert projection.stage_response["claim_release_allowed"] is False
    assert projection.result_state == "needs_review"
    assert "simulation_only_local_fake" in projection.blockers


def test_empty_preview_candidate_failed_and_real_completed_states_stay_distinct(
    tmp_path: Path,
) -> None:
    from chem_compute_ops.workbench_projection import coerce_workbench_projection

    empty = coerce_workbench_projection(
        {
            "workspace_id": "workspace.empty",
            "title": "空投影",
            "projection_state": "live",
        }
    )
    stale = coerce_workbench_projection(
        {
            "workspace_id": "workspace.stale",
            "title": "陈旧空投影",
            "projection_state": "stale",
            "stale": True,
        }
    )
    assert empty.result_state == "needs_review"
    assert stale.result_state == "needs_review"

    states: dict[str, ResearchWorkbenchProjection] = {}
    cases = {
        "preview": {"status": "preview"},
        "candidate": {"status": "candidate"},
        "failed": {"status": "failed", "scheduler_terminal_confirmed": True},
        "real_completed": {
            "status": "completed",
            "source_mode": "real.local",
            "execution_performed": True,
            "process_started": True,
            "scheduler_accepted": True,
            "execution_completed": True,
            "output_collected": True,
            "output_parsed": True,
            "integrity_passed": True,
            "qualification_ceiling": "engineering_validation",
        },
    }
    for name, result in cases.items():
        case_root = tmp_path / name
        case_root.mkdir()
        path = record_project_operation_result(
            project_root=case_root,
            task_id=name,
            engine="vasp",
            action="status",
            result=result,
        )
        states[name] = ResearchWorkbenchProjection.model_validate_json(path.read_text())

    assert states["preview"].result_state == "needs_review"
    assert states["preview"].stage_response["source_mode"] == "preview"
    assert states["preview"].stage_response["qualification_ceiling"] == "dry_run"
    assert states["candidate"].result_state == "needs_review"
    assert states["failed"].result_state == "failed"
    assert states["real_completed"].result_state == "observed"
    assert states["real_completed"].tasks[0].status == "completed"
    assert states["real_completed"].stage_response["execution_completed"] is True


def test_authority_rebuild_preserves_results_and_rejects_corrupt_view(tmp_path) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="a",
        engine="vasp",
        action="analyze",
        result={"status": "ok", "analysis_result": {"energy_ev": -4.2}},
    )
    before = ResearchWorkbenchProjection.model_validate_json(path.read_text())
    rebuilt = rebuild_project_projection_from_authority(
        project_root=tmp_path,
        authority_records=[
            {
                "payload": {
                    "task_id": "a",
                    "engine": "vasp",
                    "action": "status",
                    "status": "completed",
                }
            }
        ],
    )
    after = ResearchWorkbenchProjection.model_validate_json(rebuilt.read_text())
    assert after.raw_results == before.raw_results
    assert after.figures == before.figures
    assert any("历史" in message for message in after.warnings)
    path.write_text("{corrupt")
    with pytest.raises(ValueError, match="existing_projection_invalid"):
        rebuild_project_projection_from_authority(project_root=tmp_path, authority_records=[])
    assert path.read_text() == "{corrupt"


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


def test_projection_merges_figure_series_and_points_incrementally() -> None:
    current = {
        "workspace_id": "workspace.demo",
        "title": "MD 分析",
        "figures": [
            {
                "figure_id": "figure.rdf",
                "figure_type": "rdf",
                "chart_type": "line",
                "title": "RDF",
                "x_axis_label": "Distance",
                "x_axis_unit": "nm",
                "y_axis_label": "g(r)",
                "series": [
                    {
                        "series_id": "water-water",
                        "label": "O-O",
                        "points": [{"point_id": "bin-1", "x": 0.1, "y": 0.2}],
                    }
                ],
            }
        ],
    }
    update = {
        "workspace_id": "workspace.demo",
        "title": "MD 分析",
        "figures": [
            {
                "figure_id": "figure.rdf",
                "figure_type": "rdf",
                "chart_type": "line",
                "title": "RDF",
                "x_axis_label": "Distance",
                "x_axis_unit": "nm",
                "y_axis_label": "g(r)",
                "series": [
                    {
                        "series_id": "water-water",
                        "label": "O-O",
                        "points": [
                            {
                                "point_id": "bin-2",
                                "x": 0.2,
                                "y": 0.8,
                                "source_ref": {"ref_id": "md-run-1", "ref_type": "calculation"},
                            }
                        ],
                    }
                ],
            }
        ],
    }

    merged = merge_workbench_projection(current, update)

    assert len(merged.figures) == 1
    assert merged.figures[0].figure_type == "rdf"
    points = merged.figures[0].series[0].points
    assert [point.point_id for point in points] == ["bin-1", "bin-2"]
    assert points[1].source_ref.ref_id == "md-run-1"


def test_projection_accepts_categorical_activation_barrier_comparisons() -> None:
    projection = ResearchWorkbenchProjection.model_validate(
        {
            "workspace_id": "workspace.dft",
            "title": "DFT 能垒对比",
            "figures": [
                {
                    "figure_id": "barrier.surface-comparison",
                    "figure_type": "activation_barrier",
                    "chart_type": "bar",
                    "title": "不同表面的活化能垒",
                    "x_axis_label": "基元反应",
                    "y_axis_label": "活化能垒",
                    "y_axis_unit": "eV",
                    "series": [
                        {
                            "series_id": "cu211",
                            "label": "Cu(211)",
                            "points": [
                                {
                                    "point_id": "step-1",
                                    "x": "FCHO* → FCHOH*",
                                    "y": 0.62,
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    )

    figure = projection.figures[0]
    assert figure.figure_type == "activation_barrier"
    assert figure.series[0].points[0].x == "FCHO* → FCHOH*"
    assert figure.series[0].points[0].y == 0.62


def test_projection_merges_read_only_status_and_qualification_metadata() -> None:
    current = ResearchWorkbenchProjection.model_validate(
        {
            "workspace_id": "workspace.status",
            "title": "工作台",
            "projection_state": "live",
            "qualification_ceiling": "engineering_validation",
            "warnings": ["仅完成解析"],
            "evidence_refs": [{"ref_id": "run.1", "ref_type": "calculation"}],
        }
    )
    update = {
        "workspace_id": "workspace.status",
        "title": "工作台",
        "projection_state": "stale",
        "stale": True,
        "stale_reason": "来源没有新事件",
        "qualification_ceiling": "internal_review",
        "blockers": ["missing_independent_validation"],
        "authoritative_refs": [{"ref_id": "task.1", "ref_type": "task_record"}],
    }

    merged = merge_workbench_projection(current, update)

    assert merged.projection_state == "stale"
    assert merged.stale is True
    assert merged.stale_reason == "来源没有新事件"
    assert merged.qualification_ceiling == "internal_review"
    assert merged.blockers == ["missing_independent_validation"]
    assert merged.warnings == ["仅完成解析"]
    assert [ref.ref_id for ref in merged.authoritative_refs] == ["task.1"]


def test_partial_data_update_preserves_projection_status_metadata() -> None:
    current = ResearchWorkbenchProjection.model_validate(
        {
            "workspace_id": "workspace.partial",
            "title": "进行中的计算",
            "projection_state": "live",
            "qualification_ceiling": "internal_review",
            "warnings": ["尚未完成独立验证"],
            "blockers": ["reference_state_missing"],
        }
    )
    update = {
        "workspace_id": "workspace.partial",
        "title": "进行中的计算",
        "energy_path": [{"point_id": "state.a", "label": "A*", "order": 0, "relative_energy": 0.0}],
    }

    merged = merge_workbench_projection(current, update)

    assert merged.projection_state == "live"
    assert merged.qualification_ceiling == "internal_review"
    assert merged.warnings == ["尚未完成独立验证"]
    assert merged.blockers == ["reference_state_missing"]
    assert len(merged.energy_path) == 1


def test_project_operation_result_writes_safe_task_and_energy_figure(tmp_path: Path) -> None:
    projection_path = record_project_operation_result(
        project_root=tmp_path,
        task_id="adsorption-1",
        engine="vasp",
        action="analyze",
        result={
            "status": "ok",
            "run_id": "run.daily.001",
            "project_root": "/private/project",
            "workdir": "/private/project/task",
            "blockers": [],
            "scientific_warnings": ["structure_not_independently_reviewed"],
            "analysis_result": {
                "energy_ev": -12.75,
                "max_force_ev_per_ang": 0.03,
                "free_energy_path": ["must not be inferred"],
            },
            "details": {"password": "never-project-this", "remote_workdir": "/scratch/private"},
        },
    )

    payload = json.loads(projection_path.read_text(encoding="utf-8"))
    projection = ResearchWorkbenchProjection.model_validate(payload)

    assert projection.projection_state == "live"
    assert len(projection.tasks) == 1
    assert projection.tasks[0].task_id == "vasp:adsorption-1"
    assert projection.tasks[0].stages[0].label == "结果分析"
    assert projection.tasks[0].needs_attention is True
    assert projection.energy_path == []
    assert projection.figures[0].figure_type == "custom_xy"
    assert projection.figures[0].y_axis_label == "计算能量"
    assert projection.figures[0].y_axis_unit == "eV"
    assert projection.figures[0].series[0].points[0].y == -12.75
    serialized = projection_path.read_text(encoding="utf-8")
    for forbidden in (
        "/private/project",
        "/scratch/private",
        "never-project-this",
        "free_energy_path",
    ):
        assert forbidden not in serialized
    assert any(item["type"] == "warning" for item in projection.raw_results)


def test_vasp_result_distinguishes_import_parse_convergence_forces_and_energy_kind(tmp_path: Path) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="imported-relax",
        engine="vasp",
        action="analyze",
        result={
            "status": "analyzed",
            "output_origin": "local_import",
            "output_parsed": True,
            "parser_contract": "vasp.output.real_directory.v2",
            "output_identity": {
                "OUTCAR": {"sha256": "a" * 64, "bytes": 3000},
                "OSZICAR": {"sha256": "b" * 64, "bytes": 500},
            },
            "analysis_result": {
                "energy_ev": -167.1,
                "max_force_ev_per_ang": 0.8,
                "outcar_summary": {
                    "total_energy_ev": -167.1,
                    "energy_sigma0_ev": -167.0,
                    "reached_required_accuracy": False,
                    "nelm_reached": False,
                    "max_force_ev_per_ang": 0.8,
                    "active_max_force_ev_per_ang": 0.22,
                },
            },
        },
    )
    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    task = projection.tasks[0]
    note = task.stages[0].result_note
    assert task.status == "analyzed"
    assert note is not None
    assert "来源：本地导入；已绑定输出文件：2 个。" in note.findings
    assert "解析：成功（vasp.output.real_directory.v2）。" in note.findings
    assert "OUTCAR 几何精度标志：未出现。" in note.findings
    assert "全原子最大力（含固定原子）：0.8 eV/Å。" in note.findings
    assert "活动自由度最大力（几何收敛核查用）：0.22 eV/Å。" in note.findings
    by_title = {figure.title.rsplit(" · ", 1)[-1]: figure for figure in projection.figures}
    assert by_title["计算能量"].data_note.startswith("VASP OUTCAR TOTEN")
    assert by_title["E(sigma→0)"].series[0].points[0].y == -167.0
    assert by_title["计算能量"].parser_contract == "vasp.output.real_directory.v2"


def test_project_operation_updates_merge_tasks_and_repeat_by_stable_ids(tmp_path: Path) -> None:
    first = {
        "status": "submitted",
        "run_id": "run.one",
        "job_id": "101",
    }
    second = {"status": "running", "run_id": "run.two", "job_id": "102"}
    record_project_operation_result(
        project_root=tmp_path,
        task_id="task-a",
        engine="vasp",
        action="submit",
        result=first,
    )
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="task-b",
        engine="gaussian",
        action="status",
        result=second,
    )
    record_project_operation_result(
        project_root=tmp_path,
        task_id="task-a",
        engine="vasp",
        action="submit",
        result={"status": "running", "run_id": "run.one", "job_id": "101"},
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    assert [task.task_id for task in projection.tasks] == ["vasp:task-a", "gaussian:task-b"]
    assert [stage.stage_id for stage in projection.tasks[0].stages] == ["stage.vasp.task-a.submit"]
    assert projection.tasks[0].status == "running"
    assert len(projection.raw_results) == 2


def test_project_operation_stage_notices_clear_when_stage_recovers(tmp_path: Path) -> None:
    record_project_operation_result(
        project_root=tmp_path,
        task_id="task-a",
        engine="vasp",
        action="analyze",
        result={
            "status": "blocked",
            "blockers": ["reference_state_missing"],
            "warnings": ["Bearer secret-value"],
        },
    )
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="task-a",
        engine="vasp",
        action="analyze",
        result={"status": "ok"},
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))

    assert projection.blockers == []
    assert projection.warnings == []
    assert projection.tasks[0].needs_attention is False
    assert projection.tasks[0].stages[0].status == "completed"
    assert projection.tasks[0].stages[0].blockers == []
    assert "secret-value" not in path.read_text(encoding="utf-8")


def test_project_operation_result_does_not_turn_gaussian_scf_energy_into_free_energy(
    tmp_path: Path,
) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="molecule-1",
        engine="gaussian",
        action="analyze",
        result={
            "status": "ok",
            "analysis_result": {"last_scf_energy_hartree": -40.25},
        },
    )
    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))

    assert projection.energy_path == []
    assert projection.figures[0].y_axis_label == "SCF 总能量"
    assert projection.figures[0].y_axis_unit == "Hartree"
    assert projection.figures[0].series[0].points[0].y == -40.25


def test_untrusted_result_cannot_raise_qualification_or_project_non_string_warnings(
    tmp_path: Path,
) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="molecule-1",
        engine="gaussian",
        action="analyze",
        result={
            "status": "ok",
            "qualification_ceiling": "publication_ready",
            "warnings": [{"secret": "do-not-serialize"}],
            "analysis_result": {"last_scf_energy_hartree": -40.25},
        },
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))

    assert projection.qualification_ceiling == "not_qualified"
    assert projection.warnings == []
    assert "do-not-serialize" not in path.read_text(encoding="utf-8")


def test_project_operation_result_without_numeric_result_does_not_create_figure(
    tmp_path: Path,
) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="task-no-energy",
        engine="md",
        action="status",
        result={"status": "running", "details": {"progress": "50%"}},
    )
    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))

    assert projection.figures == []
    assert projection.energy_path == []
    assert projection.raw_results[0]["type"] == "operation_status"


@pytest.mark.parametrize(
    ("status", "action", "result", "expected"),
    [
        (
            "running",
            "status",
            {"status": "running", "intermediate_observation": True},
            "running_observation",
        ),
        (
            "failed",
            "status",
            {"status": "failed", "scheduler_terminal_confirmed": True},
            "failed",
        ),
        (
            "cancelled",
            "status",
            {"status": "cancelled", "scheduler_terminal_confirmed": True},
            "cancelled",
        ),
        (
            "not_converged",
            "analyze",
            {"status": "ok", "warnings": ["vasp_not_converged"]},
            "not_converged",
        ),
    ],
)
def test_operation_projection_uses_shared_result_state(
    tmp_path: Path,
    status: str,
    action: str,
    result: dict[str, object],
    expected: str,
) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id=status,
        engine="vasp",
        action=action,
        result=result,
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))

    assert projection.result_state == expected
    assert projection.result_state not in {"accepted", "scientific_success"}


def test_projection_derives_one_conservative_result_explanation(tmp_path: Path) -> None:
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="not-converged-explanation",
        engine="vasp",
        action="analyze",
        result={"status": "ok", "warnings": ["vasp_not_converged"]},
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))

    assert projection.result_state == "not_converged"
    assert projection.result_explanation is not None
    assert projection.result_explanation.schema_version == (
        "chem_compute.ops.workbench-result-explanation.v1"
    )
    assert projection.result_explanation.state == "not_converged"
    assert "未达到" in projection.result_explanation.summary
    assert "科学资格" in projection.result_explanation.scientific_boundary
    assert "accepted" not in projection.result_explanation.summary
    assert "发布" not in projection.result_explanation.allowed_use


def test_result_explanation_derives_structured_qualification_basis() -> None:
    projection = ResearchWorkbenchProjection.model_validate(
        {
            "workspace_id": "workspace.qualification-basis",
            "title": "资格依据",
            "qualification_ceiling": "engineering_validation",
            "result_state": "needs_review",
            "blockers": ["project_blocker"],
            "warnings": ["project_warning"],
            "evidence_refs": [{"ref_type": "evidence", "ref_id": "evidence.1"}],
            "authoritative_refs": [{"ref_type": "task", "ref_id": "task-authority.1"}],
            "tasks": [
                {
                    "task_id": "task.qualification-basis",
                    "title": "资格依据任务",
                    "blockers": ["task_blocker"],
                    "warnings": ["task_warning"],
                    "stages": [
                        {
                            "stage_id": "stage.review",
                            "label": "结果复核",
                            "status": "review",
                            "blockers": ["stage_blocker"],
                            "warnings": ["stage_warning"],
                        }
                    ],
                }
            ],
        }
    )

    assert projection.result_explanation is not None
    basis = projection.result_explanation.qualification_basis
    assert basis.schema_version == "chem_compute.ops.workbench-qualification-basis.v2"
    assert basis.status == "blocked"
    assert basis.qualification_ceiling == "engineering_validation"
    assert basis.evidence_refs == ["evidence.1"]
    assert basis.authoritative_refs == ["task-authority.1"]
    assert basis.diagnostics == [
        "project_blocker",
        "project_warning",
        "task_blocker",
        "task_warning",
        "stage_blocker",
        "stage_warning",
    ]
    details = basis.diagnostic_details
    assert [(item.severity, item.scope, item.code, item.message) for item in details] == [
        ("blocker", "project", "project_blocker", "project_blocker"),
        ("warning", "project", "project_warning", "project_warning"),
        ("blocker", "task", "task_blocker", "task_blocker"),
        ("warning", "task", "task_warning", "task_warning"),
        ("blocker", "stage", "stage_blocker", "stage_blocker"),
        ("warning", "stage", "stage_warning", "stage_warning"),
    ]
    assert details[4].task_id == "task.qualification-basis"
    assert details[4].stage_id == "stage.review"
    assert all(re.fullmatch(r"wb\.[a-f0-9]{24}", item.diagnostic_id) for item in details)
    rebuilt = ResearchWorkbenchProjection.model_validate(projection.model_dump(mode="python"))
    assert [
        item.diagnostic_id
        for item in rebuilt.result_explanation.qualification_basis.diagnostic_details
    ] == [item.diagnostic_id for item in details]
    assert basis.missing_checks


def test_warning_only_qualification_basis_remains_partial() -> None:
    projection = ResearchWorkbenchProjection.model_validate(
        {
            "workspace_id": "workspace.qualification-warning",
            "title": "资格提示",
            "qualification_ceiling": "engineering_validation",
            "result_state": "observed",
            "warnings": ["sampling_not_evaluated"],
        }
    )

    assert projection.result_explanation is not None
    assert projection.result_explanation.qualification_basis.status == "partial"


def test_qualification_basis_keeps_result_note_diagnostic_source() -> None:
    projection = ResearchWorkbenchProjection.model_validate(
        {
            "workspace_id": "workspace.qualification-note",
            "title": "结果备注诊断",
            "tasks": [
                {
                    "task_id": "task.note",
                    "title": "备注任务",
                    "stages": [
                        {
                            "stage_id": "stage.note",
                            "label": "解析",
                            "status": "review",
                            "result_note": {
                                "state": "review",
                                "summary": "需要复核",
                                "diagnostics": [
                                    {
                                        "code": "parser_incomplete",
                                        "message": "解析结果不完整",
                                        "level": "review",
                                    }
                                ],
                                "source_id": "run.note",
                                "recorded_at": "2026-10-27T00:00:00Z",
                            },
                        }
                    ],
                }
            ],
        }
    )

    details = projection.result_explanation.qualification_basis.diagnostic_details
    assert [(item.severity, item.scope, item.code, item.message) for item in details] == [
        ("warning", "result_note", "parser_incomplete", "解析结果不完整")
    ]
    assert details[0].task_id == "task.note"
    assert details[0].stage_id == "stage.note"
    assert details[0].source_id == "run.note"


@pytest.mark.parametrize("engine", ["gaussian", "md"])
def test_terminal_analysis_engines_share_observed_boundary(tmp_path: Path, engine: str) -> None:
    analysis = (
        {"normal_termination": True, "last_scf_energy_hartree": -40.2}
        if engine == "gaussian"
        else {"plot_data": {"schema_version": "chem.compute.md.xvg-plot.v1", "points": []}}
    )
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id=engine,
        engine=engine,
        action="analyze",
        result={"status": "ok", "analysis_result": analysis},
    )

    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))

    assert projection.result_state == "observed"
    assert projection.qualification_ceiling == "not_qualified"


def test_campaign_queue_observation_uses_engineering_only_result_state(tmp_path: Path) -> None:
    observe = build_campaign_workbench_observer(tmp_path)
    result = observe(
        {
            "schema_version": "chem_compute.campaign_queue_observation.v1",
            "campaign_id": "campaign.result-state",
            "graph_id": "graph.result-state",
            "tasks": [
                {
                    "task_id": "task.result-state",
                    "node_id": "node.result-state",
                    "campaign_id": "campaign.result-state",
                    "graph_id": "graph.result-state",
                    "state": "completed",
                    "engine_family": "vasp",
                    "produced_evidence_refs": ["evidence.result-state"],
                    "blockers": [],
                    "next_actions": [],
                }
            ],
        }
    )

    projection = ResearchWorkbenchProjection.model_validate_json(
        Path(result["path"]).read_text(encoding="utf-8")
    )

    assert projection.result_state == "engineering_only"
    assert projection.qualification_ceiling == "engineering_validation"


def test_campaign_queue_observation_aggregates_multi_task_notices(tmp_path: Path) -> None:
    observe = build_campaign_workbench_observer(tmp_path)
    result = observe(
        {
            "schema_version": "chem_compute.campaign_queue_observation.v1",
            "campaign_id": "campaign.aggregate",
            "graph_id": "graph.aggregate",
            "tasks": [
                {
                    "task_id": "task.first",
                    "node_id": "node.first",
                    "campaign_id": "campaign.aggregate",
                    "graph_id": "graph.aggregate",
                    "state": "blocked",
                    "engine_family": "vasp",
                    "produced_evidence_refs": [],
                    "blockers": ["first_blocker"],
                    "next_actions": ["first_action"],
                },
                {
                    "task_id": "task.second",
                    "node_id": "node.second",
                    "campaign_id": "campaign.aggregate",
                    "graph_id": "graph.aggregate",
                    "state": "completed",
                    "engine_family": "gaussian",
                    "produced_evidence_refs": ["evidence.second"],
                    "blockers": ["second_blocker"],
                    "warnings": ["second_warning"],
                    "next_actions": ["second_action"],
                },
            ],
        }
    )

    projection = ResearchWorkbenchProjection.model_validate_json(
        Path(result["path"]).read_text(encoding="utf-8")
    )

    assert projection.notice_task_ids == ["vasp:task.first", "gaussian:task.second"]
    assert projection.blockers == ["first_blocker", "second_blocker"]
    assert projection.warnings == ["second_warning"]
    assert projection.next_actions == ["first_action", "second_action"]
    assert projection.result_state == "needs_review"
    second_task = projection.tasks[1]
    assert second_task.blockers == ["second_blocker"]
    assert second_task.warnings == ["second_warning"]
    assert {
        (item.scope, item.code, item.task_id)
        for item in projection.result_explanation.qualification_basis.diagnostic_details
    } >= {
        ("task", "second_blocker", "gaussian:task.second"),
        ("task", "second_warning", "gaussian:task.second"),
    }


def test_legacy_projection_defaults_to_unavailable_result_state() -> None:
    projection = ResearchWorkbenchProjection.model_validate(
        {"workspace_id": "workspace.legacy", "title": "旧快照"}
    )

    assert projection.result_state == "unavailable"
    assert projection.result_explanation is not None
    assert projection.result_explanation.state == "unavailable"


def test_project_operation_result_preserves_corrupt_projection(tmp_path: Path) -> None:
    projection_path = tmp_path / ".chem-compute" / "workbench" / "projection.json"
    projection_path.parent.mkdir(parents=True)
    projection_path.write_text("{bad json", encoding="utf-8")

    with pytest.raises(ValueError, match="existing_projection_invalid"):
        record_project_operation_result(
            project_root=tmp_path,
            task_id="task-1",
            engine="vasp",
            action="status",
            result={"status": "ok"},
        )

    assert projection_path.read_text(encoding="utf-8") == "{bad json"


def test_project_operation_result_rejects_projection_symlink(tmp_path: Path) -> None:
    projection_dir = tmp_path / ".chem-compute" / "workbench"
    projection_dir.mkdir(parents=True)
    external = tmp_path / "external.json"
    external.write_text("{}", encoding="utf-8")
    projection_path = projection_dir / "projection.json"
    projection_path.symlink_to(external)

    with pytest.raises(ValueError, match="projection_path_symlink"):
        record_project_operation_result(
            project_root=tmp_path,
            task_id="task-1",
            engine="vasp",
            action="status",
            result={"status": "ok"},
        )
    assert external.read_text(encoding="utf-8") == "{}"


def test_concurrent_project_operation_results_do_not_lose_sibling_tasks(tmp_path: Path) -> None:
    def write(index: int) -> None:
        record_project_operation_result(
            project_root=tmp_path,
            task_id=f"task-{index}",
            engine="vasp",
            action="status",
            result={"status": "running", "run_id": f"run.{index}"},
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(write, range(12)))

    projection_path = tmp_path / ".chem-compute" / "workbench" / "projection.json"
    projection = ResearchWorkbenchProjection.model_validate_json(
        projection_path.read_text(encoding="utf-8")
    )
    assert len(projection.tasks) == 12
