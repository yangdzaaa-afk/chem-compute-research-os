"""Database task references and compact changes for the existing durable store."""

from __future__ import annotations

import hashlib
import re
from copy import deepcopy
from typing import Any, cast

from chem_compute_core.runtime_support import JsonDict

EVENT_SCHEMA = "chem.compute.task-event.v2"
_REF = re.compile(
    r"chem-task://([a-f0-9]{64})/([A-Za-z0-9][A-Za-z0-9_.-]{0,127})(?:/([a-f0-9]{32}))?"
)


def task_record_ref(record: JsonDict, *, current: bool = False) -> str:
    root = f"chem-task://{record['project_root_sha256']}/{record['task_id']}"
    return root if current else root + "/" + record["event_id"]


def task_record_receipt(reference: str) -> JsonDict:
    """Only real legacy/exported files are described as paths."""
    return {
        "task_record_ref" if reference.startswith("chem-task://") else "task_record_path": reference
    }


def parse_task_record_ref(reference: str, project_root: str) -> tuple[str, str | None]:
    match = _REF.fullmatch(reference)
    if not match or match[1] != hashlib.sha256(project_root.encode()).hexdigest():
        raise ValueError("task_record_project_mismatch")
    return match[2], match[3]


def record_changes(
    previous: JsonDict, record: JsonDict, prefix: tuple[str, ...] = ()
) -> list[JsonDict]:
    """Keep changed leaves; unchanged plans, input text and receipts are omitted."""
    changes = []
    for key in sorted(previous.keys() | record.keys()):
        path = [*prefix, key]
        if key not in record:
            changes.append({"path": path, "remove": True})
        elif key not in previous or previous[key] != record[key]:
            if isinstance(previous.get(key), dict) and isinstance(record[key], dict):
                changes.extend(record_changes(previous[key], record[key], tuple(path)))
            else:
                changes.append({"path": path, "value": deepcopy(record[key])})
    return changes


def apply_record_changes(record: JsonDict, changes: list[JsonDict]) -> JsonDict:
    output = deepcopy(record)
    for change in changes:
        path = change["path"]
        target = output
        for key in path[:-1]:
            target = target.setdefault(key, {})
        if change.get("remove"):
            target.pop(path[-1], None)
        else:
            target[path[-1]] = deepcopy(change["value"])
    return output


def task_event(record: JsonDict, previous: JsonDict) -> JsonDict:
    ignored = {"last_observation", "last_queried_at_ns", "repeat_count", "last_repeated_at_ns"}
    old = {key: value for key, value in previous.items() if key not in ignored}
    new = {key: value for key, value in record.items() if key not in ignored}
    return {
        "version": EVENT_SCHEMA,
        "task_id": record["task_id"],
        "event_id": record["event_id"],
        "recorded_at_ns": record["recorded_at_ns"],
        "action": record["action"],
        "status": record["status"],
        "previous_event_id": previous.get("event_id"),
        "changes": record_changes(old, new),
    }


def meaningful_task_change(previous: JsonDict, record: JsonDict, result: JsonDict) -> bool:
    if not previous:
        return True
    action = record["action"]
    # Every executed attempt remains separate, including failures with equal text.
    if action not in {"status", "reconcile", "prepare", "submit", "submit_intent"}:
        return True
    if action in {"submit", "submit_intent"} and (
        record.get("submission_uncertain")
        or result.get("submit_executed")
        or result.get("submission_performed")
        or result.get("submission_attempted")
        or (result.get("details", {}).get("submission") or {}).get("submission_attempted")
    ):
        return True
    fields = (
        "status",
        "context",
        "job_ids",
        "input_identity",
        "output_identity",
        "analysis_id",
        "scheduler_terminal_confirmed",
        "submission_uncertain",
        "lifecycle_stage",
        "blockers",
        "warnings",
        "failure_diagnosis",
        "assessment",
        "preparation_plan",
        "task_intent",
        "input_revision",
    )
    return any(previous.get(key) != record.get(key) for key in fields)


def stored_result(result: JsonDict) -> JsonDict:
    """Retain operation context while redacting credentials and raw diagnosis logs."""

    def clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: "[redacted]"
                if re.search(
                    r"(?i)(password|secret|^(authorization|token)$|access[_-]?token|refresh[_-]?token|api[_-]?key)",
                    key,
                )
                and not isinstance(item, (dict, list))
                else clean(item)
                for key, item in value.items()
                if not key.startswith("_")
            }
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, str):
            return re.sub(
                r"(?i)\b(password|secret|token|authorization|access[_ -]?token|refresh[_ -]?token|api[_ -]?key)\b\s*[:=]\s*[^,;\s]+",
                r"\1=[redacted]",
                value,
            )
        return value

    return cast(dict[str, Any], clean(result))
