"""Single registration and restart reconstruction for existing task monitors."""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import monitor_storage
from chem_mcp_shared import JsonDict, remote_read_path_blocker
from monitor_notifications import NOTIFICATION_FIELDS, POLICY_VERSION, WAKEUP_EVENT_TYPES
from project_monitor_config import _monitor_directory, _validated_start
from project_monitor_process import _source_fingerprint, _spawn_worker, _worker_is_alive
from project_monitor_store import (
    _append_registry_event,
    _atomic_json,
    _file_lock,
    _read_state,
    _stored_json,
)
from project_monitor_values import (
    _SDK_MONITOR_THREAD,
    MONITOR_RESUME_VERSION,
    MONITOR_SCHEMA,
    RECOVERY_ACTIVE_STATES,
    _json_bytes,
    _recovering_status,
    _utc_now,
    current_sdk_monitor_thread,
)
from servers.authorization import configured_authorization_context


def recover_background_monitors(evidence_root: str | Path | None = None) -> JsonDict:
    """Scan persisted monitor states and restart active workers after MCP restart."""
    if evidence_root is None:
        try:
            evidence_root = configured_authorization_context({})["evidence_root"]
        except (KeyError, OSError, ValueError):
            return {"status": "skipped", "reason": "evidence_root_unavailable", "scanned": 0}
    evidence_path = Path(evidence_root).expanduser().resolve()
    roots: list[Path] = []
    direct_root = evidence_path / "background-monitors"
    if direct_root.is_dir() and not direct_root.is_symlink():
        roots.append(direct_root)
    projects_root = evidence_path / "projects"
    if projects_root.is_dir() and not projects_root.is_symlink():
        for project in sorted(projects_root.iterdir()):
            if not project.is_dir() or project.is_symlink():
                continue
            candidate = project / "background-monitors"
            if candidate.is_dir() and not candidate.is_symlink():
                roots.append(candidate)
    candidates = set(monitor_storage.registered_directories(evidence_path))
    for root in roots:
        candidates.update(root.iterdir())
        candidates.update(monitor_storage.registered_directories(root.parent))
    scanned = restarted = 0
    errors: list[str] = []
    seen: set[Path] = set()
    for directories in (sorted(candidates),):
        for directory in directories:
            if (
                directory in seen
                or not directory.is_dir()
                or directory.is_symlink()
                or _stored_json(directory / "state.json") is None
            ):
                continue
            seen.add(directory)
            try:
                state = _read_state(directory)
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                errors.append(f"{directory.name}:{type(exc).__name__}")
                continue
            scanned += 1
            if state.get("status") not in RECOVERY_ACTIVE_STATES:
                continue
            # Serialize recovery with an explicit operator-triggered recover
            # action and with another MCP process performing startup scanning.
            with _file_lock(directory / "recovery.lock"):
                alive = _worker_is_alive(directory)
                process_path = directory / "process.json"
                # A missing process record is the crash window between the
                # durable state write and _spawn_worker's PID receipt. During
                # startup recovery there cannot be a surviving worker to probe.
                if alive is not False and (
                    _stored_json(process_path) is not None or process_path.is_symlink()
                ):
                    continue
                try:
                    state = _read_state(directory)
                except (ValueError, OSError) as exc:
                    errors.append(f"{directory.name}:{type(exc).__name__}")
                    continue
                if state.get("status") not in RECOVERY_ACTIVE_STATES:
                    continue
                try:
                    state.update(
                        status=_recovering_status(state),
                        updated_at=_utc_now(),
                        recovery_count=int(state.get("recovery_count") or 0) + 1,
                    )
                    _atomic_json(directory / "state.json", state)
                    pid = _spawn_worker(directory)
                    _append_registry_event(directory, action="recovered", pid=pid)
                    restarted += 1
                except (OSError, ValueError) as exc:
                    errors.append(f"{directory.name}:worker_restart:{type(exc).__name__}")
                    state.update(
                        status="failed",
                        error=f"worker_restart_failed:{type(exc).__name__}",
                        updated_at=_utc_now(),
                    )
                    _atomic_json(directory / "state.json", state)
    result: JsonDict = {"status": "ok" if not errors else "partial", "scanned": scanned, "restarted": restarted}
    if errors:
        result["errors"] = errors
    return result


