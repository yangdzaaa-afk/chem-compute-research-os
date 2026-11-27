"""Bounded read-only monitor workers for Codex background follow-up."""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

if __name__ == "__main__":
    _worker_root = Path(__file__).resolve().parents[2]
    for _package_source in sorted((_worker_root / "packages").glob("*/src")):
        sys.path.insert(0, str(_package_source))
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import monitor_storage
from chem_compute_vasp.fixture_replay import IONIC_SUMMARY_PATTERN, SCF_STEP_PATTERN
from chem_compute_vasp.force_metrics import parse_force_metrics
from chem_compute_vasp.scientific_monitor import (
    PROFILE_ID as ADSORBATE_IDENTITY_PROFILE_ID,
)
from chem_compute_vasp.scientific_monitor import (
    PROFILE_VERSION as ADSORBATE_IDENTITY_PROFILE_VERSION,
)
from chem_compute_vasp.scientific_monitor import (
    IntactAdsorbateMonitorProfile,
    observe_intact_adsorbate,
)
from chem_compute_vasp.scientific_monitor import (
    validate_profile as validate_scientific_profile,
)
from chem_compute_vasp.text_output import detect_nelm_reached
from chem_compute_vasp.walltime_monitor import (
    WALLTIME_RULE_ID,
    WALLTIME_RULE_VERSION,
    assess_walltime_budget,
    parse_slurm_duration,
)
from chem_mcp_shared import (
    JsonDict,
    ToolSpec,
    object_schema,
    remote_read_path_blocker,
)
from monitor_notifications import (
    NOTIFICATION_FIELDS,
    POLICY_VERSION,
    SCIENCE_EVENTS,
    WAKEUP_EVENT_TYPES,
    apply_notification_policy,
    notification_schema,
    notification_settings,
    readable_wakeup,
    record_delivery,
)
from servers.authorization import assert_no_reparse_path, configured_authorization_context
from servers.remote_monitor_snapshot import DEFAULT_MONITOR_LINES

MONITOR_SCHEMA = "chem.compute.background-monitor.v1"
# Bump when persisted settings, events, or delivery semantics are incompatible.
MONITOR_RESUME_VERSION = "chem.compute.background-monitor.resume.v1"
_SDK_MONITOR_THREAD: ContextVar[str | None] = ContextVar("_SDK_MONITOR_THREAD", default=None)


@contextlib.contextmanager
def sdk_monitor_thread_binding(thread_id: str | None):
    """Mark a registration made within a host-bound SDK request only."""
    token = _SDK_MONITOR_THREAD.set(thread_id)
    try:
        yield
    finally:
        _SDK_MONITOR_THREAD.reset(token)


def current_sdk_monitor_thread() -> str | None:
    """Return the thread bound to the currently executing SDK request."""
    return _SDK_MONITOR_THREAD.get()


# Project native arrays expose at most 100 exact child IDs. Keep the observer
# bound aligned with that public batch limit so registration cannot silently
# fail for a valid array; each ID is still validated and observed explicitly.
MAX_JOB_IDS = 100
MAX_TASK_REFS = MAX_JOB_IDS
MAX_TASK_REF_CHARS = 32768
MAX_WORKDIRS = 32
MAX_POLL_SECONDS = 3600
MAX_RUNTIME_SECONDS = 604800
TERMINAL_DELIVERY_GRACE_SECONDS = 120
DELIVERY_RETRY_INTERVAL_SECONDS = 5
TERMINAL_STATES = {
    "BOOT_FAIL",
    "CANCELLED",
    "COMPLETED",
    "DEADLINE",
    "FAILED",
    "NODE_FAIL",
    "OOM",
    "OUT_OF_MEMORY",
    "PREEMPTED",
    "REVOKED",
    "SPECIAL_EXIT",
    "TIMEOUT",
}
FAILED_TERMINAL_STATES = TERMINAL_STATES - {"COMPLETED"}
WAKEUP_EVENT_TYPE_NAMES = tuple(sorted(WAKEUP_EVENT_TYPES))
DEFAULT_WAKEUP_EVENT_TYPES = SCIENCE_EVENTS
DEFAULT_SLURM_WAKEUP_EVENT_TYPES = frozenset(notification_settings({}, monitor_kind="slurm")["wake_on"])
WAKEUP_TIMEOUT_SECONDS = 30
MAX_WAKEUP_ATTEMPTS = 3
WAKEUP_ATTEMPT_LEASE_SECONDS = 120
RECOVERY_ACTIVE_STATES = frozenset(
    {"starting", "monitoring", "running", "event_ready", "delivery_pending", "stop_requested"}
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _parse_utc_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def _atomic_json(path: Path, value: object) -> None:
    if not isinstance(value, dict):
        raise ValueError("monitor_storage_object_required")
    monitor_storage.write(path.parent, path.name, value)


def _stored_json(path: Path):
    return monitor_storage.read(path.parent, path.name)


@contextlib.contextmanager
def _file_lock(path: Path):
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            stream.write(b"0")
            stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _monitor_directory(arguments: JsonDict, monitor_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", monitor_id):
        raise ValueError("monitor_id_invalid")
    if not str(arguments.get("project_root") or "").strip():
        raise ValueError("monitor_project_root_required")
    context = configured_authorization_context(arguments)
    evidence_root = Path(context["evidence_root"]).resolve()
    root = evidence_root / "background-monitors"
    path = root / monitor_id
    assert_no_reparse_path(evidence_root, path)
    return path


def _codex_cli_path() -> str | None:
    candidates = (
        os.environ.get("CODEX_APP_RUNTIME_CLI_PATH"),
        os.environ.get("CODEX_CLI_PATH"),
        shutil.which("codex"),
    )
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return str(path.resolve())
    return None


def _codex_thread_id(arguments: JsonDict, *, monitor_kind: str = "vasp") -> str | None:
    raw = arguments.get("codex_thread_id")
    if raw is None and monitor_kind != "slurm":
        # Slurm wakeups must be bound by the MCP request adapter or by an
        # explicit caller argument. A shared MCP process may inherit the
        # desktop process environment, which is not evidence that this
        # submission belongs to that chat. Keep environment fallback only for
        # the legacy VASP monitor compatibility path.
        raw = os.environ.get("CODEX_THREAD_ID")
        if raw is None and monitor_kind == "vasp":
            raw = os.environ.get("CODEX_SESSION_ID")
    if raw is None or not str(raw).strip():
        return None
    value = str(raw).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise ValueError("monitor_codex_thread_id_invalid")
    return value


def _validated_start(arguments: JsonDict) -> JsonDict:
    from chem_mcp_shared import normalize_remote_target

    monitor_kind = str(arguments.get("monitor_kind") or "vasp").strip().lower()
    if monitor_kind not in {"vasp", "slurm"}:
        raise ValueError("monitor_kind_invalid")
    target = str(arguments.get("target") or "").strip()
    if not target:
        raise ValueError("monitor_target_required")
    target = normalize_remote_target(target)
    remote_root = str(arguments.get("remote_root") or "").strip()
    if monitor_kind == "vasp" and (
        not remote_root.startswith("/") or ".." in remote_root.split("/")
    ):
        raise ValueError("monitor_remote_root_absolute_required")
    job_ids = [str(value).strip() for value in arguments.get("job_ids") or []]
    workdirs = [str(value).strip() for value in arguments.get("workdirs") or []]
    if not job_ids:
        raise ValueError("monitor_job_ids_required_for_terminal_detection")
    if len(job_ids) > MAX_JOB_IDS or len(set(job_ids)) != len(job_ids):
        raise ValueError("monitor_job_ids_invalid")
    if any(not re.fullmatch(r"\d+(?:_\d+)?", value) for value in job_ids):
        raise ValueError("monitor_job_ids_invalid")
    if len(workdirs) > MAX_WORKDIRS or len(set(workdirs)) != len(workdirs):
        raise ValueError("monitor_workdirs_invalid")
    if monitor_kind == "slurm" and (workdirs or arguments.get("scientific_profile")):
        raise ValueError("slurm_monitor_does_not_accept_vasp_paths_or_profile")
    if monitor_kind == "vasp" and any(
        remote_read_path_blocker(path, remote_root=remote_root) for path in workdirs
    ):
        raise ValueError("monitor_workdir_outside_remote_root")
    queue_prefix = str(arguments.get("queue_workdir_prefix") or remote_root).strip()
    if monitor_kind == "vasp" and remote_read_path_blocker(
        queue_prefix, remote_root=remote_root
    ):
        raise ValueError("monitor_queue_prefix_outside_remote_root")
    max_seconds = arguments.get("max_seconds", 86400)
    poll_seconds = arguments.get("poll_seconds", min(180, max_seconds) if type(max_seconds) is int else 180)
    stall_after = arguments.get("stall_after", 6)
    walltime_minimum_loops = arguments.get("walltime_minimum_loops", 10)
    notifications = notification_settings(arguments, monitor_kind=monitor_kind)
    if type(poll_seconds) is not int or not 15 <= poll_seconds <= MAX_POLL_SECONDS:
        raise ValueError("monitor_poll_seconds_out_of_range")
    if type(max_seconds) is not int or not poll_seconds <= max_seconds <= MAX_RUNTIME_SECONDS:
        raise ValueError("monitor_max_seconds_out_of_range")
    if monitor_kind == "slurm" and any(
        name in arguments for name in ("stall_after", "walltime_minimum_loops")
    ):
        raise ValueError("slurm_monitor_does_not_accept_vasp_progress_options")
    if monitor_kind == "vasp" and (
        type(stall_after) is not int or not 3 <= stall_after <= 128
    ):
        raise ValueError("monitor_stall_after_out_of_range")
    if monitor_kind == "vasp" and (
        type(walltime_minimum_loops) is not int
        or not 1 <= walltime_minimum_loops <= 100
    ):
        raise ValueError("walltime_minimum_loops_out_of_range")
    scientific_profile = (
        validate_scientific_profile(arguments.get("scientific_profile"), workdirs=workdirs)
        if monitor_kind == "vasp"
        else None
    )
    if scientific_profile is not None and len(job_ids) != 1:
        raise ValueError("science_profile_requires_one_exact_job_id")
    codex_thread_id = _codex_thread_id(arguments, monitor_kind=monitor_kind)
    codex_cli_path = _codex_cli_path() if codex_thread_id else None
    if (monitor_kind == "slurm" or arguments.get("_submission_followup")) and not codex_thread_id:
        raise ValueError("monitor_current_codex_thread_required")
    if codex_thread_id and not codex_cli_path:
        raise ValueError("monitor_codex_cli_unavailable")
    raw_task_refs = arguments.get("task_refs")
    if raw_task_refs is not None:
        if (
            type(raw_task_refs) is not list
            or len(raw_task_refs) > MAX_TASK_REFS
            or any(type(value) is not str or not value.strip() for value in raw_task_refs)
        ):
            raise ValueError("monitor_task_refs_invalid")
        task_refs = list(dict.fromkeys(value.strip() for value in raw_task_refs))
        if len(task_refs) != len(raw_task_refs):
            raise ValueError("monitor_task_refs_invalid")
    else:
        task_ref = str(
            arguments.get("task_ref") or arguments.get("task_record_ref") or arguments.get("task_record_path") or ""
        ).strip()
        task_refs = [task_ref] if task_ref else []
    if any(len(value) > 4096 for value in task_refs) or sum(map(len, task_refs)) > MAX_TASK_REF_CHARS:
        raise ValueError("monitor_task_ref_invalid")
    return {
        "monitor_kind": monitor_kind,
        "target": target,
        "remote_root": remote_root or None,
        "queue_workdir_prefix": queue_prefix or None,
        "job_ids": job_ids,
        "workdirs": workdirs,
        "task_ref": task_refs[0] if task_refs else None,
        "task_refs": task_refs,
        "poll_seconds": poll_seconds,
        "max_seconds": max_seconds,
        "stall_after": stall_after,
        "walltime_minimum_loops": walltime_minimum_loops,
        **notifications,
        "scientific_profile": (
            scientific_profile.model_dump(mode="json")
            if scientific_profile is not None
            else None
        ),
        "codex_thread_id": codex_thread_id,
        "codex_cli_path": codex_cli_path,
    }


def _source_fingerprint() -> str:
    root = Path(__file__).resolve().parent
    repo = root.parents[1]
    paths = [
        root / "project_background.py",
        root / "monitor_storage.py",
        root / "monitor_notifications.py",
        root / "chem_mcp_shared.py",
        root / "servers" / "authorization.py",
        root / "servers" / "remote_monitor_snapshot.py",
        root / "servers" / "remote_slurm_monitor.py",
        root / "servers" / "remote_cluster.py",
        repo / "packages/chem_compute_core/src/chem_compute_core/monitor_trend.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/scientific_monitor.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/custodian_vasp_signatures.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/walltime_monitor.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/monitor_convergence.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/text_output.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/force_metrics.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/daily_science.py",
    ]
    digest = hashlib.sha256()
    for path in paths:
        digest.update(str(path.relative_to(repo)).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _spawn_worker(directory: Path) -> int:
    """Start one detached worker for an already persisted monitor state."""
    log_path = directory / "worker.log"
    if log_path.is_file() and log_path.stat().st_size > 1_048_576:
        os.replace(log_path, directory / "worker.log.1")
    with log_path.open("ab", buffering=0) as log:
        options = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), str(directory)],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            cwd=directory,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            **options,
        )
    _atomic_json(
        directory / "process.json",
        {
            "pid": child.pid,
            "started_at": _utc_now(),
            "command": str(Path(__file__).resolve()),
            "directory": str(directory.resolve()),
        },
    )
    return int(child.pid)


