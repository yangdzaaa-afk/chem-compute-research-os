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
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

if __name__ == "__main__":
    _worker_root = Path(__file__).resolve().parents[2]
    for _package_source in sorted((_worker_root / "packages").glob("*/src")):
        sys.path.insert(0, str(_package_source))
    sys.path.insert(0, str(Path(__file__).resolve().parent))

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
from chem_compute_vasp.walltime_monitor import WALLTIME_RULE_ID, WALLTIME_RULE_VERSION
from chem_mcp_shared import (
    JsonDict,
    ToolSpec,
    object_schema,
    remote_read_path_blocker,
)
from servers.authorization import assert_no_reparse_path, configured_authorization_context

MONITOR_SCHEMA = "chem.compute.background-monitor.v1"
MAX_JOB_IDS = 64
MAX_WORKDIRS = 32
MAX_POLL_SECONDS = 3600
MAX_RUNTIME_SECONDS = 604800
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
WAKEUP_EVENT_TYPES = frozenset(
    {
        "abnormal",
        "monitor_blocked",
        "monitor_completed",
        "monitor_observation_failed",
        "parse_empty",
        "permission_denied",
        "progress_scope_ambiguous",
        "remote_unreachable",
        "scheduler_mismatch",
        "scientific_identity_violation_persistent",
        "scientific_identity_suspect",
        "scientific_monitor_unavailable",
        "stalled",
        "walltime_budget_risk",
        "terminal",
        "worker_failed",
    }
)
WAKEUP_EVENT_TYPE_NAMES = tuple(sorted(WAKEUP_EVENT_TYPES))
DEFAULT_WAKEUP_EVENT_TYPES = frozenset(
    {
        "terminal",
        "abnormal",
        "stalled",
        "parse_empty",
        "scheduler_mismatch",
        "remote_unreachable",
        "permission_denied",
        "progress_scope_ambiguous",
        "scientific_identity_suspect",
        "scientific_identity_violation_persistent",
        "scientific_monitor_unavailable",
        "walltime_budget_risk",
        "monitor_blocked",
        "worker_failed",
    }
)
WAKEUP_TIMEOUT_SECONDS = 30
MAX_WAKEUP_ATTEMPTS = 3
WAKEUP_ATTEMPT_LEASE_SECONDS = 120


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
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex)
    with temporary.open("xb") as stream:
        stream.write(_json_bytes(value))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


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


def _codex_thread_id(arguments: JsonDict) -> str | None:
    raw = arguments.get("codex_thread_id")
    if raw is None:
        raw = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
    if raw is None or not str(raw).strip():
        return None
    value = str(raw).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise ValueError("monitor_codex_thread_id_invalid")
    return value