def _start(arguments: JsonDict) -> JsonDict:
    settings = _validated_start(arguments)
    project_root = str(Path(arguments["project_root"]).resolve())
    registered_submission = arguments.get("_submission_followup") is True
    if registered_submission:
        settings["submission_followup"] = True
    deduplicate = registered_submission or settings["monitor_kind"] == "slurm"
    if deduplicate:
        identity = {
            "project_root": project_root,
            "target": settings["target"],
            "job_ids": sorted(settings["job_ids"]),
            "thread_id": settings["codex_thread_id"],
        }
        monitor_id = "slurm." + hashlib.sha256(_json_bytes(identity)).hexdigest()
    else:
        monitor_id = uuid.uuid4().hex
    directory = _monitor_directory(arguments, monitor_id)
    try:
        directory.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        if not deduplicate:
            raise
        existing = _read_state(directory)
        return {
            "status": "already_registered",
            "monitor_id": monitor_id,
            "monitor_status": existing.get("status"),
            "monitor_dir": str(directory),
            "job_ids": settings["job_ids"],
            "thread_id": settings["codex_thread_id"],
            "registration_reused": True,
            "can_promote_to_success": False,
        }
    state = {
        "schema_version": MONITOR_SCHEMA,
        "monitor_id": monitor_id,
        "status": "starting",
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
        "deadline": time.time() + settings["max_seconds"],
        "source_sha256": _source_fingerprint(),
        "settings": settings,
        "project_root": project_root,
        "codex_wakeup": {
            "enabled": bool(settings["codex_thread_id"]),
            "thread_id": settings["codex_thread_id"],
            "cli_path": settings["codex_cli_path"],
            "delivery": "event_only",
            "wake_on": settings["wake_on"],
        },
        "poll_count": 0,
        "notification_policy_version": POLICY_VERSION,
        "settings_revision": 0,
        "sampled_count": 0,
        "suppressed_event_count": 0,
        "wake_count": 0,
        "last_sampled_at": None,
        "last_notified_at": None,
        "consecutive_observation_failures": 0,
        "last_snapshot_sha256": None,
        "last_event_id": None,
        "stop_requested": False,
    }
    bound_thread = _SDK_MONITOR_THREAD.get()
    if bound_thread and bound_thread == settings["codex_thread_id"]:
        state["sdk_resume_binding"] = {
            "version": MONITOR_RESUME_VERSION,
            "thread_id": bound_thread,
        }
    # Serialize the state-to-process receipt window with startup recovery. If
    # this process dies after state.json is durable but before process.json is
    # written, the next recovery scan can safely restart the active monitor;
    # while this start is live, recovery cannot race it into a duplicate worker.
    with _file_lock(directory / "recovery.lock"):
        _atomic_json(directory / "state.json", state)
        try:
            child_pid = _spawn_worker(directory)
        except OSError as exc:
            state.update(status="failed", error=f"worker_start_failed:{type(exc).__name__}", updated_at=_utc_now())
            _atomic_json(directory / "state.json", state)
            return {"status": "failed", "monitor_id": monitor_id, "error": state["error"]}
    _append_registry_event(directory, action="registered", pid=child_pid)
    return {
        "status": "started",
        "monitor_id": monitor_id,
        "pid": child_pid,
        "monitor_dir": str(directory),
        "poll_seconds": settings["poll_seconds"],
        "effective_notification_profile": settings["effective_notification_profile"],
        "notification_reason": settings["notification_reason"],
        "deadline": datetime.fromtimestamp(state["deadline"], UTC).isoformat(),
        "side_effects": "bounded read-only SSH snapshots; no submit/cancel/remote writes",
        "codex_wakeup": {
            "enabled": bool(settings["codex_thread_id"]),
            "mode": "event_driven" if settings["codex_thread_id"] else "not_bound",
            "mechanism": "codex queue --thread <current-thread> --resume"
            if settings["codex_thread_id"]
            else None,
            "thread_id": settings["codex_thread_id"],
            "event_types": sorted(WAKEUP_EVENT_TYPES),
            "wake_on": settings["wake_on"],
            "sampling_is_silent": True,
        },
        "can_promote_to_success": False,
    }