def _append_registry_event(directory: Path, *, action: str, pid: int | None = None) -> None:
    """Append a small durable index entry; monitor state remains authoritative."""
    with _file_lock(directory.parent / "registry.lock"):
        entry = {
            "monitor_id": directory.name,
            "monitor_dir": str(directory),
            "action": action,
            "pid": pid,
            "recorded_at": _utc_now(),
        }
        monitor_storage.registry(directory, entry)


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


def _recovering_status(state: JsonDict) -> str:
    status = str(state["status"])
    return status if status in {"delivery_pending", "stop_requested"} else "starting"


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


def _load_wakeup_receipts(directory: Path) -> list[JsonDict]:
    path = directory / "wakeup_receipts.jsonl"
    receipts = monitor_storage.rows(directory, "delivery:")
    for line in (path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []):
        with contextlib.suppress(json.JSONDecodeError):
            value = json.loads(line)
            if isinstance(value, dict):
                receipts.append(value)
    unique = {hashlib.sha256(_json_bytes(item)).hexdigest(): item for item in receipts}
    return sorted(unique.values(), key=lambda item: str(item.get("recorded_at") or item.get("attempted_at") or ""))


def _append_wakeup_receipt(directory: Path, receipt: JsonDict) -> None:
    monitor_storage.write(directory, "delivery:" + str(time.time_ns()) + ":" + uuid.uuid4().hex, receipt)


def _codex_wakeup_message(
    monitor_id: str,
    project_root: str,
    evidence_directory: str,
    event_ids: list[str],
    event_types: list[str],
    *,
    state: JsonDict,
    events: list[JsonDict] | None = None,
) -> str:
    if events is None:
        events = [event for event in _load_events(Path(evidence_directory), limit=10000) if event.get("event_id") in event_ids]
        if not events:
            events = [{"event_id": value, "event_type": event_types[min(index, len(event_types) - 1)], "details": {}} for index, value in enumerate(event_ids) if event_types]
    return readable_wakeup({**state, "monitor_id": monitor_id, "project_root": project_root}, events)


