"""Existing notification selection, delivery attempts and acknowledgement settlement."""
from __future__ import annotations

import hashlib
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from chem_mcp_shared import JsonDict
from monitor_notifications import WAKEUP_EVENT_TYPES, readable_wakeup, record_delivery
from project_monitor_store import (
    _append_wakeup_receipt,
    _file_lock,
    _load_events,
    _load_wakeup_receipts,
    _reload_monitor_settings,
)
from project_monitor_values import (
    MAX_WAKEUP_ATTEMPTS,
    WAKEUP_ATTEMPT_LEASE_SECONDS,
    WAKEUP_TIMEOUT_SECONDS,
    _parse_utc_timestamp,
    _utc_now,
)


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