def register_submission_monitor(arguments: JsonDict, result: JsonDict) -> JsonDict:
    """Register only confirmed Slurm submissions, preserving submission outcome."""
    monitor_requested = arguments.get("background_monitor", True)
    if type(monitor_requested) is not bool:
        return {"status": "failed", "reason": "background_monitor_invalid"}
    if not monitor_requested:
        return {"status": "skipped", "reason": "background_monitor_disabled"}
    if arguments.get("execute") is not True or arguments.get("backend", "remote") == "local":
        return {"status": "skipped", "reason": "submission_not_remote_execution"}
    if not str(arguments.get("project_root") or "").strip():
        return {"status": "skipped", "reason": "project_root_missing"}
    if not str(arguments.get("target") or "").strip():
        return {"status": "skipped", "reason": "monitor_target_required"}
    if result.get("submission_uncertain") or result.get("recording_error"):
        return {"status": "skipped", "reason": "submission_or_recording_uncertain"}
    nested = result.get("details") if isinstance(result.get("details"), dict) else {}
    submission = nested.get("submission") if isinstance(nested.get("submission"), dict) else {}
    scheduler = str(
        result.get("scheduler")
        or submission.get("scheduler")
        or nested.get("scheduler")
        or ""
    ).strip().lower()
    if scheduler != "slurm":
        return {"status": "skipped", "reason": "confirmed_slurm_scheduler_not_returned"}
    raw_job_ids = result.get("job_ids")
    job_ids = [
        str(value)
        for value in raw_job_ids
        if isinstance(value, (str, int)) and str(value).strip()
    ] if isinstance(raw_job_ids, list) else []
    job_id = result.get("job_id") or result.get("scheduler_job_id")
    if isinstance(job_id, (str, int)) and str(job_id) not in job_ids:
        job_ids.insert(0, str(job_id))
    if not job_ids:
        return {"status": "skipped", "reason": "slurm_job_id_missing"}
    remote_root = str(arguments.get("remote_root") or "")
    workdir = str(arguments.get("remote_workdir") or "")
    exact_vasp_workdir = (
        arguments.get("engine") == "vasp"
        and len(job_ids) == 1
        and remote_root.startswith("/")
        and workdir.startswith(remote_root.rstrip("/") + "/")
        and (not arguments.get("scheduler_workdir") or arguments["scheduler_workdir"] == workdir)
        and not remote_read_path_blocker(workdir, remote_root=remote_root)
    )
    start_arguments: JsonDict = {
        "action": "start",
        "monitor_kind": "vasp" if exact_vasp_workdir else "slurm",
        "_submission_followup": True,
        "project_root": str(arguments["project_root"]),
        "target": arguments.get("target"),
        "job_ids": job_ids,
        "task_ref": result.get("task_record_ref") or result.get("task_record_path"),
        "task_refs": result.get("task_record_refs") or result.get("task_record_paths") or [
            result[key] for key in ("task_record_ref", "task_record_path") if result.get(key)
        ],
        "codex_thread_id": arguments.get("codex_thread_id") or current_sdk_monitor_thread() or "",
        "poll_seconds": arguments.get("monitor_poll_seconds", min(180, arguments.get("monitor_max_seconds", 86400)) if type(arguments.get("monitor_max_seconds", 86400)) is int else 180),
        "max_seconds": arguments.get("monitor_max_seconds", 86400),
        "background_monitor": True,
    }
    if exact_vasp_workdir:
        start_arguments.update(remote_root=remote_root, workdirs=[workdir])
    for field in NOTIFICATION_FIELDS:
        if field in arguments:
            start_arguments[field] = arguments[field]
    options = arguments.get("monitor_options")
    if isinstance(options, dict):
        start_arguments.update({key: value for key, value in options.items() if key in {
            *NOTIFICATION_FIELDS, "wake_on", "scientific_profile", "stall_after", "walltime_minimum_loops",
        }})
    if arguments.get("evidence_root"):
        start_arguments["evidence_root"] = arguments["evidence_root"]
    try:
        receipt = _start(start_arguments)
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        return {
            "status": "failed",
            "reason": str(exc),
            "submission_preserved": True,
            "job_ids": job_ids,
        }
    return {
        "status": "registered" if receipt.get("status") == "started" else receipt.get("status"),
        "monitor_id": receipt.get("monitor_id"),
        "monitor_status": receipt.get("monitor_status", receipt.get("status")),
        "job_ids": job_ids,
        "thread_id": (receipt.get("codex_wakeup") or {}).get("thread_id")
        or receipt.get("thread_id"),
        "registration_reused": receipt.get("registration_reused", False),
        "effective_notification_profile": receipt.get("effective_notification_profile"),
        "notification_reason": receipt.get("notification_reason"),
        "submission_preserved": True,
        "next_wait_point": "background_monitor_events",
    }
