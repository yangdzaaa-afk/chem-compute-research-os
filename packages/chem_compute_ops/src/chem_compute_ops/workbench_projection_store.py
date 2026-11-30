"""Persistent read/write and authority reconstruction for workbench projections."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any

from chem_compute_core import QueueTaskState
from chem_compute_ops._file_lock import project_file_lock as _projection_lock
from chem_compute_ops.workbench_operation_projection import (
    _operation_projection_update as _operation_projection_update,
)
from chem_compute_ops.workbench_projection_values import (
    _MAX_LIST_ITEMS,
    WORKBENCH_PROJECTION_RELATIVE_PATH,
    ResearchWorkbenchProjection,
    _as_list,
    _ceiling_rank,
    _derive_result_explanation,
    _merge_action_handoffs,
    _merge_messages,
    _merge_refs,
    _observation_identifier,
    _observation_reference,
    _projection_result_state,
    _qualification_ceiling,
    _safe_reference,
    _safe_text,
    coerce_workbench_projection,
    merge_workbench_projection,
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