def _dispatch_pending_wakeups(directory: Path, state: JsonDict) -> JsonDict | None:
    binding = state.get("codex_wakeup")
    if not isinstance(binding, dict) or not binding.get("enabled"):
        return None
    with _file_lock(directory / "wakeup.lock"):
        _reload_monitor_settings(directory, state)
        configured_wake_on = (state.get("settings") or {}).get("wake_on")
        wake_on = (
            WAKEUP_EVENT_TYPES - {"scientific_converged", "recovered"}
            if configured_wake_on is None
            else frozenset(str(value) for value in configured_wake_on)
        )
        events = [
            event
            for event in _load_events(directory, limit=10000)
            if not event.get("handled")
            and event.get("event_type") in wake_on
            and event.get("event_id")
            and (event.get("notification") or {}).get("eligible", True)
        ]
        if not events:
            return None
        receipts = _load_wakeup_receipts(directory)
        protected: set[str] = set()
        failed_attempts: dict[str, int] = {}
        latest_by_attempt = {}
        for receipt in receipts:
            batch_id = str(receipt.get("batch_id") or "")
            if not batch_id:
                continue
            attempt_id = str(receipt.get("attempt_id") or "")
            attempted_at = str(receipt.get("attempted_at") or "")
            key = attempt_id or f"{batch_id}|{attempted_at}"
            previous = latest_by_attempt.get(key)
            if previous is None or str(receipt.get("finished_at") or "") >= str(
                previous.get("finished_at") or ""
            ):
                latest_by_attempt[key] = receipt
        for receipt in latest_by_attempt.values():
            status = receipt.get("status")
            for value in receipt.get("event_ids", []):
                event_id = str(value)
                attempting_at = _parse_utc_timestamp(receipt.get("attempted_at"))
                lease_expired = (
                    status == "attempting"
                    and (
                        attempting_at is None
                        or (datetime.now(UTC) - attempting_at).total_seconds()
                        > WAKEUP_ATTEMPT_LEASE_SECONDS
                    )
                )
                if status in {"uncertain", "queued"} or (
                    status == "attempting" and not lease_expired
                ):
                    protected.add(event_id)
                elif status == "failed" or lease_expired:
                    failed_attempts[event_id] = failed_attempts.get(event_id, 0) + 1
        pending = [
            event
            for event in events
            if str(event["event_id"]) not in protected
            and failed_attempts.get(str(event["event_id"]), 0) < MAX_WAKEUP_ATTEMPTS
        ][:100]
        if not pending:
            return None
        event_ids = [str(event["event_id"]) for event in pending]
        event_types = sorted({str(event["event_type"]) for event in pending})
        batch_id = hashlib.sha256(
            f"{state['monitor_id']}|{'|'.join(sorted(event_ids))}".encode()
        ).hexdigest()
        receipt = {
            "batch_id": batch_id,
            "attempt_id": uuid.uuid4().hex,
            "monitor_id": str(state["monitor_id"]),
            "thread_id": str(binding["thread_id"]),
            "event_ids": event_ids,
            "event_types": event_types,
            "attempt_numbers": {
                event_id: failed_attempts.get(event_id, 0) + 1
                for event_id in event_ids
            },
            "attempted_at": _utc_now(),
            "status": "attempting",
            "notification_items": [
                {"scope": event["notification"]["scope"], "episode": event["notification"]["episode"],
                 "event_type": event["event_type"], "details": {
                     key: (event.get("details") or {}).get(key)
                     for key in ("job_id", "allocation_epoch", "scheduler_state")
                 }}
                for event in pending if event.get("notification")
            ],
            "notified_at_epoch": time.time(),
        }
        _append_wakeup_receipt(directory, receipt)
        command = [
            str(binding["cli_path"]),
            "queue",
            "--thread",
            str(binding["thread_id"]),
            "--message",
            _codex_wakeup_message(
                str(state["monitor_id"]),
                str(state.get("project_root") or ""),
                str(directory),
                event_ids,
                event_types,
                state=state,
                events=pending,
            ),
            "--resume",
        ]
        try:
            result = subprocess.run(
                command,
                cwd=directory,
                capture_output=True,
                text=True,
                timeout=WAKEUP_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            receipt.update(status="uncertain", failure_class="codex_queue_timeout")
        except OSError as exc:
            receipt.update(status="failed", failure_class=f"codex_queue_{type(exc).__name__}")
        else:
            output = f"{result.stdout or ''}\n{result.stderr or ''}".lower()
            receipt.update(
                status="queued" if result.returncode == 0 else "failed",
                returncode=result.returncode,
                resume_warning="warning" in output and "resume" in output,
            )
        receipt["finished_at"] = _utc_now()
        _append_wakeup_receipt(directory, receipt)
        _refresh_notification_delivery(directory, state)
        return receipt


def _delivery_attempts_by_event(directory: Path) -> dict[str, list[JsonDict]]:
    latest_by_attempt: dict[str, JsonDict] = {}
    for receipt in _load_wakeup_receipts(directory):
        batch_id = str(receipt.get("batch_id") or "")
        if not batch_id:
            continue
        key = str(receipt.get("attempt_id") or "") or (
            f"{batch_id}|{receipt.get('attempted_at') or ''}"
        )
        previous = latest_by_attempt.get(key)
        if previous is None or str(receipt.get("finished_at") or "") >= str(
            previous.get("finished_at") or ""
        ):
            latest_by_attempt[key] = receipt
    grouped: dict[str, list[JsonDict]] = {}
    for receipt in latest_by_attempt.values():
        for event_id in receipt.get("event_ids") or []:
            grouped.setdefault(str(event_id), []).append(receipt)
    return grouped


def _finish_delivery_if_settled(
    directory: Path, state: JsonDict, *, now: float | None = None
) -> str:
    if state.get("status") != "delivery_pending":
        return str(state.get("status") or "unknown")
    now = time.time() if now is None else now
    binding = state.get("codex_wakeup") or {}
    wake_on = set((state.get("settings") or {}).get("wake_on") or [])
    selected = [
        event
        for event in _load_events(directory, limit=10000)
        if event.get("event_type") in wake_on and event.get("event_id")
        and (event.get("notification") or {}).get("eligible", True)
    ]
    if not binding.get("enabled"):
        outcome = "delivery_failed"
    else:
        attempts_by_event = _delivery_attempts_by_event(directory)
        pending = False
        uncertain = False
        exhausted = False
        for event in selected:
            receipts = attempts_by_event.get(str(event["event_id"]), [])
            statuses = [str(item.get("status") or "") for item in receipts]
            if "queued" in statuses:
                continue
            if "uncertain" in statuses:
                uncertain = True
                continue
            failed_count = sum(status == "failed" for status in statuses)
            if failed_count >= MAX_WAKEUP_ATTEMPTS:
                exhausted = True
            else:
                pending = True
        if pending and now < float(state.get("delivery_deadline") or 0):
            outcome = "delivery_pending"
        elif pending or exhausted:
            outcome = "delivery_failed"
        elif uncertain:
            outcome = "delivery_uncertain"
        else:
            outcome = (
                "expired"
                if state.get("completion_reason") == "deadline_reached"
                else "completed"
            )
    state["status"] = outcome
    state["delivery_finished_at"] = _utc_now()
    state["updated_at"] = _utc_now()
    return outcome


def _read_state(directory: Path) -> JsonDict:
    state_path = directory / "state.json"
    state = _stored_json(state_path)
    if state is None or state_path.is_symlink():
        raise ValueError("monitor_not_found")
    if state.get("schema_version") != MONITOR_SCHEMA:
        raise ValueError("monitor_state_version_unsupported")
    _reload_monitor_settings(directory, state)
    return state


def _reload_monitor_settings(directory: Path, state: JsonDict) -> bool:
    """Read only the independent settings component, avoiding worker/update lost writes."""
    update = _stored_json(directory / "settings.json")
    if not update or int(update["revision"]) <= int(state.get("settings_revision") or 0):
        return False
    state.update(settings=update["settings"], settings_revision=update["revision"])
    state["notification_policy_version"] = POLICY_VERSION
    state["codex_wakeup"]["wake_on"] = update["settings"]["wake_on"]
    return True


def _save_worker_state(directory: Path, state: JsonDict) -> None:
    with _file_lock(directory / "settings.lock"):
        _reload_monitor_settings(directory, state)
        persisted = _stored_json(directory / "state.json") or {}
        if persisted.get("stop_requested"):
            state["stop_requested"] = True
        _atomic_json(directory / "state.json", state)


def _refresh_notification_delivery(directory: Path, state: JsonDict) -> None:
    latest = {}
    for receipt in _load_wakeup_receipts(directory):
        latest[receipt.get("attempt_id") or receipt.get("batch_id")] = receipt
    queued = []
    for receipt in latest.values():
        record_delivery(state, receipt)
        if receipt.get("status") == "queued":
            queued.append(receipt)
    state["wake_count"] = len(queued)
    state["last_notified_at"] = max((str(row.get("finished_at") or row.get("attempted_at") or "") for row in queued), default=None)


def _windows_pid_is_alive(pid: int) -> bool | None:
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True,
            check=False,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return any(
        len(row) > 1 and row[1].isdigit() and int(row[1]) == pid
        for row in csv.reader(io.StringIO(result.stdout))
    )


def _worker_is_alive(directory: Path) -> bool | None:
    process_path = directory / "process.json"
    process = _stored_json(process_path)
    if process is None or process_path.is_symlink():
        return None
    try:
        pid = int(process["pid"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return False
    if os.name == "nt":
        return _windows_pid_is_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    expected_command = str(process.get("command") or "").strip()
    expected_directory = str(process.get("directory") or "").strip()
    if not expected_command and not expected_directory:
        # Legacy records only had a PID; preserve their compatibility.
        return True
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            capture_output=True,
            check=False,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return False
    command_line = (result.stdout or "").strip()
    if expected_command and expected_command not in command_line:
        return False
    return not expected_directory or expected_directory in command_line


def _write_heartbeat(directory: Path, state: JsonDict) -> None:
    """Persist liveness separately from state so restarts have an audit trail."""
    heartbeat = {
        "monitor_id": str(state.get("monitor_id") or directory.name),
        "pid": os.getpid(),
        "heartbeat_at": _utc_now(),
        "status": state.get("status"),
        "poll_count": state.get("poll_count", 0),
    }
    _atomic_json(directory / "heartbeat.json", heartbeat)


def _refresh_worker_state(directory: Path, state: JsonDict) -> JsonDict:
    active_states = {
        "starting", "monitoring", "running", "event_ready", "delivery_pending", "stop_requested"
    }
    if state.get("status") not in active_states or _worker_is_alive(directory) is not False:
        return state
    error = "worker_exited_without_terminal_receipt"
    event = {
        "event_id": uuid.uuid4().hex,
        "monitor_id": str(state["monitor_id"]),
        "event_type": "worker_failed",
        "severity": "error",
        "observed_at": _utc_now(),
        "dedupe_key": hashlib.sha256(
            f"{state['monitor_id']}|worker_failed|{error}".encode()
        ).hexdigest(),
        "snapshot_sha256": state.get("last_snapshot_sha256"),
        "snapshot_path": "latest_snapshot.json",
        "details": {"failure_class": error},
        "handled": False,
    }
    latest_path = directory / "latest_snapshot.json"
    latest_snapshot = _stored_json(latest_path)
    if latest_snapshot is not None:
        event["snapshot_sha256"] = hashlib.sha256(_json_bytes(latest_snapshot)).hexdigest()
        _append_event(directory, event, latest_snapshot)
    else:
        _append_event(directory, event)
    state.update(
        status="failed",
        error=error,
        last_event_id=event["event_id"],
        updated_at=_utc_now(),
    )
    wakeup = _dispatch_pending_wakeups(directory, state)
    if wakeup is not None:
        state["last_wakeup"] = wakeup
    _atomic_json(directory / "state.json", state)
    return state


def _load_events(directory: Path, *, limit: int = 100) -> list[JsonDict]:
    path = directory / "events.jsonl"
    rows = monitor_storage.rows(directory, "event:")
    known = {item.get("event_id") for item in rows}
    for line in (path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []):
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and item.get("event_id") not in known:
            rows.append(item)
    handled = set()
    receipts = directory / "handled.jsonl"
    if receipts.is_file():
        for line in receipts.read_text(encoding="utf-8", errors="replace").splitlines():
            with contextlib.suppress(json.JSONDecodeError):
                item = json.loads(line)
                if isinstance(item, dict) and item.get("event_id"):
                    handled.add(str(item["event_id"]))
    decisions = {str(row["event_id"]): row for row in monitor_storage.rows(directory, "notification:")}
    for item in rows:
        item["handled"] = item.get("handled", False) or item.get("event_id") in handled
        if decision := decisions.get(str(item.get("event_id"))):
            item["notification"] = decision
            if decision.get("qualification_snapshot_sha256"):
                item["first_snapshot_sha256"] = decision.get("first_snapshot_sha256")
                item["snapshot_sha256"] = decision["qualification_snapshot_sha256"]
                item["snapshot_ref"] = (
                    "chem-monitor://" + directory.name + "/" + item["snapshot_sha256"]
                )
    return sorted(rows, key=lambda item: (
        str(item.get("observed_at") or ""), item.get("recorded_at_ns", 0),
        str(item.get("event_id") or ""),
    ))[-limit:]


def _suppressed_event_count(directory: Path) -> int:
    return sum(
        bool((event.get("notification") or {}).get("ever_suppressed"))
        for event in _load_events(directory, limit=10000)
    )


def _append_event(
    directory: Path, event: JsonDict, snapshot: JsonDict | None = None
) -> bool:
    with _file_lock(directory / "events.lock"):
        existing = _load_events(directory, limit=10000)
        dedupe_key = event["dedupe_key"]
        previous = next((item for item in existing if item.get("dedupe_key") == dedupe_key), None)
        notification = event.pop("notification", None)
        previous_notification = (previous or {}).get("notification") or {}
        if previous:
            event["event_id"] = previous["event_id"]
        if notification is not None:
            if previous_notification.get("eligible") is True:
                # Once an event qualified for notification, later samples must
                # not downgrade it or move its evidence to a weaker observation.
                notification["eligible"] = True
                notification["reason"] = previous_notification.get("reason", "selected")
                for key in ("qualification_snapshot_sha256", "first_snapshot_sha256"):
                    if previous_notification.get(key):
                        notification[key] = previous_notification[key]
            elif previous and notification["eligible"]:
                first_snapshot = previous.get("snapshot_sha256")
                if first_snapshot:
                    notification["first_snapshot_sha256"] = first_snapshot
                if snapshot is not None:
                    qualifying_sha256 = str(event.get("snapshot_sha256") or "")
                    actual_sha256 = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
                    if actual_sha256 != qualifying_sha256:
                        raise ValueError("monitor_event_snapshot_hash_mismatch")
                    monitor_storage.write(
                        directory,
                        f"snapshot-{qualifying_sha256}.json",
                        snapshot,
                        immutable=True,
                    )
                    notification["qualification_snapshot_sha256"] = qualifying_sha256
            elif previous_notification.get("qualification_snapshot_sha256"):
                notification["qualification_snapshot_sha256"] = previous_notification[
                    "qualification_snapshot_sha256"
                ]
                notification["first_snapshot_sha256"] = previous_notification.get(
                    "first_snapshot_sha256"
                )
            notification.update(
                event_id=event["event_id"],
                ever_suppressed=not notification["eligible"]
                or bool(previous_notification.get("ever_suppressed")),
            )
            monitor_storage.write(directory, "notification:" + event["event_id"], notification)
            event["notification"] = notification
        if previous:
            return False
        event["recorded_at_ns"] = time.time_ns()
        if snapshot is not None:
            actual_sha256 = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
            if actual_sha256 != event.get("snapshot_sha256"):
                raise ValueError("monitor_event_snapshot_hash_mismatch")
            snapshot_name = f"snapshot-{event['snapshot_sha256']}.json"
            monitor_storage.write(directory, snapshot_name, snapshot, immutable=True)
            event.pop("snapshot_path", None)
            event["snapshot_ref"] = "chem-monitor://" + directory.name + "/" + event["snapshot_sha256"]
        else:
            event.pop("snapshot_path", None)
        monitor_storage.write(directory, "event:" + event["event_id"], {key: value for key, value in event.items() if key != "notification"}, immutable=True)
    return True


def _state_name(record: object) -> str:
    if not isinstance(record, dict):
        return ""
    raw = str(record.get("JobState") or record.get("State") or record.get("state") or "")
    return re.split(r"[ +]", raw.strip().upper(), maxsplit=1)[0]


def _vasp_scientific_progress(snapshot: JsonDict, settings: JsonDict) -> list[JsonDict]:
    progress = snapshot.get("progress") or []
    jobs = (snapshot.get("jobs") or {}).get("lookup_by_job") or {}
    summaries = []
    for job_id in settings["job_ids"]:
        job = jobs.get(job_id) or {}
        workdir = job.get("WorkDir")
        if not workdir:
            continue
        matches = [
            item
            for item in progress
            if isinstance(item, dict)
            and item.get("workdir") == workdir
            and item.get("resolved_workdir") == workdir
            and item.get("path_status") == "observed"
        ]
        if len(matches) == 1:
            summaries.append(_vasp_progress_row(job_id, job, matches[0], settings))
    return summaries


def _vasp_progress_row(job_id: str, job: JsonDict, item: JsonDict, settings: JsonDict) -> JsonDict:
    files = item.get("files") or {}
    mismatched_files = {
        name for name, details in files.items()
        if details.get("resolved_path")
        and details["resolved_path"] != str(PurePosixPath(item["workdir"]) / name)
    }
    files = {name: details for name, details in files.items() if name not in mismatched_files}
    outcar = "" if "OUTCAR" in mismatched_files else str(item.get("outcar_tail") or "")
    oszicar = "" if "OSZICAR" in mismatched_files else str(item.get("oszicar_tail") or "")
    ionic = [int(float(match[1])) for match in IONIC_SUMMARY_PATTERN.finditer(oszicar)]
    scf = list(SCF_STEP_PATTERN.finditer(oszicar))
    outcar_iteration = "" if "OUTCAR" in mismatched_files else str(item.get("latest_outcar_iteration") or outcar)
    iterations = re.findall(r"\bIteration\s+(\d+)\(\s*(\d+)\s*\)", outcar_iteration)
    electronic_step = int(scf[-1][2]) if scf else None
    if iterations:
        ionic_index, electronic_index = map(int, iterations[-1])
        ionic.append(max(0, ionic_index - 1))
        if electronic_step is None:
            electronic_step = electronic_index
    outcar_header = "" if "OUTCAR" in mismatched_files else str(item.get("outcar_nelm") or outcar)
    nelm = re.search(r"\bNELM\s*=\s*(\d+)", outcar_header)
    scf_cap = int(nelm[1]) if nelm else None
    force = None
    with contextlib.suppress(ValueError):
        force = parse_force_metrics(outcar)["max_force_ev_per_ang"]
    log_timestamps = [
        files.get(name, {}).get("mtime_epoch_seconds") for name in ("OUTCAR", "OSZICAR", "vasp.err")
    ]
    checkpoint = files.get("CONTCAR") or {}
    checkpoint_bytes = checkpoint.get("size")
    checkpoint_present = None
    if type(checkpoint_bytes) is int:
        checkpoint_present = checkpoint_bytes > 0
    elif checkpoint.get("exists") is False:
        checkpoint_present = False
    scheduler_state = _state_name(job)
    walltime_risk = "unknown"
    if scheduler_state == "RUNNING" and "OUTCAR" not in mismatched_files:
        walltime_risk = assess_walltime_budget(
            {**job, "JobState": scheduler_state},
            str(item.get("latest_outcar_loop") or outcar),
            minimum_electronic_loops=settings.get("walltime_minimum_loops", 10),
        )["status"]
    elapsed = parse_slurm_duration(job.get("RunTime"))
    limit = parse_slurm_duration(job.get("TimeLimit"))
    return {
        "job_id": job_id,
        "workdir": item["workdir"],
        "scheduler_state": scheduler_state,
        "allocation_epoch": job.get("allocation_epoch") or job.get("StartTime"),
        "electronic_step": electronic_step,
        "ionic_steps_completed": max(ionic, default=None),
        "max_force_ev_per_ang": force,
        "scf_cap_reached": True if detect_nelm_reached(outcar) else (
            electronic_step >= scf_cap if electronic_step is not None and scf_cap is not None else None
        ),
        "last_output_mtime_epoch_seconds": max(
            (value for value in log_timestamps if type(value) is int), default=None
        ),
        "checkpoint_present": checkpoint_present,
        "checkpoint_mtime_epoch_seconds": checkpoint.get("mtime_epoch_seconds") if checkpoint_present else None,
        "remaining_walltime_seconds": max(0, limit - elapsed) if limit is not None and elapsed is not None else None,
        "walltime_risk": walltime_risk,
    }


def _snapshot_summary(snapshot: JsonDict) -> JsonDict:
    job_observations = snapshot.get("jobs") if isinstance(snapshot.get("jobs"), dict) else {}
    lookup = job_observations.get("lookup_by_job") if isinstance(job_observations, dict) else {}
    progress = snapshot.get("progress") if isinstance(snapshot.get("progress"), list) else []
    return {
        "snapshot_id": snapshot.get("snapshot_id"),
        "status": snapshot.get("status"),
        "target": snapshot.get("target"),
        "observed_at": snapshot.get("observed_at"),
        "queue": snapshot.get("queue"),
        "job_states": {
            str(job_id): _state_name(record) or None
            for job_id, record in (lookup or {}).items()
        },
        "progress": [
            {
                "workdir": item.get("workdir"),
                "resolved_workdir": item.get("resolved_workdir"),
                "path_status": item.get("path_status"),
                "files": {
                    name: meta.get("size")
                    for name, meta in (item.get("files") or {}).items()
                    if isinstance(meta, dict)
                },
            }
            for item in progress
            if isinstance(item, dict)
        ],
        "warning_classes": snapshot.get("warning_classes") or [],
        "fatal_markers": snapshot.get("fatal_markers") or [],
        "scientific_classification": snapshot.get("scientific_classification"),
        "scientific_progress": snapshot.get("scientific_progress") or [],
        "transport_status": (snapshot.get("transport_receipt") or {}).get("status"),
        "snapshot_error": snapshot.get("error"),
        "source_failures": [
            {
                "source_id": source.get("source_id"),
                "failure_class": (source.get("error") or {}).get("failure_class"),
            }
            for source in snapshot.get("sources") or []
            if source.get("status") == "failed"
        ],
        "can_promote_to_success": False,
    }


def _progress_marker(item: JsonDict) -> str:
    files = item.get("files") if isinstance(item.get("files"), dict) else {}
    checkpoint = files.get("CONTCAR") or {}
    payload = {
        "files": {
            name: meta.get("size")
            for name, meta in sorted(files.items())
            if isinstance(meta, dict) and name in {"OUTCAR", "OSZICAR", "vasp.err"}
        },
        "tails": {
            field: hashlib.sha256(str(item.get(field) or "").encode("utf-8")).hexdigest()
            for field in ("outcar_tail", "oszicar_tail", "vasp_err_tail")
        },
    }
    if (checkpoint.get("size") or 0) > 0:
        payload["checkpoint"] = {
            "size": checkpoint["size"],
            "mtime_epoch_seconds": checkpoint.get("mtime_epoch_seconds"),
        }
    return hashlib.sha256(_json_bytes(payload)).hexdigest()


def _candidate_events(state: JsonDict, snapshot: JsonDict, snapshot_sha256: str) -> list[JsonDict]:
    monitor_id = str(state["monitor_id"])
    observed_at = str(snapshot.get("observed_at") or _utc_now())
    summary = _snapshot_summary(snapshot)
    candidates: list[JsonDict] = []

    def add(event_type: str, severity: str, key: str, details: JsonDict) -> None:
        dedupe_key = hashlib.sha256(f"{monitor_id}|{event_type}|{key}".encode()).hexdigest()
        candidates.append(
            {
                "event_id": uuid.uuid4().hex,
                "monitor_id": monitor_id,
                "event_type": event_type,
                "severity": severity,
                "observed_at": observed_at,
                "dedupe_key": dedupe_key,
                "snapshot_sha256": snapshot_sha256,
                "snapshot_path": "latest_snapshot.json",
                "details": details,
                "handled": False,
            }
        )

    previous_progress = {
        item["job_id"]: item for item in (state.get("last_summary") or {}).get("scientific_progress", [])
    }
    for job_id, convergence in (snapshot.get("scientific_convergence") or {}).items():
        if convergence.get("status") == "converged":
            add("scientific_converged", "info", f"{job_id}:{convergence.get('allocation_epoch')}", {
                "job_id": job_id, "allocation_epoch": convergence.get("allocation_epoch"),
                "qualification": convergence,
            })
    diagnosis_counts = state.setdefault("first_scf_observations", {})
    previous_counts = dict(diagnosis_counts)
    diagnosis_counts.clear()
    for progress in summary["scientific_progress"]:
        job = progress["job_id"]
        if progress["scheduler_state"] != "RUNNING":
            continue
        previous = previous_progress.get(job) or {}
        same_allocation = progress["allocation_epoch"] == previous.get("allocation_epoch")
        checkpoint = progress["checkpoint_mtime_epoch_seconds"]
        last_checkpoint = previous.get("checkpoint_mtime_epoch_seconds")
        if same_allocation and type(checkpoint) is int and (
            (type(last_checkpoint) is int and checkpoint > last_checkpoint)
            or previous.get("checkpoint_present") is False
        ):
            add("checkpoint_updated", "info", f"{job}:{progress['allocation_epoch']}:{checkpoint}", progress)
        if (
            progress["electronic_step"] is None or progress["ionic_steps_completed"] != 0
            or progress["checkpoint_present"] is not False
        ):
            continue
        count = previous_counts.get(job, 0) + 1 if same_allocation else 1
        diagnosis_counts[job] = count
        if count >= state["settings"]["stall_after"] and (
            progress["electronic_step"] != previous.get("electronic_step")
            or progress["last_output_mtime_epoch_seconds"] != previous.get("last_output_mtime_epoch_seconds")
        ):
            add(
                "scientific_progress_needs_diagnosis", "warning", f"{job}:{progress['allocation_epoch']}",
                {**progress, "reason": "output_advances_without_ionic_step_or_checkpoint",
                 "consecutive_observations": count},
            )

    status = str(snapshot.get("status") or "unknown")
    if status in {"failed", "partial", "blocked"}:
        source_failures = summary["source_failures"]
        failure_classes = [
            str(item.get("failure_class") or "") for item in source_failures
        ]
        snapshot_error = summary.get("snapshot_error")
        if isinstance(snapshot_error, dict):
            failure_classes.append(str(snapshot_error.get("failure_class") or ""))
        failure_text = " ".join(failure_classes).lower()
        transport = str(summary.get("transport_status") or "").lower()
        if status == "blocked":
            add("monitor_blocked", "error", "blocked", {"snapshot_status": status, "source_failures": source_failures})
        elif any(word in failure_text for word in ("permission", "denied", "auth")):
            add("permission_denied", "error", "permission_denied", {"source_failures": source_failures})
        elif int(state.get("consecutive_observation_failures") or 0) >= 3:
            failure_class = str(
                next((item for item in failure_classes if item), None)
                or "monitor_observation_failed"
            )
            unreachable = transport == "failed" or any(
                word in failure_text for word in ("connection", "timeout", "unreachable", "ssh")
            )
            event_type = "remote_unreachable" if unreachable else "monitor_observation_failed"
            add(event_type, "error", failure_class, {"source_failures": source_failures, "failure_class": failure_class})

    queue = summary.get("queue") if isinstance(summary.get("queue"), dict) else {}
    query = queue.get("query") if isinstance(queue.get("query"), dict) else {}
    if int(query.get("raw_match_count") or 0) > 0 and int(query.get("parsed_job_count") or 0) == 0:
        add("parse_empty", "error", "queue_parse_empty", {"queue_query": query, "parse_failures": queue.get("parse_failures") or []})

    jobs = snapshot.get("jobs") if isinstance(snapshot.get("jobs"), dict) else {}
    lookup = jobs.get("lookup_by_job") if isinstance(jobs.get("lookup_by_job"), dict) else {}
    missing_counts = state.setdefault("job_miss_counts", {})
    queue_by_job = {
        str(row.get("job_id")): row
        for row in queue.get("jobs") or []
        if isinstance(row, dict) and _state_name(row)
    }
    terminal_workdirs: set[str] = set()
    active_workdirs: set[str] = set()
    for record in [*queue_by_job.values(), *lookup.values()]:
        if not isinstance(record, dict):
            continue
        workdir = str(record.get("WorkDir") or record.get("workdir") or "")
        if workdir and (scheduler_state := _state_name(record)):
            if scheduler_state in TERMINAL_STATES:
                terminal_workdirs.add(workdir)
            else:
                active_workdirs.add(workdir)
    ended_workdirs = terminal_workdirs - active_workdirs
    previous_job_states = (state.get("last_summary") or {}).get("job_states") or {}
    for job_id in state["settings"]["job_ids"]:
        record = lookup.get(job_id)
        scheduler_state = _state_name(record)
        if scheduler_state in TERMINAL_STATES:
            missing_counts.pop(job_id, None)
            if (
                isinstance(record, dict)
                and record.get("detail_source") == "sacct"
                and (state.get("terminal_jobs") or {}).get(job_id) == scheduler_state
            ):
                continue
            event_type = "terminal"
            severity = "error" if scheduler_state in FAILED_TERMINAL_STATES else "info"
            restart_identity = (
                str(record.get("allocation_epoch") or "")
                or "|".join(
                    str(record.get(field) or "")
                    for field in ("SubmitTime", "StartTime", "Restarts", "RestartCnt")
                )
            ) if isinstance(record, dict) else ""
            add(
                event_type,
                severity,
                f"{job_id}:{scheduler_state}:{restart_identity}",
                {
                    "job_id": job_id,
                    "scheduler_state": scheduler_state,
                    "allocation_epoch": (record.get("allocation_epoch") or record.get("StartTime")) if isinstance(record, dict) else None,
                    "exit_code": record.get("ExitCode") if isinstance(record, dict) else None,
                    "scientific_success": False,
                    "scientific_converged": (snapshot.get("scientific_convergence") or {}).get(job_id, {}).get("status") == "converged",
                },
            )
        elif record is None:
            errors = jobs.get("errors_by_job") if isinstance(jobs.get("errors_by_job"), dict) else {}
            failure = (errors.get(job_id) or {}).get("failure_class")
            if (
                state["settings"].get("monitor_kind", "vasp") == "vasp"
                and (
                    job_id in queue_by_job
                    or failure in {"monitor_source_missing", "monitor_jobs_projection_failed"}
                )
            ) or (
                failure == "scheduler_job_not_found" and status != "completed"
            ):
                missing_counts.pop(job_id, None)
            elif failure == "scheduler_job_not_found":
                missing_counts[job_id] = int(missing_counts.get(job_id) or 0) + 1
                if missing_counts[job_id] >= 3:
                    add("scheduler_mismatch", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure, "consecutive_missing_observations": missing_counts[job_id]})
            elif failure and any(
                word in str(failure).lower()
                for word in ("permission", "denied", "auth", "connection", "timeout", "unreachable", "ssh")
            ):
                failure_text = str(failure).lower()
                if any(word in failure_text for word in ("permission", "denied", "auth")):
                    add("permission_denied", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure})
                elif int(state.get("consecutive_observation_failures") or 0) >= 3:
                    add("remote_unreachable", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure})
            elif failure:
                add("scheduler_mismatch", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure})
        else:
            missing_counts.pop(job_id, None)
            previous_scheduler_state = previous_job_states.get(job_id)
            if scheduler_state and previous_scheduler_state and scheduler_state != previous_scheduler_state:
                allocation = record.get("allocation_epoch") or record.get("StartTime") or ""
                add(
                    "scheduler_state_changed", "info",
                    f"{job_id}:{allocation}:{previous_scheduler_state}:{scheduler_state}",
                    {"job_id": job_id, "previous_scheduler_state": previous_scheduler_state,
                     "scheduler_state": scheduler_state},
                )
            errors = jobs.get("errors_by_job") if isinstance(jobs.get("errors_by_job"), dict) else {}
            failure = (errors.get(job_id) or {}).get("failure_class")
            if failure:
                add(
                    "scheduler_mismatch",
                    "error",
                    f"{job_id}:{failure}",
                    {"job_id": job_id, "failure_class": failure},
                )

    fatal_markers = summary.get("fatal_markers") or []
    for marker in fatal_markers:
        name = str(marker.get("marker") or "unknown")
        refs = sorted(str(value) for value in marker.get("source_refs") or [])
        eligible_refs = [
            ref
            for ref in refs
            if not any(
                ref.startswith((f"log:{workdir}/", f"parser_file:{workdir}/", f"image_file:{workdir}/", f"progress:{workdir}:"))
                for workdir in ended_workdirs
            )
        ]
        for source_ref in eligible_refs if refs else [""]:
            add("abnormal", "error", f"{source_ref}:{name}", {"marker": name, "source_ref": source_ref, "samples": marker.get("samples") or []})

    for warning in summary.get("warning_classes") or []:
        if warning.get("warning_class") != "WALLTIME_BUDGET_RISK":
            continue
        source_refs = [str(item) for item in warning.get("source_refs") or ["unknown"]]
        add(
            "walltime_budget_risk",
            "warning",
            "|".join(source_refs),
            {
                "warning_class": "WALLTIME_BUDGET_RISK",
                "rule_id": WALLTIME_RULE_ID,
                "rule_version": WALLTIME_RULE_VERSION,
                "source_refs": source_refs,
                "samples": warning.get("samples") or [],
                "minimum_electronic_loops": state["settings"].get(
                    "walltime_minimum_loops", 10
                ),
                "automatic_remote_action": "none",
            },
        )

    science = snapshot.get("scientific_classification")
    if isinstance(science, dict):
        trigger = science.get("trigger")
        if (state.get("scientific_monitoring") or {}).get("confirmed_episode_id") == science.get("episode_id") and science.get("episode_id"):
            trigger = "persistent_criterion_violation"
        event_type = {
            "suspect": "scientific_identity_suspect",
            "persistent_criterion_violation": "scientific_identity_violation_persistent",
            "evidence_unavailable": "scientific_monitor_unavailable",
        }.get(str(trigger))
        if event_type:
            key = "|".join(
                str(value or "")
                for value in (
                    science.get("profile_sha256"),
                    science.get("episode_id"),
                    trigger,
                    science.get("blocker"),
                )
            )
            add(
                event_type,
                "error",
                key,
                {
                    "profile_id": science.get("profile_id"),
                    "profile_version": science.get("profile_version"),
                    "workdir": science.get("workdir"),
                    "classification": science.get("status"),
                    "blocker": science.get("blocker"),
                    "trigger": trigger,
                    "episode_id": science.get("episode_id"),
                    "contcar_sha256": science.get("contcar_sha256"),
                    "violated_bonds": science.get("violated_bonds") or [],
                    "species_graph": science.get("species_graph"),
                    "confirmation_observations": science.get(
                        "violation_consecutive_observations"
                    ),
                    "required_confirmation_observations": science.get(
                        "confirm_observations"
                    ),
                    "automatic_remote_action": "none",
                },
            )

    from chem_compute_core.monitor_trend import (
        ObservationSample,
        SnapshotHistoryWindow,
        StallSeverity,
        append_observation,
        evaluate_stall,
    )

    histories = state.setdefault("trend_history", {})
    for progress in snapshot.get("progress") or []:
        if not isinstance(progress, dict):
            continue
        workdir = str(progress.get("workdir") or "")
        if not workdir:
            continue
        progress_error = progress.get("error") if isinstance(progress.get("error"), dict) else {}
        if progress_error.get("failure_class") == "progress_scope_ambiguous":
            add(
                "progress_scope_ambiguous",
                "warning",
                f"{workdir}:candidate-set",
                {
                    "workdir": workdir,
                    "candidate_workdirs": progress.get("candidate_workdirs") or [],
                    "reason": "multiple_nested_candidates_require_explicit_workdirs",
                },
            )
            continue
        if progress.get("path_status") != "observed":
            continue
        resolved_workdir = str(progress.get("resolved_workdir") or workdir)
        if workdir in ended_workdirs or resolved_workdir in ended_workdirs:
            histories.pop(workdir, None)
            continue
        relative_parts = None
        try:
            relative = PurePosixPath(resolved_workdir).relative_to(
                PurePosixPath(workdir)
            )
            relative_parts = relative.parts
        except ValueError:
            pass
        if relative_parts is None or len(relative_parts) > 1:
            add(
                "progress_scope_ambiguous",
                "warning",
                f"{workdir}:{resolved_workdir}",
                {
                    "workdir": workdir,
                    "resolved_workdir": resolved_workdir,
                    "reason": "nested_candidate_scope_requires_explicit_workdirs",
                },
            )
            continue
        outcar_tail = str(progress.get("outcar_tail") or "")
        if "General timing and accounting informations for this job" in outcar_tail:
            continue
        marker = _progress_marker(progress)
        previous = histories.get(workdir) or []
        window = SnapshotHistoryWindow(
            campaign_id=monitor_id,
            task_key=workdir,
            max_samples=128,
            samples=tuple(
                ObservationSample.model_validate(item)
                for item in previous[-127:]
            ),
        )
        window = append_observation(
            window,
            ObservationSample(
                observed_at=observed_at,
                observation_sha256=snapshot_sha256,
                progress_marker=marker,
            ),
        )
        histories[workdir] = [sample.model_dump(mode="json") for sample in window.samples]
        decision = evaluate_stall(window, threshold=int(state["settings"]["stall_after"]))
        if decision.severity == StallSeverity.STALLED:
            add(
                "stalled",
                "warning",
                f"{workdir}:{marker}",
                {
                    "workdir": workdir,
                    "unchanged_progress_count": decision.unchanged_progress_count,
                    "threshold": decision.threshold,
                    "evidence_sha256": decision.evidence_sha256,
                },
            )
    return candidates


