"""Monitor limits, timestamp values and the single SDK thread binding."""
from __future__ import annotations

import contextlib
import json
import re
from contextvars import ContextVar
from datetime import UTC, datetime

from chem_mcp_shared import JsonDict
from monitor_notifications import SCIENCE_EVENTS, WAKEUP_EVENT_TYPES, notification_settings

MONITOR_SCHEMA = "chem.compute.background-monitor.v1"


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


def _recovering_status(state: JsonDict) -> str:
    status = str(state["status"])
    return status if status in {"delivery_pending", "stop_requested"} else "starting"


def _state_name(record: object) -> str:
    if not isinstance(record, dict):
        return ""
    raw = str(record.get("JobState") or record.get("State") or record.get("state") or "")
    return re.split(r"[ +]", raw.strip().upper(), maxsplit=1)[0]
