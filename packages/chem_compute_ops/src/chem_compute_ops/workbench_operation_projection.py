"""Build one operation projection in memory; persistence owns locking and writes."""

# ruff: noqa: RUF001 -- preserve existing Chinese result notes.
from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

from chem_compute_core.stage_response import stage_response_from_payload

from chem_compute_ops.workbench_gaussian_geometry import gaussian_geometry_findings
from chem_compute_ops.workbench_projection_values import (
    _IDENTITY_DRIFT_REASON,
    _IDENTITY_DRIFT_WARNING,
    ResearchWorkbenchProjection,
    WorkbenchReference,
    WorkbenchStage,
    WorkbenchTask,
    _action_label,
    _analysis_warnings,
    _as_list,
    _derive_result_state,
    _free_energy_points,
    _identifier,
    _identity_binding_drift,
    _merge_refs,
    _next_actions,
    _numeric_figures,
    _numeric_result_rows,
    _operation_status,
    _operation_structures,
    _output_binding,
    _project_status,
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
)
from chem_compute_ops.workbench_result_notes import (
    WorkbenchResultNote,
    build_result_note,
    build_status_note,
    diagnostic_needs_attention,
)


def _operation_note(
    result: Mapping[str, Any],
    *,
    safe_engine: Any,
    safe_action: Any,
    status: Any,
    warnings: Any,
    blockers: Any,
    source_id: Any,
    calculation_id: Any,
    intermediate: Any,
    intermediate_notice: Any,
) -> Any:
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
            origin = origin_labels.get(str(result.get("output_origin") or ""), "来源未声明")
            identity = result.get("output_identity")
            file_names = (
                sorted(
                    name
                    for name in identity
                    if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name)
                )
                if isinstance(identity, Mapping)
                else []
            )
            result_note.findings.insert(
                0, f"来源：{origin}；已绑定输出文件：{len(file_names)} 个。"
            )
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
                    "OUTCAR 几何精度标志：已出现。"
                    if outcar["reached_required_accuracy"]
                    else "OUTCAR 几何精度标志：未出现。"
                )
            if type(outcar.get("nelm_reached")) is bool:
                result_note.findings.append(
                    "电子自洽：达到 NELM 上限。"
                    if outcar["nelm_reached"]
                    else "电子自洽：未观察到达到 NELM 上限。"
                )
            forces = analysis.get("force_summary")
            forces = forces if isinstance(forces, Mapping) else outcar
            all_atom = forces.get(
                "max_force_ev_per_ang", forces.get("selected_max_force_ev_per_ang")
            )
            active = forces.get("active_max_force_ev_per_ang")
            if (
                isinstance(all_atom, (int, float))
                and not isinstance(all_atom, bool)
                and math.isfinite(all_atom)
            ):
                result_note.findings.append(f"全原子最大力（含固定原子）：{all_atom:.8g} eV/Å。")
            if (
                isinstance(active, (int, float))
                and not isinstance(active, bool)
                and math.isfinite(active)
            ):
                result_note.findings.append(
                    f"活动自由度最大力（几何收敛核查用）：{active:.8g} eV/Å。"
                )
    return result_note


def _operation_task(
    current: Any,
    result: Mapping[str, Any],
    stage: Any,
    *,
    safe_engine: Any,
    safe_task: Any,
    task_key: Any,
    stage_key: Any,
    status: Any,
    source_id: Any,
    calculation_id: Any,
    task_blockers: Any,
    task_warnings: Any,
    intermediate: Any,
    intermediate_notice: Any,
) -> Any:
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
    return task


def _operation_rows(
    result: Mapping[str, Any],
    *,
    safe_engine: Any,
    safe_task: Any,
    safe_action: Any,
    status: Any,
    source_id: Any,
    warnings: Any,
    blockers: Any,
    scheduler_rows: Any,
    task_key: Any,
    calculation_id: Any,
    intermediate: Any,
) -> Any:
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
    return raw_results


def _operation_visuals(
    current: Any,
    result: Mapping[str, Any],
    raw_results: Any,
    structures: Any,
    *,
    safe_engine: Any,
    safe_task: Any,
    safe_action: Any,
    source_id: Any,
    task_key: Any,
    calculation_id: Any,
    intermediate: Any,
) -> Any:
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
    return figures, energy_path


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
    if safe_action == "assess" and _trusted_engineering_assessment(result, engine=safe_engine):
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
    result_note = _operation_note(
        result,
        safe_engine=safe_engine,
        safe_action=safe_action,
        status=status,
        warnings=warnings,
        blockers=blockers,
        source_id=source_id,
        calculation_id=calculation_id,
        intermediate=intermediate,
        intermediate_notice=intermediate_notice,
    )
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
    task = _operation_task(
        current,
        result,
        stage,
        safe_engine=safe_engine,
        safe_task=safe_task,
        task_key=task_key,
        stage_key=stage_key,
        status=status,
        source_id=source_id,
        calculation_id=calculation_id,
        task_blockers=task_blockers,
        task_warnings=task_warnings,
        intermediate=intermediate,
        intermediate_notice=intermediate_notice,
    )
    raw_results = _operation_rows(
        result,
        safe_engine=safe_engine,
        safe_task=safe_task,
        safe_action=safe_action,
        status=status,
        source_id=source_id,
        warnings=warnings,
        blockers=blockers,
        scheduler_rows=scheduler_rows,
        task_key=task_key,
        calculation_id=calculation_id,
        intermediate=intermediate,
    )
    figures, energy_path = _operation_visuals(
        current,
        result,
        raw_results,
        structures,
        safe_engine=safe_engine,
        safe_task=safe_task,
        safe_action=safe_action,
        source_id=source_id,
        task_key=task_key,
        calculation_id=calculation_id,
        intermediate=intermediate,
    )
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