def monitor_tick(
    directory: Path,
    state: JsonDict,
    snapshot_provider,
    *,
    now: float | None = None,
) -> JsonDict:
    now = time.time() if now is None else now
    _reload_monitor_settings(directory, state)
    _refresh_notification_delivery(directory, state)
    if (
        state.get("stop_requested") is True or (directory / "stop").exists()
        or (_stored_json(directory / "state.json") or {}).get("stop_requested")
    ):
        state.update(status="stopped", stop_requested=True, updated_at=_utc_now())
        return state
    if state.get("status") == "delivery_pending":
        _dispatch_pending_wakeups(directory, state)
        _finish_delivery_if_settled(directory, state, now=now)
        return state
    settings = state["settings"]
    needs_delivery_window = settings.get("monitor_kind") == "slurm" or (
        settings.get("submission_followup") and settings.get("codex_thread_id")
    )
    if now >= float(state["deadline"]):
        latest_path = directory / "latest_snapshot.json"
        latest_snapshot = _stored_json(latest_path)
        event = {
            "event_id": uuid.uuid4().hex,
            "monitor_id": str(state["monitor_id"]),
            "event_type": "monitor_completed",
            "severity": "info",
            "observed_at": _utc_now(),
            "dedupe_key": hashlib.sha256(
                f"{state['monitor_id']}|monitor_completed|deadline".encode()
            ).hexdigest(),
            "snapshot_sha256": hashlib.sha256(_json_bytes(latest_snapshot)).hexdigest()
            if latest_snapshot is not None
            else None,
            "snapshot_path": "latest_snapshot.json",
            "details": {
                "reason": "deadline_reached",
                "poll_count": state.get("poll_count", 0),
                "remaining_job_ids": sorted(
                    set(state["settings"]["job_ids"])
                    - set((state.get("terminal_jobs") or {}).keys())
                ),
                "task_complete": False,
            },
            "handled": False,
        }
        apply_notification_policy(state, [event], now=now)
        _append_event(directory, event, latest_snapshot)
        state["suppressed_event_count"] = _suppressed_event_count(directory)
        final_status = "delivery_pending" if needs_delivery_window else "expired"
        state.update(
            status=final_status,
            completion_reason="deadline_reached",
            task_complete=False,
            last_event_id=event["event_id"],
            updated_at=_utc_now(),
        )
        if final_status == "delivery_pending":
            state["delivery_deadline"] = now + TERMINAL_DELIVERY_GRACE_SECONDS
        _dispatch_pending_wakeups(directory, state)
        _finish_delivery_if_settled(directory, state, now=now)
        return state
    arguments = {
        **state["settings"],
        "timeout_seconds": min(300, max(30, int(state["settings"]["poll_seconds"]))),
    }
    if state["settings"].get("monitor_kind", "vasp") == "vasp":
        arguments.update(
            include_parser_files=False,
            include_structure_files=bool(state["settings"].get("scientific_profile")),
            lines=DEFAULT_MONITOR_LINES,
            include_convergence_evidence=bool(settings.get("notification_policy_version")),
        )
    try:
        snapshot = snapshot_provider(arguments)
        if not isinstance(snapshot, dict):
            raise TypeError("monitor_snapshot_result_invalid")
    except Exception as exc:
        snapshot = {"status": "failed", "error": {"failure_class": type(exc).__name__}}
    if state["settings"].get("monitor_kind", "vasp") == "vasp":
        _apply_scientific_profile(state, snapshot)
        snapshot["scientific_progress"] = _vasp_scientific_progress(snapshot, state["settings"])
        if settings.get("notification_policy_version"):
            _apply_convergence_evidence(state, snapshot)
    serialized = _json_bytes(snapshot)
    snapshot_sha256 = hashlib.sha256(serialized).hexdigest()
    _atomic_json(directory / "latest_snapshot.json", snapshot)
    state["poll_count"] = int(state.get("poll_count") or 0) + 1
    state["sampled_count"] = state["poll_count"]
    state["last_snapshot_sha256"] = snapshot_sha256
    state["last_observed_at"] = snapshot.get("observed_at") or _utc_now()
    state["last_sampled_at"] = state["last_observed_at"]
    if snapshot.get("status") == "completed":
        state["last_valid_sampled_at"] = state["last_sampled_at"]
    summary = _snapshot_summary(snapshot)
    state["last_snapshot_status"] = snapshot.get("status")
    if snapshot.get("status") in {"failed", "partial", "blocked"}:
        state["consecutive_observation_failures"] = int(state.get("consecutive_observation_failures") or 0) + 1
    else:
        state["consecutive_observation_failures"] = 0
    emitted = []
    candidates = _candidate_events(state, snapshot, snapshot_sha256)
    apply_notification_policy(state, candidates, now=now)
    state["last_summary"] = summary
    terminal_jobs = state.setdefault("terminal_jobs", {})
    lookup = (snapshot.get("jobs") or {}).get("lookup_by_job") or {}
    # A missing lookup is not proof of completion. Clear any cached terminal
    # observation so a later allocation or accounting result must be observed.
    for requested_job_id in state["settings"]["job_ids"]:
        record = lookup.get(requested_job_id)
        if record is None or _state_name(record) not in TERMINAL_STATES:
            terminal_jobs.pop(str(requested_job_id), None)
    for event in candidates:
        if event["event_type"] == "terminal":
            job_id = str(event["details"].get("job_id") or "")
            if job_id:
                terminal_jobs[job_id] = event["details"].get("scheduler_state")
    requested_job_ids = set(state["settings"]["job_ids"])
    terminal_event_detected = bool(requested_job_ids) and requested_job_ids.issubset(
        terminal_jobs
    )
    for event in candidates:
        if _append_event(directory, event, snapshot):
            emitted.append(event)
            state["last_event_id"] = event["event_id"]
    state["updated_at"] = _utc_now()
    unhandled_events = _load_events(directory, limit=10000)
    state["suppressed_event_count"] = _suppressed_event_count(directory)
    has_unhandled_events = any(not event.get("handled") and (event.get("notification") or {}).get("eligible", True) for event in unhandled_events)
    if terminal_event_detected:
        state["completion_reason"] = "all_jobs_terminal"
        if needs_delivery_window:
            state["status"] = "delivery_pending"
            state["delivery_deadline"] = now + TERMINAL_DELIVERY_GRACE_SECONDS
        else:
            state["status"] = "completed"
    elif has_unhandled_events:
        state["status"] = "event_ready"
    elif float(state["deadline"]) <= now + int(state["settings"]["poll_seconds"]):
        state["status"] = "running"
    else:
        state["status"] = "monitoring"
    wakeup = _dispatch_pending_wakeups(directory, state)
    if wakeup is not None:
        state["last_wakeup"] = wakeup
    _finish_delivery_if_settled(directory, state, now=now)
    return state


