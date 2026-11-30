"""Persistent read/write and authority reconstruction for workbench projections."""
# ruff: noqa: RUF001 -- text is user-facing Chinese.
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any

from chem_compute_core.stage_response import stage_response_from_payload

from chem_compute_core import QueueTaskState
from chem_compute_ops._file_lock import project_file_lock as _projection_lock
from chem_compute_ops.workbench_gaussian_geometry import gaussian_geometry_findings
from chem_compute_ops.workbench_projection_values import (
    _IDENTITY_DRIFT_REASON,
    _IDENTITY_DRIFT_WARNING,
    _MAX_LIST_ITEMS,
    WORKBENCH_PROJECTION_RELATIVE_PATH,
    ResearchWorkbenchProjection,
    WorkbenchReference,
    WorkbenchStage,
    WorkbenchTask,
    _action_label,
    _analysis_warnings,
    _as_list,
    _ceiling_rank,
    _derive_result_explanation,
    _derive_result_state,
    _free_energy_points,
    _identifier,
    _identity_binding_drift,
    _merge_action_handoffs,
    _merge_messages,
    _merge_refs,
    _next_actions,
    _numeric_figures,
    _numeric_result_rows,
    _observation_identifier,
    _observation_reference,
    _operation_status,
    _operation_structures,
    _output_binding,
    _project_status,
    _projection_result_state,
    _qualification_ceiling,
    _real_evidence_reference,
    _replace_by_id,
    _result_scheduler_details,
    _result_status,
    _safe_action_handoffs,
    _safe_messages,
    _safe_reference,
    _safe_text,
    _scheduler_result_rows,
    _source_id,
    _stable_id,
    _stage_status,
    _status_label,
    _trusted_engineering_assessment,
    _utc_now,
    coerce_workbench_projection,
    merge_workbench_projection,
)
from chem_compute_ops.workbench_result_notes import (
    WorkbenchResultNote,
    build_result_note,
    build_status_note,
    diagnostic_needs_attention,
)


def workbench_projection_path(project_root: str | Path) -> Path:
    """Return the project-local projection path without consulting global state."""

    root = Path(project_root).expanduser().resolve()
    if not root.is_dir() or root.is_symlink():
        raise ValueError("project_root_invalid")
    return root / WORKBENCH_PROJECTION_RELATIVE_PATH


def record_project_operation_result(
    *,
    project_root: str | Path,
    task_id: str,
    engine: str,
    action: str,
    result: Mapping[str, Any],
) -> Path:
    """Merge one compact project result into its read-only workbench projection.

    This adapter deliberately consumes only the public project-facade result shape.
    It does not persist the response, paths, authorization material, or inferred
    scientific values.  A failed write raises so callers can report the projection
    problem separately from the original operation outcome.
    """

    path = workbench_projection_path(project_root)
    _ensure_projection_parent(path)
    _validate_projection_location(path)
    with _projection_lock(path):
        current = _read_projection_or_default(path, project_root=project_root)
        update = _operation_projection_update(
            current=current,
            task_id=task_id,
            engine=engine,
            action=action,
            result=result,
        )
        merged = merge_workbench_projection(current, update)
        _atomic_write_projection(path, merged)
    return path


