"""Interpret existing engineering and scientific qualification evidence for the workbench."""
# ruff: noqa: RUF001 -- preserve existing Chinese result text.
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from chem_compute_ops.workbench_projection_models import (
    ResearchWorkbenchProjection,
    ResultState,
    WorkbenchQualificationBasis,
    WorkbenchQualificationDiagnostic,
    WorkbenchResultExplanation,
)
from chem_compute_ops.workbench_projection_text import (
    _as_list,
    _safe_action_handoffs,
    _safe_messages,
    _safe_reference,
    _safe_text,
    _stable_id,
)


def _qualification_ceiling(
    current: str,
    result: Mapping[str, Any],
    *,
    action: str | None = None,
    engine: str | None = None,
) -> str:
    requested = result.get("qualification_ceiling")
    analysis = result.get("analysis_result")
    if isinstance(analysis, Mapping) and isinstance(analysis.get("qualification_ceiling"), str):
        requested = analysis["qualification_ceiling"]
    assessment = result.get("assessment")
    if (
        action == "assess"
        and isinstance(assessment, Mapping)
        and isinstance(assessment.get("qualification_ceiling"), str)
    ):
        requested = assessment["qualification_ceiling"]
    if not isinstance(requested, str) or requested not in _QUALIFICATION_RANK:
        return current if current in _QUALIFICATION_RANK else "not_qualified"
    if (
        action == "status"
        and result.get("source_mode") == "campaign_queue_observation"
        and result.get("engineering_only_observation") is True
    ):
        return requested if requested == "engineering_validation" else current
    if action != "assess" or not _trusted_engineering_assessment(result, engine=engine):
        return current if current in _QUALIFICATION_RANK else "not_qualified"
    return requested if _ceiling_rank(requested) > _ceiling_rank(current) else current


_QUALIFICATION_RANK = {
    "not_qualified": 0,
    "engineering_validation": 1,
    "internal_review": 2,
    "publication_ready": 3,
}


def _ceiling_rank(value: str) -> int:
    return _QUALIFICATION_RANK.get(value, 0)


def _trusted_engineering_assessment(
    result: Mapping[str, Any], *, engine: str | None = None
) -> bool:
    """Require a durable, real VASP assessment before promoting the projection."""
    assessment = result.get("assessment")
    source = assessment if isinstance(assessment, Mapping) else result
    status = source.get("status")
    analysis = source.get("analysis_result")
    if isinstance(analysis, Mapping) and status is None:
        status = analysis.get("status")
    source_mode = source.get("source_mode") or result.get("source_mode")
    assessment_engine = source.get("engine") or result.get("engine") or engine
    event_id = source.get("event_id") or result.get("event_id")
    recorded_at = source.get("event_recorded_at_ns")
    if recorded_at is None:
        recorded_at = result.get("task_event_recorded_at_ns")
    if type(recorded_at) is not int:
        recorded_at = source.get("recorded_at_ns")
    qualification_ceiling = source.get("qualification_ceiling")
    scientific_qualification_passed = source.get("scientific_qualification_passed")
    publication_ready = source.get("publication_ready")
    blockers = source.get("blockers")
    if not isinstance(blockers, list):
        blockers = result.get("blockers")
    return (
        assessment_engine == "vasp"
        and status == "accepted"
        and scientific_qualification_passed is True
        and qualification_ceiling == "engineering_validation"
        and publication_ready is False
        and not _as_list(blockers)
        and not _as_list(result.get("task_blockers"))
        and type(recorded_at) is int
        and recorded_at > 0
        and isinstance(event_id, str)
        and re.fullmatch(r"[a-f0-9]{32}", event_id) is not None
        and isinstance(result.get("calculation_id"), str)
        and re.fullmatch(r"calculation\.[a-f0-9]{64}", result["calculation_id"]) is not None
        and result.get("simulation_only") is not True
        and source_mode not in {"fixture", "mock", "local.fake", "local.fake_runner"}
    )


def _derive_result_state(
    *,
    status: str,
    qualification: str,
    blockers: Sequence[str],
    warnings: Sequence[str],
    intermediate: bool = False,
    stale: bool = False,
    has_result: bool = True,
) -> ResultState:
    """Map operation facts to the shared, non-claim result-state vocabulary."""

    if status == "failed":
        return "failed"
    if status == "cancelled":
        return "cancelled"
    diagnostic_codes = [*blockers, *warnings]
    if any(
        "not_converged" in code or code in {"vasp_not_converged", "vasp_electronic_not_converged"}
        for code in diagnostic_codes
        if isinstance(code, str)
    ):
        return "not_converged"
    if stale or blockers or status in {"blocked", "review", "unknown"}:
        return "needs_review"
    if intermediate or status in {"planned", "pending", "waiting", "submitted", "running"}:
        return "running_observation"
    if not has_result:
        return "unavailable"
    if qualification == "publication_ready":
        return "publication_ready"
    if qualification == "internal_review":
        return "internal_review"
    if qualification == "engineering_validation":
        return "engineering_only"
    return "observed"