def _apply_convergence_evidence(state: JsonDict, snapshot: JsonDict) -> None:
    from chem_compute_vasp.monitor_convergence import assess_monitor_convergence

    settings = state["settings"]
    results = {}
    for job_id in settings["job_ids"]:
        job = ((snapshot.get("jobs") or {}).get("lookup_by_job") or {}).get(job_id) or {}
        workdir = job.get("WorkDir")
        evidence = (snapshot.get("convergence_evidence") or {}).get(workdir) or {}
        result = {"status": "unknown", "blockers": ["exact_allocation_evidence_unavailable"]}
        started = None
        with contextlib.suppress(ValueError, TypeError):
            started = datetime.fromisoformat(str(job.get("StartTime") or "").replace("Z", "+00:00"))
            if started.tzinfo is None:
                offset = evidence.get("timezone_offset_seconds")
                started = started.replace(tzinfo=timezone(timedelta(seconds=offset))) if type(offset) is int else None
        mtime = evidence.get("outcar_mtime")
        if (
            workdir in settings.get("workdirs", []) and started is not None
            and isinstance(mtime, (float, int)) and mtime >= started.timestamp()
            and evidence.get("workdir") == workdir
        ):
            result = assess_monitor_convergence(
                evidence, identity=snapshot.get("scientific_classification"),
                require_identity=bool(settings.get("scientific_profile")),
            )
        result["allocation_epoch"] = job.get("allocation_epoch") or job.get("StartTime")
        results[job_id] = result
    snapshot["scientific_convergence"] = results
    state["scientific_convergence"] = results


