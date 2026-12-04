"""Small durable daily-task context; history never grants execution authority."""

from __future__ import annotations

import base64
import binascii
import hashlib
import heapq
import json
import os
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from chem_compute_core.runtime_support import JsonDict

from chem_compute_ops.output_identity import safe_file_identity
from chem_compute_ops.project_authorization import (
    assert_no_reparse_path,
    configured_authorization_context,
)
from chem_compute_ops.task_record_storage import (
    EVENT_SCHEMA,
    apply_record_changes,
    parse_task_record_ref,
)


def _no_thread_identity() -> Any:
    return None


def _no_monitor(arguments: dict[str, Any], result: dict[str, Any]) -> Any:
    return {"status": "skipped", "reason": "independent_service_owns_monitoring"}


def _no_engine_tools(executor: Any, *, facade: Any=None) -> Any:
    return []


def _no_layout_operations() -> None:
    raise ValueError("project_layout_migration_not_configured")


def _no_geometry_recovery(arguments: dict[str, Any], source: Any, record: Any, executor: Any) -> Any:
    return {"status": "blocked", "blockers": ["geometry_recovery_adapter_not_configured"]}


@dataclass(frozen=True)
class TaskIntegrations:
    """Optional host integrations; ordinary services have no Codex dependency."""

    thread_identity: Callable[[], Any] = _no_thread_identity
    register_monitor: Callable[[dict[str, Any], dict[str, Any]], Any] = _no_monitor
    engine_tools: Callable[..., Any] = _no_engine_tools
    layout_operations: Callable[[], Any] = _no_layout_operations
    recover_geometry: Callable[[dict[str, Any], Any, Any, Any], Any] = _no_geometry_recovery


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
def task_integrations_scope(integrations: TaskIntegrations | None = None) -> Iterator[None]:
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
    "adsorption_scientific_policy",
    "adsorption_scientific_review",
    "xy_centering_policy",
    "xy_centering_reference",
    "xy_centering_anchor_indices",
    "adsorbate_indices",
    "slab_indices",
    "fixed_layer_indices",
    "adsorbate_bond_pairs",
    "selective_dynamics_policy",
    "require_selective_dynamics",
    "min_adsorbate_height",
    "min_adsorbate_slab_distance",
    "min_lateral_image_distance",
    "min_vacuum_thickness",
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
    "description": "Short local task purpose and stop conditions. Save full research goals in ResearchPlanStore first; link tasks by objective_ref/branch_ref/research_question_ref.",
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


def _safe_task_intent(value: object, *, legacy: bool = False) -> JsonDict:
    oversized = isinstance(value, dict) and isinstance(value.get("goal"), str) and len(value["goal"]) > _AUTHORITY_MAX_TEXT_LENGTH
    if oversized and not legacy:
        raise ValueError("task_intent_goal_too_long_use_research_objective")
    if not isinstance(value, dict) or not (goal := value["goal"] if oversized else _safe_authority_text(value.get("goal"))):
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


def research_references(record: JsonDict) -> JsonDict:
    from chem_compute_ops.research_plan_store import research_binding

    return research_binding(record)


def validate_research_references(arguments: JsonDict, previous: JsonDict) -> JsonDict:
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    refs = research_references(previous)
    for key in ("objective_ref", "branch_ref", "research_question_ref"):
        if key in arguments:
            if refs.get(key) and arguments[key] != refs[key]:
                raise ValueError("task_research_reference_conflict:" + key)
            refs[key] = arguments[key]
    if not any(refs.get(key) for key in ("objective_ref", "branch_ref", "research_question_ref")):
        return {"objective_binding": "legacy_unbound"}
    if not all(isinstance(refs.get(key), str) and refs[key] for key in ("objective_ref", "branch_ref", "research_question_ref")):
        raise ValueError("task_research_references_incomplete")
    objective = ResearchPlanStore(configured_authorization_context(arguments)["project_root"]).read_objective(refs["objective_ref"])
    state = (objective or {}).get("branch_states", {}).get(refs["branch_ref"])
    if state is None or state["research_question_ref"] != refs["research_question_ref"]:
        raise ValueError("research_branch_reference_mismatch")
    return {**refs, "objective_binding": "bound"}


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
            return str(status)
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
    intent = _safe_task_intent(record.get("task_intent"), legacy=True)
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
        **research_references(record),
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