def rebuild_project_projection_from_authority(
    *,
    project_root: str | Path,
    authority_records: Sequence[Mapping[str, Any]],
    title: str = "科研工作区",
) -> Path:
    """Rebuild the derived workbench view from current task authority records.

    Authority records are reduced to task status and safe scheduler identity;
    they never become authoritative through this function. Rebuilding replaces
    task status while retaining existing result data as explicitly historical.
    """

    path = workbench_projection_path(project_root)
    _ensure_projection_parent(path)
    _validate_projection_location(path)
    workspace_id = (
        "workspace."
        + hashlib.sha256(
            str(Path(project_root).expanduser().resolve()).encode("utf-8")
        ).hexdigest()[:20]
    )
    with _projection_lock(path):
        current = _read_projection_or_default(path, project_root=project_root)
        rebuilt = ResearchWorkbenchProjection(
            workspace_id=workspace_id,
            title=_safe_text(title, fallback="科研工作区"),
            projection_state="live" if authority_records else "unspecified",
            stale=False,
            next_actions=["检查结果来源和科学警告再决定是否进入后续分析"],
        )
        for authority in authority_records:
            payload = authority.get("payload") if isinstance(authority, Mapping) else None
            if not isinstance(payload, Mapping):
                payload = authority
            task_id = payload.get("task_id")
            engine = payload.get("engine") or "unknown"
            if not isinstance(task_id, str) or not task_id.strip():
                continue
            raw_action = payload.get("action")
            action: str = raw_action if isinstance(raw_action, str) else "status"
            job_ids = list(payload.get("job_ids") or [])[:32]
            result: dict[str, Any] = {
                "status": payload.get("status") or "unknown",
                "job_ids": job_ids,
                "job_id": job_ids[0] if len(job_ids) == 1 else None,
                "submission_uncertain": bool(payload.get("submission_uncertain")),
                "scheduler_terminal_confirmed": bool(payload.get("scheduler_terminal_confirmed")),
                "calculation_id": payload.get("calculation_id"),
                "blockers": list(payload.get("blockers") or [])[:_MAX_LIST_ITEMS],
                "warnings": list(payload.get("warnings") or [])[:_MAX_LIST_ITEMS],
                "task_blockers": list(payload.get("task_blockers") or [])[:_MAX_LIST_ITEMS],
                "task_warnings": list(payload.get("task_warnings") or [])[:_MAX_LIST_ITEMS],
                "next_actions": list(payload.get("next_actions") or [])[:_MAX_LIST_ITEMS],
                "qualification_ceiling": payload.get("qualification_ceiling"),
                "scientific_qualification_passed": payload.get("scientific_qualification_passed"),
                "publication_ready": payload.get("publication_ready"),
                "task_event_recorded_at_ns": payload.get(
                    "event_recorded_at_ns", payload.get("recorded_at_ns", 0)
                ),
                "event_id": payload.get("event_id"),
                "assessment": payload.get("assessment"),
                "source_mode": payload.get("source_mode"),
                "engineering_only_observation": payload.get("engineering_only_observation") is True,
                "run_id": _safe_reference(
                    f"authority:{task_id}:r{authority.get('revision', 0)}"
                    if isinstance(authority, Mapping)
                    else f"authority:{task_id}"
                ),
            }
            evidence_refs = payload.get("evidence_refs")
            if isinstance(evidence_refs, list):
                result["evidence_refs"] = [
                    _safe_reference(item)
                    for item in evidence_refs
                    if isinstance(item, str) and item.strip()
                ][:_MAX_LIST_ITEMS]
            diagnosis = payload.get("failure_diagnosis")
            if isinstance(diagnosis, Mapping) and diagnosis:
                result["details"] = {"failure_diagnosis": dict(diagnosis)}
            update = _operation_projection_update(
                current=rebuilt,
                task_id=task_id,
                engine=str(engine),
                action=action,
                result=result,
            )
            rebuilt = merge_workbench_projection(rebuilt, update)
        for task in rebuilt.tasks:
            prior = next((item for item in current.tasks if item.task_id == task.task_id), None)
            if prior:
                task.result_history = [
                    *prior.result_history,
                    *(stage.result_note for stage in prior.stages if stage.result_note),
                ][-32:]
        # Authority status refreshes do not carry a new result identity. Keep an
        # existing currentness warning until a later analysis binds a new
        # identity and explicitly clears it.
        rebuilt.projection_state = (
            "stale" if current.stale else "live" if authority_records else "unspecified"
        )
        rebuilt.stale = current.stale
        rebuilt.stale_reason = current.stale_reason if current.stale else None
        for field in (
            "structures",
            "energy_path",
            "energy_series",
            "figures",
            "raw_results",
        ):
            setattr(rebuilt, field, getattr(current, field))
        rebuilt.evidence_refs = _merge_refs(current.evidence_refs, rebuilt.evidence_refs)
        rebuilt.qualification_ceiling = current.qualification_ceiling
        for authority in authority_records:
            payload = authority.get("payload") if isinstance(authority, Mapping) else None
            if not isinstance(payload, Mapping):
                payload = authority
            if isinstance(payload, Mapping):
                if payload.get("engineering_only_observation") is True:
                    candidate = _qualification_ceiling(
                        rebuilt.qualification_ceiling,
                        payload,
                        action="status",
                    )
                    if _ceiling_rank(candidate) > _ceiling_rank(rebuilt.qualification_ceiling):
                        rebuilt.qualification_ceiling = candidate
                    continue
                assessment = payload.get("assessment")
                if not isinstance(assessment, Mapping):
                    continue
                candidate = _qualification_ceiling(
                    rebuilt.qualification_ceiling,
                    assessment,
                    action="assess",
                    engine=str(payload.get("engine") or ""),
                )
                if _ceiling_rank(candidate) > _ceiling_rank(rebuilt.qualification_ceiling):
                    rebuilt.qualification_ceiling = candidate
        # A queue snapshot may contain several task authority records. Keep the
        # project-level notices as an aggregate instead of exposing only the
        # last task processed by the rebuild loop.
        rebuilt.blockers = _merge_messages(
            [],
            [blocker for task in rebuilt.tasks for blocker in task.blockers]
            + [
                blocker
                for task in rebuilt.tasks
                for stage in task.stages
                for blocker in stage.blockers
            ],
        )
        rebuilt.warnings = _merge_messages(
            [],
            [warning for task in rebuilt.tasks for warning in task.warnings]
            + [
                warning
                for task in rebuilt.tasks
                for stage in task.stages
                for warning in stage.warnings
            ],
        )
        rebuilt.next_actions = _merge_messages(
            [
                *[
                    action
                    for authority in authority_records
                    if isinstance(authority, Mapping)
                    for payload in [
                        authority.get("payload")
                        if isinstance(authority.get("payload"), Mapping)
                        else authority
                    ]
                    if isinstance(payload, Mapping)
                    for action in _as_list(payload.get("next_actions"))
                    if isinstance(action, str)
                ],
                *rebuilt.next_actions,
            ],
            [
                action
                for task in rebuilt.tasks
                for stage in task.stages
                for action in (stage.result_note.next_actions if stage.result_note else [])
            ],
        )
        rebuilt.next_action_handoffs = _merge_action_handoffs(
            current.next_action_handoffs,
            [
                action
                for authority in authority_records
                if isinstance(authority, Mapping)
                for payload in [
                    authority.get("payload")
                    if isinstance(authority.get("payload"), Mapping)
                    else authority
                ]
                if isinstance(payload, Mapping)
                for action in _as_list(payload.get("next_action_handoffs"))
                if isinstance(action, Mapping)
            ],
        )
        rebuilt.notice_task_ids = [task.task_id for task in rebuilt.tasks]
        rebuilt.result_state = _projection_result_state(rebuilt)
        if (
            current.raw_results
            or current.figures
            or current.energy_path
            or current.energy_series
            or current.structures
        ):
            rebuilt.warnings = _merge_messages(
                current.warnings,
                [
                    "任务状态已从权威记录重建。保留的历史图、结构和结果未重新解析。请核对来源及更新时间。"
                ],
            )
        rebuilt.result_explanation = _derive_result_explanation(rebuilt)
        _atomic_write_projection(path, rebuilt)
    return path