def _snapshot_provider(arguments: JsonDict) -> JsonDict:
    if arguments.get("monitor_kind", "vasp") == "slurm":
        from servers.remote_slurm_monitor import remote_slurm_monitor_snapshot

        return remote_slurm_monitor_snapshot(arguments)
    from servers.remote_monitor_snapshot import remote_vasp_monitor_snapshot

    return remote_vasp_monitor_snapshot(arguments)


def _structure_evidence(
    snapshot: JsonDict,
    *,
    workdir: str,
    filename: str,
) -> tuple[str | None, bool, str | None]:
    expected_path = str(PurePosixPath(workdir) / filename)
    for item in snapshot.get("logs") or []:
        if not isinstance(item, dict) or item.get("logical_name") != filename:
            continue
        observation = item.get("path_observation")
        if not isinstance(observation, dict):
            continue
        requested = str(observation.get("requested_path") or "")
        if requested != expected_path:
            continue
        if observation.get("status") != "observed":
            return None, False, str(
                (observation.get("error") or {}).get("failure_class")
                or f"science_{filename.lower()}_not_observed"
            )
        return str(item.get("tail") or ""), bool(item.get("truncated")), None
    return None, False, f"science_{filename.lower()}_not_in_snapshot"


def _apply_scientific_profile(state: JsonDict, snapshot: JsonDict) -> None:
    raw_profile = (state.get("settings") or {}).get("scientific_profile")
    if not isinstance(raw_profile, dict):
        return
    try:
        profile = IntactAdsorbateMonitorProfile.model_validate(raw_profile)
    except Exception as exc:
        snapshot["scientific_classification"] = {
            "profile_id": ADSORBATE_IDENTITY_PROFILE_ID,
            "profile_version": ADSORBATE_IDENTITY_PROFILE_VERSION,
            "status": "unknown",
            "blocker": f"science_profile_invalid:{type(exc).__name__}",
            "can_promote_to_success": False,
        }
        return

    poscar_text, poscar_truncated, poscar_error = _structure_evidence(
        snapshot, workdir=profile.workdir, filename="POSCAR"
    )
    contcar_text, contcar_truncated, contcar_error = _structure_evidence(
        snapshot, workdir=profile.workdir, filename="CONTCAR"
    )
    profile_payload = profile.model_dump(mode="json")
    profile_sha256 = hashlib.sha256(_json_bytes(profile_payload)).hexdigest()
    state_profile = state.setdefault("scientific_monitoring", {})
    if state_profile.get("profile_sha256") != profile_sha256:
        state_profile.clear()
        state_profile.update(
            profile_sha256=profile_sha256,
            input_poscar_sha256=None,
            last_contcar_sha256=None,
            violation_consecutive_observations=0,
            active_episode_id=None,
            active_violation_bonds=None,
            confirmed_episode_id=None,
        )

    if poscar_error or contcar_error:
        classification = {
            "profile_id": profile.profile_id,
            "profile_version": profile.profile_version,
            "profile_sha256": profile_sha256,
            "workdir": profile.workdir,
            "status": "unknown",
            "blocker": poscar_error or contcar_error,
            "automatic_remote_action": "none",
            "evidence_refs": [item.model_dump(mode="json") for item in profile.evidence_refs],
            "can_promote_to_success": False,
        }
        if (poscar_error and poscar_error != "science_poscar_not_observed") or (
            contcar_error and contcar_error != "science_contcar_not_observed"
        ):
            classification["trigger"] = "evidence_unavailable"
        snapshot["scientific_classification"] = classification
        return

    classification = observe_intact_adsorbate(
        poscar_text=poscar_text,
        contcar_text=contcar_text,
        profile=profile,
        bound_poscar_sha256=state_profile.get("input_poscar_sha256"),
        poscar_truncated=poscar_truncated,
        contcar_truncated=contcar_truncated,
    )
    classification["profile_sha256"] = profile_sha256
    classification["confirm_observations"] = profile.confirm_observations
    classification["automatic_remote_action"] = "none"
    geometry_sha256 = classification.get("contcar_sha256")
    if classification.get("status") in {
        "intact_observed",
        "criterion_violated",
        "species_graph_changed",
    }:
        observed_poscar_sha256 = classification.get("poscar_sha256")
        if not state_profile.get("input_poscar_sha256"):
            state_profile["input_poscar_sha256"] = observed_poscar_sha256
        classification["bound_poscar_sha256"] = state_profile.get("input_poscar_sha256")
    if not geometry_sha256 or classification.get("status") not in {
        "intact_observed",
        "criterion_violated",
        "species_graph_changed",
    }:
        if classification.get("blocker") != "science_current_contcar_missing":
            classification["trigger"] = "evidence_unavailable"
        snapshot["scientific_classification"] = classification
        return

    unique_geometry = geometry_sha256 != state_profile.get("last_contcar_sha256")
    classification["unique_geometry_observation"] = unique_geometry
    if not unique_geometry:
        classification["violation_consecutive_observations"] = state_profile.get(
            "violation_consecutive_observations", 0
        )
        classification["episode_id"] = state_profile.get("active_episode_id")
        snapshot["scientific_classification"] = classification
        return
    state_profile["last_contcar_sha256"] = geometry_sha256

    if classification["status"] == "intact_observed":
        state_profile["violation_consecutive_observations"] = 0
        state_profile["active_episode_id"] = None
        state_profile["active_violation_bonds"] = None
        state_profile["confirmed_episode_id"] = None
        classification["violation_consecutive_observations"] = 0
        snapshot["scientific_classification"] = classification
        return

    violating_bonds = classification.get("violated_bonds") or []
    bond_key = [
        [int(item["atom_i"]), int(item["atom_j"])]
        for item in violating_bonds
        if isinstance(item, dict)
    ]
    graph = classification.get("species_graph")
    if classification.get("status") == "species_graph_changed" and isinstance(graph, dict):
        bond_key = [
            "graph",
            graph.get("initial_components"),
            graph.get("current_components"),
        ]
    if (
        state_profile.get("active_episode_id") is None
        or state_profile.get("active_violation_bonds") != bond_key
    ):
        episode_id = hashlib.sha256(
            f"{profile_sha256}|{geometry_sha256}|{bond_key}".encode()
        ).hexdigest()
        state_profile["active_episode_id"] = episode_id
        state_profile["active_violation_bonds"] = bond_key
        state_profile["violation_consecutive_observations"] = 0
        state_profile["confirmed_episode_id"] = None
        classification["trigger"] = "suspect"
    consecutive = int(state_profile.get("violation_consecutive_observations") or 0) + 1
    state_profile["violation_consecutive_observations"] = consecutive
    episode_id = str(state_profile.get("active_episode_id"))
    classification.update(
        episode_id=episode_id,
        violation_consecutive_observations=consecutive,
    )
    if (
        consecutive >= profile.confirm_observations
        and state_profile.get("confirmed_episode_id") != episode_id
    ):
        classification["trigger"] = "persistent_criterion_violation"
        state_profile["confirmed_episode_id"] = episode_id
    snapshot["scientific_classification"] = classification


