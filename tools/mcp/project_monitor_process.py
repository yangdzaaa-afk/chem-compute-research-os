"""Detached worker process identity, version compatibility and liveness observation."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from chem_mcp_shared import JsonDict
from project_monitor_delivery import _dispatch_pending_wakeups
from project_monitor_store import _append_event, _atomic_json, _stored_json
from project_monitor_values import _json_bytes, _utc_now


def _source_fingerprint() -> str:
    root = Path(__file__).resolve().parent
    repo = root.parents[1]
    paths = [
        root / "project_background.py",
        root / "project_monitor_values.py",
        root / "project_monitor_config.py",
        root / "project_monitor_store.py",
        root / "project_monitor_process.py",
        root / "project_monitor_delivery.py",
        root / "project_monitor_events.py",
        root / "project_monitor_observation.py",
        root / "project_monitor_worker.py",
        root / "project_monitor_registration.py",
        root / "project_monitor_control.py",
        root / "project_monitor_catalog.py",
        root / "monitor_storage.py",
        root / "monitor_notifications.py",
        root / "chem_mcp_shared.py",
        root / "servers" / "authorization.py",
        root / "servers" / "remote_monitor_snapshot.py",
        root / "servers" / "remote_slurm_monitor.py",
        root / "servers" / "remote_cluster.py",
        repo / "packages/chem_compute_core/src/chem_compute_core/monitor_trend.py",
        repo / "packages/chem_compute_ops/src/chem_compute_ops/remote_slurm_monitor.py",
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
            [sys.executable, str(Path(__file__).with_name("project_background.py").resolve()), str(directory)],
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
            "command": str(Path(__file__).with_name("project_background.py").resolve()),
            "directory": str(directory.resolve()),
        },
    )
    return int(child.pid)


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
