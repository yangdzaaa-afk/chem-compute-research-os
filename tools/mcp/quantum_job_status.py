"""Read-only adaptation of existing quantum-engine scheduler observations."""

from __future__ import annotations

import posixpath
import re
from typing import Any

SCHEMA = "chem.compute.scheduler-observation.v1"
_ID = re.compile(r"[0-9]+(?:_[0-9]+)?")
_FAILED = {"FAILED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL", "BOOT_FAIL", "DEADLINE", "PREEMPTED"}
_RUNNING = {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SIGNALING", "STAGE_OUT"}
_PENDING = {"PENDING", "REQUEUED", "REQUEUE_HOLD", "REQUEUE_FED"}


def _state(row: dict[str, Any]) -> str:
    raw = str(row.get("JobState") or row.get("State") or "").strip()
    # sacct adds the cancelling operator; truncated state names are not evidence.
    return "CANCELLED" if re.fullmatch(r"CANCELLED(?: by [0-9]+)?", raw) else raw


def allocation_job_id(row: dict[str, Any]) -> str:
    value = str(row.get("JobId") or row.get("JobID") or "")
    if "." in value:
        return value
    if row.get("JobId") and row.get("JobID") and str(row["JobId"]) != str(row["JobID"]):
        return ""
    array, index = row.get("ArrayJobId"), row.get("ArrayTaskId")
    if array is not None and index is not None and str(index).isdigit():
        return f"{array}_{index}"
    return value


def _successful(execution: Any) -> bool:
    return isinstance(execution, dict) and (
        (execution.get("status") == "completed" and execution.get("exit_code") == 0)
        or (execution.get("status") == "fixture" and execution.get("exit_code") in {None, 0})
    )


def scheduler_observation(scheduler: dict[str, Any], job_ids: list[str]) -> dict[str, Any]:
    """Only unique requested allocations and successful per-source reads count."""
    result = scheduler.get("result")
    usable = scheduler.get("call_status") == "ok" and isinstance(result, dict)
    data = result if usable else {}
    usable = usable and data.get("status") in {"ok", "partial_ok"}
    valid_request = (
        bool(job_ids)
        and len(set(job_ids)) == len(job_ids)
        and all(_ID.fullmatch(job) for job in job_ids)
    )
    observations = []
    for job in dict.fromkeys(job_ids):
        item: dict[str, Any] = {
            "job_id": job,
            "status": "unknown",
            "terminal_confirmed": False,
            "reason": "scheduler_evidence_unavailable",
        }
        observations.append(item)
        if not usable or not valid_request:
            continue
        if isinstance(data.get("lookup_by_job"), dict):
            # Framed VASP monitor already validates per-source reads. Preserve its
            # missing/conflicting-source failures even if other jobs were observed.
            if job in (data.get("errors_by_job") or {}):
                continue
            receipt = data.get("execution") or {}
            if receipt.get("status") not in {"completed", "partial", "fixture"}:
                continue
            source_kind = "fixture" if receipt.get("execution_location") == "fixture" else "remote"
            primary = data["lookup_by_job"].get(job)
            account = (data.get("accounting_by_job") or {}).get(job)
            if not isinstance(primary, dict) or allocation_job_id(primary) != job:
                continue
            if isinstance(account, dict):
                if allocation_job_id(account) != job or _state(account) != _state(primary):
                    item["reason"] = "scheduler_observations_conflict"
                    continue
                first_exit, second_exit = primary.get("ExitCode"), account.get("ExitCode")
                if first_exit and second_exit and first_exit != second_exit:
                    item["reason"] = "scheduler_observations_conflict"
                    continue
                first_dir, second_dir = primary.get("WorkDir"), account.get("WorkDir")
                if (
                    first_dir
                    and second_dir
                    and posixpath.normpath(str(first_dir)) != posixpath.normpath(str(second_dir))
                ):
                    item["reason"] = "scheduler_observations_conflict"
                    continue
                primary = {**primary, "ExitCode": first_exit or second_exit}
        else:
            rows = data.get("jobs") or []
            matches = [r for r in rows if isinstance(r, dict) and allocation_job_id(r) == job]
            if len(matches) != 1:
                item["reason"] = "scheduler_job_missing_or_duplicate"
                continue
            primary = matches[0]
            evidence = (data.get("failed_by_job") or {}).get(job) or {}
            source = "fallback" if primary.get("detail_source") == "sacct" else "primary"
            if not _successful(evidence.get(source)):
                continue
            source_kind = "fixture" if evidence[source].get("status") == "fixture" else "remote"
        raw, exit_code = _state(primary), str(primary.get("ExitCode") or "")
        status = (
            "completed"
            if raw == "COMPLETED" and exit_code == "0:0"
            else "cancelled"
            if raw == "CANCELLED"
            else "failed"
            if raw in _FAILED
            else "running"
            if raw in _RUNNING
            else "pending"
            if raw in _PENDING
            else "waiting"
            if raw == "SUSPENDED"
            else "unknown"
        )
        item.update(
            status=status,
            raw_state=raw,
            exit_code=exit_code,
            source_kind=source_kind,
            terminal_confirmed=status in {"completed", "failed", "cancelled"},
            reason="scheduler_observed"
            if status != "unknown"
            else "scheduler_state_or_exit_unconfirmed",
        )
        if primary.get("WorkDir"):
            item["workdir"] = str(primary["WorkDir"])
    states = {item["status"] for item in observations}
    terminal = bool(observations) and all(item["terminal_confirmed"] for item in observations)
    status = (
        "unknown"
        if not states or "unknown" in states
        else "running"
        if "running" in states
        else "waiting"
        if "waiting" in states
        else "pending"
        if "pending" in states
        else "failed"
        if "failed" in states
        else "cancelled"
        if "cancelled" in states
        else "completed"
    )
    return {
        "schema_version": SCHEMA,
        "job_ids": job_ids,
        "jobs": observations,
        "status": status,
        "terminal_confirmed": terminal,
        **({"job_id": job_ids[0]} if len(job_ids) == 1 else {}),
    }
