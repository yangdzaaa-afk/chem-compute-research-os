"""Monitor state, immutable snapshots, event deduplication and heartbeat persistence."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time
import uuid
from pathlib import Path

import monitor_storage
from chem_mcp_shared import JsonDict
from monitor_notifications import POLICY_VERSION
from project_monitor_values import MONITOR_SCHEMA, _json_bytes, _utc_now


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