def _sdk_resume_thread(state: JsonDict) -> str | None:
    binding = state.get("sdk_resume_binding")
    settings = state.get("settings")
    wakeup = state.get("codex_wakeup")
    if not all(isinstance(value, dict) for value in (binding, settings, wakeup)):
        return None
    thread_id = binding.get("thread_id")
    if (
        not isinstance(thread_id, str)
        or not thread_id
        or thread_id != settings.get("codex_thread_id")
        or thread_id != wakeup.get("thread_id")
        or wakeup.get("enabled") is not True
    ):
        return None
    return thread_id


def _block_changed_worker(directory: Path, state: JsonDict) -> None:
    error = "worker_source_changed"
    latest_path = directory / "latest_snapshot.json"
    latest_snapshot = _stored_json(latest_path)
    event = {
        "event_id": uuid.uuid4().hex,
        "monitor_id": str(state["monitor_id"]),
        "event_type": "monitor_blocked",
        "severity": "error",
        "observed_at": _utc_now(),
        "dedupe_key": hashlib.sha256(
            f"{state['monitor_id']}|monitor_blocked|{error}".encode()
        ).hexdigest(),
        "snapshot_sha256": hashlib.sha256(_json_bytes(latest_snapshot)).hexdigest()
        if latest_snapshot is not None
        else None,
        "snapshot_path": "latest_snapshot.json",
        "details": {"failure_class": error},
        "handled": False,
    }
    _append_event(directory, event, latest_snapshot)
    state.update(status="blocked", error=error, last_event_id=event["event_id"], updated_at=_utc_now())
    # Neither a legacy recipient nor an incompatible delivery queue is reusable.
    _atomic_json(directory / "state.json", state)


def run_worker(directory: Path) -> None:
    with _file_lock(directory / "worker.lock"):
        state = _read_state(directory)
        _write_heartbeat(directory, state)
        fingerprint = _source_fingerprint()
        if fingerprint != state.get("source_sha256"):
            binding = state.get("sdk_resume_binding")
            if (
                _sdk_resume_thread(state)
                and binding.get("version") == MONITOR_RESUME_VERSION
                and state["settings"].get("monitor_kind") in {"slurm", "vasp"}
            ):
                state.update(source_sha256=fingerprint, updated_at=_utc_now())
                _save_worker_state(directory, state)
            else:
                _block_changed_worker(directory, state)
                return
        try:
            while True:
                state = monitor_tick(directory, state, _snapshot_provider)
                _write_heartbeat(directory, state)
                if state.get("status") == "delivery_pending":
                    delivery_status = _finish_delivery_if_settled(directory, state)
                    if delivery_status == "delivery_pending":
                        _save_worker_state(directory, state)
                        time.sleep(DELIVERY_RETRY_INTERVAL_SECONDS)
                        continue
                _save_worker_state(directory, state)
                if state["status"] in {
                    "stopped",
                    "expired",
                    "completed",
                    "delivery_failed",
                    "delivery_uncertain",
                    "failed",
                    "blocked",
                }:
                    return
                interval = int(state["settings"]["poll_seconds"])
                for _ in range(interval):
                    if (
                        _reload_monitor_settings(directory, state)
                        or
                        (directory / "stop").exists()
                        or (_stored_json(directory / "state.json") or {}).get("stop_requested")
                        or time.time() >= float(state["deadline"])
                    ):
                        break
                    time.sleep(1)
        except BaseException as exc:
            error = f"worker_crash:{type(exc).__name__}"
            latest_path = directory / "latest_snapshot.json"
            latest_snapshot = _stored_json(latest_path)
            event = {
                "event_id": uuid.uuid4().hex,
                "monitor_id": str(state["monitor_id"]),
                "event_type": "worker_failed",
                "severity": "error",
                "observed_at": _utc_now(),
                "dedupe_key": hashlib.sha256(
                    f"{state['monitor_id']}|worker_failed|{error}".encode()
                ).hexdigest(),
                "snapshot_sha256": hashlib.sha256(_json_bytes(latest_snapshot)).hexdigest()
                if latest_snapshot is not None
                else None,
                "snapshot_path": "latest_snapshot.json",
                "details": {"failure_class": error},
                "handled": False,
            }
            _append_event(directory, event, latest_snapshot)
            state.update(status="failed", error=error, last_event_id=event["event_id"], updated_at=_utc_now())
            wakeup = _dispatch_pending_wakeups(directory, state)
            if wakeup is not None:
                state["last_wakeup"] = wakeup
            _save_worker_state(directory, state)
            raise


def _update_monitor(directory: Path, arguments: JsonDict) -> JsonDict:
    allowed = {*NOTIFICATION_FIELDS, "wake_on", "poll_seconds", "scientific_profile", "stall_after", "walltime_minimum_loops"}
    unexpected = set(arguments) - allowed - {"action", "monitor_id", "project_root", "evidence_root"}
    if unexpected:
        raise ValueError("monitor_update_immutable_fields:" + ",".join(sorted(unexpected)))
    with _file_lock(directory / "wakeup.lock"), _file_lock(directory / "settings.lock"):
        state = _read_state(directory)
        if not state.get("notification_policy_version") and _worker_is_alive(directory) is not False:
            return {"status": "worker_upgrade_required", "monitor_id": state["monitor_id"],
                    "reason": "正在运行的旧版进程不支持热更新; 保留其控制与读取, 升级工作进程后可使用同一监视器 ID。"}
        changes = {key: value for key, value in arguments.items() if key in allowed}
        merged = {**state["settings"], **changes}
        # Re-select profile defaults only when policy selection changes, never replay old events.
        if {"notification_profile", "monitoring_intent"} & changes.keys() and "wake_on" not in changes:
            merged.pop("wake_on", None)
            for field in ("abnormal_min_consecutive", "stalled_min_consecutive", "identity_violation_min_consecutive", "cooldown_seconds", "notification_reason"):
                if field not in changes:
                    merged.pop(field, None)
        elif "wake_on" in changes and "notification_profile" not in changes:
            merged["notification_profile"] = "custom"
        original_max = merged["max_seconds"]
        merged["max_seconds"] = max(original_max, merged.get("poll_seconds", 180))
        settings = _validated_start(merged)
        settings["max_seconds"] = original_max
        if state["settings"].get("submission_followup"):
            settings["submission_followup"] = True
        revision = int(state.get("settings_revision") or 0) + 1
        _atomic_json(directory / "settings.json", {
            "revision": revision, "settings": settings, "updated_at": _utc_now(),
        })
        _reload_monitor_settings(directory, state)
        return {
            "status": "updated", "monitor_id": state["monitor_id"], "settings_revision": revision,
            "deadline": datetime.fromtimestamp(state["deadline"], UTC).isoformat(),
            "settings": settings, "worker_reload": "next_poll_or_sleep_check",
            "remote_job_changed": False,
        }