def _operation_projection_update(
    *,
    current: ResearchWorkbenchProjection,
    task_id: str,
    engine: str,
    action: str,
    result: Mapping[str, Any],
) -> ResearchWorkbenchProjection:
    safe_engine = _safe_text(engine, fallback="unknown-engine")
    safe_task = _safe_text(task_id, fallback="unknown-task")
    safe_action = _safe_text(action, fallback="operation")
    task_key = f"{_identifier(safe_engine)}:{_identifier(safe_task)}"
    stage_key = (
        f"stage.{_identifier(safe_engine)}.{_identifier(safe_task)}.{_identifier(safe_action)}"
    )
    status = _operation_status(result, action=safe_action)
    if safe_action == "assess" and _trusted_engineering_assessment(
        result, engine=safe_engine
    ):
        status = "completed"
    stage_projection = stage_response_from_payload(
        result,
        default_source_mode="workbench.projection",
    )
    simulated_source = bool(result.get("simulation_only")) or stage_projection["source_mode"] in {
        "fixture",
        "mock",
        "local.fake",
        "local.fake_runner",
    }
    warnings = _safe_messages(
        _as_list(result.get("warnings"))
        + _as_list(result.get("scientific_warnings"))
        + _analysis_warnings(result.get("analysis_result"))
    )
    intermediate = safe_action == "status" and result.get("intermediate_observation") is True
    intermediate_notice = "计算运行中: 能量和结构仅为临时观察, 不代表最终收敛或自由能结果"
    if intermediate and intermediate_notice not in warnings:
        warnings.append(intermediate_notice)
    blockers = _safe_messages(_as_list(result.get("blockers")))
    if simulated_source:
        blockers = _safe_messages([*blockers, "simulation_only_local_fake"])
    task_blockers = _safe_messages(_as_list(result.get("task_blockers")))
    task_warnings = _safe_messages(_as_list(result.get("task_warnings")))
    scheduler_rows = (
        _scheduler_result_rows(result, task_id=safe_task, engine=safe_engine)
        if safe_action == "status"
        else []
    )
    if any(row["status"] == "failed" or row["value"] == "已取消" for row in scheduler_rows):
        warnings.append("scheduler_branch_requires_review")
    if status in {"blocked", "failed"} and not blockers:
        blockers = [f"project_operation_{status}"]
    source_id = _source_id(result, safe_engine, safe_task, safe_action)
    calculation_id = result.get("calculation_id")
    if not isinstance(calculation_id, str) or not re.fullmatch(
        r"calculation\.[a-f0-9]{64}", calculation_id
    ):
        calculation_id = None
    binding = _output_binding(result)
    identity_drift = safe_action == "analyze" and _identity_binding_drift(
        current.raw_results, calculation_id, binding
    )
    if identity_drift:
        warnings.append(_IDENTITY_DRIFT_WARNING)
    structures = _operation_structures(
        result=result, action=safe_action, task_key=task_key, calculation_id=calculation_id
    )
    if result.get("visualization_structures") and not structures:
        warnings.append("结构数据不完整或缺少文件来源, 暂时无法显示; 其他结果继续保留")
    if result.get("structure_preview_unavailable") is True:
        warnings.append("尚未提取到完整结构; 请查看解析器诊断, 其他结果继续保留")
    recorded_at = _utc_now()
    result_note = (
        build_result_note(
            engine=safe_engine,
            analysis=result.get("analysis_result"),
            warnings=warnings,
            blockers=blockers,
            operation_status=status,
            source_id=source_id,
            recorded_at=recorded_at,
        )
        if safe_action == "analyze"
        else build_status_note(
            status=status if result.get("scheduler_terminal_confirmed") is True else "unknown",
            diagnosis=_result_scheduler_details(result).get("failure_diagnosis"),
            job_id=result.get("job_id"),
            source_id=source_id,
            recorded_at=recorded_at,
        )
        if safe_action == "status" and status in {"failed", "cancelled", "unknown", "blocked"}
        else None
    )
    if intermediate:
        result_note = WorkbenchResultNote(
            state="observed",
            summary="计算仍在运行, 已读取当前阶段的输出。",
            findings=["仅展示当前文件已能提取的字段; 缺项保持空缺。"]
            + (
                gaussian_geometry_findings(result.get("analysis_result"))
                if safe_engine == "gaussian"
                else []
            ),
            next_actions=["继续查看计算进度; 后续输出到达时更新能量和结构。"],
            use_limit=intermediate_notice,
            source_id=source_id,
            recorded_at=recorded_at,
        )
    if result_note is not None:
        result_note.calculation_id = calculation_id
        if safe_action == "analyze" and safe_engine == "vasp":
            origin_labels = {"collected": "集群结果收集", "local_import": "本地导入"}
            origin = origin_labels.get(result.get("output_origin"), "来源未声明")
            identity = result.get("output_identity")
            file_names = sorted(
                name for name in identity
                if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name)
            ) if isinstance(identity, Mapping) else []
            result_note.findings.insert(0, f"来源：{origin}；已绑定输出文件：{len(file_names)} 个。")
            parser_contract = result.get("parser_contract")
            if result.get("output_parsed") is True and isinstance(parser_contract, str):
                result_note.findings.insert(1, f"解析：成功（{parser_contract}）。")
            elif result.get("output_parsed") is not True:
                result_note.findings.insert(1, "解析：尚未确认。")
            analysis = result.get("analysis_result")
            analysis = analysis if isinstance(analysis, Mapping) else {}
            outcar = analysis.get("outcar_summary")
            outcar = outcar if isinstance(outcar, Mapping) else {}
            if type(outcar.get("reached_required_accuracy")) is bool:
                result_note.findings.append(
                    "OUTCAR 几何精度标志：已出现。" if outcar["reached_required_accuracy"]
                    else "OUTCAR 几何精度标志：未出现。"
                )
            if type(outcar.get("nelm_reached")) is bool:
                result_note.findings.append(
                    "电子自洽：达到 NELM 上限。" if outcar["nelm_reached"]
                    else "电子自洽：未观察到达到 NELM 上限。"
                )
            forces = analysis.get("force_summary")
            forces = forces if isinstance(forces, Mapping) else outcar
            all_atom = forces.get("max_force_ev_per_ang", forces.get("selected_max_force_ev_per_ang"))
            active = forces.get("active_max_force_ev_per_ang")
            if isinstance(all_atom, (int, float)) and not isinstance(all_atom, bool) and math.isfinite(all_atom):
                result_note.findings.append(f"全原子最大力（含固定原子）：{all_atom:.8g} eV/Å。")
            if isinstance(active, (int, float)) and not isinstance(active, bool) and math.isfinite(active):
                result_note.findings.append(f"活动自由度最大力（几何收敛核查用）：{active:.8g} eV/Å。")
    stage = WorkbenchStage(
        stage_id=stage_key,
        label=_action_label(safe_action),
        status=_stage_status(status),
        completed=1 if status in {"ok", "completed", "collected", "submitted", "analyzed"} else 0,
        total=1,
        blockers=blockers,
        warnings=warnings,
        result_note=result_note,
    )
    prior_task = next((item for item in current.tasks if item.task_id == task_key), None)
    current_calculation_id = (
        result.get("current_calculation_id")
        if "current_calculation_id" in result
        else calculation_id
        if "calculation_id" in result
        else prior_task.current_calculation_id
        if prior_task
        else None
    )
    if not isinstance(current_calculation_id, str) or not re.fullmatch(
        r"calculation\.[a-f0-9]{64}", current_calculation_id
    ):
        current_calculation_id = None
    history = list(prior_task.result_history) if prior_task else []
    if prior_task:
        for prior_stage in prior_task.stages:
            note = prior_stage.result_note
            if (
                note
                and note.calculation_id
                and note.calculation_id != current_calculation_id
                and note not in history
            ):
                history.append(note)
    prior_stages = list(prior_task.stages) if prior_task else []
    stages = _replace_by_id(prior_stages, stage, "stage_id")
    current_run_id = (
        source_id
        if any(
            isinstance(result.get(key), str) and result[key].strip() for key in ("run_id", "job_id")
        )
        else prior_task.current_run_id
        if prior_task
        else None
    )
    needs_attention = any(
        task_blockers
        or any(diagnostic_needs_attention(code) for code in task_warnings)
        or item.blockers
        or any(
            diagnostic_needs_attention(code)
            for code in item.warnings
            if not (
                intermediate
                and item.stage_id == stage_key
                and code
                in {
                    intermediate_notice,
                    "vasp_force_missing",
                    "vasp_contcar_missing",
                    "vasp_vasprun_missing",
                    "gaussian_normal_termination_missing",
                    "gaussian_thermochemistry_unavailable",
                    "gaussian_thermochemistry_incomplete",
                }
            )
        )
        or item.status in {"blocked", "failed", "review"}
        or (item.result_note is not None and item.result_note.state == "review")
        for item in stages
        if not (
            item.result_note
            and (
                (
                    current_calculation_id
                    and item.result_note.calculation_id
                    and item.result_note.calculation_id != current_calculation_id
                )
                or (
                    not current_calculation_id
                    and current_run_id
                    and item.result_note.source_id != current_run_id
                )
            )
        )
    )
    task = WorkbenchTask(
        task_id=task_key,
        title=f"{safe_engine.upper()} · {safe_task}",
        status=_project_status(result.get("current_status"))
        if "current_status" in result
        else status,
        completed=sum(item.completed for item in stages),
        total=sum(item.total for item in stages),
        needs_attention=needs_attention,
        blockers=task_blockers,
        warnings=task_warnings,
        current_run_id=current_run_id,
        current_calculation_id=current_calculation_id,
        current_event_recorded_at_ns=(
            result["current_event_recorded_at_ns"]
            if type(result.get("current_event_recorded_at_ns")) is int
            else result["task_event_recorded_at_ns"]
            if type(result.get("task_event_recorded_at_ns")) is int
            else prior_task.current_event_recorded_at_ns
            if prior_task
            else 0
        ),
        result_history=history[-32:],
        stages=stages,
    )
    raw_results: list[dict[str, Any]] = [
        {
            "result_id": _stable_id(f"operation:{safe_engine}:{safe_task}:{safe_action}"),
            "label": f"{safe_engine.upper()} {_action_label(safe_action)}",
            "type": "operation_status",
            "status": _result_status(status),
            "value": _status_label(status),
            "source": source_id,
        }
    ]
    raw_results.extend(
        {
            "result_id": _stable_id(f"warning:{safe_engine}:{safe_task}:{safe_action}:{warning}"),
            "label": warning,
            "type": "warning",
            "status": "review",
            "value": warning,
            "source": source_id,
        }
        for warning in warnings
    )
    raw_results.extend(
        {
            "result_id": _stable_id(f"blocker:{safe_engine}:{safe_task}:{safe_action}:{blocker}"),
            "label": blocker,
            "type": "blocker",
            "status": "failed",
            "value": blocker,
            "source": source_id,
        }
        for blocker in blockers
    )
    raw_results.extend(scheduler_rows)
    raw_results.extend(
        _numeric_result_rows(
            analysis=result.get("analysis_result"),
            source_id=source_id,
            engine=safe_engine,
            task_id=safe_task,
            action=safe_action,
        )
    )
    for row in raw_results:
        row["task_ids"] = [task_key]
        row["calculation_id"] = calculation_id
        row.update(_output_binding(result) if safe_action == "analyze" or intermediate else {})
    figures = _numeric_figures(
        engine=safe_engine,
        task_id=safe_task,
        action=safe_action,
        source_id=source_id,
        result=result,
        previous_figures=current.figures,
    )
    energy_path = (
        []
        if intermediate
        else _free_energy_points(
            current=current,
            task_id=safe_task,
            task_key=task_key,
            source_id=source_id,
            result=result,
        )
    )
    for figure in figures:
        figure.calculation_id = calculation_id
        for key, value in _output_binding(result).items():
            setattr(figure, key, value)
        for series in figure.series:
            series.calculation_id = calculation_id
            for point in series.points:
                point.calculation_id = calculation_id
    for energy_point in energy_path:
        energy_point.calculation_id = calculation_id
        for key, value in _output_binding(result).items():
            setattr(energy_point, key, value)
    if structures:
        reference = WorkbenchReference(ref_id=structures[-1].structure_id, ref_type="structure")
        for row in raw_results:
            if row["type"] not in {"warning", "blocker"}:
                row["structure_ref"] = reference.model_dump()
        for energy_point in energy_path:
            energy_point.structure_ref = reference
    refs: list[WorkbenchReference] = []
    if not simulated_source:
        if source_id:
            refs.append(WorkbenchReference(ref_id=source_id, ref_type="run"))
        refs.extend(
            WorkbenchReference(ref_id="sha256:" + item["sha256"], ref_type="artifact")
            for item in binding["output_identity"].values()
        )
        refs.extend(
            WorkbenchReference(ref_id=_safe_reference(item), ref_type="evidence")
            for item in _as_list(result.get("evidence_refs"))
            if _real_evidence_reference(item)
        )
    qualification = (
        "not_qualified"
        if simulated_source
        else _qualification_ceiling(
            current.qualification_ceiling,
            result,
            action=safe_action,
            engine=safe_engine,
        )
    )
    next_actions = _safe_messages(_as_list(result.get("next_actions"))) or _next_actions(
        status, blockers
    )
    next_action_handoffs = _safe_action_handoffs(result.get("next_action_handoffs"))
    update = ResearchWorkbenchProjection(
        workspace_id=current.workspace_id,
        title=current.title,
        updated_at=_utc_now(),
        projection_state=(
            "stale" if identity_drift or (current.stale and safe_action == "status") else "live"
        ),
        stale=identity_drift or (current.stale and safe_action == "status"),
        stale_reason=(
            _IDENTITY_DRIFT_REASON
            if identity_drift
            else current.stale_reason
            if current.stale and safe_action == "status"
            else None
        ),
        qualification_ceiling=qualification,
        stage_response=stage_projection,
        result_state=_derive_result_state(
            status=status,
            qualification=qualification,
            blockers=blockers,
            warnings=warnings,
            intermediate=intermediate,
            stale=identity_drift or (current.stale and safe_action == "status"),
            has_result=True,
        ),
        blockers=blockers,
        warnings=warnings,
        next_actions=next_actions,
        next_action_handoffs=next_action_handoffs,
        notice_task_ids=[task_key],
        evidence_refs=_merge_refs(current.evidence_refs, refs),
        authoritative_refs=_merge_refs(
            current.authoritative_refs,
            [WorkbenchReference(ref_id=task_key, ref_type="task")],
        ),
        tasks=[task],
        structures=structures,
        energy_path=energy_path,
        figures=figures,
        raw_results=raw_results,
    )
    return update