_RESULT_EXPLANATION_TEXT: dict[str, tuple[str, str]] = {
    "unavailable": (
        "尚未得到可展示的真实结果。",
        "当前内容不能支持科学比较、科学结论或对外发布。",
    ),
    "running_observation": (
        "计算仍在运行，当前数据只是中间观察。",
        "中间数据不代表最终收敛、采样充分或科学资格。",
    ),
    "observed": (
        "已有输出可查看，但科学适用性和证据条件仍需核查。",
        "图形和数值不自动证明收敛、化学合理性或论文可用性。",
    ),
    "needs_review": (
        "已有结果或任务状态需复核。",
        "在阻塞、来源或诊断问题解决前，不应把结果作为科学结论使用。",
    ),
    "not_converged": (
        "当前输出未达到已声明的收敛条件。",
        "未收敛结果只能用于诊断和后续修复，不能作为科学资格或已收敛科学结果。",
    ),
    "failed": (
        "计算任务已失败，已保留可用状态和诊断。",
        "失败记录不等于科学结果，也不应在原因未核实前自动重投。",
    ),
    "cancelled": (
        "计算任务已取消，停止原因和已有输出仍需核对。",
        "取消状态不等于成功完成或科学结果合格。",
    ),
    "engineering_only": (
        "操作和解析链已到达工程验证边界。",
        "工程验证不等于科学资格、论文结论或对外发布许可。",
    ),
    "internal_review": (
        "结果可供内部审查，但仍受内部资格边界限制。",
        "内部审查不等于已接受科学结论或外部发布许可。",
    ),
    "publication_ready": (
        "结果达到发布前核查边界，仍需完成正式发布审查。",
        "该状态不执行 claim release，也不替代人工审查和完整证据包。",
    ),
}


def _qualification_basis_status(
    state: str,
    qualification: str,
    blockers: Sequence[str],
    diagnostics: Sequence[str],
) -> str:
    if blockers or state in {"needs_review", "not_converged", "failed", "cancelled"}:
        return "blocked"
    if diagnostics:
        return "partial"
    if qualification == "not_qualified":
        return "not_evaluated"
    if qualification == "engineering_validation":
        return "engineering_validation"
    if qualification == "internal_review":
        return "internal_review"
    if qualification == "publication_ready":
        return "publication_review"
    return "observed"


def _qualification_basis_summary(status: str) -> str:
    return {
        "blocked": "存在阻塞、失败、未收敛或需复核事实，科学资格不能向上解释。",
        "partial": "已有部分诊断或结果观察，但尚未形成完整的科学资格依据。",
        "not_evaluated": "当前只有结果观察，尚未形成可核验的科学资格依据。",
        "engineering_validation": "当前依据最多支持工程验证，科学门禁仍需按任务目的核查。",
        "internal_review": "当前依据最多支持内部审查，不能作为外部发布批准。",
        "publication_review": "当前仍需正式发布审查，依据对象不等于发布批准。",
        "observed": "当前依据来自已记录的结果观察，科学适用性仍需核查。",
    }.get(status, "资格依据状态未知，按保守边界处理。")


def _qualification_missing_checks(*, state: str, qualification: str, status: str) -> list[str]:
    checks: list[str] = []
    if state in {"unavailable", "running_observation"}:
        checks.append("等待完整结果和来源后再评估科学用途")
    if state in {"needs_review", "not_converged", "failed", "cancelled"}:
        checks.append("处理当前状态和诊断后重新核对科学门禁")
    if state in {"observed", "engineering_only", "internal_review", "publication_ready"}:
        checks.append("按任务目的核对方法适用性、收敛或采样和参考态")
    if qualification == "not_qualified":
        checks.append("尚未提供科学资格评估和完整证据包")
    elif qualification == "engineering_validation":
        checks.append("工程验证上限不能替代任务特定的科学资格核查")
    elif qualification == "internal_review":
        checks.append("内部审查上限不能替代正式发布审查")
    elif qualification == "publication_ready":
        checks.append("仍需完成正式发布审查和 claim release 门禁")
    if status == "blocked" and "处理当前状态和诊断后重新核对科学门禁" not in checks:
        checks.append("先处理已记录的阻塞或诊断")
    return list(dict.fromkeys(checks))