def _validated_start(arguments: JsonDict) -> JsonDict:
    from chem_mcp_shared import normalize_remote_target

    target = str(arguments.get("target") or "").strip()
    if not target:
        raise ValueError("monitor_target_required")
    target = normalize_remote_target(target)
    remote_root = str(arguments.get("remote_root") or "").strip()
    if not remote_root.startswith("/") or ".." in remote_root.split("/"):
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
    if any(remote_read_path_blocker(path, remote_root=remote_root) for path in workdirs):
        raise ValueError("monitor_workdir_outside_remote_root")
    queue_prefix = str(arguments.get("queue_workdir_prefix") or remote_root).strip()
    if remote_read_path_blocker(queue_prefix, remote_root=remote_root):
        raise ValueError("monitor_queue_prefix_outside_remote_root")
    poll_seconds = arguments.get("poll_seconds", 60)
    max_seconds = arguments.get("max_seconds", 86400)
    stall_after = arguments.get("stall_after", 6)
    walltime_minimum_loops = arguments.get("walltime_minimum_loops", 10)
    wake_on = arguments.get("wake_on")
    if wake_on is None:
        wake_on = sorted(DEFAULT_WAKEUP_EVENT_TYPES)
    elif type(wake_on) is not list or len(wake_on) > len(WAKEUP_EVENT_TYPE_NAMES):
        raise ValueError("monitor_wake_on_invalid")
    else:
        if any(type(value) is not str or value not in WAKEUP_EVENT_TYPES for value in wake_on):
            raise ValueError("monitor_wake_on_invalid")
        if len(set(wake_on)) != len(wake_on):
            raise ValueError("monitor_wake_on_invalid")
    if type(poll_seconds) is not int or not 15 <= poll_seconds <= MAX_POLL_SECONDS:
        raise ValueError("monitor_poll_seconds_out_of_range")
    if type(max_seconds) is not int or not poll_seconds <= max_seconds <= MAX_RUNTIME_SECONDS:
        raise ValueError("monitor_max_seconds_out_of_range")
    if type(stall_after) is not int or not 3 <= stall_after <= 128:
        raise ValueError("monitor_stall_after_out_of_range")
    if type(walltime_minimum_loops) is not int or not 1 <= walltime_minimum_loops <= 100:
        raise ValueError("walltime_minimum_loops_out_of_range")
    scientific_profile = validate_scientific_profile(
        arguments.get("scientific_profile"), workdirs=workdirs
    )
    if scientific_profile is not None and len(job_ids) != 1:
        raise ValueError("science_profile_requires_one_exact_job_id")
    codex_thread_id = _codex_thread_id(arguments)
    codex_cli_path = _codex_cli_path() if codex_thread_id else None
    if codex_thread_id and not codex_cli_path:
        raise ValueError("monitor_codex_cli_unavailable")
    return {
        "target": target,
        "remote_root": remote_root,
        "queue_workdir_prefix": queue_prefix,
        "job_ids": job_ids,
        "workdirs": workdirs,
        "poll_seconds": poll_seconds,
        "max_seconds": max_seconds,
        "stall_after": stall_after,
        "walltime_minimum_loops": walltime_minimum_loops,
        "wake_on": wake_on,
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
        root / "chem_mcp_shared.py",
        root / "servers" / "authorization.py",
        root / "servers" / "remote_monitor_snapshot.py",
        root / "servers" / "remote_cluster.py",
        repo / "packages/chem_compute_core/src/chem_compute_core/monitor_trend.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/scientific_monitor.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/custodian_vasp_signatures.py",
        repo / "packages/chem_compute_vasp/src/chem_compute_vasp/walltime_monitor.py",
    ]
    digest = hashlib.sha256()
    for path in paths:
        digest.update(str(path.relative_to(repo)).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _start(arguments: JsonDict) -> JsonDict:
    settings = _validated_start(arguments)
    monitor_id = uuid.uuid4().hex
    directory = _monitor_directory(arguments, monitor_id)
    directory.mkdir(parents=True, exist_ok=False)
    state = {
        "schema_version": MONITOR_SCHEMA,
        "monitor_id": monitor_id,
        "status": "starting",
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
        "deadline": time.time() + settings["max_seconds"],
        "source_sha256": _source_fingerprint(),
        "settings": settings,
        "project_root": str(arguments["project_root"]),
        "codex_wakeup": {
            "enabled": bool(settings["codex_thread_id"]),
            "thread_id": settings["codex_thread_id"],
            "cli_path": settings["codex_cli_path"],
            "delivery": "event_only",
            "wake_on": settings["wake_on"],
        },
        "poll_count": 0,
        "consecutive_observation_failures": 0,
        "last_snapshot_sha256": None,
        "last_event_id": None,
        "stop_requested": False,
    }
    _atomic_json(directory / "state.json", state)
    try:
        with (directory / "worker.log").open("ab", buffering=0) as log:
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
    except OSError as exc:
        state.update(status="failed", error=f"worker_start_failed:{type(exc).__name__}", updated_at=_utc_now())
        _atomic_json(directory / "state.json", state)
        return {"status": "failed", "monitor_id": monitor_id, "error": state["error"]}
    _atomic_json(directory / "process.json", {"pid": child.pid, "started_at": _utc_now()})
    return {
        "status": "started",
        "monitor_id": monitor_id,
        "pid": child.pid,
        "monitor_dir": str(directory),
        "poll_seconds": settings["poll_seconds"],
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


def _load_wakeup_receipts(directory: Path) -> list[JsonDict]:
    path = directory / "wakeup_receipts.jsonl"
    if not path.is_file():
        return []
    receipts = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        with contextlib.suppress(json.JSONDecodeError):
            value = json.loads(line)
            if isinstance(value, dict):
                receipts.append(value)
    return receipts


def _append_wakeup_receipt(directory: Path, receipt: JsonDict) -> None:
    with (directory / "wakeup_receipts.jsonl").open("ab") as stream:
        stream.write(_json_bytes(receipt))
        stream.flush()
        os.fsync(stream.fileno())


def _codex_wakeup_message(
    monitor_id: str,
    project_root: str,
    evidence_directory: str,
    event_ids: list[str],
    event_types: list[str],
) -> str:
    return (
        f"Chem Compute 后台监视器 {monitor_id} 发现新事件。"
        f"event_id: {', '.join(event_ids)}; 类型: {', '.join(event_types)}。"
        f"项目目录: {project_root}; 本地证据目录: {evidence_directory}。"
        "请从该目录的 events.jsonl 找到这些 event_id, 校验对应不可变 snapshot-<sha256>.json。"
        "用有边界的只读 Slurm/VASP 输出复核, 区分网络、权限、调度解析和计算异常。"
        "终态后继续解析 OUTCAR/OSZICAR 并独立判断科学收敛, COMPLETED 不代表科学成功。"
        "不得自动提交、取消、重提、续算或写远端计算目录; 处理完后 acknowledge 对应 event_id。"
    )


def _dispatch_pending_wakeups(directory: Path, state: JsonDict) -> JsonDict | None:
    binding = state.get("codex_wakeup")
    if not isinstance(binding, dict) or not binding.get("enabled"):
        return None
    with _file_lock(directory / "wakeup.lock"):
        configured_wake_on = (state.get("settings") or {}).get("wake_on")
        wake_on = (
            DEFAULT_WAKEUP_EVENT_TYPES
            if configured_wake_on is None
            else frozenset(str(value) for value in configured_wake_on)
        )
        events = [
            event
            for event in _load_events(directory, limit=10000)
            if not event.get("handled")
            and event.get("event_type") in wake_on
            and event.get("event_id")
        ]
        if not events:
            return None
        receipts = _load_wakeup_receipts(directory)
        protected: set[str] = set()
        failed_attempts: dict[str, int] = {}
        latest_by_batch = {}
        for receipt in receipts:
            batch_id = str(receipt.get("batch_id") or "")
            if batch_id:
                latest_by_batch[batch_id] = receipt
        for receipt in latest_by_batch.values():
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
        ]
        if not pending:
            return None
        event_ids = [str(event["event_id"]) for event in pending]
        event_types = sorted({str(event["event_type"]) for event in pending})
        batch_id = hashlib.sha256(
            f"{state['monitor_id']}|{'|'.join(sorted(event_ids))}".encode()
        ).hexdigest()
        receipt = {
            "batch_id": batch_id,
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
        return receipt


def _read_state(directory: Path) -> JsonDict:
    state_path = directory / "state.json"
    if not state_path.is_file() or state_path.is_symlink():
        raise ValueError("monitor_not_found")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state.get("schema_version") != MONITOR_SCHEMA:
        raise ValueError("monitor_state_version_unsupported")
    return state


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
    if not process_path.is_file() or process_path.is_symlink():
        return None
    try:
        pid = int(json.loads(process_path.read_text(encoding="utf-8"))["pid"])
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
    return True


def _refresh_worker_state(directory: Path, state: JsonDict) -> JsonDict:
    active_states = {"starting", "monitoring", "event_ready", "stop_requested"}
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
    latest_snapshot = (
        json.loads(latest_path.read_text(encoding="utf-8"))
        if latest_path.is_file() and not latest_path.is_symlink()
        else None
    )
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
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    handled = set()
    receipts = directory / "handled.jsonl"
    if receipts.is_file():
        for line in receipts.read_text(encoding="utf-8", errors="replace").splitlines():
            with contextlib.suppress(json.JSONDecodeError):
                item = json.loads(line)
                if isinstance(item, dict) and item.get("event_id"):
                    handled.add(str(item["event_id"]))
    for item in rows:
        item["handled"] = item.get("event_id") in handled
    return rows


def _append_event(
    directory: Path, event: JsonDict, snapshot: JsonDict | None = None
) -> bool:
    path = directory / "events.jsonl"
    with _file_lock(directory / "events.lock"):
        existing = _load_events(directory, limit=10000)
        dedupe_key = event["dedupe_key"]
        if any(item.get("dedupe_key") == dedupe_key for item in existing):
            return False
        if snapshot is not None:
            actual_sha256 = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
            if actual_sha256 != event.get("snapshot_sha256"):
                raise ValueError("monitor_event_snapshot_hash_mismatch")
            snapshot_name = f"snapshot-{event['snapshot_sha256']}.json"
            snapshot_path = directory / snapshot_name
            if snapshot_path.is_symlink():
                raise ValueError("monitor_snapshot_symlink_forbidden")
            if not snapshot_path.exists():
                _atomic_json(snapshot_path, snapshot)
            event["snapshot_path"] = snapshot_name
        with path.open("ab") as stream:
            stream.write(_json_bytes(event))
            stream.flush()
            os.fsync(stream.fileno())
    return True


def _state_name(record: object) -> str:
    if not isinstance(record, dict):
        return ""
    raw = str(record.get("JobState") or record.get("State") or record.get("state") or "")
    return re.split(r"[ +]", raw.strip().upper(), maxsplit=1)[0]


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
    for job_id in state["settings"]["job_ids"]:
        record = lookup.get(job_id)
        scheduler_state = _state_name(record)
        if scheduler_state in TERMINAL_STATES:
            event_type = "terminal"
            severity = "error" if scheduler_state in FAILED_TERMINAL_STATES else "info"
            add(
                event_type,
                severity,
                f"{job_id}:{scheduler_state}",
                {"job_id": job_id, "scheduler_state": scheduler_state, "scientific_success": False},
            )
        elif record is None:
            errors = jobs.get("errors_by_job") if isinstance(jobs.get("errors_by_job"), dict) else {}
            failure = (errors.get(job_id) or {}).get("failure_class")
            if failure == "scheduler_job_not_found" and status == "completed":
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

    fatal_markers = summary.get("fatal_markers") or []
    for marker in fatal_markers:
        name = str(marker.get("marker") or "unknown")
        refs = sorted(str(value) for value in marker.get("source_refs") or [])
        for source_ref in refs or [""]:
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
    if (directory / "stop").exists():
        state.update(status="stopped", stop_requested=True, updated_at=_utc_now())
        return state
    if now >= float(state["deadline"]):
        latest_path = directory / "latest_snapshot.json"
        latest_snapshot = (
            json.loads(latest_path.read_text(encoding="utf-8"))
            if latest_path.is_file() and not latest_path.is_symlink()
            else None
        )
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
            "details": {"reason": "deadline_reached", "poll_count": state.get("poll_count", 0)},
            "handled": False,
        }
        _append_event(directory, event, latest_snapshot)
        state.update(status="expired", last_event_id=event["event_id"], updated_at=_utc_now())
        _dispatch_pending_wakeups(directory, state)
        return state
    arguments = {
        **state["settings"],
        "include_parser_files": False,
        "include_structure_files": bool(state["settings"].get("scientific_profile")),
        "lines": 80,
        "timeout_seconds": min(300, max(30, int(state["settings"]["poll_seconds"]))),
    }
    try:
        snapshot = snapshot_provider(arguments)
        if not isinstance(snapshot, dict):
            raise TypeError("monitor_snapshot_result_invalid")
    except Exception as exc:
        snapshot = {"status": "failed", "error": {"failure_class": type(exc).__name__}}
    _apply_scientific_profile(state, snapshot)
    serialized = _json_bytes(snapshot)
    snapshot_sha256 = hashlib.sha256(serialized).hexdigest()
    _atomic_json(directory / "latest_snapshot.json", snapshot)
    state["poll_count"] = int(state.get("poll_count") or 0) + 1
    state["last_snapshot_sha256"] = snapshot_sha256
    state["last_observed_at"] = snapshot.get("observed_at") or _utc_now()
    summary = _snapshot_summary(snapshot)
    state["last_snapshot_status"] = snapshot.get("status")
    state["last_summary"] = summary
    if snapshot.get("status") in {"failed", "partial", "blocked"}:
        state["consecutive_observation_failures"] = int(state.get("consecutive_observation_failures") or 0) + 1
    else:
        state["consecutive_observation_failures"] = 0
    emitted = []
    candidates = _candidate_events(state, snapshot, snapshot_sha256)
    terminal_jobs = state.setdefault("terminal_jobs", {})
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
    has_unhandled_events = any(not event.get("handled") for event in unhandled_events)
    if terminal_event_detected:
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
    return state


def _snapshot_provider(arguments: JsonDict) -> JsonDict:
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


def run_worker(directory: Path) -> None:
    with _file_lock(directory / "worker.lock"):
        state = _read_state(directory)
        if _source_fingerprint() != state.get("source_sha256"):
            error = "worker_source_changed"
            event = {
                "event_id": uuid.uuid4().hex,
                "monitor_id": str(state["monitor_id"]),
                "event_type": "monitor_blocked",
                "severity": "error",
                "observed_at": _utc_now(),
                "dedupe_key": hashlib.sha256(
                    f"{state['monitor_id']}|monitor_blocked|{error}".encode()
                ).hexdigest(),
                "snapshot_sha256": state.get("last_snapshot_sha256"),
                "snapshot_path": "latest_snapshot.json",
                "details": {"failure_class": error},
                "handled": False,
            }
            latest_path = directory / "latest_snapshot.json"
            latest_snapshot = (
                json.loads(latest_path.read_text(encoding="utf-8"))
                if latest_path.is_file() and not latest_path.is_symlink()
                else None
            )
            if latest_snapshot is not None:
                event["snapshot_sha256"] = hashlib.sha256(
                    _json_bytes(latest_snapshot)
                ).hexdigest()
            _append_event(directory, event, latest_snapshot)
            state.update(
                status="blocked",
                error=error,
                last_event_id=event["event_id"],
                updated_at=_utc_now(),
            )
            wakeup = _dispatch_pending_wakeups(directory, state)
            if wakeup is not None:
                state["last_wakeup"] = wakeup
            _atomic_json(directory / "state.json", state)
            return
        try:
            while True:
                state = monitor_tick(directory, state, _snapshot_provider)
                _atomic_json(directory / "state.json", state)
                if state["status"] in {"stopped", "expired", "completed", "failed", "blocked"}:
                    return
                interval = int(state["settings"]["poll_seconds"])
                for _ in range(interval):
                    if (directory / "stop").exists() or time.time() >= float(state["deadline"]):
                        break
                    time.sleep(1)
        except BaseException as exc:
            error = f"worker_crash:{type(exc).__name__}"
            latest_path = directory / "latest_snapshot.json"
            latest_snapshot = (
                json.loads(latest_path.read_text(encoding="utf-8"))
                if latest_path.is_file() and not latest_path.is_symlink()
                else None
            )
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
            _atomic_json(directory / "state.json", state)
            raise


def background_monitor_control(arguments: JsonDict) -> JsonDict:
    action = str(arguments.get("action") or "").strip().lower()
    if action == "start":
        return _start(arguments)
    monitor_id = str(arguments.get("monitor_id") or "")
    directory = _monitor_directory(arguments, monitor_id)
    state = _read_state(directory)
    state = _refresh_worker_state(directory, state)
    if action == "status":
        return {
            "status": "ok",
            "monitor": state,
            "recent_events": _load_events(directory, limit=10),
            "recent_wakeups": _load_wakeup_receipts(directory)[-10:],
            "latest_snapshot_path": str(directory / "latest_snapshot.json") if (directory / "latest_snapshot.json").exists() else None,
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
        snapshot_name = str(event.get("snapshot_path") or "")
        snapshot_path = directory / snapshot_name
        if snapshot_path.parent != directory or not re.fullmatch(
            r"snapshot-[0-9a-f]{64}\.json", snapshot_name
        ):
            raise ValueError("monitor_snapshot_path_invalid")
        if not snapshot_path.is_file() or snapshot_path.is_symlink():
            raise ValueError("monitor_snapshot_missing")
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
        if digest != expected_hash:
            raise ValueError("monitor_snapshot_hash_mismatch")
        return {
            "status": "ok",
            "event_id": event_id,
            "snapshot_sha256": digest,
            "snapshot": snapshot,
            "can_promote_to_success": False,
        }
    if action == "acknowledge":
        event_ids = [str(value) for value in arguments.get("event_ids") or []]
        if not event_ids or len(event_ids) > 100 or len(event_ids) != len(set(event_ids)):
            raise ValueError("monitor_event_ids_required_or_invalid")
        known = {str(item.get("event_id")) for item in _load_events(directory, limit=10000)}
        unknown = sorted(set(event_ids) - known)
        if unknown:
            raise ValueError("monitor_event_id_unknown")
        with _file_lock(directory / "handled.lock"):
            path = directory / "handled.jsonl"
            existing = {
                str(item.get("event_id"))
                for item in _load_events(directory, limit=10000)
                if item.get("handled")
            }
            with path.open("ab") as stream:
                for event_id in event_ids:
                    if event_id not in existing:
                        stream.write(_json_bytes({"event_id": event_id, "handled_at": _utc_now()}))
                stream.flush()
                os.fsync(stream.fileno())
        return {"status": "acknowledged", "monitor_id": monitor_id, "event_ids": event_ids}
    if action == "stop":
        if state.get("status") in {"stopped", "expired", "completed", "failed", "blocked"}:
            return {"status": state.get("status"), "monitor_id": monitor_id, "stop_requested": False}
        (directory / "stop").touch(exist_ok=True)
        state.update(status="stop_requested", stop_requested=True, updated_at=_utc_now())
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


def _scientific_profile_schema() -> JsonDict:
    schema = IntactAdsorbateMonitorProfile.model_json_schema()

    def rebase(value):
        if isinstance(value, dict):
            return {
                key: (
                    child.replace(
                        "#/$defs/", "#/properties/scientific_profile/$defs/"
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
                "Start or control a bounded detached read-only VASP monitor. On terminal, fatal-marker, "
                "walltime-budget-risk, stalled, or ambiguous nested-progress events selected by wake_on, queue one message to "
                "the calling Codex thread; sampling is silent and the worker never submits, cancels, or "
                "restarts jobs. Walltime risk is a bounded estimate from finite Slurm TimeLimit/RunTime "
                "and recent OUTCAR LOOP timing; it does not establish convergence or job failure."
            ),
            input_schema={
                **object_schema(
                    {
                    "action": {"type": "string", "enum": ["start", "status", "events", "snapshot", "acknowledge", "stop"]},
                    "monitor_id": {"type": "string"},
                    "event_id": {"type": "string"},
                    "project_root": {"type": "string"},
                    "codex_thread_id": {
                        "type": "string",
                        "description": "Optional Codex thread override; defaults to CODEX_THREAD_ID from the calling session.",
                    },
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "queue_workdir_prefix": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": MAX_JOB_IDS, "uniqueItems": True},
                    "workdirs": {"type": "array", "items": {"type": "string"}, "maxItems": MAX_WORKDIRS, "uniqueItems": True},
                    "poll_seconds": {"type": "integer", "minimum": 15, "maximum": MAX_POLL_SECONDS, "default": 60},
                    "max_seconds": {"type": "integer", "minimum": 60, "maximum": MAX_RUNTIME_SECONDS, "default": 86400},
                    "stall_after": {"type": "integer", "minimum": 3, "maximum": 128, "default": 6},
                    "walltime_minimum_loops": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "default": 10,
                        "description": "Emit a read-only walltime-risk event when the most recent OUTCAR LOOP time times this count exceeds the remaining finite Slurm TimeLimit. This is an estimate, not a convergence or completion prediction.",
                    },
                    "wake_on": {
                        "type": "array",
                        "items": {"type": "string", "enum": list(WAKEUP_EVENT_TYPE_NAMES)},
                        "uniqueItems": True,
                        "default": sorted(DEFAULT_WAKEUP_EVENT_TYPES),
                        "description": "Event types that wake the bound Codex thread. The default is terminal or actionable abnormal/scientific events; use an explicit list to narrow or [] to record without automatic wakeup.",
                    },
                    "scientific_profile": {
                        "description": (
                            "Optional evidence-bound VASP scientific monitor profile. "
                            "The intact-adsorbate profile requires explicit atom mapping, "
                            "required bonds, per-bond distance criteria, evidence refs, and "
                            "one exact remote workdir. It only alerts; it never stops or repairs jobs."
                        ),
                        **_scientific_profile_schema(),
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
                            "properties": {"action": {"const": "start"}},
                            "required": ["action"],
                        },
                        "then": {
                            "required": ["project_root", "target", "remote_root", "job_ids"]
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


if __name__ == "__main__":
    run_worker(Path(sys.argv[1]).resolve())