def _read_projection_or_default(
    path: Path, *, project_root: str | Path
) -> ResearchWorkbenchProjection:
    if not path.exists():
        workspace_id = (
            "workspace."
            + hashlib.sha256(
                str(Path(project_root).expanduser().resolve()).encode("utf-8")
            ).hexdigest()[:20]
        )
        return ResearchWorkbenchProjection(
            workspace_id=workspace_id,
            title="科研工作区",
            projection_state="unspecified",
        )
    _validate_projection_location(path)
    try:
        return coerce_workbench_projection(
            ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
        )
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("existing_projection_invalid") from exc


def _validate_projection_location(path: Path) -> None:
    for parent in (path.parent.parent, path.parent):
        if parent.exists() and parent.is_symlink():
            raise ValueError("projection_parent_symlink")
    if path.is_symlink():
        raise ValueError("projection_path_symlink")


def _ensure_projection_parent(path: Path) -> None:
    project_root = path.parents[2]
    if not project_root.is_dir() or project_root.is_symlink():
        raise ValueError("project_root_invalid")
    for directory in (path.parents[1], path.parent):
        if directory.exists() or directory.is_symlink():
            if directory.is_symlink():
                raise ValueError("projection_parent_symlink")
            if not directory.is_dir():
                raise ValueError("projection_parent_not_directory")
        else:
            try:
                directory.mkdir(mode=0o700)
            except FileExistsError:
                if directory.is_symlink():
                    raise ValueError("projection_parent_symlink") from None
                if not directory.is_dir():
                    raise ValueError("projection_parent_not_directory") from None