def _safe_failure_diagnosis(value: object, *, job_ids: Sequence[object]) -> JsonDict:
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
    identity: JsonDict = {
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


def _task_authority_store(arguments: JsonDict, *, read_only: bool = False) -> Any:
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


def _task_authority_key(arguments: JsonDict) -> Any:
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
    raw_context = record.get("context")
    context = raw_context if isinstance(raw_context, dict) else {}
    identity = _safe_input_identity(record)
    job_ids = record.get("job_ids")
    if not isinstance(job_ids, list):
        job_ids = []
    safe_job_ids = [str(value)[:256] for value in job_ids if isinstance(value, (str, int))]
    payload = {
        **research_references(record),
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


def read_task_authority_page(
    arguments: JsonDict, *, limit: int = 20, codex_thread_id: str | None = None
) -> JsonDict:
    """Read one project/engine page without materializing the full task history."""
    prefix = _task_authority_key({**arguments, "task_id": "page"}).entity_id.rsplit(":", 1)[0] + ":"
    engine = arguments.get("engine") or None
    before = None
    cursor = arguments.get("cursor")
    if cursor:
        try:
            if not isinstance(cursor, str) or len(cursor) > 2048:
                raise ValueError
            decoded = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
            if (decoded["v"] != 1 or decoded["project"] != prefix or decoded["engine"] != engine
                    or decoded.get("codex_thread_id") != codex_thread_id):
                raise ValueError
            if not decoded["entity_id"].startswith(prefix):
                raise ValueError
            before = (decoded["recorded_at"], decoded["entity_id"])
        except (ValueError, KeyError, TypeError, AttributeError, binascii.Error) as exc:
            raise ValueError("task_cursor_invalid_or_scope_mismatch") from exc
    records, total = _task_authority_store(arguments, read_only=True).read_scope_recent_page(
        TASK_AUTHORITY_SCOPE, entity_prefix=prefix,
        payload_equals={**({"engine": engine} if engine else {}),
                        **({"codex_thread_id": codex_thread_id} if codex_thread_id else {})},
        before=before, limit=limit + 1,
    )
    has_more = len(records) > limit
    page = records[:limit]
    next_cursor = None
    if has_more:
        last = page[-1]
        next_cursor = base64.urlsafe_b64encode(json.dumps({
            "v": 1, "project": prefix, "engine": engine, "codex_thread_id": codex_thread_id,
            "recorded_at": last.recorded_at.isoformat(), "entity_id": last.key.entity_id,
        }, sort_keys=True).encode()).decode()
    return {
        "entries": [{"payload": dict(record.payload)} for record in page],
        "total": total, "has_more": has_more, "next_cursor": next_cursor,
    }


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
            return {**deepcopy(full_record), **research_references(full_record)}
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
                # Older compact authority rows did not always retain the
                # external event file.  The durable authority history is the
                # existing migration source for those rows; reconstructing it
                # here keeps a status correction or SSH receipt attachable
                # without creating a second record store.
                reconstructed: JsonDict = {}
                for history in _task_authority_store(arguments, read_only=True).read_history(
                    _task_authority_key(arguments)
                ):
                    historical = history.payload
                    if isinstance(historical.get("record"), dict):
                        reconstructed = deepcopy(historical["record"])
                    elif historical.get("version") == EVENT_SCHEMA and isinstance(
                        historical.get("changes"), list
                    ):
                        reconstructed = apply_record_changes(
                            reconstructed, historical["changes"]
                        )
                    if reconstructed.get("event_id") == event_id:
                        break
                if reconstructed.get("event_id") == event_id:
                    record = _task_record_for_project(reconstructed, project)
                else:
                    raise ValueError("task_authority_event_missing")
            else:
                record = _read_task_record(path, project, expected_sha256=digest or None)
        if not digest and record.get("authority_schema"):
            raise ValueError("task_authority_event_integrity")
        if (
            record.get("event_id") != event_id
            or record.get("task_id") != directory.name
            or record.get("recorded_at_ns") != timestamp
        ):
            raise ValueError("task_authority_event_identity_invalid")
        return {**record, **research_references(record)}
    files = heapq.nlargest(1, directory.glob("*.json"))
    if not files:
        return None
    path = files[0]
    record = _read_task_record(path, project)
    if record.get("authority_schema"):
        raise ValueError("task_authority_write_incomplete")
    return {**record, **research_references(record)}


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
    from chem_compute_ops.project_task_events import _save_task_event_locked as save

    return save(arguments, action=action, result=result)


def hydrate_task(
    arguments: JsonDict, *, revise_unsubmitted: bool = False
) -> tuple[JsonDict, JsonDict | None]:
    record = latest_task(arguments)
    references = validate_research_references(arguments, record or {})
    arguments = {**arguments, **{key: value for key, value in references.items() if key != "objective_binding"}}
    if not record:
        return {**arguments, "_project_preparation_plan": None}, None
    context = record.get("context", {})
    saved_plan = record.get("preparation_plan") or {}
    scientific_context = {
        field: saved_plan.get(field, context.get(field))
        for field in ("adsorption_scientific_policy", "adsorption_scientific_review")
    }
    arguments = dict(arguments)
    for field, value in scientific_context.items():
        if value is not None and arguments.get(field) is None:
            arguments[field] = value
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
            "adsorption_scientific_policy", "adsorption_scientific_review",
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
    paths: list[Path] = []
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
    files: dict[str, str | None] = {}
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


def project_task_call(handler: Any, *, action_name: str | None = None) -> Any:
    """Compatibility boundary for the shared durable action wrapper."""
    from chem_compute_ops.project_task_tracking import project_task_call as track

    return track(handler, action_name=action_name)


def _record_workbench_projection(arguments: JsonDict, *, action: str, result: JsonDict) -> JsonDict:
    """Compatibility boundary for recovery and legacy projection callers."""
    from chem_compute_ops.project_task_tracking import _record_workbench_projection as record

    return record(arguments, action=action, result=result)





def project_task_tools(executor: Any, *, facade: Any=None) -> Any:
    """Compatibility import for callers that historically used the store module."""
    from chem_compute_ops.project_task_catalog import project_task_tools as catalog

    return catalog(executor, facade=facade)
