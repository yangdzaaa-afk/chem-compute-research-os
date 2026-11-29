"""Small durable daily-task context; history never grants execution authority."""

from __future__ import annotations

import hashlib
import heapq
import json
import os
import re
import time
import uuid
from collections.abc import Callable
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path

from chem_compute_core.runtime_support import JsonDict

from chem_compute_ops.output_identity import safe_file_identity
from chem_compute_ops.project_authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    configured_authorization_context,
)
from chem_compute_ops.task_record_storage import (
    EVENT_SCHEMA,
    apply_record_changes,
    meaningful_task_change,
    parse_task_record_ref,
    stored_result,
    task_event,
    task_record_receipt,
    task_record_ref,
)


def _no_thread_identity():
    return None


def _no_monitor(arguments, result):
    return {"status": "skipped", "reason": "independent_service_owns_monitoring"}


def _no_engine_tools(executor, *, facade=None):
    return []


def _no_layout_operations():
    raise ValueError("project_layout_migration_not_configured")


def _no_geometry_recovery(arguments, source, record, executor):
    return {"status": "blocked", "blockers": ["geometry_recovery_adapter_not_configured"]}


@dataclass(frozen=True)
class TaskIntegrations:
    """Optional host integrations; ordinary services have no Codex dependency."""

    thread_identity: Callable = _no_thread_identity
    register_monitor: Callable = _no_monitor
    engine_tools: Callable = _no_engine_tools
    layout_operations: Callable = _no_layout_operations
    recover_geometry: Callable = _no_geometry_recovery


_DEFAULT_INTEGRATIONS = TaskIntegrations()
_TASK_INTEGRATIONS: ContextVar[TaskIntegrations | None] = ContextVar(
    "chem_compute_task_integrations", default=None
)


def configure_task_integrations(integrations: TaskIntegrations) -> None:
    """Configure a host adapter without importing the adapter in this package."""
    global _DEFAULT_INTEGRATIONS
    _DEFAULT_INTEGRATIONS = integrations


def task_integrations() -> TaskIntegrations:
    return _TASK_INTEGRATIONS.get() or _DEFAULT_INTEGRATIONS


@contextmanager
def task_integrations_scope(integrations: TaskIntegrations | None = None):
    token = _TASK_INTEGRATIONS.set(integrations or TaskIntegrations())
    try:
        yield
    finally:
        _TASK_INTEGRATIONS.reset(token)

CONTEXT_FIELDS = (
    "display_name",
    "remote_name",
    "local_bundle_dir",
    "engine",
    "backend",
    "target",
    "remote_root",
    "remote_workdir",
    "workdir",
    "task_family",
    "input_file",
    "tpr_path",
    "deffnm",
    "logical_task_id",
    "job_name",
    "module",
    "executable",
    "resources",
    "parameters",
    "manifest_path",
    "project_lease_path",
    "lease_id",
    "mpi_type",
    "mpi_library",
    "launcher",
    "jobsub",
    "scheduler_dependency",
    "reviewed_slurm_script_sha256",
    "authorized_nodes",
    "scientific_spec",
    "candidate_source",
    "neb_path",
    "remote_input_sources",
    "expected_remote_hashes",
    "restart_files",
    "restart_identity",
    "electronic_restart_mode",
    "scheduler_workdir",
    "array_task_index",
    "source_directory",
    "input_path",
    "input_paths",
)
IDENTITY_FIELDS = ("engine", "target", "remote_workdir")
TASK_AUTHORITY_SCHEMA = "chem_compute.daily-task-authority.v1"
TASK_AUTHORITY_SCOPE = "daily_task"
_AUTHORITY_MAX_TEXT_LENGTH = 160
_AUTHORITY_MAX_LIST_ITEMS = 32
_TASK_STAGES = (
    "prepared", "submitted", "running", "completed", "collected", "scientifically_qualified"
)
TASK_INTENT_SCHEMA = {
    "type": "object",
    "description": "Persist the user's original goal and stop conditions with this project task.",
    "properties": {
        "goal": {"type": "string", "minLength": 1, "maxLength": _AUTHORITY_MAX_TEXT_LENGTH},
        **{
            key: {
                "type": "array",
                "maxItems": 8,
                "items": {"type": "string", "maxLength": _AUTHORITY_MAX_TEXT_LENGTH},
            }
            for key in ("deliverables", "stop_conditions", "review_questions")
        },
        "stop_after": {"type": "string", "enum": [stage for stage in _TASK_STAGES if stage != "running"]},
    },
    "required": ["goal"],
    "additionalProperties": False,
}
_AUTHORITY_QUALIFICATION_CEILINGS = {
    "not_qualified",
    "engineering_validation",
    "internal_review",
    "publication_ready",
}


def _safe_authority_text(value: object) -> str:
    """Bound explanation text while removing secrets and local/remote paths."""
    text = value.strip() if isinstance(value, str) else ""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = re.sub(
        r"(?i)\b(password|secret|token|api[_ -]?key|authorization)\b\s*[:=]\s*[^,;\s]+",
        r"\1=[redacted]",
        text,
    )
    text = re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer [redacted]", text)
    text = re.sub(r"(?<![\w])(?:[A-Za-z]:\\|/)[^,;\s]+", "[path]", text)
    return text[:_AUTHORITY_MAX_TEXT_LENGTH]