def _atomic_write_projection(path: Path, projection: ResearchWorkbenchProjection) -> None:
    _validate_projection_location(path)
    data = json.dumps(
        projection.model_dump(mode="json"),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=".projection.", suffix=".tmp", delete=False
        ) as handle:
            temporary = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
        if os.name != "nt":
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    finally:
        if temporary:
            with suppress(FileNotFoundError):
                os.unlink(temporary)



def build_campaign_workbench_observer(
    project_root: str | Path,
    *,
    title: str = "科研工作区",
) -> Any:
    """Build a fail-closed sink for versioned campaign queue observations."""

    def observe(payload: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, Mapping) or payload.get("schema_version") != (
            "chem_compute.campaign_queue_observation.v1"
        ):
            raise ValueError("queue_observation_schema_invalid")
        campaign_id = payload.get("campaign_id")
        graph_id = payload.get("graph_id")
        if not _observation_identifier(campaign_id) or not _observation_identifier(graph_id):
            raise ValueError("queue_observation_identity_invalid")
        tasks = payload.get("tasks")
        if not isinstance(tasks, list) or len(tasks) > 10_000:
            raise ValueError("queue_observation_tasks_invalid")
        records: list[dict[str, Any]] = []
        allowed_states = {item.value for item in QueueTaskState}
        for task in tasks:
            if not isinstance(task, Mapping):
                raise ValueError("queue_observation_task_invalid")
            task_id = task.get("task_id")
            node_id = task.get("node_id")
            state = task.get("state")
            if state not in allowed_states:
                raise ValueError("queue_observation_state_invalid")
            if not _observation_identifier(task_id) or not _observation_identifier(node_id):
                raise ValueError("queue_observation_identity_invalid")
            if task.get("campaign_id") != campaign_id or task.get("graph_id") != graph_id:
                raise ValueError("queue_observation_identity_invalid")
            evidence_refs = task.get("produced_evidence_refs", [])
            if not isinstance(evidence_refs, list) or len(evidence_refs) > _MAX_LIST_ITEMS:
                raise ValueError("queue_observation_reference_invalid")
            if any(not _observation_reference(ref) for ref in evidence_refs):
                raise ValueError("queue_observation_reference_invalid")
            blockers = task.get("blockers", [])
            warnings = task.get("warnings", [])
            next_actions = task.get("next_actions", [])
            if (
                not isinstance(blockers, list)
                or not isinstance(warnings, list)
                or not isinstance(next_actions, list)
            ):
                raise ValueError("queue_observation_message_invalid")
            if not all(
                isinstance(item, str) and _safe_text(item)
                for item in [*blockers, *warnings, *next_actions]
            ):
                raise ValueError("queue_observation_message_invalid")
            run_id = task.get("run_id")
            records.append(
                {
                    "task_id": task_id,
                    "engine": task.get("engine_family") or "unknown",
                    "action": "status",
                    "current_status": state,
                    "status": state,
                    "run_id": run_id,
                    "job_ids": [run_id] if isinstance(run_id, str) else [],
                    "scheduler_terminal_confirmed": state in {"completed", "failed", "cancelled"},
                    "task_blockers": list(blockers)[:_MAX_LIST_ITEMS],
                    "task_warnings": list(warnings)[:_MAX_LIST_ITEMS],
                    "next_actions": list(next_actions)[:_MAX_LIST_ITEMS],
                    "evidence_refs": list(evidence_refs),
                    "qualification_ceiling": "engineering_validation",
                    "event_recorded_at_ns": 0,
                    "source_mode": "campaign_queue_observation",
                    "engineering_only_observation": True,
                }
            )
        path = rebuild_project_projection_from_authority(
            project_root=project_root,
            authority_records=records,
            title=title,
        )
        return {"status": "written", "path": str(path), "task_count": len(records)}

    return observe