def _build_qualification_basis(
    *,
    state: str,
    qualification: str,
    evidence_refs: Sequence[str],
    authoritative_refs: Sequence[str],
    blockers: Sequence[str],
    diagnostics: Sequence[str],
    diagnostic_details: Sequence[WorkbenchQualificationDiagnostic] = (),
) -> WorkbenchQualificationBasis:
    clean_diagnostics = _safe_messages(diagnostics)
    status = _qualification_basis_status(state, qualification, blockers, clean_diagnostics)
    return WorkbenchQualificationBasis(
        status=status,
        qualification_ceiling=qualification,
        summary=_qualification_basis_summary(status),
        evidence_refs=list(dict.fromkeys(_safe_reference(ref) for ref in evidence_refs if ref)),
        authoritative_refs=list(
            dict.fromkeys(_safe_reference(ref) for ref in authoritative_refs if ref)
        ),
        diagnostics=clean_diagnostics,
        diagnostic_details=list(diagnostic_details),
        missing_checks=_qualification_missing_checks(
            state=state,
            qualification=qualification,
            status=status,
        ),
    )


def _build_result_explanation(
    *,
    state: str,
    qualification: str,
    next_actions: Sequence[str],
    next_action_handoffs: Sequence[Mapping[str, Any]] = (),
    evidence_refs: Sequence[str] = (),
    authoritative_refs: Sequence[str] = (),
    blockers: Sequence[str] = (),
    diagnostics: Sequence[str] = (),
    diagnostic_details: Sequence[WorkbenchQualificationDiagnostic] = (),
) -> WorkbenchResultExplanation:
    summary, boundary = _RESULT_EXPLANATION_TEXT.get(
        state,
        (
            "结果状态未能可靠分类，已按保守边界处理。",
            "未知状态不能支持科学结论、claim release 或对外发布。",
        ),
    )
    qualification_text = {
        "not_qualified": "当前没有已确认的科学资格上限。",
        "engineering_validation": "当前最多用于工程验证和内部诊断。",
        "internal_review": "当前最多用于内部审查。",
        "publication_ready": "当前仍需正式发布审查。",
    }.get(qualification, "资格上限未能核实，按更保守边界处理。")
    actions = _safe_messages(next_actions)
    if not actions:
        actions = ["核对来源、诊断和科学门禁后再决定下一步"]
    return WorkbenchResultExplanation(
        state=state if state in _RESULT_EXPLANATION_TEXT else "unavailable",
        qualification_ceiling=qualification,
        summary=summary,
        allowed_use=qualification_text,
        scientific_boundary=boundary,
        next_actions=actions,
        next_action_handoffs=_safe_action_handoffs(next_action_handoffs),
        qualification_basis=_build_qualification_basis(
            state=state,
            qualification=qualification,
            evidence_refs=evidence_refs,
            authoritative_refs=authoritative_refs,
            blockers=blockers,
            diagnostics=diagnostics,
            diagnostic_details=diagnostic_details,
        ),
    )


def _qualification_diagnostic(
    *,
    severity: Literal["blocker", "warning", "diagnostic"],
    scope: Literal["project", "task", "stage", "result_note"],
    code: object,
    message: object,
    task_id: str | None = None,
    stage_id: str | None = None,
    source_id: str | None = None,
) -> WorkbenchQualificationDiagnostic | None:
    safe_code = _safe_text(code, fallback="unknown_diagnostic")
    safe_message = _safe_text(message, fallback=safe_code)
    safe_task = _safe_text(task_id, fallback="") if task_id else None
    safe_stage = _safe_text(stage_id, fallback="") if stage_id else None
    safe_source = _safe_text(source_id, fallback="") if source_id else None
    return WorkbenchQualificationDiagnostic(
        diagnostic_id=_stable_id(
            "qualification-diagnostic:"
            + "|".join(
                [
                    scope,
                    severity,
                    safe_task or "",
                    safe_stage or "",
                    safe_source or "",
                    safe_code,
                    safe_message,
                ]
            )
        ),
        severity=severity,
        scope=scope,
        code=safe_code,
        message=safe_message,
        task_id=safe_task,
        stage_id=safe_stage,
        source_id=safe_source,
    )