def _safe_authority_messages(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    messages = [_safe_authority_text(item) for item in value]
    return list(dict.fromkeys(item for item in messages if item))[:_AUTHORITY_MAX_LIST_ITEMS]


def _safe_task_intent(value: object) -> JsonDict:
    if not isinstance(value, dict) or not (goal := _safe_authority_text(value.get("goal"))):
        return {}
    return {
        "goal": goal,
        **{
            key: _safe_authority_messages(value[key])[:8]
            for key in ("deliverables", "stop_conditions", "review_questions")
            if key in value
        },
        **({"stop_after": value["stop_after"]} if value.get("stop_after") in _TASK_STAGES else {}),
    }


def _scheduler_terminal_stage(value: object) -> str | None:
    state = str(value or "").split(" ", 1)[0].rstrip("+")
    return {
        "COMPLETED": "completed",
        "CANCELLED": "cancelled",
        "TIMEOUT": "timeout",
        "DEADLINE": "timeout",
        "FAILED": "failed",
        "NODE_FAIL": "failed",
        "OUT_OF_MEMORY": "failed",
        "PREEMPTED": "failed",
        "BOOT_FAIL": "failed",
    }.get(state)


def _canonical_task_stage(value: object) -> str:
    """Normalize lifecycle names retained by older durable task records."""
    stage = str(value or "")
    return {
        "qualified": "scientifically_qualified",
        "complete": "completed",
    }.get(stage, stage)


def _task_stage_rank(value: object) -> int:
    stage = _canonical_task_stage(value)
    try:
        return _TASK_STAGES.index(stage)
    except ValueError:
        return -1


def _observed_task_stage(record: JsonDict, result: JsonDict) -> str:
    action, status = record.get("action"), record.get("status")
    assessment = record.get("assessment")
    if (
        isinstance(assessment, dict)
        and assessment.get("scientific_qualification_passed") is True
        and assessment.get("qualification_ceiling") == "engineering_validation"
        and record.get("output_origin") in {"collected", "local_import"}
    ):
        return "scientifically_qualified"
    if action == "collect" and status == "collected":
        return "collected"
    if action == "record_ssh_fallback":
        fallback = result.get("ssh_fallback_execution") or record.get("ssh_fallback_execution") or {}
        scheduler_state = str(fallback.get("scheduler_state") or "").split(" ", 1)[0]
        terminal_stage = _scheduler_terminal_stage(scheduler_state)
        if record.get("scheduler_terminal_confirmed") and terminal_stage:
            return terminal_stage
        if scheduler_state in {"RUNNING", "COMPLETING", "CONFIGURING"}:
            return "running"
    if action in {"status", "reconcile"}:
        if status == "completed" or (
            record.get("scheduler_terminal_confirmed")
            and result.get("accounting")
            and all(
                _scheduler_terminal_stage(item.get("state")) == "completed"
                for item in result["accounting"].values()
            )
        ):
            return "completed"
        if status in {"failed", "cancelled", "timeout"}:
            return status
        accounting = result.get("accounting")
        if record.get("scheduler_terminal_confirmed") and isinstance(accounting, dict) and accounting:
            stages = [_scheduler_terminal_stage(item.get("state")) for item in accounting.values()]
            if "failed" in stages:
                return "failed"
            if "timeout" in stages:
                return "timeout"
            if all(stage == "cancelled" for stage in stages):
                return "cancelled"
            return "failed"
        if status == "running":
            return "running"
    if record.get("mlip_batch"):
        return "completed"
    if ((record.get("context") or {}).get("engine", record.get("engine")) == "ml" and result.get("source_mode") == "real.local"
            and result.get("execution_performed") is True
            and result.get("execution_completed") is True and not record.get("blockers")):
        return "completed"
    if record.get("job_ids"):
        return "submitted"
    if action in {"prepare", "recover_inputs"} and status in {
        "ok", "planned", "prepared", "inputs_recovered", "stage_inputs_prepared"
    } and not record.get("blockers"):
        return "prepared"
    return "planned"


def task_recovery_card(record: JsonDict) -> JsonDict:
    """Project a short, read-only continuation from an existing task event."""
    stage = _canonical_task_stage(record.get("lifecycle_stage") or _observed_task_stage(record, {}))
    intent = _safe_task_intent(record.get("task_intent"))
    next_action = {
        "planned": "prepare",
        "prepared": "submit",
        "submitted": "monitor",
        "running": "monitor",
        "completed": "collect",
        "collected": "analyze",
        "scientifically_qualified": "done",
    }.get(stage, "review")
    stop_after = intent.get("stop_after")
    if (
        _task_stage_rank(stage) >= 0
        and _task_stage_rank(stop_after) >= 0
        and _task_stage_rank(stage) >= _task_stage_rank(stop_after)
    ):
        next_action = "done"
    if record.get("status") == "review" or (
        record.get("status") == "blocked"
        and record.get("action") in {"collect", "analyze", "assess"}
    ):
        next_action = "review"
    if record.get("status") == "blocked" and record.get("action") == "prepare":
        next_action = "prepare"
    if record.get("submission_uncertain"):
        next_action = "reconcile"
    context = record.get("context") or {}
    preparation = record.get("preparation_plan") or {}
    native_check = preparation.get("check")
    if stage == "prepared" and isinstance(native_check, dict) and native_check.get("can_submit") is not True:
        next_action = "configure"
    diagnosis = record.get("failure_diagnosis") or {}
    observations = diagnosis.get("observations") if isinstance(diagnosis, dict) else []
    if not isinstance(observations, list):
        observations = []
    failure_codes = sorted(
        {
            item["code"]
            for item in observations if isinstance(item, dict)
            and isinstance(item.get("code"), str)
        }
    )
    scope = {
        key: context[key]
        for key in ("engine", "target", "remote_root", "lease_id")
        if context.get(key)
    }
    if preparation.get("lease_id"):
        scope["lease_id"] = preparation["lease_id"]
    return {
        "task_id": record.get("task_id"),
        "stage": stage,
        "next_action": next_action,
        "submission_state": "submit_ready" if stage == "prepared" and next_action == "submit" else (
            "configuration_required" if next_action == "configure" else stage),
        "input_revision": record.get("input_revision", int(bool(record.get("input_identity")))),
        "input_identity": _safe_input_identity(record),
        "job_ids": record.get("job_ids") or [],
        **(
            {"failure_domain": diagnosis["failure_domain"]}
            if isinstance(diagnosis, dict) and diagnosis.get("failure_domain")
            else {}
        ),
        **({"failure_codes": failure_codes} if failure_codes else {}),
        **intent,
        "authorization_scope": scope,
        "history_is_authorization": False,
    }


def _record_input_revision(record: JsonDict, previous: JsonDict, reason: object) -> None:
    previous_hashes = _input_hashes(previous)
    current_hashes = _input_hashes(record)
    revision = previous.get("input_revision", int(bool(previous_hashes)))
    files = {
        name: {"previous_sha256": previous_hashes.get(name), "sha256": current_hashes.get(name)}
        for name in sorted(previous_hashes.keys() | current_hashes.keys())
        if previous_hashes.get(name) != current_hashes.get(name)
    }
    old_plan = previous.get("preparation_plan") or {}
    new_plan = record.get("preparation_plan") or {}
    plan_changes = {
        name: {"previous": old_plan.get(name), "current": new_plan.get(name)}
        for name in ("resource_plan_sha256", "script_sha256", "lease_id", "lease_scope_sha256",
                     "model_sha256")
        if old_plan and new_plan and old_plan.get(name) != new_plan.get(name)
    }
    record["input_revision"] = revision + int(bool(files or plan_changes))
    if (files and previous_hashes) or plan_changes:
        record["input_revision_change"] = {
            "reason": _safe_authority_text(reason) or (
                "input_identity_changed" if files else "preparation_plan_changed"
            ),
            "affected_stage": record["action"],
            "next_action": task_recovery_card(record)["next_action"],
            "files": files,
            **({"plan_changes": plan_changes} if plan_changes else {}),
        }


def _safe_background_monitor(value: object) -> JsonDict | None:
    if not isinstance(value, dict):
        return None
    status = value.get("status")
    monitor_id = value.get("monitor_id")
    if status not in {"registered", "started", "already_registered", "failed", "skipped"}:
        return None
    result: JsonDict = {"status": status}
    if isinstance(monitor_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", monitor_id):
        result["monitor_id"] = monitor_id
    thread_id = value.get("thread_id")
    if isinstance(thread_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", thread_id):
        result["thread_id"] = thread_id
    reason = value.get("reason")
    if isinstance(reason, str) and reason.strip():
        result["reason"] = _safe_authority_text(reason)
    return result


def _safe_failure_diagnosis(value: object, *, job_ids: list[object]) -> JsonDict:
    from chem_compute_ops.workbench_result_notes import safe_failure_diagnosis

    return safe_failure_diagnosis(value, job_ids=job_ids)


def _result_failure_diagnosis(result: JsonDict) -> object:
    direct = result.get("failure_diagnosis")
    if isinstance(direct, dict):
        return direct
    details = result.get("details")
    return details.get("failure_diagnosis") if isinstance(details, dict) else None


def _calculation_id(record: JsonDict) -> str | None:
    """Derive a display reference from recorded computation facts, never a call ID."""
    context = record.get("context") or {}
    inputs = _safe_input_identity(record)
    jobs = sorted({str(value) for value in record.get("job_ids", [])})
    batch = record.get("mlip_batch") or {}
    if not jobs and not inputs and not batch:
        return None
    identity = {
        "version": "chem.compute.calculation-identity.v1",
        "project": record.get("project_root_sha256"),
        "task": record.get("task_id"),
        "context": {
            key: context[key]
            for key in (
                "engine",
                "backend",
                "target",
                "task_family",
                "input_file",
                "tpr_path",
                "deffnm",
                "parameters",
                "scientific_spec",
                "module",
                "executable",
                "restart_identity",
                "electronic_restart_mode",
            )
            if key in context
        },
        "directory": (record.get("calculation_origin") or {}).get("directory")
        or context.get("remote_workdir") or context.get("workdir"),
        "jobs": jobs,
        "inputs": inputs,
        **({"mlip_batch": {
            "request_sha256": batch["request_sha256"],
            "manifest_sha256": batch["result_summary"].get("manifest_sha256"),
        }} if batch else {}),
    }
    for key, value in (record.get("calculation_origin") or {}).get("context_paths", {}).items():
        if key in identity["context"]:
            identity["context"][key] = value
    digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, ensure_ascii=True, allow_nan=False).encode("utf-8")
    ).hexdigest()
    return "calculation." + digest


def _task_authority_database(arguments: JsonDict) -> Path:
    """Return the external, project-independent authority database path."""
    context = configured_authorization_context(arguments)
    evidence_root = Path(context["evidence_root"]).resolve()
    project_root = Path(context["project_root"]).resolve()
    if evidence_root == project_root or evidence_root.is_relative_to(project_root):
        raise ValueError("task_authority_root_must_be_external")
    path = evidence_root / "daily-tasks" / "authority.sqlite3"
    assert_no_reparse_path(evidence_root, path)
    return path


def _task_authority_dsn() -> str | None:
    """PostgreSQL DSN for task authority; unset keeps the local SQLite store."""
    value = (os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_DSN") or "").strip()
    return value or None


def _task_authority_store(arguments: JsonDict, *, read_only: bool = False):
    dsn = _task_authority_dsn()
    if dsn:
        from chem_compute_ops.postgresql_durable_state_store import PostgresqlDurableStateStore

        return PostgresqlDurableStateStore(
            dsn=dsn,
            schema=(os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA") or "chem_compute_daily"),
            read_only=read_only,
        )
    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    return SqliteDurableStateStore(
        database_path=_task_authority_database(arguments), read_only=read_only
    )


def _task_authority_available(arguments: JsonDict) -> bool:
    return bool(_task_authority_dsn()) or _task_authority_database(arguments).is_file()


def _task_authority_key(arguments: JsonDict):
    from chem_compute_core.durable_state import DurableStateKey

    context = configured_authorization_context(arguments)
    project_digest = hashlib.sha256(
        str(Path(context["project_root"]).resolve()).encode("utf-8")
    ).hexdigest()
    task_id = str(arguments.get("task_id") or arguments.get("task") or "")
    return DurableStateKey(
        scope=TASK_AUTHORITY_SCOPE,
        entity_id=f"{project_digest}:{task_id}",
    )


def _safe_input_identity(record: JsonDict) -> JsonDict:
    raw_identity = record.get("input_identity")
    identity: JsonDict = {}
    if isinstance(raw_identity, dict):
        for name, details in raw_identity.items():
            if not isinstance(name, str) or not re.fullmatch(
                r"(?:[A-Za-z0-9_.-]{1,128}|[0-9]{2,3}/POSCAR)", name
            ):
                continue
            if not isinstance(details, dict):
                continue
            digest = str(details.get("sha256") or "")
            if not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
                continue
            size = details.get("bytes")
            identity[name] = {
                "sha256": digest.lower(),
                "bytes": int(size) if type(size) is int and size >= 0 else None,
            }
    return identity


def _input_hashes(record: JsonDict) -> dict[str, str]:
    return {key: value["sha256"] for key, value in _safe_input_identity(record).items()}


def _assessment_summary(record: JsonDict) -> JsonDict | None:
    """Return the durable assess result that may raise the qualification ceiling."""
    context = record.get("context")
    engine = context.get("engine") if isinstance(context, dict) else None
    if (
        engine != "vasp"
        or record.get("action") != "assess"
        or record.get("status") != "accepted"
        or record.get("scientific_qualification_passed") is not True
        or record.get("qualification_ceiling") != "engineering_validation"
        or record.get("publication_ready") is not False
        or record.get("output_origin") not in {"collected", "local_import"}
        or record.get("blockers")
        or record.get("task_blockers")
        or not re.fullmatch(r"[a-f0-9]{32}", str(record.get("event_id") or ""))
        or type(record.get("recorded_at_ns")) is not int
        or record["recorded_at_ns"] <= 0
        or not re.fullmatch(r"calculation\.[a-f0-9]{64}", str(record.get("calculation_id") or ""))
    ):
        return None
    return {
        "action": "assess",
        "event_id": record["event_id"],
        "event_recorded_at_ns": record["recorded_at_ns"],
        "calculation_id": record["calculation_id"],
        "analysis_id": record.get("analysis_id"),
        "input_identity": _safe_input_identity(record),
        "output_identity": safe_file_identity(record.get("output_identity")),
        "status": "accepted",
        "qualification_ceiling": "engineering_validation",
        "scientific_qualification_passed": True,
        "publication_ready": False,
        "blockers": [],
    }


def _assessment_matches_record(record: JsonDict, assessment: object) -> bool:
    if not isinstance(assessment, dict):
        return False
    return (
        assessment.get("calculation_id") == record.get("calculation_id")
        and assessment.get("analysis_id") == record.get("analysis_id")
        and assessment.get("input_identity") == _safe_input_identity(record)
        and assessment.get("output_identity")
        == safe_file_identity(record.get("output_identity"))
    )


def _authority_payload(record: JsonDict) -> JsonDict:
    """Reduce a detailed task event to safe state needed for recovery."""
    context = record.get("context") if isinstance(record.get("context"), dict) else {}
    identity = _safe_input_identity(record)
    job_ids = record.get("job_ids")
    if not isinstance(job_ids, list):
        job_ids = []
    safe_job_ids = [str(value)[:256] for value in job_ids if isinstance(value, (str, int))]
    payload = {
        "version": TASK_AUTHORITY_SCHEMA,
        "project_root_sha256": str(record.get("project_root_sha256") or ""),
        "task_id": str(record.get("task_id") or ""),
        "event_id": str(record.get("event_id") or ""),
        "event_sha256": str(record.get("event_sha256") or ""),
        "event_recorded_at_ns": int(record.get("recorded_at_ns") or 0),
        "action": str(record.get("action") or "unknown"),
        "status": str(record.get("status") or "unknown"),
        "engine": str(context.get("engine") or ""),
        "backend": str(context.get("backend") or ""),
        "task_family": str(context.get("task_family") or ""),
        "job_ids": safe_job_ids,
        "scheduler_terminal_confirmed": bool(record.get("scheduler_terminal_confirmed")),
        "submission_uncertain": bool(record.get("submission_uncertain")),
        "blockers": _safe_authority_messages(record.get("blockers")),
        "warnings": _safe_authority_messages(record.get("warnings")),
        "next_actions": _safe_authority_messages(record.get("next_actions")),
        "qualification_ceiling": (
            record.get("assessment", {}).get("qualification_ceiling")
            if isinstance(record.get("assessment"), dict)
            and record["assessment"].get("qualification_ceiling") in _AUTHORITY_QUALIFICATION_CEILINGS
            else "not_qualified"
        ),
        "scientific_qualification_passed": bool(
            record.get("assessment", {}).get("scientific_qualification_passed")
            if isinstance(record.get("assessment"), dict)
            else False
        ),
        "publication_ready": bool(
            record.get("assessment", {}).get("publication_ready")
            if isinstance(record.get("assessment"), dict)
            else False
        ),
        "assessment": deepcopy(record.get("assessment")) if isinstance(record.get("assessment"), dict) else None,
        "failure_diagnosis": _safe_failure_diagnosis(
            record.get("failure_diagnosis"), job_ids=safe_job_ids
        ),
        "input_identity": identity,
        "output_identity": safe_file_identity(record.get("output_identity")),
        "analysis_input_identity": safe_file_identity(record.get("analysis_input_identity")),
        "parser_parameters": deepcopy(record.get("parser_parameters", {})),
        "output_origin": record.get("output_origin")
        if record.get("output_origin") in {"collected", "local_import"}
        else None,
        "analysis_id": record.get("analysis_id")
        if re.fullmatch(r"analysis\.[a-f0-9]{64}", str(record.get("analysis_id") or ""))
        else None,
        "parser_contract": record.get("parser_contract")
        if re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", str(record.get("parser_contract") or ""))
        else None,
        "calculation_id": record.get("calculation_id"),
        **{
            key: record[key]
            for key in ("task_intent", "lifecycle_stage", "input_revision", "codex_thread_id")
            if key in record
        },
    }
    background_monitor = _safe_background_monitor(record.get("background_monitor"))
    if background_monitor is not None:
        payload["background_monitor"] = background_monitor
    payload["record"] = deepcopy(record)
    return payload


def _authority_recorded_at(record: JsonDict) -> datetime:
    timestamp_ns = record.get("recorded_at_ns")
    if type(timestamp_ns) is int and timestamp_ns > 0:
        try:
            return datetime.fromtimestamp(timestamp_ns / 1_000_000_000, tz=UTC)
        except (OverflowError, OSError, ValueError):
            pass
    return datetime.now(UTC)


def _persist_task_authority(
    arguments: JsonDict, record: JsonDict, *, history_payload: JsonDict | None = None,
    retain_history: bool = True,
) -> dict[str, object]:
    """Persist the latest safe task state with stale-event protection."""
    from chem_compute_core.durable_state import DurableStateWriteRequest

    key = _task_authority_key(arguments)
    store = _task_authority_store(arguments)
    payload = _authority_payload(record)
    context = configured_authorization_context(arguments)
    payload["project_evidence_root"] = str(context["evidence_root"])
    current = store.read(key)
    current_event_ns = int((current.payload if current else {}).get("event_recorded_at_ns") or 0)
    candidate_event_ns = int(payload.get("event_recorded_at_ns") or 0)
    if current is not None and current_event_ns > candidate_event_ns:
        return {"status": "superseded", "revision": current.revision}

    expected_revision = current.revision if current is not None else 0
    request = DurableStateWriteRequest(
        key=key,
        schema_ref=TASK_AUTHORITY_SCHEMA,
        expected_revision=expected_revision,
        payload=payload,
        recorded_at=_authority_recorded_at(record),
    )
    receipt = store.compare_and_set(
        request, retain_history=retain_history, history_payload=history_payload
    )
    if receipt.status.value == "conflict":
        latest = store.read(key)
        latest_event_ns = int((latest.payload if latest else {}).get("event_recorded_at_ns") or 0)
        if latest is not None and latest_event_ns >= candidate_event_ns:
            return {"status": "superseded", "revision": latest.revision}
        retry = DurableStateWriteRequest(
            key=key,
            schema_ref=TASK_AUTHORITY_SCHEMA,
            expected_revision=latest.revision if latest is not None else 0,
            payload=payload,
            recorded_at=_authority_recorded_at(record),
        )
        receipt = store.compare_and_set(
            retry, retain_history=retain_history, history_payload=history_payload
        )
    if receipt.status.value == "conflict":
        raise ValueError("task_authority_revision_conflict")
    persisted = {"status": receipt.status.value, "revision": receipt.current_revision}
    try:
        from chem_compute_ops.workbench_catalog import register_project

        register_project(
            store, Path(context["project_root"]), Path(context["evidence_root"]),
            source="task_authority",
        )
        persisted["catalog_status"] = "registered"
    except Exception:
        # Task/remote effects are already durable. Location metadata cannot
        # turn a successful submission into a failure or provoke a retry.
        persisted["catalog_status"] = "pending"
        persisted["catalog_warning"] = "project_catalog_registration_pending"
    return persisted


def read_task_authority(arguments: JsonDict) -> JsonDict | None:
    """Read the compact latest task state for restart-safe consumers."""
    if not _task_authority_available(arguments):
        return None
    record = _task_authority_store(arguments, read_only=True).read(_task_authority_key(arguments))
    if record is None:
        return None
    return {
        "revision": record.revision,
        "schema_ref": record.schema_ref,
        "recorded_at": record.recorded_at.isoformat(),
        "payload": dict(record.payload),
    }


def read_task_authority_scope(
    arguments: JsonDict, *, limit: int = 1000, read_only: bool = False
) -> list[JsonDict]:
    """Read all current task authority records for one project identity."""

    context = configured_authorization_context(arguments)
    project_digest = hashlib.sha256(
        str(Path(context["project_root"]).resolve()).encode("utf-8")
    ).hexdigest()
    records = _task_authority_store(arguments, read_only=read_only).read_scope(
        TASK_AUTHORITY_SCOPE,
        entity_prefix=project_digest + ":",
        limit=limit,
    )
    return [
        {
            "revision": record.revision,
            "schema_ref": record.schema_ref,
            "recorded_at": record.recorded_at.isoformat(),
            "payload": dict(record.payload),
        }
        for record in records
    ]


def task_directory(arguments: JsonDict, *, task_id: str | None = None) -> tuple[Path, Path]:
    context = configured_authorization_context(arguments)
    root = Path(context["evidence_root"]) / "daily-tasks"
    task = task_id or str(arguments.get("task_id") or arguments.get("task") or "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", task):
        raise ValueError("task_id_invalid")
    path = root / task
    assert_no_reparse_path(Path(context["evidence_root"]), path)
    return path, Path(context["project_root"])


def latest_task(arguments: JsonDict) -> JsonDict | None:
    directory, project = task_directory(arguments)
    authority = (
        read_task_authority(arguments) if _task_authority_available(arguments) else None
    )
    if authority:
        payload = authority["payload"]
        full_record = payload.get("record")
        if isinstance(full_record, dict):
            if full_record.get("project_root") != str(project):
                raise ValueError("task_record_project_mismatch")
            return deepcopy(full_record)
        event_id = payload.get("event_id")
        timestamp = payload.get("event_recorded_at_ns")
        if (
            not isinstance(event_id, str)
            or not re.fullmatch(r"[a-f0-9]{32}", event_id)
            or type(timestamp) is not int
            or timestamp <= 0
        ):
            raise ValueError("task_authority_event_identity_invalid")
        digest = payload.get("event_sha256")
        if digest and (not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise ValueError("task_authority_event_integrity")
        record = _read_imported_task_event(arguments, event_id, project, expected_sha256=digest)
        if record is None:
            filename = f"{timestamp:020d}-{event_id}.json"
            path = directory / filename
            if not path.exists() and not path.is_symlink():
                raise ValueError("task_authority_event_missing")
            record = _read_task_record(path, project, expected_sha256=digest or None)
        if not digest and record.get("authority_schema"):
            raise ValueError("task_authority_event_integrity")
        if (
            record.get("event_id") != event_id
            or record.get("task_id") != directory.name
            or record.get("recorded_at_ns") != timestamp
        ):
            raise ValueError("task_authority_event_identity_invalid")
        return record
    files = heapq.nlargest(1, directory.glob("*.json"))
    if not files:
        return None
    path = files[0]
    record = _read_task_record(path, project)
    if record.get("authority_schema"):
        raise ValueError("task_authority_write_incomplete")
    return record


def _read_imported_task_event(
    arguments: JsonDict, event_id: str, project: Path, *, expected_sha256: str | None = None
) -> JsonDict | None:
    """Resolve compact legacy authority from archived database bytes first."""
    from chem_compute_core.durable_state import DurableStateKey

    from chem_compute_ops.task_record_migration import read_imported_document

    key = _task_authority_key(arguments)
    legacy = _task_authority_store(arguments, read_only=True).read(
        DurableStateKey(scope="daily_task_legacy_event", entity_id=key.entity_id + ":" + event_id)
    )
    if legacy is None:
        return None
    raw = read_imported_document(arguments, legacy.payload["source_path"])
    digest = hashlib.sha256(raw).hexdigest()
    if digest != legacy.payload["source_sha256"] or (expected_sha256 and digest != expected_sha256):
        raise ValueError("task_authority_event_integrity")
    record = _task_record_for_project(json.loads(raw), project)
    if (
        record.get("event_id") != event_id
        or record.get("task_id") != key.entity_id.split(":", 1)[1]
        or record.get("recorded_at_ns") != legacy.payload["recorded_at_ns"]
    ):
        raise ValueError("task_authority_event_identity_invalid")
    return record


def read_task_record(reference: str, arguments: JsonDict) -> JsonDict:
    """Read a database reference or an existing legacy file without exporting."""
    project = Path(configured_authorization_context(arguments)["project_root"]).resolve()
    if not reference.startswith("chem-task://"):
        if Path(reference).is_file():
            return _read_task_record(Path(reference), project)
        from chem_compute_ops.task_record_migration import read_imported_document

        return _task_record_for_project(json.loads(read_imported_document(arguments, reference)), project)
    task_id, event_id = parse_task_record_ref(reference, str(project))
    values = {**arguments, "task_id": task_id}
    current = latest_task(values)
    if current and (event_id is None or current.get("event_id") == event_id):
        return current
    key = _task_authority_key(values)
    legacy = _read_imported_task_event(values, str(event_id), project)
    if legacy is not None:
        return legacy
    reconstructed: JsonDict = {}
    for event in _task_authority_store(values, read_only=True).read_history(_task_authority_key(values)):
        payload = event.payload
        if payload.get("version") == EVENT_SCHEMA:
            previous_event_id = payload.get("previous_event_id")
            if (
                not reconstructed
                and previous_event_id
                and previous_event_id != payload.get("event_id")
            ):
                # A migrated task starts native deltas from its archived legacy record.
                reconstructed = read_task_record(
                    f"chem-task://{key.entity_id.replace(':', '/')}/{previous_event_id}",
                    values,
                )
            reconstructed = apply_record_changes(reconstructed, payload["changes"])
        elif isinstance(payload.get("record"), dict):
            reconstructed = deepcopy(payload["record"])
        if reconstructed.get("event_id") == event_id:
            return reconstructed
    raise ValueError("task_record_missing")


def _read_task_record(
    path: Path, project: Path | None, *, expected_sha256: str | None = None
) -> JsonDict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
        raise ValueError("task_record_invalid")
    data = path.read_bytes()
    if len(data) > 1_000_000:
        raise ValueError("task_record_invalid")
    if expected_sha256 is not None and hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("task_authority_event_integrity")
    return _task_record_for_project(json.loads(data), project)


def _task_record_for_project(record: object, project: Path | None) -> JsonDict:
    """Keep legacy same-directory aliases readable after the source file is removed."""
    if not isinstance(record, dict):
        raise ValueError("task_record_invalid")
    if project is not None and record.get("project_root") != str(project):
        source_project = Path(record.get("project_root") or "")
        if not source_project.is_dir() or not source_project.samefile(project):
            raise ValueError("task_record_project_mismatch")
        # Case-insensitive volumes can have historical spellings of the same root.
        record["project_root"] = str(project)
        record["project_root_sha256"] = hashlib.sha256(str(project).encode()).hexdigest()
    return record


def save_task_event(
    arguments: JsonDict,
    *,
    action: str,
    result: JsonDict,
    expected_record: JsonDict | None = None,
    expected_event_id: str | None = None,
) -> str:
    from chem_compute_ops._file_lock import project_file_lock

    directory, _project = task_directory(arguments)
    directory.mkdir(parents=True, exist_ok=True)
    with project_file_lock(directory / "events"):
        if action == "adopt" and latest_task(arguments):
            raise ValueError("task_record_already_exists")
        if result.get("_retained_vasp_collection_pin") is not None:
            from chem_compute_ops.retained_collection import (
                assert_retained_vasp_collection_unchanged,
            )

            assert_retained_vasp_collection_unchanged(
                arguments, result["_retained_vasp_collection_pin"]
            )
        if expected_event_id is not None:
            latest = latest_task(arguments) or {}
            if latest.get("event_id") != expected_event_id:
                raise ValueError("task_context_changed_during_operation")
        if expected_record is not None:
            latest = latest_task(arguments) or {}
            if _calculation_id(latest) != _calculation_id(expected_record) or (
                action in {"prepare", "submit_intent", "assess"}
                and latest.get("event_id") != expected_record.get("event_id")
            ):
                raise ValueError("task_context_changed_during_operation")
        return _save_task_event_locked(arguments, action=action, result=result)


def _save_task_event_locked(arguments: JsonDict, *, action: str, result: JsonDict) -> str:
    directory, project = task_directory(arguments)
    directory.mkdir(parents=True, exist_ok=True)
    previous = latest_task(arguments) or {}
    returned_result = result
    result = stored_result(result)
    if "failure_diagnosis" in result:
        result["failure_diagnosis"] = _safe_failure_diagnosis(
            result["failure_diagnosis"], job_ids=result.get("job_ids") or previous.get("job_ids", [])
        )
    if isinstance(result.get("details"), dict) and "failure_diagnosis" in result["details"]:
        result["details"]["failure_diagnosis"] = _safe_failure_diagnosis(
            result["details"]["failure_diagnosis"],
            job_ids=result.get("job_ids") or previous.get("job_ids", []),
        )
    prepared_inputs = (action == "prepare" and not result.get("blockers")) or (
        action == "submit"
        and (result.get("prepare_stages") or {}).get("readback_verified") is True
        and (
            result.get("preparation_plan")
            or (
                arguments.get("engine") == "gaussian"
                and result.get("input_file")
                and (result.get("input_identity") or {}).get(result["input_file"])
            )
        )
    )
    request = _submission_request_arguments(arguments) if action == "submit" else arguments
    context = {
        **previous.get("context", {}),
        **{key: request[key] for key in CONTEXT_FIELDS if request.get(key) is not None},
    }
    if previous.get("preparation_plan") and (
        action == "submit_intent"
        or (action == "prepare" and result.get("blockers"))
        or (
            action == "submit"
            and not prepared_inputs
            and result.get("status") in {"block", "blocked", "denied"}
            and not (result.get("job_id") or result.get("job_ids") or result.get("submission_uncertain"))
        )
    ):
        # Rejected overrides do not replace the last reviewed submission context.
        context = dict(previous["context"])
    if previous.get("context", {}).get("backend") and action not in {
        "submit_intent",
        "recover_inputs",
    }:
        context["backend"] = previous["context"]["backend"]
    if action == "prepare" or prepared_inputs:
        for key in ("input_file", "engine", "backend"):
            if result.get(key):
                context[key] = result[key]
    if result.get("workdir"):
        context["workdir"] = result["workdir"]
    job_ids = result.get("job_ids") or (
        [str(result["job_id"])] if result.get("job_id") else previous.get("job_ids", [])
    )
    identity = deepcopy(result.get("input_identity") or previous.get("input_identity", {}))
    # Copy trusted engine snapshots into the durable task record directory.
    for name, details in identity.items():
        snapshot = details.get("snapshot_path")
        digest = str(details.get("sha256") or "")
        if not snapshot or Path(name).name != name or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            continue
        source = Path(snapshot)
        if source.is_file() and not source.is_symlink() and source.stat().st_size <= 128_000_000:
            with source.open("rb") as handle:
                actual = hashlib.file_digest(handle, "sha256").hexdigest()
            if actual != digest:
                raise ValueError("input_snapshot_identity_mismatch")
            destination = directory / "inputs" / digest / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.exists():
                from chem_compute_core.file_output import write_new_bytes

                with suppress(FileExistsError):
                    write_new_bytes(destination, source.read_bytes())
            with destination.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                    raise ValueError("retained_input_identity_mismatch")
            details["snapshot_path"] = str(destination)
    record = {
        "version": "chem.compute.daily-task.v1",
        "authority_schema": TASK_AUTHORITY_SCHEMA,
        "project_root": str(project),
        "project_root_sha256": hashlib.sha256(str(project).encode("utf-8")).hexdigest(),
        "task_id": str(arguments.get("task_id") or arguments.get("task")),
        "event_id": uuid.uuid4().hex,
        "recorded_at_ns": max(time.time_ns(), int(previous.get("recorded_at_ns") or 0) + 1),
        "action": action,
        "status": result.get("status", "unknown"),
        "context": context,
        "job_ids": job_ids,
        "scheduler_terminal_confirmed": bool(
            result.get(
                "scheduler_terminal_confirmed", previous.get("scheduler_terminal_confirmed", False)
            )
        ),
        "submission_uncertain": bool(
            result.get("submission_uncertain", previous.get("submission_uncertain", False))
        ),
        "input_identity": identity,
    }
    for key in ("operation_results", "supplements", "last_observation", "last_queried_at_ns"):
        if key in previous:
            record[key] = deepcopy(previous[key])
    for key in ("source_input_identity", "check_id", "scheduler_identity", "scheduler_resources"):
        if key in result:
            record[key] = deepcopy(result[key])
        elif key in previous:
            record[key] = deepcopy(previous[key])
    record["blockers"] = _safe_authority_messages(result.get("blockers"))
    record["warnings"] = _safe_authority_messages(result.get("warnings"))
    record["next_actions"] = _safe_authority_messages(result.get("next_actions"))
    record["qualification_ceiling"] = (
        result.get("qualification_ceiling")
        if result.get("qualification_ceiling") in _AUTHORITY_QUALIFICATION_CEILINGS
        else "not_qualified"
    )
    record["scientific_qualification_passed"] = result.get("scientific_qualification_passed") is True
    record["publication_ready"] = result.get("publication_ready") is True
    record["failure_diagnosis"] = _safe_failure_diagnosis(
        _result_failure_diagnosis(result), job_ids=job_ids
    )
    thread_id = task_integrations().thread_identity() or previous.get("codex_thread_id")
    if thread_id:
        record["codex_thread_id"] = thread_id
    intent = _safe_task_intent(arguments.get("task_intent"))
    if not intent:
        intent = _safe_task_intent(previous.get("task_intent"))
    if intent:
        record["task_intent"] = intent
    if prepared_inputs and result.get("preparation_plan"):
        plan = result["preparation_plan"]
        record["preparation_plan"] = deepcopy(plan)
        if "authorized_nodes" in plan:
            context["authorized_nodes"] = list(plan["authorized_nodes"])
    elif (action != "prepare" or record["blockers"]) and previous.get("preparation_plan"):
        record["preparation_plan"] = previous["preparation_plan"]
    if prepared_inputs and result.get("model_identity"):
        record["model_identity"] = deepcopy(result["model_identity"])
    elif (action != "prepare" or record["blockers"]) and previous.get("model_identity"):
        record["model_identity"] = previous["model_identity"]
    refresh_local_inputs = action == "recover_inputs" or (
        action == "submit_intent" and not previous.get("preparation_plan")
    ) or (
        prepared_inputs
        and bool(result.get("preparation_plan"))
    )
    workdir = Path(context.get("workdir") or project / record["task_id"]).resolve()
    if workdir.is_relative_to(project):
        for name in (
            "INCAR",
            "KPOINTS",
            "POSCAR",
            "POTCAR",
            str(context.get("input_file") or "input.gjf"),
        ):
            path = workdir / name
            if (
                path.resolve().is_relative_to(workdir)
                and path.is_file()
                and not path.is_symlink()
                and (
                    (refresh_local_inputs and name not in (result.get("input_identity") or {}))
                    or name not in record["input_identity"]
                )
            ):
                before = path.stat()
                with path.open("rb") as handle:
                    digest = hashlib.file_digest(handle, "sha256").hexdigest()
                if path.stat().st_mtime_ns != before.st_mtime_ns:
                    raise ValueError("input_changed_during_identity_capture")
                record["input_identity"][name] = {
                    "sha256": digest,
                    "bytes": before.st_size,
                    **(
                        {"text": path.read_text(encoding="utf-8", errors="replace")}
                        if name == "INCAR" and before.st_size <= 1_000_000
                        else {}
                    ),
                }
    bundle = (result.get("prepare_stages") or {}).get("local_bundle_dir")
    if prepared_inputs and bundle:
        record["prepared_local_bundle_dir"] = bundle
    elif previous.get("prepared_local_bundle_dir"):
        record["prepared_local_bundle_dir"] = previous["prepared_local_bundle_dir"]
    if action == "submit":
        request_identity = _submission_prepare_request_identity(arguments, record)
        if request_identity:
            record["submission_prepare_request_sha256"] = request_identity
    elif previous.get("submission_prepare_request_sha256"):
        record["submission_prepare_request_sha256"] = previous["submission_prepare_request_sha256"]
    if action == "submit" and _completed_mlip_batch(result, context):
        fields = _mlip_request_fields(arguments)
        record["mlip_batch"] = {
            "request_sha256": _request_digest(fields),
            "request_fields": fields,
            "result_summary": deepcopy(result["result_summary"]),
        }
    elif previous.get("mlip_batch"):
        record["mlip_batch"] = deepcopy(previous["mlip_batch"])
    if previous.get("calculation_origin"):
        record["calculation_origin"] = deepcopy(previous["calculation_origin"])
    if result.get("lineage") or previous.get("lineage"):
        record["lineage"] = deepcopy(result.get("lineage") or previous["lineage"])
    record["calculation_id"] = _calculation_id(record)
    from chem_compute_ops.retained_collection import retain_vasp_collection

    retained = retain_vasp_collection(
        record,
        previous,
        action,
        result,
        project,
        execution_mode=arguments.get("execution_mode"),
    )
    if retained is not None:
        record["retained_vasp_collection"] = retained
    same_calculation = record["calculation_id"] == _calculation_id(previous)
    if (
        same_calculation
        and previous.get("scheduler_terminal_confirmed") is True
        and action
        in {
            "status",
            "reconcile",
            "record_ssh_fallback",
            "collect",
            "analyze",
            "assess",
            "monitor_registered",
            "monitor_registration_failed",
        }
    ):
        # A later read of the same scheduler allocation cannot revoke an
        # already confirmed terminal observation. A new submission changes
        # the calculation identity through its job id and may start fresh.
        record["scheduler_terminal_confirmed"] = True
    if action == "record_ssh_fallback":
        record["ssh_fallback_execution"] = deepcopy(result["ssh_fallback_execution"])
    elif same_calculation and previous.get("ssh_fallback_execution"):
        record["ssh_fallback_execution"] = previous["ssh_fallback_execution"]
    historical_job = result.get("job_identity") if action == "adopt" else None
    if historical_job is None and same_calculation:
        historical_job = previous.get("historical_job")
    if historical_job is not None:
        record["historical_job"] = historical_job
    background_monitor = _safe_background_monitor(result.get("background_monitor"))
    if background_monitor is None and same_calculation:
        background_monitor = _safe_background_monitor(previous.get("background_monitor"))
    if background_monitor is not None:
        record["background_monitor"] = background_monitor
    record["output_identity"] = safe_file_identity(
        result.get("output_identity")
        if "output_identity" in result
        else previous.get("output_identity")
        if same_calculation and action != "analyze"
        else {}
    )
    for key in ("output_origin", "parser_contract", "analysis_id"):
        record[key] = result.get(
            key, previous.get(key) if same_calculation and action != "analyze" else None
        )
    # Analysis inputs are separate from simulation inputs: importing a trajectory
    # cannot create or change the identity of a purported simulation.
    for key in ("analysis_input_identity", "parser_parameters"):
        value = result.get(
            key, previous.get(key, {}) if same_calculation and action != "analyze" else {}
        )
        record[key] = (
            safe_file_identity(value) if key == "analysis_input_identity" else deepcopy(value)
        )
    if (
        (
            action == "analyze"
            or (action == "status" and result.get("intermediate_observation") is True)
        )
        and result.get("output_identity")
        and result.get("parser_contract")
    ):
        binding = {
            "schema": "chem.compute.analysis-identity.v1",
            "project": record["project_root_sha256"],
            "task": record["task_id"],
            "calculation": record["calculation_id"],
            "outputs": record["output_identity"],
            **(
                {"analysis_inputs": record["analysis_input_identity"]}
                if record["analysis_input_identity"]
                else {}
            ),
            "origin": record["output_origin"],
            "parser": record["parser_contract"],
            "options": record["parser_parameters"],
        }
        record["analysis_id"] = (
            "analysis."
            + hashlib.sha256(
                json.dumps(binding, sort_keys=True, ensure_ascii=True, allow_nan=False).encode()
            ).hexdigest()
        )
    elif (
        action in {"collect", "analyze"} or "intermediate_observation_status" in result
    ) and "output_identity" in result:
        # Collected bytes without a successful parser cannot inherit an older analysis.
        record["analysis_id"] = None
    previous_stage = _canonical_task_stage(
        previous.get("lifecycle_stage") or _observed_task_stage(previous, {})
    )
    if same_calculation and _assessment_matches_record(record, previous.get("assessment")):
        record["assessment"] = deepcopy(previous.get("assessment"))
    else:
        record["assessment"] = None
    assessment = _assessment_summary(record)
    if assessment is not None:
        record["assessment"] = assessment
    persisted_assessment = record.get("assessment")
    record["qualification_ceiling"] = (
        persisted_assessment.get("qualification_ceiling")
        if isinstance(persisted_assessment, dict)
        and persisted_assessment.get("qualification_ceiling")
        in _AUTHORITY_QUALIFICATION_CEILINGS
        else "not_qualified"
    )
    record["scientific_qualification_passed"] = bool(
        persisted_assessment.get("scientific_qualification_passed")
        if isinstance(persisted_assessment, dict)
        else False
    )
    record["publication_ready"] = bool(
        persisted_assessment.get("publication_ready")
        if isinstance(persisted_assessment, dict)
        else False
    )
    stage = _observed_task_stage(record, result)
    if (
        same_calculation
        and (
            (
                stage in {"planned", "submitted", "running"}
                and previous_stage in {"completed", "failed", "timeout", "cancelled"}
                and previous.get("scheduler_terminal_confirmed") is True
            )
            or (
                stage in {"planned", "submitted", "running"}
                and _task_stage_rank(previous_stage) >= 0
                and _task_stage_rank(previous_stage) > _task_stage_rank(stage)
            )
            or previous_stage == "scientifically_qualified"
        )
    ):
        stage = previous_stage
    record["lifecycle_stage"] = stage
    if action == "supplement":
        record["supplements"] = {
            **previous.get("supplements", {}),
            record["event_id"]: {
                "recorded_at_ns": record["recorded_at_ns"],
                "note": result["note"],
                "evidence_refs": result.get("evidence_refs", []),
                "codex_thread_id": thread_id,
            },
        }
    _record_input_revision(record, previous, arguments.get("input_revision_reason"))
    meaningful = meaningful_task_change(previous, record, result)
    if action in {"status", "reconcile"}:
        record["last_queried_at_ns"] = time.time_ns()
        record["last_observation"] = deepcopy(result)
    else:
        record["operation_results"] = {
            **previous.get("operation_results", {}), action: deepcopy({
                key: value for key, value in result.items()
                if not key.startswith("_") and key not in {"task_card", "preparation_plan", "input_identity"}
            }),
        }
    if not meaningful:
        for key in ("event_id", "recorded_at_ns", "action"):
            record[key] = previous[key]
        if record.get("status") in {"block", "blocked", "denied"}:
            record["repeat_count"] = int(previous.get("repeat_count") or 1) + 1
            record["last_repeated_at_ns"] = time.time_ns()
    # The first database event is self-contained even when upgrading a legacy task.
    old = previous if (read_task_authority(arguments) or {}).get("payload", {}).get("record") else {}
    authority_receipt = _persist_task_authority(
        arguments, record, retain_history=meaningful,
        history_payload=task_event(record, old) if meaningful else None,
    )
    if authority_receipt.get("catalog_warning"):
        warnings = returned_result.get("warnings")
        if not isinstance(warnings, list):
            if isinstance(warnings, tuple):
                warnings = list(warnings)
            else:
                warnings = [] if warnings is None else [warnings]
            returned_result["warnings"] = warnings
        warnings.append(authority_receipt["catalog_warning"])
    return task_record_ref(record)


def hydrate_task(
    arguments: JsonDict, *, revise_unsubmitted: bool = False
) -> tuple[JsonDict, JsonDict | None]:
    record = latest_task(arguments)
    if not record:
        return {**arguments, "_project_preparation_plan": None}, None
    context = record.get("context", {})
    for key in IDENTITY_FIELDS:
        if (
            arguments.get(key) is not None
            and context.get(key) is not None
            and arguments[key] != context[key]
        ):
            if key == "remote_workdir" and revise_unsubmitted:
                directory, _ = task_directory(arguments)
                if (
                    record.get("job_ids") or record.get("submission_uncertain")
                    or (directory / "submit-reservation").exists()
                ):
                    raise ValueError("task_submission_requires_reconciliation")
                continue
            raise ValueError("task_context_conflict:" + key)
    if (
        context.get("expected_remote_hashes") is not None
        and "expected_remote_hashes" in arguments
        and arguments["expected_remote_hashes"] != context["expected_remote_hashes"]
    ):
        raise ValueError("task_context_conflict:expected_remote_hashes")
    if (
        context.get("expected_remote_hashes")
        and "remote_input_sources" in arguments
        and arguments["remote_input_sources"] != context.get("remote_input_sources")
    ):
        raise ValueError("task_context_conflict:remote_input_sources")
    hydrated = {
        **context,
        **arguments,
        "project_root": str(record.get("project_root") or arguments.get("project_root") or ""),
        "_project_preparation_plan": record.get("preparation_plan"),
    }
    if not arguments.get("job_ids") and not arguments.get("job_id"):
        hydrated["job_ids"] = record.get("job_ids", [])
        if len(hydrated["job_ids"]) == 1:
            hydrated["job_id"] = hydrated["job_ids"][0]
    return hydrated, record


def _submission_request_arguments(arguments: JsonDict) -> JsonDict:
    requested = dict(arguments)
    nested = arguments.get("submit_arguments")
    if isinstance(nested, dict):
        # Match the facade's nested overrides: resources/parameters replace the
        # top-level objects, with only explicit walltime aliases carried over.
        protected = {
            "engine", "project_root", "workdir", "manifest_path", "input_file", "structure_path",
            "campaign_root", "remote_root", "remote_workdir", "local_dir", "backend", "target",
            "task_family", "logical_task_id", "task_id", "request_id", "submission_locator",
            "submission_ref", "expected_remote_hashes", "remote_input_sources",
            "_project_preparation_plan", "project_lease_path", "lease_id", "authorization_ticket",
            "authorization_ticket_path", "execute",
        }
        requested.update({
            key: deepcopy(value) for key, value in nested.items()
            if key not in protected or (
                key not in requested
                and key not in {"project_root", "workdir", "backend", "task_id", "logical_task_id"}
            )
        })
        top_resources, nested_resources = arguments.get("resources"), nested.get("resources")
        if isinstance(top_resources, dict) and isinstance(nested_resources, dict):
            for key in ("walltime", "walltime_seconds", "walltime_minutes", "time_limit_minutes"):
                if key in top_resources and key not in nested_resources:
                    requested["resources"][key] = top_resources[key]
    return requested


def _request_digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _mlip_request_fields(arguments: JsonDict) -> JsonDict:
    request = _submission_request_arguments(arguments)
    keys = (*CONTEXT_FIELDS, "structures", "model", "weight_ref", "operation", "steps", "fmax", "task")
    return {key: _request_digest(request[key]) for key in keys if request.get(key) is not None}


def _completed_mlip_batch(result: JsonDict, context: JsonDict) -> bool:
    return bool(
        context.get("engine") == "ml"
        and result.get("mlip_batch_completed") is True
        and result.get("execution_performed") is True
        and result.get("status") in {"ok", "completed"}
        and not (result.get("blockers") or result.get("submission_uncertain"))
        and isinstance(result.get("result_summary"), dict)
        and result["result_summary"].get("manifest_path") == context.get("manifest_path")
    )


def _completed_local_mlip(result: JsonDict, context: JsonDict) -> bool:
    return bool(
        context.get("engine") == "ml" and result.get("source_mode") == "real.local"
        and result.get("execution_performed") is True
        and result.get("execution_completed") is True
        and result.get("status") in {"ok", "completed"}
        and not (result.get("blockers") or result.get("submission_uncertain"))
    )


def _submission_prepare_request_identity(arguments: JsonDict, record: JsonDict) -> str | None:
    requested = _submission_request_arguments(arguments)
    source = {
        key: requested[key]
        for key in (
            "input_bundle_arguments", "local_bundle_dir", "preflight_arguments",
            "candidate_source", "reviewed_slurm_script", "structure_path",
        )
        if requested.get(key) is not None
    }
    if not source:
        return None
    project = Path(record["project_root"])
    paths = []
    bundle_arguments = source.get("input_bundle_arguments") or {}
    bundle = source.get("local_bundle_dir") or bundle_arguments.get("workdir") or (
        record.get("preparation_plan") or {}
    ).get("local_bundle_dir") or record.get("prepared_local_bundle_dir")
    if bundle:
        paths.extend(Path(bundle) / name for name in _input_hashes(record))
    if source.get("structure_path"):
        paths.append(Path(source["structure_path"]))
    for options in (bundle_arguments, source.get("preflight_arguments") or {}):
        for key in ("poscar_path", "potcar_path", "structure_path"):
            if options.get(key):
                paths.append(Path(options[key]))
    files = {}
    try:
        for path in paths:
            path = path if path.is_absolute() else project / path
            if path.is_symlink():
                return None
            if path.is_file():
                with path.open("rb") as handle:
                    files[str(path)] = hashlib.file_digest(handle, "sha256").hexdigest()
            else:
                files[str(path)] = None
        encoded = json.dumps({"request": source, "files": files}, sort_keys=True, separators=(",", ":"))
    except (OSError, TypeError, ValueError):
        return None
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _same_submission_request(arguments: JsonDict, record: JsonDict) -> bool:
    """Reuse confirmed jobs only for the persisted input and execution request."""
    context = record.get("context") or {}
    requested = _submission_request_arguments(arguments)
    if any(requested.get(key) is not None for key in (
        "input_bundle_arguments", "local_bundle_dir", "preflight_arguments",
        "candidate_source", "reviewed_slurm_script", "structure_path",
    )):
        identity = _submission_prepare_request_identity(requested, record)
        if not identity or identity != record.get("submission_prepare_request_sha256"):
            return False
    for key in CONTEXT_FIELDS:
        if key in requested and requested[key] is not None and requested[key] != context.get(key):
            return False
    jobs = {str(job) for job in record.get("job_ids") or []}
    requested_jobs = requested.get("job_ids") or (
        [requested["job_id"]] if requested.get("job_id") else []
    )
    if requested_jobs and {str(job) for job in requested_jobs} != jobs:
        return False
    expected = requested.get("expected_input_identity")
    if expected is not None and safe_file_identity(expected) != safe_file_identity(
        _safe_input_identity(record)
    ):
        return False
    if requested.get("input_revision_reason"):
        return False
    workdir = Path(
        record.get("prepared_local_bundle_dir")
        or context.get("workdir") or Path(record["project_root"]) / record["task_id"]
    )
    for name, digest in _input_hashes(record).items():
        path = workdir / name
        if path.is_symlink():
            return False
        if path.exists():
            if not path.is_file():
                return False
            with path.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                    return False
    return True


def project_task_call(handler):
    @wraps(handler)
    def tracked(arguments):
        action = handler.__name__.rsplit("_", 1)[-1]
        if arguments.get("task_id") and not arguments.get("project_root"):
            arguments = {**arguments, "project_root": os.environ.get("CHEM_COMPUTE_PROJECT_ROOT") or str(Path.cwd())}
        background_monitor_fields = (
            "background_monitor",
            "codex_thread_id",
            "monitor_max_seconds",
            "monitor_poll_seconds",
            "monitor_options",
        )
        background_monitor_options = {
            key: arguments[key] for key in background_monitor_fields if key in arguments
        }
        arguments = {
            key: value
            for key, value in arguments.items()
            if key not in background_monitor_fields and key != "_project_preparation_plan"
        }
        execute = arguments.get("execute") is True and arguments.get("dry_run") is not True

        def early_failure(error: Exception) -> JsonDict:
            from chem_compute_core.execution_mode import (
                active_execution_mode,
                configured_execution_mode,
                normalize_execution_mode,
            )

            try:
                mode = (
                    active_execution_mode()
                    or normalize_execution_mode(
                        arguments.get("execution_mode"), default=configured_execution_mode()
                    )
                ).value
            except ValueError:
                mode = configured_execution_mode().value
            cause = getattr(error, "__cause__", None)
            details = {
                "exception_type": type(error).__name__,
                "message": _safe_authority_text(str(error)),
            }
            if cause is not None:
                details["cause_type"] = type(cause).__name__
                sqlstate = getattr(cause, "sqlstate", None)
                if isinstance(sqlstate, str) and re.fullmatch(r"[0-9A-Z]{5}", sqlstate):
                    details["sqlstate"] = sqlstate
                # Report useful connection diagnostics without copying libpq's
                # arbitrary message, which can contain credentials or DSNs.
                message = str(cause).lower()
                details["reason"] = next(
                    (
                        label
                        for marker, label in (
                            ("authentication", "authentication_failed"),
                            ("connection refused", "connection_refused"),
                            ("timeout", "connection_timeout"),
                            ("timed out", "connection_timeout"),
                            ("ssl", "tls_failure"),
                            ("could not translate host", "host_resolution_failed"),
                        )
                        if marker in message
                    ),
                    "unclassified",
                )
            database_error = str(error) == "durable state database connect failed"
            if database_error:
                details.update(
                    stage="connect",
                    configuration_source="CHEM_COMPUTE_TASK_AUTHORITY_DSN",
                )
            return {
                "contract_version": "chem.mcp.project-facade.v1",
                "status": "blocked",
                "action": action,
                "project_root": arguments.get("project_root"),
                "task_id": arguments.get("task_id") or arguments.get("task"),
                "engine": str(arguments.get("engine") or "unknown"),
                "backend": arguments.get("backend"),
                "workdir": arguments.get("workdir") or arguments.get("remote_workdir"),
                "execution_mode": mode,
                "run_id": f"run.{mode}.{uuid.uuid4().hex[:16]}",
                "execution_allowed": False,
                "execute_requested": bool(arguments.get("execute") is True),
                "execution_performed": False,
                "quality_status": "not_evaluated",
                "scientific_warnings": [],
                "evidence_level": "none",
                "blockers": [str(error)],
                "details": {"task_authority_error": details},
                "next_step": (
                    "先恢复持久化状态服务。然后重试当前项目入口。"
                    if database_error
                    else "根据 task_authority_error 核对任务上下文。然后重试当前项目入口。"
                ),
                "side_effects_executed": False,
                "mutating_side_effects_executed": False,
                "can_promote_to_success": False,
                "source_mode": "preview" if not execute else "mcp.handler",
                "files_written": False,
                "scientific_qualification_passed": False,
                "claim_release_allowed": False,
            }

        def finish(call_arguments, result):
            if result.get("recording_error"):
                return {**result, "workbench_projection_error": "task_record_not_committed"}
            return _record_workbench_projection(
                call_arguments,
                action=action,
                result=result,
            )

        def blocked_projection(call_arguments, result, *, execution_mode=None):
            """Keep durable-wrapper short-circuits within the public facade contract."""
            mode_value = execution_mode
            if hasattr(mode_value, "value"):
                execution_mode = mode_value.value
            else:
                execution_mode = str(call_arguments.get("execution_mode") or "assist")
            project_root = call_arguments.get("project_root")
            task_id = call_arguments.get("task_id") or call_arguments.get("task")
            backend = call_arguments.get("backend")
            workdir = call_arguments.get("workdir") or call_arguments.get("remote_workdir")
            blockers = result.get("blockers")
            if not isinstance(blockers, list):
                blockers = ["project_operation_blocked"]
            return {
                "contract_version": "chem.mcp.project-facade.v1",
                "status": result.get("status", "blocked"),
                "action": action,
                "project_root": project_root,
                "task_id": task_id,
                "engine": str(call_arguments.get("engine") or "unknown"),
                "backend": backend,
                "workdir": workdir,
                "execution_mode": execution_mode,
                "run_id": f"run.{execution_mode}.blocked.{uuid.uuid4().hex[:16]}",
                "execution_allowed": False,
                "execute_requested": call_arguments.get("execute") is True,
                "execution_performed": False,
                "files_written": False,
                "quality_status": "not_evaluated",
                "scientific_warnings": [],
                "evidence_level": "none",
                "blockers": [str(value) for value in blockers],
                "next_step": (
                    "沿用已确认的作业编号，等待监控事件或按需查看状态。"  # noqa: RUF001
                    if result.get("status") == "already_running"
                    else "提交结果尚未确认，先对账，不要重复提交。"  # noqa: RUF001
                    if result.get("status") == "uncertain"
                    else "先处理阻塞原因, 再重复当前项目入口。"
                ),
                "details": {
                    "task_card": result.get("task_card"),
                    "job_ids": result.get("job_ids") or [],
                },
                "side_effects_executed": False,
                "mutating_side_effects_executed": False,
                "can_promote_to_success": False,
                **{
                    key: value
                    for key, value in result.items()
                    if key not in {"status", "blockers"}
                },
            }

        if action == "prepare" and (
            not arguments.get("project_root") or not arguments.get("task_id")
        ):
            return handler(arguments)
        try:
            from chem_compute_core.execution_mode import (
                ExecutionMode,
                active_execution_mode,
                configured_execution_mode,
                normalize_execution_mode,
            )

            mode = active_execution_mode() or normalize_execution_mode(
                arguments.get("execution_mode"), default=configured_execution_mode()
            )
            # Daily previews can reuse local pins without connecting to a configured remote store.
            offline_preview = (
                action in {"prepare", "submit"}
                and not execute
                and mode is not ExecutionMode.CONTROLLED
                and _task_authority_dsn()
            )
            if offline_preview:
                hydrated, record = dict(arguments), None
            elif action == "prepare" and _safe_authority_text(arguments.get("input_revision_reason")):
                hydrated, record = hydrate_task(arguments, revise_unsubmitted=True)
            else:
                hydrated, record = hydrate_task(arguments)
        except AuthorizationTicketRootPolicyError as exc:
            if exc.code == "evidence_root_not_configured":
                return finish(arguments, handler(arguments))
            return finish(arguments, {"status": "blocked", "blockers": [exc.code]})
        except (ValueError, OSError) as exc:
            return finish(arguments, early_failure(exc))
        if hydrated.get("backend") == "local" and action in {"analyze", "collect"}:
            hydrated.pop("remote_workdir", None)
        if action == "submit" and execute and record and record.get("mlip_batch"):
            batch = record["mlip_batch"]
            supplied = _mlip_request_fields(arguments)
            same_request = all(batch["request_fields"].get(key) == value for key, value in supplied.items())
            card = task_recovery_card(record)
            return finish(hydrated, blocked_projection(hydrated, {
                "status": card["stage"] if same_request else "blocked",
                "blockers": [] if same_request else ["completed_mlip_batch_request_changed"],
                "submission_reused": same_request,
                "retry_permitted": False,
                "next_action": card["next_action"] if same_request else "new_task",
                "task_card": card,
                **({"result_summary": batch["result_summary"]} if same_request else {}),
                "calculation_id": _calculation_id(record),
            }, execution_mode=mode))
        if (
            action in {"prepare", "submit"}
            and execute
            and record
            and (record.get("job_ids") or record.get("submission_uncertain"))
        ):
            if (
                action == "submit"
                and record.get("job_ids")
                and not record.get("submission_uncertain")
                and _same_submission_request(arguments, record)
            ):
                jobs = [str(job) for job in record["job_ids"]]
                card = task_recovery_card(record)
                reused_status = (
                    card["stage"] if record.get("scheduler_terminal_confirmed") else "already_running"
                )
                return finish(
                    hydrated,
                    blocked_projection(
                        hydrated,
                        {
                            "status": reused_status,
                            "job_id": jobs[0],
                            "job_ids": jobs,
                            "blockers": [],
                            "submission_reused": True,
                            "submission_uncertain": False,
                            "scheduler_terminal_confirmed": record.get("scheduler_terminal_confirmed", False),
                            "retry_permitted": False,
                            "task_card": card,
                            "input_identity": _safe_input_identity(record),
                            "calculation_id": _calculation_id(record),
                            "background_monitor": record.get("background_monitor"),
                            "next_action": card["next_action"],
                        },
                        execution_mode=mode,
                    ),
                )
            return finish(
                hydrated,
                blocked_projection(
                    hydrated,
                    {
                        "status": "uncertain" if record.get("submission_uncertain") else "blocked",
                        "blockers": ["task_submission_requires_reconciliation"],
                        "job_ids": record.get("job_ids", []),
                        "retry_permitted": False,
                        "next_action": "reconcile",
                        "submission_uncertain": bool(record.get("submission_uncertain")),
                        "task_card": {**task_recovery_card(record), "next_action": "reconcile"},
                    },
                    execution_mode=mode,
                ),
            )
        if hydrated.get("project_root") and hydrated.get("task_id") and action in {"prepare", "submit"}:
            try:
                from chem_compute_ops.project_layout import bind_project_paths

                if not (record and record.get("job_ids") and not execute):
                    hydrated = bind_project_paths(
                        hydrated, action=action, record=record, persist=execute,
                        read_authority=not offline_preview,
                    )
            except (ValueError, OSError) as exc:
                return finish(hydrated, early_failure(exc))
        if action == "submit" and execute:
            directory, _project = task_directory(hydrated)
            directory.mkdir(parents=True, exist_ok=True)
            reservation = directory / "submit-reservation"
            try:
                with reservation.open("x", encoding="utf-8") as handle:
                    handle.write("Submission reserved; reconcile before any retry.\n")
            except FileExistsError:
                return finish(
                    hydrated,
                    blocked_projection(
                        hydrated,
                        {
                            "status": "uncertain",
                            "blockers": ["task_submission_requires_reconciliation"],
                            "retry_permitted": False,
                            "next_action": "reconcile",
                            "submission_uncertain": True,
                        },
                        execution_mode=mode,
                    ),
                )
            try:
                save_task_event(
                    hydrated,
                    action="submit_intent",
                    result={"status": "started", "submission_uncertain": True},
                    expected_record=record or {},
                )
            except ValueError as exc:
                if str(exc) == "task_context_changed_during_operation":
                    reservation.unlink(missing_ok=True)
                    return finish(hydrated, early_failure(exc))
                raise
        try:
            result = handler(hydrated)
        except Exception:
            finish(
                hydrated,
                {"status": "blocked", "blockers": ["project_operation_interrupted"]},
            )
            raise
        # Only our exact committed event may supply the calculation binding.
        # Engine output or a later concurrent latest-task record is not that event.
        result.pop("calculation_id", None)
        retained_pin = result.pop("_retained_vasp_collection_pin", None)
        if execute:
            if action == "submit" and (
                _completed_mlip_batch(result, _submission_request_arguments(hydrated))
                or _completed_local_mlip(result, _submission_request_arguments(hydrated))
            ):
                result["status"] = "completed"
            outcome = dict(result)
            if retained_pin is not None:
                outcome["_retained_vasp_collection_pin"] = retained_pin
            if (
                action == "analyze" or "intermediate_observation_status" in result
            ) and not result.get("output_identity"):
                # This attempt did not bind parsed bytes; do not label it with a
                # prior successful parser's identity, even within the same run.
                outcome.update(output_identity={}, output_origin=None, parser_contract=None)
            if action == "submit":
                submission = (result.get("details") or {}).get("submission") or {}
                if submission.get("input_identity"):
                    outcome["input_identity"] = submission["input_identity"]
                outcome["submission_uncertain"] = bool(
                    result.get("submission_uncertain")
                    or result.get("status") == "uncertain"
                    or (submission.get("submission_attempted") and not result.get("job_id"))
                )
                if (
                    not result.get("job_id")
                    and not outcome["submission_uncertain"]
                    and str(result.get("status", "")).lower() in {"block", "blocked", "denied"}
                ):
                    reservation.unlink(missing_ok=True)
            try:
                reference = save_task_event(
                    hydrated,
                    action=action,
                    result=outcome,
                    expected_record=(record or {})
                    if action in {"prepare", "status", "collect", "analyze", "assess"}
                    else None,
                )
                result.update(task_record_receipt(reference))
                saved = read_task_record(reference, hydrated)
                result["task_id"] = saved["task_id"]
                result["calculation_id"] = _calculation_id(saved)
                if action != "prepare" or not result.get("input_identity"):
                    result["input_identity"] = _safe_input_identity(saved)
                result["task_card"] = task_recovery_card(saved)
                for key in (
                    "output_identity",
                    "output_origin",
                    "parser_contract",
                    "analysis_id",
                    "assessment",
                    "analysis_input_identity",
                    "parser_parameters",
                    "scientific_qualification_passed",
                    "publication_ready",
                ):
                    result[key] = saved.get(key)
                result["event_id"] = saved.get("event_id")
                result["task_event_recorded_at_ns"] = saved["recorded_at_ns"]
                if action == "submit" and (saved.get("mlip_batch") or _completed_local_mlip(
                    result, _submission_request_arguments(hydrated)
                )):
                    reservation.unlink(missing_ok=True)
            except (ValueError, OSError) as exc:
                result["recording_error"] = str(exc)
                result["retry_permitted"] = False
                if retained_pin is not None:
                    result.update(
                        status="blocked",
                        execution_allowed=False,
                        output_identity={},
                        output_origin=None,
                        parser_contract=None,
                        analysis_id=None,
                    )
                    result["blockers"] = [*(result.get("blockers") or []), str(exc)]
            if action == "submit" and (result.get("task_record_ref") or result.get("task_record_path")) and not result.get(
                "recording_error"
            ):
                monitor_arguments = {
                    **_submission_request_arguments(hydrated),
                    **background_monitor_options,
                    **{key: result[key] for key in ("task_record_ref", "task_record_path") if key in result},
                }
                try:
                    native_plan = hydrated.get("_project_preparation_plan") or {}
                    if native_plan.get("engine_adapter_version") and background_monitor_options.get("background_monitor") is not True:
                        monitored = _no_monitor(monitor_arguments, result)
                    else:
                        monitored = task_integrations().register_monitor(monitor_arguments, result)
                    if isinstance(monitored, dict):
                        if "background_monitor" in monitored:
                            result = monitored
                        else:
                            result["background_monitor"] = monitored
                    monitor_state = result.get("background_monitor")
                    monitor_status = (
                        monitor_state.get("status") if isinstance(monitor_state, dict) else None
                    )
                    monitor_started = result.get("submit_executed") is True or result.get(
                        "submission_performed"
                    ) is True
                    if (
                        monitor_started
                        and monitor_status
                        in {
                            "registered",
                            "started",
                            "already_registered",
                            "failed",
                            "skipped",
                        }
                        and (
                            monitor_status in {"failed", "skipped"}
                            or monitor_state.get("monitor_id")
                        )
                    ):
                        record_field = "task_record_ref" if result.get("task_record_ref") else "task_record_path"
                        submission_record_path = str(result[record_field])
                        current = latest_task(hydrated)
                        submitted_jobs = result.get("job_ids") or (
                            [str(result["job_id"])] if result.get("job_id") else []
                        )
                        if (
                            current is None
                            or current.get("calculation_id") != result.get("calculation_id")
                            or {str(value) for value in current.get("job_ids") or []}
                            != {str(value) for value in submitted_jobs}
                        ):
                            result["background_monitor_recording"] = {
                                "status": "skipped",
                                "reason": "task_context_changed_after_submit",
                            }
                        else:
                            monitor_event_result = {
                                "status": current.get("status", result.get("status")),
                                "job_ids": current.get("job_ids") or submitted_jobs,
                                "scheduler_terminal_confirmed": current.get(
                                    "scheduler_terminal_confirmed", False
                                ),
                                "submission_uncertain": current.get("submission_uncertain", False),
                                "input_identity": current.get("input_identity") or {},
                                "background_monitor": monitor_state,
                            }
                            try:
                                result["submission_" + record_field] = submission_record_path
                                result[record_field] = save_task_event(
                                    monitor_arguments,
                                    action=(
                                        "monitor_registered"
                                        if monitor_status
                                        in {"registered", "started", "already_registered"}
                                        else "monitor_registration_" + str(monitor_status)
                                    ),
                                    result=monitor_event_result,
                                    expected_record=current,
                                    expected_event_id=current.get("event_id"),
                                )
                                result["background_monitor_recording"] = {"status": "saved"}
                            except (ValueError, OSError) as exc:
                                result[record_field] = submission_record_path
                                result["background_monitor_recording"] = {
                                    "status": "failed",
                                    "reason": str(exc),
                                }
                except Exception as exc:
                    result["background_monitor"] = {
                        "status": "failed",
                        "reason": f"registration_error:{type(exc).__name__}",
                    }
        if record:
            result["context_restored"] = True
        if execute and result.get("task_record_ref"):
            try:
                from chem_compute_ops.project_layout import update_overview

                update_overview(hydrated)
            except (ValueError, OSError) as exc:
                result["overview_update_error"] = type(exc).__name__ + ":" + str(exc)
        return finish(hydrated, result)

    return tracked


def _record_workbench_projection(arguments: JsonDict, *, action: str, result: JsonDict) -> JsonDict:
    output = dict(result)
    project_root = arguments.get("project_root")
    task_id = arguments.get("task_id") or arguments.get("task")
    engine = arguments.get("engine")
    if not all(
        isinstance(value, str) and value.strip() for value in (project_root, task_id, engine)
    ):
        return output
    try:
        from chem_compute_ops.workbench_projection import record_project_operation_result

        projection_result = dict(output)
        if type(output.get("task_event_recorded_at_ns")) is int:
            authority = read_task_authority(arguments)
            latest = authority["payload"] if authority else {}
            if latest.get("event_recorded_at_ns", 0) > output["task_event_recorded_at_ns"]:
                projection_result.update(
                    current_calculation_id=latest.get("calculation_id"),
                    current_event_recorded_at_ns=latest["event_recorded_at_ns"],
                    current_status=latest.get("status"),
                )
        record_project_operation_result(
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            action=action,
            result=projection_result,
        )
    except Exception as exc:
        error = str(exc)
        output["workbench_projection_error"] = (
            error if re.fullmatch(r"[a-z0-9_]+", error) else "projection_write_failed"
        )
    else:
        output["workbench_projection_updated"] = True
    return output


def project_task_tools(executor, *, facade=None):
    from chem_compute_core.file_output import write_new_bytes
    from chem_compute_core.runtime_support import ToolSpec, object_schema, quote_linux

    from chem_compute_ops.project_authorization import (
        authorization_record_execution,
        issue_project_operation_ticket,
        project_authorization_scope,
        record_project_execution,
        validate_authorization_ticket_scope,
        validate_project_lease_scope,
    )

    def blocked(code):
        return {"status": "blocked", "blockers": [code], "retry_permitted": False}

    def missing_task(arguments, *, action):
        result = blocked("task_record_missing")
        fields = ["project_root", "task_id", "job_id", "target", "remote_root", "remote_workdir"]
        if all(arguments.get(key) for key in fields):
            result["next_action"] = {
                "tool": "chem_compute_project_adopt",
                "arguments": {
                    **{key: arguments[key] for key in fields},
                    **({"engine": arguments["engine"]} if arguments.get("engine") else {}),
                    "execute": True,
                },
            }
        else:
            result["next_action"] = {"tool": "chem_compute_project_adopt", "required_fields": fields}
        result["resume_tool"] = "chem_compute_project_" + action
        return result

    def historical_owner_guard(record):
        owner = (record.get("historical_job") or {}).get("owner")
        if not owner:
            return []
        return [
            f'test "$(id -un)" = {quote_linux(owner)} '
            '|| { echo HISTORICAL_JOB_OWNER_MISMATCH >&2; exit 65; }',
        ]

    def listing(arguments):
        if arguments.get("view") in {"layout", "organize"}:
            inventory, organize_project = task_integrations().layout_operations()

            if arguments["view"] == "layout":
                from chem_compute_ops.project_layout import (
                    LOCAL_DIRECTORIES,
                    REMOTE_DIRECTORIES,
                    layout_state,
                )

                _, _, current = layout_state(arguments, read_only=True)
                return {"status": "ok", "inventory": inventory(arguments["project_root"]),
                        "local_directories": list(LOCAL_DIRECTORIES), "remote_directories": list(REMOTE_DIRECTORIES),
                        "max_directory_depth": 3, "bindings": current.payload if current else {}}
            return organize_project(arguments, executor=executor)
        if arguments.get("view") == "compact":
            return compact_context(arguments)
        if arguments.get("record_ref"):
            if arguments["record_ref"].startswith("chem-file://"):
                from chem_compute_ops.task_record_migration import read_imported_document

                raw = read_imported_document(arguments, arguments["record_ref"])
                try:
                    document = json.loads(raw)
                except json.JSONDecodeError:
                    document = [json.loads(line) for line in raw.splitlines() if line.strip()]
                return {"status": "ok", "record_ref": arguments["record_ref"], "record": document}
            if not arguments["record_ref"].startswith("chem-task://"):
                return {
                    "status": "ok", "record_ref": arguments["record_ref"],
                    "record": read_task_record(arguments["record_ref"], arguments),
                }
            project = str(Path(configured_authorization_context(arguments)["project_root"]).resolve())
            task_id, _ = parse_task_record_ref(arguments["record_ref"], project)
            arguments = {**arguments, "task_id": task_id}
        summary = arguments.get("view") == "summary"
        if arguments.get("task_id"):
            record = (
                read_task_record(arguments["record_ref"], arguments)
                if arguments.get("record_ref") else latest_task(arguments)
            )
            if not record:
                return blocked("task_record_missing")
            if arguments.get("view") == "annotate":
                note = str(arguments.get("note") or "").strip()
                if not note:
                    return blocked("task_note_required")
                reference = save_task_event(arguments, action="supplement", result={
                    "status": record["status"], "note": note,
                    "evidence_refs": arguments.get("evidence_refs") or [],
                }, expected_record=record, expected_event_id=record["event_id"])
                return {"status": "recorded", "task_id": record["task_id"], **task_record_receipt(reference)}
            if arguments.get("view") == "export":
                path = Path(arguments.get("export_path") or "")
                if not path.is_absolute():
                    return blocked("task_export_absolute_path_required")
                write_new_bytes(path, json.dumps(record, ensure_ascii=False, indent=2).encode())
                return {"status": "exported", "task_id": record["task_id"], "task_record_path": str(path)}
            if arguments.get("view") == "history":
                events = _task_authority_store(arguments, read_only=True).read_history(
                    _task_authority_key(arguments)
                )
                legacy = _task_authority_store(arguments, read_only=True).read_scope(
                    "daily_task_legacy_event", entity_prefix=_task_authority_key(arguments).entity_id+":"
                )
                combined = {entry.payload["event_id"]: dict(entry.payload) for entry in [*events, *legacy]}
                ordered = sorted(combined.values(), key=lambda item: item.get("recorded_at_ns") or item.get("event_recorded_at_ns") or 0)
                return {
                    "status": "ok", "task_id": record["task_id"],
                    "task_record_ref": task_record_ref(record, current=True),
                    "events": ordered[-int(arguments.get("limit", 20)):],
                    "total": len(ordered),
                }
            from chem_compute_ops.task_record_migration import related_documents

            return {
                "status": "ok",
                "task_id": record["task_id"],
                "task_record_ref": task_record_ref(record, current=True),
                "task": record if arguments.get("view") == "full" else task_recovery_card(record),
                **({"related_records": related_documents(arguments)}
                   if arguments.get("view") == "full" else {}),
                "history_is_authorization": False,
            }
        context = configured_authorization_context(arguments)
        root = Path(context["evidence_root"]) / "daily-tasks"
        limit = min(int(arguments.get("limit", 20)), 100)
        if limit < 1:
            return blocked("limit_invalid")
        records = []
        if _task_authority_available(arguments):
            for entry in read_task_authority_scope(arguments, read_only=True):
                record = entry["payload"].get("record")
                if not isinstance(record, dict):
                    record = latest_task({**arguments, "task_id": entry["payload"]["task_id"]})
                if record:
                    records.append(record)
        seen = {record["task_id"] for record in records}
        if root.exists():
            for directory in root.iterdir():
                if len(records) >= 1000:
                    return blocked("task_index_scan_limit_exceeded")
                if directory.is_dir() and not directory.is_symlink() and directory.name not in seen:
                    record = latest_task({**arguments, "task_id": directory.name})
                    if record:
                        records.append(record)
        records.sort(key=lambda r: r["recorded_at_ns"], reverse=True)
        return {
            "status": "ok",
            "tasks": [task_recovery_card(record) if summary else record for record in records[:limit]],
            "total": len(records),
            "history_is_authorization": False,
        }

    def compact_context(arguments):
        session_id = arguments.get("session_id") or ""
        if not isinstance(session_id, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", session_id
        ):
            return {}
        with project_authorization_scope(arguments.get("project_root"), read_only=True):
            if not _task_authority_available(arguments):
                return {}
            records = read_task_authority_scope(arguments, read_only=True)
            bound = [
                entry["payload"]
                for entry in records
                if entry["payload"].get("codex_thread_id") == session_id
            ]
            bound.sort(key=lambda record: record["event_recorded_at_ns"], reverse=True)
            cards = []
            for entry in bound[:4]:
                record = latest_task({**arguments, "task_id": entry["task_id"]})
                if record is None or record.get("codex_thread_id") != session_id:
                    continue
                card = task_recovery_card(record)
                cards.append({
                    key: card[key]
                    for key in (
                        "task_id",
                        "stage",
                        "next_action",
                        "input_revision",
                        "input_identity",
                        "job_ids",
                    )
                })
        if not cards:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "Chem Compute 持久任务恢复 " + json.dumps(cards, ensure_ascii=False),
            }
        }

    def reconcile(arguments):
        arguments, record = hydrate_task(arguments)
        if not record:
            return missing_task(arguments, action="reconcile")
        workdir = str(arguments.get("remote_workdir") or "")
        if not workdir.startswith("/") or ".." in Path(workdir).parts:
            return blocked("remote_workdir_invalid")
        scheduler_workdir = record.get("context", {}).get("scheduler_workdir") or workdir
        array_index = record.get("context", {}).get("array_task_index")
        if array_index is not None and (type(array_index) is not int or not 0 <= array_index < 100):
            return blocked("array_task_index_invalid")
        lock_name = ".chem-compute-gromacs-submit.lock" if (
            (record.get("preparation_plan") or {}).get("engine_adapter_version") == "chem.compute.md.prepared-tpr.v1"
        ) else ".chem-compute-daily-submit.lock"
        lock_path = str(scheduler_workdir).rstrip("/") + "/" + lock_name + "/job-id"
        command = "\n".join(
            [
                "set -euo pipefail",
                *historical_owner_guard(record),
                f"path=$(readlink -f -- {quote_linux(workdir)})",
                'test -d "$path"',
                'printf "WORKDIR=%s\\n" "$path"',
                "lock_job=''",
                f"if test -f {quote_linux(lock_path)} && test ! -L {quote_linux(lock_path)}; then",
                f"lock_job=$(head -c 128 -- {quote_linux(lock_path)})",
                "lock_job=${lock_job%%;*}",
                "if [[ ! \"$lock_job\" =~ ^[0-9]+(_[0-9]+)?$ ]]; then lock_job=''; fi",
                *(
                    [f'if test -n "$lock_job"; then lock_job="${{lock_job}}_{array_index}"; fi']
                    if array_index is not None
                    else []
                ),
                'if test -n "$lock_job"; then printf "LOCK_JOB=%s\\n" "$lock_job"; fi; fi',
                'squeue --noheader --array --user="$(id -un)" --format="%i|%Z"',
            ]
        )
        indexed_jobs = [str(job) for job in record.get("job_ids", [])]
        historical_job = record.get("historical_job") or {}
        accounting_fields = "JobID%64,State,ExitCode"
        if historical_job:
            accounting_fields += ",User,WorkDir"
        if indexed_jobs and all(re.fullmatch(r"\d+(?:_\d+)?", job) for job in indexed_jobs):
            command += "\n" + "\n".join(
                [
                    f"if accounting=$(sacct -n -P -j {','.join(indexed_jobs)} --format={accounting_fields}); then",
                    "printf '%s\\n' \"$accounting\" | sed 's/^/ACCOUNT|/'",
                    "else echo ACCOUNTING_UNAVAILABLE; fi",
                ]
            )
        elif not indexed_jobs:
            command += '\nif test -n "$lock_job"; then\n' + "\n".join(
                [
                    'if accounting=$(sacct -n -P -j "$lock_job" --format=JobID%64,State,ExitCode); then',
                    "printf '%s\\n' \"$accounting\" | sed 's/^/ACCOUNT|/'",
                    "else echo ACCOUNTING_UNAVAILABLE; fi\nfi",
                ]
            )
        if arguments.get("execute") is not True:
            return {"status": "planned", "remote_command": command, "retry_permitted": False}
        execution = executor(
            target=arguments.get("target"),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=30,
            tool_id="squeue",
            side_effect_level="P3_remote_probe",
            expected_outputs=[],
        )
        matches = []
        accounting = {}
        queue_rows = []
        actual = None
        for line in str(execution.get("stdout") or "").splitlines():
            if line.startswith("WORKDIR="):
                actual = line.removeprefix("WORKDIR=")
            elif line.startswith("LOCK_JOB=") and not indexed_jobs:
                candidate = line.removeprefix("LOCK_JOB=")
                if re.fullmatch(r"\d+(?:_\d+)?", candidate) and (
                    array_index is None or candidate.endswith("_" + str(array_index))
                ):
                    indexed_jobs.append(candidate)
            elif line.startswith("ACCOUNT|"):
                fields = line.split("|")
                if len(fields) >= 4 and fields[1] in indexed_jobs:
                    if historical_job and fields[4:6] != [historical_job["owner"], scheduler_workdir]:
                        continue
                    accounting[fields[1]] = {"state": fields[2], "exit_code": fields[3]}
            elif "|" in line:
                queue_rows.append(line.split("|", 1))
        if execution.get("status") != "completed":
            reason = (
                "historical_job_owner_mismatch"
                if "HISTORICAL_JOB_OWNER_MISMATCH" in str(execution.get("stderr") or "")
                else "scheduler_reconciliation_failed"
            )
            return {**blocked(reason), "execution": execution}
        if actual != workdir:
            return {**blocked("scheduler_reconciliation_workdir_mismatch"), "execution": execution}
        for job, scheduler_path in queue_rows:
            if scheduler_path != scheduler_workdir or not re.fullmatch(r"\d+(?:_\d+)?", job):
                continue
            if indexed_jobs and job not in indexed_jobs:
                continue
            if not indexed_jobs and array_index is not None and not job.endswith(f"_{array_index}"):
                continue
            if not indexed_jobs and array_index is None and scheduler_workdir != workdir:
                continue
            matches.append(job)
        result = {
            "status": "observed",
            "execution": execution,
            "job_ids": indexed_jobs or matches,
            "matching_active_job_ids": matches,
            "accounting": accounting,
            "scheduler_terminal_confirmed": bool(indexed_jobs)
            and all(
                accounting.get(job, {}).get("state", "").split(" ", 1)[0]
                in {
                    "COMPLETED",
                    "FAILED",
                    "CANCELLED",
                    "TIMEOUT",
                    "NODE_FAIL",
                    "OUT_OF_MEMORY",
                    "PREEMPTED",
                    "BOOT_FAIL",
                    "DEADLINE",
                }
                for job in indexed_jobs
            ),
            "retry_permitted": False,
            "submission_uncertain": not bool(matches or indexed_jobs),
        }
        if matches or accounting or (indexed_jobs and not record.get("job_ids")):
            save_task_event(arguments, action="reconcile", result=result, expected_record=record)
        return result

    def cancel(arguments):
        arguments, record = hydrate_task(arguments)
        if not record:
            return missing_task(arguments, action="cancel")
        jobs = record.get("job_ids") or []
        requested = str(arguments.get("job_id") or (jobs[0] if len(jobs) == 1 else ""))
        if requested not in jobs or not re.fullmatch(r"\d+(?:_\d+)?", requested):
            return blocked("indexed_job_id_required")
        workdir = str(arguments.get("remote_workdir") or "")
        remote_root = str(arguments.get("remote_root") or "")
        scheduler_workdir = str(record.get("context", {}).get("scheduler_workdir") or workdir)
        if not workdir.startswith("/") or not remote_root.startswith("/") or workdir == remote_root:
            return blocked("remote_project_scope_required")
        command = "\n".join(
            [
                "set -euo pipefail",
                *historical_owner_guard(record),
                f"root=$(readlink -f -- {quote_linux(remote_root)})",
                f"path=$(readlink -f -- {quote_linux(workdir)})",
                'case "$path" in "$root"/*) ;; *) exit 64;; esac',
                f"scheduler_path=$(readlink -f -- {quote_linux(scheduler_workdir)})",
                'case "$scheduler_path" in "$root"/*) ;; *) exit 64;; esac',
                f"job={quote_linux(requested)}",
                'actual=$(squeue --noheader --array --jobs="$job" --format="%i|%u|%Z")',
                'test "$actual" = "$job|$(id -un)|$scheduler_path" || { echo JOB_OWNER_OR_WORKDIR_MISMATCH >&2; exit 65; }',
                'scancel --user="$(id -un)" -- "$job"',
            ]
        )
        if arguments.get("execute") is not True:
            return {
                "status": "planned",
                "job_id": requested,
                "remote_command": command,
                "side_effects_executed": False,
            }
        with project_authorization_scope(arguments.get("project_root")):
            remote_paths = list(dict.fromkeys([workdir, scheduler_workdir]))
            run_id = "cancel." + uuid.uuid4().hex
            project_lease = bool(
                arguments.get("project_lease_path") or arguments.get("lease_id")
            )
            if project_lease:
                checked = validate_project_lease_scope(
                    arguments,
                    target=arguments.get("target"),
                    engine=arguments["engine"],
                    operation="cancel",
                    remote_paths=remote_paths,
                    resources=arguments.get("resources"),
                )
                if checked.get("status") != "authorized":
                    return checked
                record_args = {
                    "project_lease_path": checked.get("lease_path"),
                    "lease_id": checked.get("lease_id"),
                    "target": arguments.get("target"),
                    "engine": arguments["engine"],
                    "operation": "cancel",
                    "action": "cancel_own_job",
                    "task_path": workdir,
                    "remote_paths": remote_paths,
                    "run_id": run_id,
                    "job_id": requested,
                }
                started = record_project_execution({**record_args, "event": "started"})
            else:
                ticket = issue_project_operation_ticket(
                    arguments,
                    action="cancel_own_job",
                    engine=arguments["engine"],
                    operation="cancel",
                    target=arguments.get("target"),
                    remote_paths=remote_paths,
                    command_candidates=["scancel"],
                )
                if ticket.get("status") != "authorized":
                    return ticket
                checked = validate_authorization_ticket_scope(
                    ticket_path=ticket["ticket_path"],
                    command_candidates=["cancel_own_job"],
                    target=arguments.get("target"),
                    remote_paths=remote_paths,
                )
                if checked.get("status") != "authorized":
                    return checked
                record_args = {
                    "ticket_path": ticket["ticket_path"],
                    "target": arguments.get("target"),
                    "run_id": run_id,
                    "command": "cancel_own_job",
                    "job_id": requested,
                }
                started = authorization_record_execution({**record_args, "status": "started"})
            if started.get("status") != "ok":
                return started
            execution = executor(
                target=arguments.get("target"),
                remote_command="bash -lc " + quote_linux(command),
                timeout_seconds=30,
                tool_id="scancel",
                side_effect_level="P5_remote_scheduler_write",
                expected_outputs=[],
            )
            result = {
                "status": "cancel_requested"
                if execution.get("status") == "completed"
                else "blocked",
                "job_id": requested,
                "execution": execution,
                "side_effects_executed": execution.get("status") == "completed",
                "scheduler_terminal_confirmed": False,
            }
            if result["status"] == "blocked":
                stderr = str(execution.get("stderr") or "")
                if "HISTORICAL_JOB_OWNER_MISMATCH" in stderr:
                    result["blockers"] = ["historical_job_owner_mismatch"]
                elif "JOB_OWNER_OR_WORKDIR_MISMATCH" in stderr:
                    result["blockers"] = ["job_identity_mismatch"]
            if project_lease:
                result["execution_record"] = record_project_execution(
                    {
                        **record_args,
                        "event": "completed" if result["status"] == "cancel_requested" else "failed",
                        "status": result["status"],
                        "result_summary": result["status"],
                    }
                )
            else:
                result["execution_record"] = authorization_record_execution(
                    {**record_args, "status": result["status"]}
                )
            save_task_event(arguments, action="cancel", result=result)
            return result

    def adjust_queue(arguments):
        arguments, record = hydrate_task(arguments)
        if not record:
            return missing_task(arguments, action="adjust_queue")
        context = record.get("context", {})
        target = context.get("target")
        engine = context.get("engine")
        workdir = context.get("remote_workdir") or ""
        scheduler_workdir = context.get("scheduler_workdir") or workdir
        remote_root = context.get("remote_root") or ""
        if not target or not engine or not all(
            path.startswith("/") for path in (remote_root, workdir, scheduler_workdir)
        ):
            return blocked("indexed_remote_task_scope_required")
        jobs = record.get("job_ids") or []
        job_id = str(arguments.get("job_id") or (jobs[0] if len(jobs) == 1 else ""))
        if job_id not in jobs or not re.fullmatch(r"[0-9]+(?:_[0-9]+)?", job_id):
            return blocked("indexed_job_id_required")

        priority = arguments.get("priority")
        nice = arguments.get("nice")
        partition = arguments.get("partition")
        if priority is None and nice is None and partition is None:
            return blocked("queue_setting_required")
        if priority is not None and nice is not None:
            return blocked("priority_and_nice_are_mutually_exclusive")
        if priority is not None and (type(priority) is not int or not 1 <= priority <= 4294967293):
            return blocked("invalid_slurm_priority")
        if nice is not None and (type(nice) is not int or not 0 <= nice <= 2147483645):
            return blocked("invalid_slurm_nice")
        if partition is not None and (
            not isinstance(partition, str)
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", partition)
        ):
            return blocked("invalid_slurm_partition")
        settings = {
            key: value
            for key, value in (("Priority", priority), ("Nice", nice), ("Partition", partition))
            if value is not None
        }
        update = " ".join(
            quote_linux(value)
            for value in [
                "scontrol",
                "update",
                f"JobId={job_id}",
                *(f"{key}={value}" for key, value in settings.items()),
            ]
        )
        result = {"status": "planned", "job_id": job_id, "settings": settings}
        if arguments.get("execute") is not True:
            return {**result, "side_effects_executed": False}

        command = "\n".join(
            [
                "set -euo pipefail",
                *historical_owner_guard(record),
                f"root=$(readlink -f -- {quote_linux(remote_root)})",
                f"path=$(readlink -f -- {quote_linux(workdir)})",
                'case "$path" in "$root"/*) ;; *) exit 64;; esac',
                f"scheduler_path=$(readlink -f -- {quote_linux(scheduler_workdir)})",
                'case "$scheduler_path" in "$root"/*) ;; *) exit 64;; esac',
                f"job={quote_linux(job_id)}",
                'actual=$(squeue --noheader --array --jobs="$job" --format="%i|%u|%Z|%T")',
                'test "$actual" = "$job|$(id -un)|$scheduler_path|PENDING" || '
                '{ echo JOB_NOT_PENDING_OR_IDENTITY_MISMATCH >&2; exit 65; }',
                update,
            ]
        )
        resources = dict(context.get("resources") or {})
        if partition is not None:
            resources["partition"] = partition
        operation = {
            **arguments,
            "action": "adjust_own_job_queue",
            "operation": "adjust_queue",
            "target": target,
            "engine": engine,
            "remote_paths": list(dict.fromkeys((workdir, scheduler_workdir))),
            "task_path": workdir,
            "resources": resources,
            "job_id": job_id,
            "run_id": "adjust_queue." + uuid.uuid4().hex,
        }
        with project_authorization_scope(arguments.get("project_root")):
            started = record_project_execution({**operation, "event": "started"})
            if started.get("status") != "ok":
                return started
            execution = executor(
                target=target,
                remote_command="bash -lc " + quote_linux(command),
                timeout_seconds=30,
                tool_id="scontrol",
                side_effect_level="P5_remote_scheduler_write",
                expected_outputs=[],
            )
            updated = execution.get("status") == "completed"
            result["status"] = "queue_update_accepted" if updated else "queue_update_unconfirmed"
            execution_record = record_project_execution(
                {
                    **operation,
                    "project_lease_path": started["authorization"]["lease_path"],
                    "lease_id": started["lease_id"],
                    "event": "completed" if updated else "failed",
                    "status": result["status"],
                    "result_summary": f"{result['status']} {json.dumps(settings, sort_keys=True)}",
                }
            )
        return {
            **result,
            "execution": execution,
            "execution_record": execution_record,
            "side_effects_executed": True if updated else None,
        }

    def recover(arguments):
        source, record = hydrate_task(arguments)
        if not record:
            return blocked("task_record_missing")
        from chem_compute_ops.project_layout import recovery_paths

        paths = recovery_paths(source, arguments)
        arguments = {**arguments, "new_remote_workdir": paths.get("remote_workdir"),
                     "_recovery_workdir": paths["workdir"]}
        if arguments.get("recovery_mode", "original") != "original":
            return task_integrations().recover_geometry(arguments, source, record, executor)
        new_id = str(arguments.get("new_task_id") or "")
        if new_id == record["task_id"]:
            return blocked("new_task_identity_required")
        # Validate task id and project before creating anything.
        _, project = task_directory({**source, "task_id": new_id})
        destination = Path(paths["workdir"])
        remote = str(arguments.get("new_remote_workdir") or "")
        old_remote = str(source.get("remote_workdir") or "")
        root = str(source.get("remote_root") or "")
        if source.get("backend", "remote") == "remote" and (
            not remote.startswith(root.rstrip("/") + "/")
            or not root.startswith("/")
            or ".." in Path(remote).parts
            or remote == old_remote
        ):
            return blocked("new_remote_workdir_in_project_required")
        plan = record.get("preparation_plan") or {}
        original = Path(
            plan.get("local_bundle_dir") or source.get("workdir") or project / record["task_id"]
        ).resolve()
        if not original.is_relative_to(project):
            return blocked("recovery_source_outside_project")
        names = list(record.get("input_identity") or {})
        inputs = []
        for name in names:
            if Path(name).name != name:
                continue
            path = original / name
            snapshot = record["input_identity"][name].get("snapshot_path")
            allowed_root = original
            if not path.exists() and snapshot:
                allowed_root = Path(configured_authorization_context(source)["evidence_root"])
                path = Path(snapshot)
            if path.is_symlink() or not path.resolve().is_relative_to(allowed_root):
                return blocked("recovery_input_symlink_forbidden")
            if path.is_file():
                if (
                    path.stat().st_size > 128_000_000
                    or sum(len(data) for _, data in inputs) + path.stat().st_size > 256_000_000
                ):
                    return blocked("recovery_input_copy_budget_exceeded")
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != record["input_identity"][name]["sha256"]:
                    return blocked("recovery_input_identity_changed")
                inputs.append((name, data))
            else:
                return blocked("recovery_original_input_missing:" + name)
        if not inputs:
            return blocked("recovery_original_inputs_missing")
        next_args = {
            **{
                key: source[key]
                for key in CONTEXT_FIELDS
                if key in source and key not in {"scheduler_workdir", "array_task_index",
                    "source_directory", "input_path", "input_paths", "local_bundle_dir"}
            },
            "project_root": str(project),
            "task_id": new_id,
            "workdir": str(destination),
            "local_bundle_dir": str(destination),
            "remote_workdir": remote,
            "logical_task_id": source.get("logical_task_id") or record["task_id"],
            "input_paths": [str(destination / name) for name, _ in inputs],
        }
        selected = Path(str(source.get("input_file") or "POSCAR")).name
        native_recovery = str(plan.get("engine_adapter_version") or "").startswith("chem.compute.")
        if selected in dict(inputs):
            next_args["input_file"] = selected
            if source.get("engine") != "vasp" or native_recovery:
                next_args["input_path"] = str(destination / selected)
        if source.get("engine") == "vasp" and native_recovery:
            next_args["source_directory"] = str(destination)
        for key in ("tpr_path", "manifest_path"):
            if source.get(key):
                next_args[key] = str(destination / Path(source[key]).name)
        recovered_identity = {name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                              for name, data in inputs}
        existing_child = latest_task(next_args)
        if existing_child:
            lineage = existing_child.get("lineage") or {}
            context = existing_child.get("context") or {}
            if (lineage.get("parent_calculation_id") != _calculation_id(record)
                or lineage.get("parent_task_id") != record["task_id"]
                or lineage.get("recovery_mode", "original") != "original"
                or context.get("workdir") != str(destination) or context.get("remote_workdir") != remote
                or _safe_input_identity(existing_child) != recovered_identity):
                return blocked("recovery_child_task_already_exists")
            if any((destination / name).is_symlink() or not (destination / name).is_file()
                   or (destination / name).read_bytes() != data for name, data in inputs):
                return blocked("recovery_destination_content_mismatch")
            # An identical retry returns the existing child without appending
            # an event or reverting a child that has since advanced.
            return {"status": "inputs_recovered", "task_id": new_id, "workdir": str(destination),
                    "remote_workdir": remote, "recovery_reused": True, "submission_performed": False,
                    **task_record_receipt(task_record_ref(existing_child))}
        if arguments.get("execute") is not True:
            return {
                "status": "planned",
                "new_workdir": str(destination),
                "new_remote_workdir": remote,
                "input_files": [name for name, _ in inputs],
                "submission_performed": False,
            }
        destination.mkdir(parents=True, exist_ok=True)
        for name, data in inputs:
            path = destination / name
            if path.exists():
                if path.is_symlink() or path.read_bytes() != data:
                    return blocked("recovery_destination_content_mismatch")
            else:
                write_new_bytes(path, data)
        receipt = save_task_event(
            next_args, action="recover_inputs", result={
                "status": "inputs_recovered", "job_ids": [],
                "input_identity": recovered_identity,
                "lineage": {"parent_task_id": record["task_id"],
                            "parent_calculation_id": _calculation_id(record),
                            "parent_input_revision": record.get("input_revision"),
                            "recovery_mode": "original", "parent_input_identity": record["input_identity"],
                            "reason": arguments.get("input_revision_reason") or "original_inputs"},
            }, expected_record={},
        )
        return {
            "status": "inputs_recovered",
            "task_id": new_id,
            "workdir": str(destination),
            "remote_workdir": remote,
            **task_record_receipt(receipt),
            "submission_performed": False,
            "message": "已在新目录恢复原始输入。提交时仍会重新检查许可、资源和远端输入。",
        }

    def rebuild_projection(arguments):
        project_root = arguments.get("project_root")
        if not isinstance(project_root, str) or not project_root.strip():
            return blocked("project_root_required")
        records = read_task_authority_scope(arguments, limit=int(arguments.get("limit", 1000)))
        from chem_compute_ops.workbench_projection import (
            rebuild_project_projection_from_authority,
        )

        path = rebuild_project_projection_from_authority(
            project_root=project_root,
            authority_records=records,
            title=str(arguments.get("title") or "科研工作区"),
        )
        return {
            "status": "ok",
            "projection_path": str(path),
            "authority_record_count": len(records),
            "authoritative_state": True,
            "projection_is_derived": True,
        }

    def guarded(handler):
        def call(arguments):
            try:
                return handler(arguments)
            except (ValueError, OSError, KeyError) as exc:
                return blocked(str(exc))

        return call

    common = {
        "project_root": {"type": "string"},
        "task_id": {"type": "string"},
        "execute": {"type": "boolean"},
        "job_id": {"type": "string"},
        "project_lease_path": {"type": "string"},
        "lease_id": {"type": "string"},
        "engine": {"type": "string"},
        "backend": {"type": "string"},
        "target": {"type": "string"},
        "remote_root": {"type": "string"},
        "remote_workdir": {"type": "string"},
    }
    return [
        *task_integrations().engine_tools(executor, facade=facade),
        ToolSpec(
            "chem_compute_project_tasks",
            "Read a short continuation for a named task, list recent project tasks, or restore tasks in a Codex compact hook.",
            object_schema(
                {
                    "project_root": {"type": "string"},
                    "task_id": {"type": "string", "minLength": 1},
                    "record_ref": {"type": "string"},
                    "view": {"type": "string", "enum": ["summary", "full", "history", "compact", "annotate", "export", "layout", "organize"]},
                    "execute": {"type": "boolean", "default": False},
                    "layout_moves": {"type": "array", "items": {"type": "object", "properties": {
                        "source": {"type": "string"}, "destination": {"type": "string"},
                        "reason": {"type": "string", "minLength": 1}, "archive": {"type": "boolean"},
                    }, "required": ["source", "destination", "reason"], "additionalProperties": False}},
                    "legacy_record_paths": {"type": "array", "items": {"type": "string"}},
                    "reference_files": {"type": "array", "items": {"type": "string"}, "description": "Current manifests/links to rebind. Original text is retained in the migration record; historical evidence is unchanged."},
                    "retained_root_files": {"type": "array", "items": {"type": "string", "minLength": 1}, "description": "Necessary root files kept in place and reported as a layout exception."},
                    "retained_directories": {"type": "array", "items": {"type": "string", "minLength": 1}, "description": "Historical or required directories kept in place and reported separately from data access."},
                    "remote_layout_moves": {"type": "array", "items": {"type": "object", "properties": {
                        "source": {"type": "string"}, "destination": {"type": "string"},
                        "reason": {"type": "string", "minLength": 1},
                    }, "required": ["source", "destination", "reason"], "additionalProperties": False}},
                    "remote_root": {"type": "string"}, "target": {"type": "string"},
                    "engine": {"type": "string"}, "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "note": {"type": "string", "maxLength": 100000},
                    "evidence_refs": {"type": "array", "items": {"type": "string"}, "maxItems": 100},
                    "export_path": {"type": "string", "description": "Only for an explicitly requested export."},
                    "session_id": {
                        "type": "string", "maxLength": 128,
                        "description": "Exact Codex session identity used only by view=compact.",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                }
            ),
            guarded(listing),
        ),
        ToolSpec(
            "chem_compute_project_rebuild_projection",
            "Rebuild the derived workbench projection from current task authority; never executes a calculation.",
            object_schema(
                {
                    "project_root": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10000},
                    "title": {"type": "string"},
                },
                required=["project_root"],
            ),
            guarded(rebuild_projection),
        ),
        ToolSpec(
            "chem_compute_project_reconcile",
            "Inspect own queue and submit lock for an uncertain task; never resubmit.",
            object_schema(common, required=["task_id"]),
            guarded(reconcile),
        ),
        ToolSpec(
            "chem_compute_project_cancel",
            "Request cancellation of an indexed own job after current project lease, owner and exact workdir checks.",
            object_schema(common, required=["task_id"]),
            guarded(cancel),
        ),
        ToolSpec(
            "chem_compute_project_adjust_queue",
            "Set priority, nice, or partition on an indexed pending Slurm job owned by the project user.",
            object_schema(
                {
                    **common,
                    "priority": {"type": "integer", "minimum": 1, "maximum": 4294967293},
                    "nice": {"type": "integer", "minimum": 0, "maximum": 2147483645},
                    "partition": {"type": "string"},
                },
                required=["task_id"],
            ),
            guarded(adjust_queue),
        ),
        ToolSpec(
            "chem_compute_project_recover",
            "Recover hash-verified original inputs or collected final geometry into a new task; never submits or overwrites.",
            object_schema(
                {
                    **common,
                    "new_task_id": {"type": "string"},
                    "new_remote_workdir": {"type": "string"},
                    "recovery_mode": {
                        "type": "string",
                        "enum": ["original", "final_geometry", "electronic"],
                    },
                    "electronic_restart_mode": {
                        "type": "string",
                        "enum": ["wavefunction", "charge", "wavefunction_and_charge"],
                    },
                    "parameter_reasons": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": "Explicit reasons for selected INCAR settings in electronic recovery.",
                    },
                    "vasp_version": {"type": "string"},
                },
                required=["task_id", "new_task_id"],
            ),
            guarded(recover),
        ),
    ]
