"""Existing monitor status, update, stop and snapshot tool actions."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import monitor_storage
from chem_mcp_shared import JsonDict
from monitor_notifications import NOTIFICATION_FIELDS
from project_monitor_config import _monitor_directory, _validated_start
from project_monitor_delivery import _refresh_notification_delivery
from project_monitor_process import _refresh_worker_state, _spawn_worker, _worker_is_alive
from project_monitor_registration import _start, recover_background_monitors
from project_monitor_store import (
    _append_registry_event,
    _atomic_json,
    _file_lock,
    _load_events,
    _load_wakeup_receipts,
    _read_state,
    _reload_monitor_settings,
    _stored_json,
    _suppressed_event_count,
)
from project_monitor_values import RECOVERY_ACTIVE_STATES, _json_bytes, _recovering_status, _utc_now


def _update_monitor(directory: Path, arguments: JsonDict) -> JsonDict:
    allowed = {
        *NOTIFICATION_FIELDS,
        "wake_on",
        "poll_seconds",
        "scientific_profile",
        "stall_after",
        "walltime_minimum_loops",
        # Job membership can be reconciled in place.  The monitor identity,
        # thread binding and deadline stay attached to this worker.
        "job_ids",
        "workdirs",
        "queue_workdir_prefix",
        "remote_root",
    }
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
        for field in ("job_ids", "workdirs"):
            values = merged.get(field)
            if isinstance(values, list):
                merged[field] = list(dict.fromkeys(str(value).strip() for value in values))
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
        # Preserve observations for jobs that remain watched, while dropping
        # stale terminal entries so newly attached jobs must be observed from
        # the current scheduler snapshot.
        requested = set(settings.get("job_ids") or [])
        terminal_jobs = state.get("terminal_jobs")
        if isinstance(terminal_jobs, dict):
            state["terminal_jobs"] = {
                str(job_id): value
                for job_id, value in terminal_jobs.items()
                if str(job_id) in requested
            }
        state["settings"] = settings
        state["settings_revision"] = revision
        state["updated_at"] = _utc_now()
        _atomic_json(directory / "state.json", state)
        _reload_monitor_settings(directory, state)
        _append_registry_event(directory, action="updated")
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