def background_monitor_control(arguments: JsonDict) -> JsonDict:
    action = str(arguments.get("action") or "").strip().lower()
    if action == "start":
        return _start(arguments)
    if action == "recover_all":
        return recover_background_monitors(arguments.get("evidence_root"))
    monitor_id = str(arguments.get("monitor_id") or "")
    directory = _monitor_directory(arguments, monitor_id)
    state = _read_state(directory)
    if action == "update":
        return _update_monitor(directory, arguments)
    if action != "recover":
        state = _refresh_worker_state(directory, state)
    if action == "recover":
        if state.get("status") not in RECOVERY_ACTIVE_STATES:
            return {
                "status": "not_recoverable",
                "monitor_id": monitor_id,
                "monitor_status": state.get("status"),
                "can_promote_to_success": False,
            }
        with _file_lock(directory / "recovery.lock"):
            alive = _worker_is_alive(directory)
            state = _read_state(directory)
            if state.get("status") not in RECOVERY_ACTIVE_STATES:
                return {
                    "status": "not_recoverable",
                    "monitor_id": monitor_id,
                    "monitor_status": state.get("status"),
                    "can_promote_to_success": False,
                }
            if alive is not False and _stored_json(directory / "process.json") is not None:
                return {
                    "status": "already_running" if alive else "worker_status_unknown",
                    "monitor_id": monitor_id,
                    "monitor_status": state.get("status"),
                    "can_promote_to_success": False,
                }
            try:
                state.update(
                    status=_recovering_status(state),
                    updated_at=_utc_now(),
                    recovery_count=int(state.get("recovery_count") or 0) + 1,
                )
                _atomic_json(directory / "state.json", state)
                pid = _spawn_worker(directory)
            except OSError as exc:
                state.update(status="failed", error=f"worker_restart_failed:{type(exc).__name__}", updated_at=_utc_now())
                _atomic_json(directory / "state.json", state)
                return {"status": "failed", "monitor_id": monitor_id, "error": state["error"]}
            _append_registry_event(directory, action="recovered", pid=pid)
            return {"status": "recovered", "monitor_id": monitor_id, "pid": pid, "can_promote_to_success": False}
    if action == "status":
        _refresh_notification_delivery(directory, state)
        state["suppressed_event_count"] = _suppressed_event_count(directory)
        state["effective_notification_profile"] = state["settings"].get("effective_notification_profile", "legacy")
        return {
            "status": "ok",
            "monitor": state,
            "recent_events": _load_events(directory, limit=10),
            "recent_wakeups": _load_wakeup_receipts(directory)[-10:],
            "latest_snapshot_ref": "chem-monitor://" + monitor_id + "/latest",
            "can_promote_to_success": False,
        }
    if action == "events":
        limit = arguments.get("limit", 100)
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("monitor_event_limit_out_of_range")
        unhandled_only = arguments.get("unhandled_only", True) is not False
        events = _load_events(directory, limit=limit)
        if unhandled_only:
            events = [event for event in events if not event.get("handled")]
        return {"status": "ok", "monitor_id": monitor_id, "events": events, "can_promote_to_success": False}
    if action == "snapshot":
        snapshot_ref = arguments.get("snapshot_ref")
        if snapshot_ref is not None:
            prefix = "chem-monitor://" + monitor_id + "/"
            if not isinstance(snapshot_ref, str) or not snapshot_ref.startswith(prefix):
                raise ValueError("monitor_snapshot_ref_invalid")
            reference_value = snapshot_ref[len(prefix):]
            if reference_value == "latest":
                expected_hash = str(state.get("last_snapshot_sha256") or "")
                snapshot_path = directory / "latest_snapshot.json"
            elif re.fullmatch(r"[0-9a-f]{64}", reference_value):
                expected_hash = reference_value
                snapshot_path = directory / f"snapshot-{expected_hash}.json"
            else:
                raise ValueError("monitor_snapshot_ref_invalid")
            snapshot = _stored_json(snapshot_path)
            if snapshot is None or snapshot_path.is_symlink():
                raise ValueError("monitor_snapshot_missing")
            digest = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
            if not expected_hash or digest != expected_hash:
                raise ValueError("monitor_snapshot_hash_mismatch")
            return {
                "status": "ok",
                "snapshot_ref": snapshot_ref,
                "snapshot_sha256": digest,
                "snapshot": snapshot,
                "can_promote_to_success": False,
            }
        event_id = str(arguments.get("event_id") or "")
        events = _load_events(directory, limit=10000)
        event = next((item for item in events if item.get("event_id") == event_id), None)
        if event is None:
            raise ValueError("monitor_event_id_unknown")
        expected_hash = event.get("snapshot_sha256")
        if expected_hash is None:
            return {
                "status": "ok",
                "event_id": event_id,
                "snapshot": None,
                "details": event.get("details") or {},
                "can_promote_to_success": False,
            }
        snapshot_name = str(event.get("snapshot_path") or f"snapshot-{expected_hash}.json")
        snapshot_path = directory / snapshot_name
        if snapshot_path.parent != directory or not re.fullmatch(
            r"snapshot-[0-9a-f]{64}\.json", snapshot_name
        ):
            raise ValueError("monitor_snapshot_path_invalid")
        snapshot = _stored_json(snapshot_path)
        if snapshot is None or snapshot_path.is_symlink():
            raise ValueError("monitor_snapshot_missing")
        digest = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
        if digest != expected_hash:
            raise ValueError("monitor_snapshot_hash_mismatch")
        return {
            "status": "ok",
            "event_id": event_id,
            "snapshot_sha256": digest,
            "snapshot_ref": event.get("snapshot_ref"),
            **({"first_snapshot_sha256": event["first_snapshot_sha256"]}
               if event.get("first_snapshot_sha256") else {}),
            "snapshot": snapshot,
            "can_promote_to_success": False,
        }
    if action == "acknowledge":
        legacy_worker = monitor_storage.legacy_worker_storage(directory)
        event_ids = [str(value) for value in arguments.get("event_ids") or []]
        if not event_ids or len(event_ids) > 100 or len(event_ids) != len(set(event_ids)):
            raise ValueError("monitor_event_ids_required_or_invalid")
        known = {str(item.get("event_id")) for item in _load_events(directory, limit=10000)}
        unknown = sorted(set(event_ids) - known)
        if unknown:
            raise ValueError("monitor_event_id_unknown")
        with _file_lock(directory / "handled.lock"):
            for event in _load_events(directory, limit=10000):
                if event["event_id"] in event_ids and not event.get("handled"):
                    event.update(handled=True, handled_at=_utc_now())
                    monitor_storage.write(directory, "event:" + event["event_id"], event)
                    if legacy_worker:
                        with (directory / "handled.jsonl").open("a", encoding="utf-8") as handle:
                            handle.write(json.dumps({
                                "event_id": event["event_id"], "handled_at": event["handled_at"],
                            }) + "\n")
        return {"status": "acknowledged", "monitor_id": monitor_id, "event_ids": event_ids}
    if action == "stop":
        if state.get("status") in {
            "stopped", "expired", "completed", "delivery_failed", "delivery_uncertain",
            "failed", "blocked",
        }:
            return {"status": state.get("status"), "monitor_id": monitor_id, "stop_requested": False}
        legacy_worker = monitor_storage.legacy_worker_storage(directory)
        state.update(status="stop_requested", stop_requested=True, updated_at=_utc_now())
        if legacy_worker:
            (directory / "stop").touch(exist_ok=True)
        else:
            _atomic_json(directory / "state.json", state)
        return {"status": "stop_requested", "monitor_id": monitor_id, "remote_job_touched": False}
    raise ValueError("monitor_action_invalid")


def _guarded(arguments: JsonDict) -> JsonDict:
    try:
        return background_monitor_control(arguments)
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        return {"status": "blocked", "blockers": [str(exc)], "can_promote_to_success": False}
    except Exception as exc:
        return {
            "status": "failed",
            "blockers": [f"background_monitor_handler_exception:{type(exc).__name__}"],
            "can_promote_to_success": False,
        }


def _scientific_profile_schema(*, schema_path: str = "#/properties/scientific_profile") -> JsonDict:
    schema = IntactAdsorbateMonitorProfile.model_json_schema()

    def rebase(value):
        if isinstance(value, dict):
            return {
                key: (
                    child.replace(
                        "#/$defs/", schema_path + "/$defs/"
                    )
                    if key == "$ref" and isinstance(child, str)
                    else rebase(child)
                )
                for key, child in value.items()
            }
        if isinstance(value, list):
            return [rebase(item) for item in value]
        return value

    return rebase(schema)


def background_monitor_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_background_monitor",
            description=(
                "Start or control a bounded detached read-only monitor. The default vasp mode observes "
                "Slurm plus VASP progress and markers; monitor_kind=slurm observes exact Slurm job IDs "
                "for any engine without reading calculation files. Selected events queue a message to "
                "the bound Codex thread after notification policy and debounce. Agent chooses notification_profile "
                "without a user menu; auto records its effective choice. update preserves ID, deadline and bindings. "
                "Chinese wake messages put readable progress and next steps first and tool references below. status "
                "returns latest_snapshot_ref for direct action=snapshot use; event snapshot_refs are SHA-256 verified. "
                "Sampling is silent; the worker never submits, cancels, restarts, "
                "or writes to remote calculation directories. Scheduler completion does not establish "
                "scientific success."
            ),
            input_schema={
                **object_schema(
                    {
                    "action": {"type": "string", "enum": ["start", "update", "status", "events", "snapshot", "acknowledge", "stop", "recover", "recover_all"]},
                    "monitor_id": {"type": "string"},
                    "event_id": {"type": "string"},
                    "snapshot_ref": {
                        "type": "string",
                        "description": "chem-monitor://<monitor_id>/latest or a snapshot SHA-256 reference from status/events.",
                    },
                    "evidence_root": {"type": "string"},
                    "monitor_kind": {"type": "string", "enum": ["vasp", "slurm"], "default": "vasp"},
                    "project_root": {"type": "string"},
                    "codex_thread_id": {
                        "type": "string",
                        "description": "Codex thread identifier for event delivery. SDK calls bind this to host-provided request metadata. Slurm mode requires an explicit request binding or caller argument and never infers a chat from shared process environment; only legacy direct VASP calls may use the validated CODEX_THREAD_ID compatibility source.",
                    },
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "queue_workdir_prefix": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": MAX_JOB_IDS, "uniqueItems": True},
                    "task_ref": {"type": "string", "maxLength": 4096},
                    "task_refs": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1, "maxLength": 4096},
                        "maxItems": MAX_TASK_REFS,
                        "uniqueItems": True,
                    },
                    "workdirs": {"type": "array", "items": {"type": "string"}, "maxItems": MAX_WORKDIRS, "uniqueItems": True},
                    "poll_seconds": {"type": "integer", "minimum": 15, "maximum": MAX_POLL_SECONDS, "default": 180},
                    **notification_schema(),
                    "max_seconds": {"type": "integer", "minimum": 60, "maximum": MAX_RUNTIME_SECONDS, "default": 86400},
                    "stall_after": {
                        "type": "integer",
                        "minimum": 3,
                        "maximum": 128,
                        "description": "VASP mode only; when omitted, the runtime uses 6 observations.",
                    },
                    "walltime_minimum_loops": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "description": "VASP mode only; when omitted, the runtime uses 10 loops. Emit a read-only walltime-risk event when the most recent OUTCAR LOOP time times this count exceeds the remaining finite Slurm TimeLimit. This is an estimate, not a convergence or completion prediction.",
                    },
                    "wake_on": {
                        "type": "array",
                        "items": {"type": "string", "enum": list(WAKEUP_EVENT_TYPE_NAMES)},
                        "uniqueItems": True,
                        "description": "Candidate wake types, further filtered by debounce/cooldown. Omitted uses the effective profile; explicit list without a profile selects custom. [] records without waking.",
                    },
                    "scientific_profile": {
                        "description": (
                            "Optional evidence-bound VASP scientific monitor profile. "
                            "The intact-adsorbate profile requires explicit atom mapping, "
                            "required bonds, per-bond distance criteria, evidence refs, and "
                            "one exact remote workdir. It only alerts; it never stops or repairs jobs."
                        ),
                        **_scientific_profile_schema(),
                        "type": ["object", "null"],
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 100},
                    "unhandled_only": {"type": "boolean", "default": True},
                    "event_ids": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 100, "uniqueItems": True},
                    },
                    required=["action"],
                ),
                "allOf": [
                    {
                        "if": {
                            "properties": {
                                "action": {"const": "start"},
                                "monitor_kind": {"const": "slurm"},
                            },
                            "required": ["action", "monitor_kind"],
                        },
                        "then": {
                            "required": ["project_root", "target", "job_ids", "monitor_kind"]
                        },
                    },
                    {
                        "if": {
                            "properties": {"action": {"const": "start"}},
                            "required": ["action"],
                        },
                        "then": {
                            "if": {
                                "properties": {"monitor_kind": {"const": "slurm"}},
                                "required": ["monitor_kind"],
                            },
                            "else": {"required": ["project_root", "target", "remote_root", "job_ids"]},
                        },
                    }
                ],
            },
            handler=_guarded,
            annotations={
                "title": "Control a background compute monitor",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        )
    ]


def submission_monitor_options_schema() -> JsonDict:
    return object_schema({
        **notification_schema(),
        "wake_on": {"type": "array", "items": {"type": "string", "enum": list(WAKEUP_EVENT_TYPE_NAMES)}, "uniqueItems": True},
        "scientific_profile": _scientific_profile_schema(schema_path="#/properties/monitor_options/properties/scientific_profile"),
        "stall_after": {"type": "integer", "minimum": 3, "maximum": 128},
        "walltime_minimum_loops": {"type": "integer", "minimum": 1, "maximum": 100},
    })


if __name__ == "__main__":
    run_worker(Path(sys.argv[1]).resolve())