def _projection_diagnostic_details(
    projection: ResearchWorkbenchProjection,
) -> list[WorkbenchQualificationDiagnostic]:
    details: list[WorkbenchQualificationDiagnostic] = []

    def add(
        *,
        severity: Literal["blocker", "warning", "diagnostic"],
        scope: Literal["project", "task", "stage", "result_note"],
        code: object,
        message: object,
        task_id: str | None = None,
        stage_id: str | None = None,
        source_id: str | None = None,
    ) -> None:
        detail = _qualification_diagnostic(
            severity=severity,
            scope=scope,
            code=code,
            message=message,
            task_id=task_id,
            stage_id=stage_id,
            source_id=source_id,
        )
        if detail is not None and detail.diagnostic_id not in {
            item.diagnostic_id for item in details
        }:
            details.append(detail)

    for blocker in projection.blockers:
        add(severity="blocker", scope="project", code=blocker, message=blocker)
    for warning in projection.warnings:
        add(severity="warning", scope="project", code=warning, message=warning)
    for task in projection.tasks:
        for blocker in task.blockers:
            add(
                severity="blocker",
                scope="task",
                code=blocker,
                message=blocker,
                task_id=task.task_id,
            )
        for warning in task.warnings:
            add(
                severity="warning",
                scope="task",
                code=warning,
                message=warning,
                task_id=task.task_id,
            )
        for stage in task.stages:
            for blocker in stage.blockers:
                add(
                    severity="blocker",
                    scope="stage",
                    code=blocker,
                    message=blocker,
                    task_id=task.task_id,
                    stage_id=stage.stage_id,
                )
            for warning in stage.warnings:
                add(
                    severity="warning",
                    scope="stage",
                    code=warning,
                    message=warning,
                    task_id=task.task_id,
                    stage_id=stage.stage_id,
                )
            if stage.result_note:
                for diagnostic in stage.result_note.diagnostics:
                    add(
                        severity="diagnostic" if diagnostic.level == "info" else "warning",
                        scope="result_note",
                        code=diagnostic.code,
                        message=diagnostic.message,
                        task_id=task.task_id,
                        stage_id=stage.stage_id,
                        source_id=stage.result_note.source_id,
                    )
    return details


def _projection_diagnostics(projection: ResearchWorkbenchProjection) -> list[str]:
    return _safe_messages([item.code for item in _projection_diagnostic_details(projection)])


def _projection_blockers(projection: ResearchWorkbenchProjection) -> list[str]:
    blockers = list(projection.blockers)
    for task in projection.tasks:
        blockers.extend(task.blockers)
        for stage in task.stages:
            blockers.extend(stage.blockers)
    return _safe_messages(blockers)


def _derive_result_explanation(
    projection: ResearchWorkbenchProjection,
) -> WorkbenchResultExplanation:
    return _build_result_explanation(
        state=projection.result_state,
        qualification=projection.qualification_ceiling,
        next_actions=projection.next_actions,
        next_action_handoffs=projection.next_action_handoffs,
        evidence_refs=[ref.ref_id for ref in projection.evidence_refs],
        authoritative_refs=[ref.ref_id for ref in projection.authoritative_refs],
        blockers=_projection_blockers(projection),
        diagnostics=_projection_diagnostics(projection),
        diagnostic_details=_projection_diagnostic_details(projection),
    )


def _projection_result_state(projection: ResearchWorkbenchProjection) -> ResultState:
    """Derive one aggregate state from task evidence without upgrading claims."""

    has_result = bool(
        projection.tasks
        or projection.raw_results
        or projection.figures
        or projection.energy_path
        or projection.energy_series
        or projection.structures
    )
    statuses = [task.status for task in projection.tasks]
    stage_items = [stage for task in projection.tasks for stage in task.stages]
    codes = [
        *projection.blockers,
        *projection.warnings,
        *(warning for task in projection.tasks for warning in task.warnings),
        *(blocker for task in projection.tasks for blocker in task.blockers),
        *(warning for stage in stage_items for warning in stage.warnings),
        *(blocker for stage in stage_items for blocker in stage.blockers),
    ]
    if any(status == "failed" for status in statuses) or any(
        stage.status == "failed" for stage in stage_items
    ):
        status = "failed"
    elif any(status == "cancelled" for status in statuses) or any(
        stage.status == "cancelled" for stage in stage_items
    ):
        status = "cancelled"
    elif any(
        "not_converged" in code or code in {"vasp_not_converged", "vasp_electronic_not_converged"}
        for code in codes
        if isinstance(code, str)
    ):
        status = "completed"
        return _derive_result_state(
            status=status,
            qualification=projection.qualification_ceiling,
            blockers=[],
            warnings=["not_converged"],
            stale=projection.stale,
            has_result=has_result,
        )
    elif (
        projection.stale
        or projection.blockers
        or any(
            task.needs_attention or stage.status in {"review", "unknown", "blocked"}
            for task in projection.tasks
            for stage in task.stages
        )
    ):
        status = "review"
    elif any(
        status in {"planned", "pending", "waiting", "submitted", "running"} for status in statuses
    ):
        status = "running"
    else:
        status = "completed" if has_result else "unknown"
    return _derive_result_state(
        status=status,
        qualification=projection.qualification_ceiling,
        blockers=projection.blockers,
        warnings=projection.warnings,
        stale=projection.stale,
        has_result=has_result,
    )
